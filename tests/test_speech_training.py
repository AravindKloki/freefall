import hashlib
import io
import math
import struct
import wave

import pytest

from freefall.speech_training import inspect_record, pcm_metrics, preflight


def make_audio(tmp_path, name, amplitude=4000, freq=300):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setparams((1, 2, 24000, 24000, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(amplitude * math.sin(2 * math.pi * freq * t / 24000)))
                               for t in range(24000)))
    raw = b.getvalue()
    p = tmp_path / name
    p.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    return sha, p


def row(sha, key="a", split="train"):
    return dict(id=key, sha256=sha, speaker="spk", session="session", split=split, language="ta-en",
                style="conversational", text="வாங்க, check பண்ணலாம்.", rights="licensed-for-training",
                consent_evidence="local-consent-reference", review=dict(
                    reviewer="owner", audio_sha256=sha, accepted=True, speaker_consent_verified=True,
                    training_rights_verified=True, scores=dict(dryness=4, naturalness=4, pronunciation=4,
                                                               transcript_accuracy=5, expressive_fit=4),
                    note="Synthetic test fixture; no actual human data."))


def test_gate_and_ineligible_reverb(tmp_path):
    sha, path = make_audio(tmp_path, "a.wav")
    record = row(sha)
    result = preflight([record], {sha: path})
    assert result["accepted_counts"]["ta-en"]["train"] == 1
    assert not result["training_performed"] and not result["ready_for_pilot"]
    record["review"]["scores"]["dryness"] = 2
    with pytest.raises(ValueError, match="listening gate"):
        inspect_record(record, {sha: path})
    record["review"]["accepted"] = False
    assert not inspect_record(record, {sha: path})["eligible"]


def test_hash_rights_and_clipping(tmp_path):
    sha, p = make_audio(tmp_path, "a.wav", amplitude=32767)
    q = row(sha)
    assert pcm_metrics(p.read_bytes())["clipped_samples"] > 0
    with pytest.raises(ValueError):
        inspect_record(q, {sha: p})
    q["review"]["accepted"] = False
    assert not inspect_record(q, {sha: p})["eligible"]
    q["review"]["audio_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="artifact-bound"):
        inspect_record(q, {sha: p})
    q["review"]["audio_sha256"] = sha
    q["rights"] = "review-only"
    q["review"]["accepted"] = True
    with pytest.raises(ValueError):
        inspect_record(q, {sha: p})


def test_split_leakage_and_duplicate(tmp_path):
    a, p = make_audio(tmp_path, "a.wav")
    b, q = make_audio(tmp_path, "b.wav", freq=400)
    x, y = row(a), row(b, "b", "test")
    with pytest.raises(ValueError, match="leaks"):
        preflight([x, y], {a: p, b: q})
    y["session"] = "different"
    with pytest.raises(ValueError, match="leaks"):
        preflight([x, y], {a: p, b: q})
    y["text"] = "another transcript"
    assert preflight([x, y], {a: p, b: q})["accepted_counts"]["ta-en"]["test"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        preflight([x, x], {a: p})
