"""Offline score-to-WAV/MIDI for original or exact user-supplied musical notes.

No reference-track reconstruction, audio downloads, soundfont/model fetching,
plugins, DAW automation or executable score syntax. Output is a simple
editable synthesizer arrangement, not a commercial recording or mastering.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import struct
import sys
import time
import wave
from array import array
from pathlib import Path

from . import narration_mix as nm
from . import youtube_workflow as yt

RATE = nm.RATE
PPQ = 480
MAX_NOTES = 1200
MAX_VOICE_SAMPLES = 24_000_000
PEAK = 0.5
TABLE_SIZE = 2048
# General MIDI program numbers (zero based) are approximations for DAW export;
# the local waveform and envelope are explicitly original implementations.
INSTRUMENTS = {
    "soft-keys": (4, (1.0, 0.28, 0.11), 0.012, 0.12, 2.1),
    "warm-pad": (89, (1.0, 0.23, 0.16, 0.06), 0.18, 0.24, 0.10),
    "bass": (38, (1.0, 0.19, 0.08), 0.018, 0.09, 0.48),
    "pluck": (45, (1.0, 0.48, 0.24, 0.12), 0.006, 0.06, 4.8),
}


def _int(value, low, high, name):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Invalid score {name}")
    return value


def _text(value, name, size):
    if not isinstance(value, str) or not value.strip() or len(value) > size or not value.isprintable():
        raise ValueError(f"Invalid score {name}")
    return value


def _sample(tick, tempo):
    # Exact rational conversion from the same integer microsecond tempo used
    # in the exported MIDI event, rounded once instead of accumulating drift.
    denominator = PPQ * 1_000_000
    return (tick * tempo * RATE + denominator // 2) // denominator


def read_score(path: Path):
    path = path.resolve(strict=True)
    with path.open("rb") as source:
        raw = source.read(131073)
    return validate_score(raw)


def validate_score(raw: bytes):
    if len(raw) > 131072:
        raise ValueError("Score exceeds 128 KiB")
    p = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    nm._fields(p, "version title origin rights_note bpm fps frames tracks", "music score")
    if type(p["version"]) is not int or p["version"] != 1:
        raise ValueError("Unsupported score version")
    title = _text(p["title"], "title", 100)
    if p["origin"] not in ("original", "exact-user-supplied"):
        raise ValueError("Only original or exact user-supplied musical material is accepted")
    rights = _text(p["rights_note"], "material declaration", 300)
    bpm = _int(p["bpm"], 60, 180, "tempo")
    fps = _int(p["fps"], 30, 60, "fps")
    if fps not in (30, 60):
        raise ValueError("Score requires a 30/60 fps timebase")
    frames = _int(p["frames"], fps, fps * nm.MAX_SECONDS, "timeline duration")
    samples = frames * (RATE // fps)
    tempo = (60_000_000 + bpm // 2) // bpm
    raw_tracks = p["tracks"]
    if not isinstance(raw_tracks, list) or not 1 <= len(raw_tracks) <= 4:
        raise ValueError("Score requires 1–4 instrument tracks")
    total = workload = 0
    global_edges = []
    tracks = []
    for track in raw_tracks:
        nm._fields(track, "instrument gain_db notes", "score track")
        instrument = track["instrument"]
        if not isinstance(instrument, str) or instrument not in INSTRUMENTS:
            raise ValueError("Unsupported local instrument")
        db = track["gain_db"]
        if type(db) not in (int, float) or not -36 <= db <= 0 or not math.isfinite(db):
            raise ValueError("Invalid score track gain")
        if not isinstance(track["notes"], list) or not track["notes"]:
            raise ValueError("Score track needs notes")
        notes = []
        edges = []
        previous = {}
        for n in track["notes"]:
            nm._fields(n, "tick duration pitch velocity", "score note")
            start = _int(n["tick"], 0, 200_000, "note tick")
            duration = _int(n["duration"], 24, 15_360, "note duration")
            end = start + duration
            pitch = _int(n["pitch"], 28, 84, "pitch")
            velocity = _int(n["velocity"], 1, 127, "velocity")
            if notes and start < notes[-1]["tick"]:
                raise ValueError("Notes must be sorted by start tick")
            if start < previous.get(pitch, 0):
                raise ValueError("Overlapping identical pitches in one track")
            previous[pitch] = end
            a, b = _sample(start, tempo), _sample(end, tempo)
            if b > samples:
                raise ValueError("Note extends beyond exact video timeline")
            workload += b - a
            total += 1
            if total > MAX_NOTES or workload > MAX_VOICE_SAMPLES:
                raise ValueError("Score synthesis work budget exceeded")
            notes.append(dict(tick=start, duration=duration, pitch=pitch, velocity=velocity, a=a, b=b))
            edges.extend(((start, 1), (end, -1)))
        active = 0
        for _, delta in sorted(edges):
            active += delta
            if active > 8:
                raise ValueError("Track polyphony exceeds eight voices")
        global_edges.extend(edges)
        tracks.append(dict(instrument=instrument, gain_db=db, notes=notes))
    active = 0
    for _, delta in sorted(global_edges):
        active += delta
        if active > 16:
            raise ValueError("Score polyphony exceeds sixteen voices")
    return dict(
        title=title,
        origin=p["origin"],
        rights_note=rights,
        bpm=bpm,
        tempo=tempo,
        fps=fps,
        frames=frames,
        samples=samples,
        tracks=tracks,
        note_count=total,
        voice_samples=workload,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
    )


def review_score(score_json: str):
    """Inline validation for a local agent; no files or synthesis are accessed."""
    if not isinstance(score_json, str) or len(score_json) > 131072:
        raise ValueError("Score exceeds 128 KiB")
    plan = validate_score(score_json.encode("utf-8"))
    return dict(
        status="validated",
        manifest_sha256=plan["manifest_sha256"],
        origin=plan["origin"],
        bpm=plan["bpm"],
        frames=plan["frames"],
        fps=plan["fps"],
        samples=plan["samples"],
        sample_rate=RATE,
        note_count=plan["note_count"],
        instruments=[tr["instrument"] for tr in plan["tracks"]],
        rights_verified=False,
        audio_rendered=False,
        uploaded=False,
    )


def _vlq(value):
    encoded = [value & 127]
    value >>= 7
    while value:
        encoded.append((value & 127) | 128)
        value >>= 7
    return bytes(reversed(encoded))


def _midi_track(events, end_tick):
    data = bytearray()
    last = 0
    for tick, _, payload in sorted(events):
        data += _vlq(tick - last) + payload
        last = tick
    data += _vlq(max(0, end_tick - last)) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def _end_tick(plan):
    # Preserve the trailing silent duration in the MIDI end-of-track marker
    # to the closest tick; WAV duration remains sample-exact for video.
    den = plan["tempo"] * RATE
    ticks = (plan["samples"] * PPQ * 1_000_000 + den // 2) // den
    return max(ticks, max(n["tick"] + n["duration"] for tr in plan["tracks"] for n in tr["notes"]))


def midi_bytes(plan):
    # Type 1, one tempo track and one independent channel per score track.
    end_tick = _end_tick(plan)
    chunks = [
        _midi_track(
            [(0, 0, b"\xff\x51\x03" + plan["tempo"].to_bytes(3, "big")), (0, 1, b"\xff\x58\x04\x04\x02\x18\x08")],
            end_tick,
        )
    ]
    for channel, track in enumerate(plan["tracks"]):
        name = track["instrument"].encode("ascii")
        volume = round(127 * 10 ** (track["gain_db"] / 20))
        events = [
            (0, -3, b"\xff\x03" + _vlq(len(name)) + name),
            (0, -2, bytes((0xC0 | channel, INSTRUMENTS[track["instrument"]][0]))),
            (0, -1, bytes((0xB0 | channel, 7, volume))),
        ]
        for n in track["notes"]:
            events.append((n["tick"], 1, bytes((0x90 | channel, n["pitch"], n["velocity"]))))
            events.append((n["tick"] + n["duration"], 0, bytes((0x80 | channel, n["pitch"], 0))))
        chunks.append(_midi_track(events, end_tick))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ) + b"".join(chunks)


def _table(harmonics):
    scale = sum(abs(x) for x in harmonics)
    return tuple(
        sum(g * math.sin(2 * math.pi * k * i / TABLE_SIZE) for k, g in enumerate(harmonics, 1)) / scale
        for i in range(TABLE_SIZE)
    )


def _synth(track, samples):
    _, harmonics, attack, release, decay = INSTRUMENTS[track["instrument"]]
    table = _table(harmonics)
    out = array("f", [0.0]) * samples
    gain = 0.32 * 10 ** (track["gain_db"] / 20)
    for note in track["notes"]:
        a, b = note["a"], note["b"]
        length = b - a
        att = max(1, min(round(RATE * attack), length // 3))
        rel = max(1, min(round(RATE * release), length // 3))
        amp = gain * (note["velocity"] / 127) ** 1.4
        inc = TABLE_SIZE * 440 * 2 ** ((note["pitch"] - 69) / 12) / RATE
        phase = 0.0
        fade = math.exp(-decay / RATE)
        for i in range(length):
            idx = int(phase)
            frac = phase - idx
            value = table[idx] + (table[(idx + 1) % TABLE_SIZE] - table[idx]) * frac
            env = min(1.0, i / att, (length - 1 - i) / rel)
            env = env * env * (3 - 2 * env)
            out[a + i] += value * amp * env
            amp *= fade
            phase = (phase + inc) % TABLE_SIZE
    return out


def _write_checked(path, floats, gain):
    pcm = array("h", (round(x * gain * 32767) for x in floats))
    peak = max(abs(x) for x in pcm) / 32768
    rms = math.sqrt(sum(x * x for x in pcm) / len(pcm)) / 32768
    if peak > PEAK + 1 / 32768 or rms < 1 / 32768:
        raise ValueError("Score output is clipped or effectively silent")
    data = pcm
    if sys.byteorder != "little":
        data = array("h", pcm)
        data.byteswap()
    with wave.open(str(path), "wb") as writer:
        writer.setparams((1, 2, RATE, len(pcm), "NONE", "not compressed"))
        writer.writeframes(data.tobytes())
    with wave.open(str(path), "rb") as reader:
        if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate(), reader.getnframes()) != (
            1,
            2,
            RATE,
            len(pcm),
        ):
            raise ValueError("Rendered score WAV did not verify")
        if reader.readframes(len(pcm)) != data.tobytes():
            raise ValueError("Score PCM readback mismatch")
    return dict(
        file=path.name,
        sha256=yt.sha256(path),
        samples=len(pcm),
        sample_peak=round(peak, 6),
        rms_dbfs=round(20 * math.log10(rms), 3),
    )


def render(score: Path, output: Path, *, expected_sha256: str | None = None):
    started = time.monotonic()
    plan = read_score(score)
    if expected_sha256 is not None and plan["manifest_sha256"] != expected_sha256:
        raise ValueError("Music score changed; review it again")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh music output directory")
    output = output.parent.resolve(strict=True) / output.name
    output.mkdir()
    try:
        stems = [_synth(tr, plan["samples"]) for tr in plan["tracks"]]
        master = array("f", [0.0]) * plan["samples"]
        peak = 0.0
        for stem in stems:
            for i, x in enumerate(stem):
                master[i] += x
                peak = max(peak, abs(x))
        peak = max(peak, max(abs(x) for x in master))
        # One gain across all stems and master, so there is no stem-specific
        # normalization changing the balance; reserve headroom for speech.
        gain = min(1.0, PEAK / max(peak, 1e-12))
        record = _write_checked(output / "music.wav", master, gain)
        stem_records = []
        for i, (tr, stem) in enumerate(zip(plan["tracks"], stems), 1):
            item = _write_checked(output / f"stem-{i:02d}-{tr['instrument']}.wav", stem, gain)
            stem_records.append(dict(instrument=tr["instrument"], **item))
        midi = output / "score.mid"
        midi.write_bytes(midi_bytes(plan))
        report = dict(
            version=1,
            title=plan["title"],
            origin=plan["origin"],
            rights_note=plan["rights_note"],
            manifest_sha256=plan["manifest_sha256"],
            bpm=plan["bpm"],
            tempo_us_per_quarter=plan["tempo"],
            fps=plan["fps"],
            frames=plan["frames"],
            samples=plan["samples"],
            sample_rate=RATE,
            note_count=plan["note_count"],
            voice_samples=plan["voice_samples"],
            common_gain=gain,
            master=record,
            stems=stem_records,
            midi_sha256=yt.sha256(midi),
            midi_end_tick=_end_tick(plan),
            render_seconds=round(time.monotonic() - started, 3),
            uploaded=False,
            requires_listening_review=True,
            rights_verified=False,
        )
        (output / "review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    except BaseException:
        shutil.rmtree(output)
        raise
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("score", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--confirm", choices=["RENDER"], required=True)
    args = parser.parse_args()
    print(json.dumps(render(args.score, args.output), ensure_ascii=False))


if __name__ == "__main__":
    main()
