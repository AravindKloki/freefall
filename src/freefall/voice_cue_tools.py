"""Deterministic local voice-cue preparation and evidence review.

These helpers do not synthesize, transcribe, infer emotion, open files, or
accept generated speech as human-quality training data. The actual provider
and user-reviewed audio remain separate.
"""

from __future__ import annotations

import math
import re
import unicodedata

from .narration_mix import DIRECTIONS

LANGUAGES = {"ta", "en", "ta-en"}
PROFILES = {
    "ta": ("ta_female", "ta_male"),
    "en": ("en_female", "en_male"),
    "ta-en": ("ta_female", "ta_male", "en_female", "en_male"),
}
MAX_TEXT = 1200
MAX_ALIASES = 24


def _plain(value, limit, caption):
    if (
        not isinstance(value, str)
        or not 1 <= len(value.strip()) <= limit
        or any(unicodedata.category(c) in {"Cc", "Cs"} and c not in "\n\t\r" for c in value)
        or any(c in value for c in "<>")
    ):
        raise ValueError(f"Use bounded plain text for {caption}; no raw model control tags")
    return unicodedata.normalize("NFC", value)


def _word_char(ch):
    # Tamil combining vowel signs and virama must count as word characters, not
    # boundaries. Python's \w alone excludes these marks.
    return bool(ch) and unicodedata.category(ch)[0] in {"L", "M", "N"}


def prepare_voice_cue(text, language, profile_id, direction, aliases=None):
    """Apply explicit, bounded pronunciation aliases once without changing source text."""
    if (
        not isinstance(language, str)
        or language not in LANGUAGES
        or not isinstance(profile_id, str)
        or profile_id not in PROFILES[language]
        or not isinstance(direction, str)
        or direction not in DIRECTIONS
    ):
        raise ValueError("Select an explicit supported language, voice profile and direction")
    original = _plain(text, MAX_TEXT, "transcript")
    aliases = [] if aliases is None else aliases
    if not isinstance(aliases, list) or len(aliases) > MAX_ALIASES:
        raise ValueError("Provide at most 24 explicit pronunciation aliases")
    mapping = {}
    for alias in aliases:
        if not isinstance(alias, dict) or set(alias) != {"source", "spoken"}:
            raise ValueError("Each alias must contain source and spoken text")
        source = _plain(alias["source"], 60, "alias source")
        spoken = _plain(alias["spoken"], 100, "alias pronunciation")
        if source != source.strip() or spoken != spoken.strip() or source in mapping:
            raise ValueError("Pronunciation aliases must be unique and neatly bounded")
        mapping[source] = spoken
    if language in {"ta", "ta-en"} and not any("\u0b80" <= c <= "\u0bff" for c in original):
        raise ValueError(
            "Provide Tamil script for Tamil or mixed-script cues; Romanized Tanglish is not automatically transliterated"
        )
    if language == "en" and any("\u0b80" <= c <= "\u0bff" for c in original):
        raise ValueError("Use the mixed-script language for Tamil-English text")
    ordered = sorted(mapping, key=lambda x: (-len(x), x))
    output, applied = [], []
    i = 0
    while i < len(original):
        matched = None
        for term in ordered:
            if original.startswith(term, i):
                end = i + len(term)
                # Require whole terms when the term itself starts/ends in a word.
                if (_word_char(term[0]) and i and _word_char(original[i - 1])) or (
                    _word_char(term[-1]) and end < len(original) and _word_char(original[end])
                ):
                    continue
                matched = term
                break
        if matched is None:
            output.append(original[i])
            i += 1
        else:
            output.append(mapping[matched])
            applied.append({"source": matched, "spoken": mapping[matched], "start": i, "end": i + len(matched)})
            i += len(matched)
    spoken = "".join(output)
    if len(spoken) > MAX_TEXT:
        raise ValueError("Pronunciation aliases make this cue too long")
    return {
        "source_text": text,
        "spoken_text": spoken,
        "language": language,
        "profile_id": profile_id,
        "direction": direction,
        "applied_aliases": applied,
        "source_preserved": True,
        "alias_span_basis": "NFC-normalized source",
        "generation_performed": False,
        "review_required": True,
        "automatic_transliteration": False,
    }


def _comparison_text(value):
    s = unicodedata.normalize("NFC", value).casefold()
    return "".join(c for c in s if unicodedata.category(c)[0] in {"L", "M", "N"})


def _edit_distance(a, b):
    # Bounded input lengths; memory grows with one string, never the full matrix.
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def review_voice_evidence(expected_text, asr_text, evidence):
    """Compare supplied measured evidence, without claiming a listening review."""
    expected = _plain(expected_text, MAX_TEXT, "expected spoken text")
    if not isinstance(asr_text, str) or len(asr_text) > MAX_TEXT * 2 or any(c in asr_text for c in "<>"):
        raise ValueError("Provide bounded ASR transcript text")
    required = {"sha256", "duration_seconds", "sample_rate", "clipped_samples", "peak_dbfs", "rms_dbfs"}
    if not isinstance(evidence, dict) or set(evidence) != required:
        raise ValueError("Provide artifact hash and the exact measured evidence fields")
    if not isinstance(evidence["sha256"], str) or not re.fullmatch(r"[a-f0-9]{64}", evidence["sha256"]):
        raise ValueError("Use SHA-256 of the measured take")
    duration, sample_rate, clipped, peak, rms = (
        evidence[x] for x in ("duration_seconds", "sample_rate", "clipped_samples", "peak_dbfs", "rms_dbfs")
    )
    if (
        type(sample_rate) is not int
        or sample_rate not in {16000, 22050, 24000, 44100, 48000}
        or type(clipped) is not int
        or clipped < 0
        or any(type(x) not in (int, float) or not math.isfinite(x) for x in (duration, peak, rms))
        or not 0 < duration <= 60
        or not -140 <= rms <= peak <= 0
        or clipped > duration * sample_rate + 1
    ):
        raise ValueError("Invalid or inconsistent PCM measurement")
    a, b = _comparison_text(expected), _comparison_text(asr_text)
    if not a:
        raise ValueError("Expected spoken text must contain letters or numbers")
    dist = _edit_distance(a, b)
    cer = dist / len(a)
    issues = []
    if clipped or peak > -0.1:
        issues.append("clipping_or_insufficient_headroom")
    if rms < -42 or rms > -8:
        issues.append("rms_outside_narration_review_range")
    if not b or cer > 0.15:
        issues.append("asr_transcript_divergence_review")
    return {
        "artifact_sha256": evidence["sha256"],
        "normalized_character_error_rate": round(cer, 4),
        "expected_characters": len(a),
        "recognized_characters": len(b),
        "issues": issues,
        "technical_review": "needs_attention" if issues else "no_flag_from_supplied_metrics",
        "evidence_is_caller_supplied": True,
        "listening_review_required": True,
        "naturalness_verified": False,
        "emotion_verified": False,
        "training_approved": False,
        "asr_errors_possible": True,
    }
