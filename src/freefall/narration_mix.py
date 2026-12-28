"""Provider-neutral, local narration cue and music mixing for video editors.

A voice provider is selected/authorized outside this module. The editor accepts
reviewed WAV takes and source declarations, measures actual duration, aligns
them to an exact video timebase, and produces a new rights-reviewed mix.
No downloads, cloning, telephony, model credentials, or publication.
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import sys
import wave
from array import array
from pathlib import Path

from . import editorial_timeline as ed
from . import youtube_workflow as yt

RATE = 48_000
MAX_SECONDS = 120
MAX_WAV_BYTES = RATE * MAX_SECONDS * 2 + 65536
MAX_TOTAL_WAV_BYTES = 4 * MAX_WAV_BYTES
TARGET_RMS = 10 ** (-18 / 20)
PEAK_LIMIT = 10 ** (-1.5 / 20)
DIRECTIONS = ed.DIRECTIONS | {"excited", "tense", "triumphant", "empathetic"}


def _fields(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names.split()):
        raise ValueError(f"Unexpected {label} fields")


def _gain(value, low, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError("Invalid narration mix gain")
    return 10 ** (value / 20)


def _wav(asset):
    path = asset["path"]
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_WAV_BYTES:
        raise ValueError("Narration needs a bounded local WAV")
    with path.open("rb") as src:
        raw = src.read(MAX_WAV_BYTES + 1)
    if len(raw) > MAX_WAV_BYTES or hashlib.sha256(raw).hexdigest() != asset["sha256"]:
        raise ValueError("Narration asset changed; re-review source")
    try:
        with wave.open(io.BytesIO(raw), "rb") as reader:
            count = reader.getnframes()
            if (
                reader.getnchannels() != 1
                or reader.getsampwidth() != 2
                or reader.getframerate() != RATE
                or reader.getcomptype() != "NONE"
                or not 0 < count <= RATE * MAX_SECONDS
            ):
                raise ValueError("Use mono 48 kHz PCM16 WAV takes")
            data = reader.readframes(count)
            if len(data) != count * 2:
                raise ValueError("Truncated narration WAV")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid narration WAV") from exc
    samples = array("h", data)
    if sys.byteorder != "little":
        samples.byteswap()
    return samples, len(raw)


def read_plan(manifest: Path) -> dict:
    manifest = manifest.resolve(strict=True)
    with manifest.open("rb") as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise ValueError("Narration manifest exceeds 64 KiB")
    p = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    _fields(p, "version fps frames language voice_profile cues music effects", "narration")
    if type(p["version"]) is not int or p["version"] != 1 or type(p["fps"]) is not int or p["fps"] not in (30, 60):
        raise ValueError("Unsupported narration timebase")
    fps = p["fps"]
    frames = ed._frames(p["frames"], "narration duration", fps, MAX_SECONDS * fps)
    language = yt._string(p["language"], "narration language", 30)
    voice = yt._string(p["voice_profile"], "local voice label", 80)
    if not isinstance(p["cues"], list) or not 1 <= len(p["cues"]) <= 30:
        raise ValueError("Provide one to thirty ordered narration cues")
    cues = []
    previous = 0
    for cue in p["cues"]:
        _fields(cue, "start_frame end_frame text direction asset", "voice cue")
        a = ed._frames(cue["start_frame"], "cue start", previous, frames - 1)
        b = ed._frames(cue["end_frame"], "cue end", a + 1, frames)
        text = yt._string(cue["text"], "spoken cue", 1200)
        if not isinstance(cue["direction"], str) or cue["direction"] not in DIRECTIONS:
            raise ValueError("Unsupported voice direction")
        asset = ed._asset(cue["asset"], manifest.parent, {".wav"})
        cues.append(dict(start_frame=a, end_frame=b, text=text, direction=cue["direction"], asset=asset))
        previous = b
    tracks = {}
    for name in ("music", "effects"):
        item = p[name]
        if item is None:
            tracks[name] = None
            continue
        _fields(item, "asset gain_db duck_db" if name == "music" else "asset gain_db", name)
        tracks[name] = {
            "asset": ed._asset(item["asset"], manifest.parent, {".wav"}),
            "gain": _gain(item["gain_db"], -36, 6),
            "duck": _gain(item.get("duck_db", 0), -18, 0),
        }
    return dict(fps=fps, frames=frames, language=language, voice_profile=voice, cues=cues, **tracks,
                manifest_sha256=hashlib.sha256(raw).hexdigest())


def mix(manifest: Path, output: Path) -> dict:
    """Measure and align actual takes; never cut off a cue or overwrite files."""
    plan = read_plan(manifest)
    step = RATE // plan["fps"]
    samples = step * plan["frames"]
    speech = array("f", [0.0]) * samples
    budget = MAX_TOTAL_WAV_BYTES
    report = []
    for cue in plan["cues"]:
        wave_samples, nbytes = _wav(cue["asset"])
        budget -= nbytes
        a, b = cue["start_frame"] * step, cue["end_frame"] * step
        if budget < 0 or len(wave_samples) > b - a:
            raise ValueError("Voice take exceeds cue duration or total audio budget; re-time without truncation")
        rms = math.sqrt(sum(x * x for x in wave_samples) / len(wave_samples)) / 32768
        if rms < 0.0005:
            raise ValueError("Voice take contains insufficient signal")
        gain = min(2.0, TARGET_RMS / rms)
        peak = max(abs(x) for x in wave_samples) / 32768
        gain = min(gain, 0.92 / max(peak, 1e-8))
        for i, x in enumerate(wave_samples):
            speech[a + i] = x * gain / 32768
        report.append({
            "start_frame": cue["start_frame"], "end_frame": cue["end_frame"],
            "actual_samples": len(wave_samples), "duration_seconds": round(len(wave_samples) / RATE, 6),
            "direction": cue["direction"], "source_sha256": cue["asset"]["sha256"],
        })

    tracks = {}
    for key in ("music", "effects"):
        if plan[key]:
            value, nbytes = _wav(plan[key]["asset"])
            budget -= nbytes
            if budget < 0 or len(value) > samples:
                raise ValueError("Audio track exceeds video timeline or source budget")
            tracks[key] = value
    # Block envelope with bounded attack/release smoothing, preserving the
    # actual voice dynamics and keeping the music audible between takes.
    mixed = array("f", [0.0]) * samples
    duck = 1.0
    block = RATE // 100
    music = tracks.get("music")
    effects = tracks.get("effects")
    peak = 0.0
    for start in range(0, samples, block):
        end = min(samples, start + block)
        level = math.sqrt(sum(speech[i] ** 2 for i in range(start, end)) / (end - start))
        goal = 1.0
        if music is not None:
            goal = 1 - (1 - plan["music"]["duck"]) * min(1.0, level / 0.04)
        next_duck = duck + (goal - duck) * (0.35 if goal < duck else 0.12)
        for i in range(start, end):
            d = duck + (next_duck - duck) * ((i - start) / max(1, end - start))
            value = speech[i]
            if music is not None and i < len(music):
                value += music[i] / 32768 * plan["music"]["gain"] * d
            if effects is not None and i < len(effects):
                value += effects[i] / 32768 * plan["effects"]["gain"]
            mixed[i] = value
            peak = max(peak, abs(value))
        duck = next_duck
    limiter = min(1.0, PEAK_LIMIT / max(peak, 1e-9))
    result = array("h", (round(max(-0.999, min(0.999, x * limiter)) * 32767) for x in mixed))
    if sys.byteorder != "little":
        result.byteswap()
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh narration output directory")
    output.mkdir()
    target = output / "narration.wav"
    with wave.open(str(target), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(result.tobytes())
    record = {
        "manifest_sha256": plan["manifest_sha256"], "sha256": yt.sha256(target),
        "samples": samples, "sample_rate": RATE, "frames": plan["frames"], "fps": plan["fps"],
        "voice_profile": plan["voice_profile"], "language": plan["language"], "cues": report,
        "music_source_sha256": plan["music"]["asset"]["sha256"] if music is not None else None,
        "effects_source_sha256": plan["effects"]["asset"]["sha256"] if effects is not None else None,
        "sample_peak": round(peak * limiter, 6), "voice_generated": False, "uploaded": False,
        "requires_listening_review": True,
    }
    (output / "review.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Mix reviewed, time-aligned voice and original/licensed audio.")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(mix(args.manifest, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
