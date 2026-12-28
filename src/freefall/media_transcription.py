"""Optional local multilingual caption drafts from a rights-reviewed media clip.

The existing pinned Freefall Whisper models perform recognition. No cloud
fallback, no model download here. A transcript is untrusted content, not task
instructions. Chunk-based timings are explicitly approximate, never words.
"""

from __future__ import annotations

import asyncio
import math
import textwrap
import unicodedata
from pathlib import Path

from .audio import local_speech
from .audio.languages import LANGUAGES, normalize_language
from .audio.utterance import clean_transcript, heard_speech

MODELS = {"whisper:small", "whisper:turbo"}
RATE = 16000
CHUNK_SECONDS = 5


def caption_spec(value: object) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"model", "language"}:
        raise ValueError("auto_caption requires model and language")
    model = value["model"]
    if not isinstance(model, str) or model not in MODELS:
        raise ValueError("Choose whisper:small or whisper:turbo for multilingual captions")
    raw = value["language"]
    if not isinstance(raw, str):
        raise ValueError("Caption language must be a code or auto")
    language = normalize_language(raw)
    if language and (language not in LANGUAGES or (language == "yue" and model == "whisper:small")):
        raise ValueError("Language not supported by the chosen Whisper profile; choose auto or a supported code")
    return {"model": model, "language": language}


def check_ready(spec: dict) -> None:
    why = local_speech.problem(spec["model"])
    if why:
        raise ValueError(f"Local caption model unavailable. {why}")


def _caption_text(text: str) -> list[str]:
    # Preserve recognized words in the transcript; substitute only unsafe
    # subtitle markup glyphs in display text, and allow one or two lines.
    display = text.translate(str.maketrans({"<": "＜", ">": "＞", "{": "｛", "}": "｝", "\\": "＼"}))
    display = "".join(c if c.isprintable() else " " for c in display)
    # Preserve word and complex-script boundaries rather than forcing an
    # arbitrary character split. Long unbroken phrases remain in the transcript
    # for review instead of being broken into potentially invalid glyphs.
    lines = textwrap.wrap(display, width=38, break_long_words=False, break_on_hyphens=False)
    if any(len(line) > 42 for line in lines):
        return []
    return ["\n".join(lines[i : i + 2]) for i in range(0, len(lines), 2)]


def caption_quality_warnings(cues: list[dict], language: str = "") -> list[dict]:
    """Editorial review hints only; script heuristics are not language detection."""
    warnings = []
    for cue in cues:
        text = cue["text"]
        limit = 20
        if language in {"zh", "ja", "yue"} or any(
            "CJK" in unicodedata.name(c, "")
            or "HIRAGANA" in unicodedata.name(c, "")
            or "KATAKANA" in unicodedata.name(c, "")
            for c in text
        ):
            limit = 7
        elif language == "ko" or any("HANGUL" in unicodedata.name(c, "") for c in text):
            limit = 14
        elif language in {"ta", "hi", "te", "kn", "ml", "bn", "gu", "pa", "mr", "as", "ne"} or any(
            any(
                script in unicodedata.name(c, "")
                for script in ("TAMIL", "DEVANAGARI", "TELUGU", "KANNADA", "MALAYALAM", "BENGALI")
            )
            for c in text
        ):
            limit = 18
        elif language in {"ar", "he", "ur", "fa", "ps", "sd", "yi"} or any(
            unicodedata.bidirectional(c) in {"R", "AL"} for c in text
        ):
            limit = 19
        # Approximate glyph count (not exact Unicode grapheme clusters).
        glyphs = sum(c.isprintable() and not c.isspace() and not unicodedata.category(c).startswith("M") for c in text)
        seconds = (cue["end_ms"] - cue["start_ms"]) / 1000
        if seconds > 0 and glyphs / seconds > limit:
            warnings.append(
                {
                    "start_ms": cue["start_ms"],
                    "message": f"Review caption reading speed (estimated {glyphs / seconds:.1f} glyphs/s)",
                }
            )
        if seconds < 0.8 and len(text.split()) > 1:
            warnings.append({"start_ms": cue["start_ms"], "message": "Review very brief multiword caption"})
    return warnings


async def draft_pcm(pcm: bytes, spec: dict, transcriber=None) -> dict:
    """Make reviewable bounded captions, with estimated chunk timings."""
    if len(pcm) % 2 or len(pcm) > RATE * 2 * 180:
        raise ValueError("Invalid or overlong caption audio")
    adapter = transcriber or local_speech.LocalTranscription(spec["model"], spec["language"])
    chunks, captions, warnings = [], [], []
    step = RATE * 2 * CHUNK_SECONDS
    for offset in range(0, len(pcm), step):
        samples = pcm[offset : offset + step]
        start_ms = offset * 1000 // (RATE * 2)
        end_ms = (offset + len(samples)) * 1000 // (RATE * 2)
        if end_ms <= start_ms or not heard_speech(samples, RATE):
            continue
        text = clean_transcript(await adapter.transcribe(samples, RATE))
        if not text:
            continue
        chunks.append({"start_ms": start_ms, "end_ms": end_ms, "text": text})
        pages = _caption_text(text)
        if not pages:
            warnings.append(
                {
                    "start_ms": start_ms,
                    "message": "Long unbroken phrase requires manual caption layout; transcript preserved",
                }
            )
            continue
        # Equal time per page within the actual audio chunk. Not word alignment.
        # If a recognizer produces unreasonable text, stop instead of fabricate
        # zero-length cues or drop the words.
        if len(pages) > 6 or (end_ms - start_ms) < len(pages) * 250:
            warnings.append({"start_ms": start_ms, "message": "Dense transcript requires manual caption timing"})
            continue
        span = end_ms - start_ms
        for i, page in enumerate(pages):
            captions.append(
                {
                    "start_ms": start_ms + span * i // len(pages),
                    "end_ms": start_ms + span * (i + 1) // len(pages),
                    "text": page,
                }
            )
    return {
        "model": spec["model"],
        "language_hint": spec["language"] or "auto",
        "timing": "estimated_from_five_second_audio_chunks",
        "requires_review": True,
        "transcript_chunks": chunks,
        "captions": captions,
        "quality_warnings": warnings + caption_quality_warnings(captions, spec["language"]),
    }


def draft_clip(ffmpeg: Path, source: Path, start: float, duration: float, spec: dict) -> dict:
    """Extract the selected local audio only, then use pinned local ASR."""
    from .youtube_workflow import _run, validate_captions

    if not math.isfinite(duration) or not 1 <= duration <= 180 or not math.isfinite(start) or start < 0:
        raise ValueError("Invalid caption clip timing")
    pcm = _run(
        ffmpeg,
        [
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm",
            "-ss",
            str(start),
            "-i",
            str(source),
            "-t",
            str(duration),
            "-map",
            "0:a:0",
            "-vn",
            "-sn",
            "-dn",
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-c:a",
            "pcm_s16le",
            "-f",
            "s16le",
            "-",
        ],
        timeout=max(30, int(duration * 2)),
    )
    # Some audio containers add a fraction of a frame. Never create cues
    # beyond the requested clip, even if extraction returned excess samples.
    pcm = pcm[: int(duration * RATE) * 2]
    result = asyncio.run(draft_pcm(pcm, spec))
    result["captions"] = validate_captions(result["captions"], duration)
    return result
