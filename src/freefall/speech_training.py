"""Offline, rights-checked acoustic corpus preflight; not a model trainer.

Audio and evidence stay local. Human reviewers must attest to perceived
dryness, naturalness and transcript accuracy; PCM metrics do not estimate RT60.
"""
from __future__ import annotations

import hashlib
import io
import math
import struct
import wave
from pathlib import Path

from .creative_training import _fields, _id, _sha, _text, _int

LANGUAGES = {"en", "ta", "ta-en"}
STYLES = {"neutral", "warm", "energetic", "calm", "dramatic", "news", "conversational", "curious", "urgent"}
SPLITS = {"train", "validation", "test"}
MAX_BYTES = 3 * 1024 * 1024
DIMENSIONS = {"dryness", "naturalness", "pronunciation", "transcript_accuracy", "expressive_fit"}


def pcm_metrics(raw: bytes):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Invalid acoustic sample byte size")
    try:
        with wave.open(io.BytesIO(raw), "rb") as f:
            rate, count = f.getframerate(), f.getnframes()
            if (f.getnchannels() != 1 or f.getsampwidth() != 2 or f.getcomptype() != "NONE"
                    or rate not in (24000, 48000) or not rate <= count <= 20 * rate):
                raise ValueError("Use 1–20 seconds of mono 24/48 kHz PCM16 WAV")
            data = f.readframes(count)
            if len(data) != count * 2:
                raise ValueError("Incomplete PCM sample")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid PCM WAV") from exc
    signal = [s[0] for s in struct.iter_unpack("<h", data)]
    peak = max(abs(s) for s in signal)
    rms = math.sqrt(sum(s * s for s in signal) / count)
    if not peak or not rms:
        raise ValueError("Silent training audio")
    clipped = sum(s >= 32760 or s <= -32760 for s in signal)
    return {"duration": count / rate, "sample_rate": rate, "peak_dbfs": 20 * math.log10(peak / 32768),
            "rms_dbfs": 20 * math.log10(rms / 32768), "clipped_samples": clipped}


def inspect_record(record, audio_map):
    _fields(record, "id sha256 speaker session split language style text rights consent_evidence review", "speech record")
    for k in ("id", "speaker", "session"):
        _id(record[k])
    sha = _sha(record["sha256"])
    if (record["split"] not in SPLITS or record["language"] not in LANGUAGES or record["style"] not in STYLES
            or record["rights"] not in ("owned", "licensed-for-training", "review-only")):
        raise ValueError("Unsupported speech metadata")
    _text(record["text"], 600, "exact transcript")
    _text(record["consent_evidence"], 256, "local consent/licensing evidence reference")
    # A missing asset never becomes a fabricated example. The map is supplied
    # separately by the operator, not read from the corpus record.
    p = audio_map.get(sha)
    if not isinstance(p, Path) or not p.is_absolute() or p.is_symlink() or not p.is_file():
        raise ValueError("Provide an explicitly selected local audio asset")
    with p.open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("Audio hash mismatch")
    m = pcm_metrics(raw)
    rev = record["review"]
    _fields(rev, "reviewer audio_sha256 accepted speaker_consent_verified training_rights_verified scores note", "speech review")
    _id(rev["reviewer"])
    if _sha(rev["audio_sha256"]) != sha or any(type(rev[k]) is not bool for k in
                                              ("accepted", "speaker_consent_verified", "training_rights_verified")):
        raise ValueError("Invalid artifact-bound speech review")
    _text(rev["note"], 1000, "listening review")
    _fields(rev["scores"], " ".join(sorted(DIMENSIONS)), "speech scores")
    scores = {k: _int(v, 1, 5, k) for k, v in rev["scores"].items()}
    eligible = (record["rights"] != "review-only" and rev["accepted"] and rev["speaker_consent_verified"]
                and rev["training_rights_verified"] and min(scores.values()) >= 4
                and m["clipped_samples"] == 0 and -42 <= m["rms_dbfs"] <= -8 and m["peak_dbfs"] <= -0.1)
    if rev["accepted"] and not eligible:
        raise ValueError("Accepted speech fails acoustic/rights/listening gate")
    return {"id": record["id"], "eligible": eligible, **m}


def preflight(records, audio_map):
    if not isinstance(records, list) or not 1 <= len(records) <= 5000:
        raise ValueError("Provide one to 5000 reviewed speech records")
    seen_id, seen_sha, groups = set(), set(), {}
    counts = {lang: {s: 0 for s in SPLITS} for lang in LANGUAGES}
    results = []
    for record in records:
        result = inspect_record(record, audio_map)
        if record["id"] in seen_id or record["sha256"] in seen_sha:
            raise ValueError("Duplicate audio or record")
        seen_id.add(record["id"])
        seen_sha.add(record["sha256"])
        # Allow the same consented speaker in a single-speaker design, but
        # isolate entire recording sessions and identical transcripts.
        for key in (("session", record["speaker"], record["session"]),
                    ("text", record["language"], " ".join(record["text"].casefold().split()))):
            if key in groups and groups[key] != record["split"]:
                raise ValueError("Recording session or transcript leaks across splits")
            groups[key] = record["split"]
        if result["eligible"]:
            counts[record["language"]][record["split"]] += 1
        results.append(result)
    return {"records": results, "accepted_counts": counts, "training_performed": False,
            "ready_for_pilot": all(c["train"] >= 80 and min(c["validation"], c["test"]) >= 10 for c in counts.values())}
