"""Pinned explicit Tamil voice inputs and local bundle security, no model in CI."""

import asyncio
import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from freefall import rasa_speech as r
from freefall.narration_speech import Cue, SpeechError


def cue(text="நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்.", language="ta", voice=r.VOICE, **kw):
    return Cue(text, "excited", language, voice, **kw)


def test_requires_explicit_supported_emotion_and_tamil():
    for emotion in r.EMOTIONS:
        r.validate_cue(cue(), emotion)
    for invalid in (None, "neutral", "auto", "excited"):
        with pytest.raises(ValueError, match="explicit Rasa emotion"):
            r.validate_cue(cue(), invalid)
    for bad in (
        cue("Vanakkam"),
        cue("தமிழ் video"),
        cue("தமிழ் 123"),
        cue("தமிழ்\u200b"),
        cue("தமிழ்", voice="clone"),
        cue("தமிழ்", language="en"),
        cue(seed=0),
        cue(temperature=0.5),
    ):
        with pytest.raises(ValueError):
            r.validate_cue(bad, "happy")


@pytest.fixture
def bundle(monkeypatch, tmp_path):
    root = tmp_path / "model"
    root.mkdir()
    files = {"fastpitch.safetensors": b"safe fixture", "source-v2.tar.gz": b"source fixture"}
    monkeypatch.setattr(
        r, "MODEL_FILES", {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()}
    )
    for name, data in files.items():
        (root / name).write_bytes(data)
    return root, files


def test_copy_verified_exact_input_snapshot(bundle, tmp_path):
    root, files = bundle
    (root / "evil.py").write_text("raise AssertionError")
    dest = tmp_path / "snapshot"
    assert r._copy_verified(root, dest) == dest
    assert {x.name: x.read_bytes() for x in dest.iterdir()} == files


def test_same_size_checksum_mutation_refused(bundle, tmp_path):
    root, files = bundle
    target = root / "fastpitch.safetensors"
    target.write_bytes(b"x" * len(files[target.name]))
    with pytest.raises(SpeechError, match="checksum"):
        r._copy_verified(root, tmp_path / "bad")


def test_missing_linked_source_refused(bundle, tmp_path):
    root, files = bundle
    target = root / "source-v2.tar.gz"
    other = tmp_path / "other"
    other.write_bytes(target.read_bytes())
    target.unlink()
    try:
        target.symlink_to(other)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(SpeechError, match="linked"):
        r._bundle_path(root)


def make_tar(path, rows):
    with tarfile.open(path, "w:gz") as tar:
        for name, payload in rows:
            member = tarfile.TarInfo(name)
            member.size = len(payload)
            tar.addfile(member, io.BytesIO(payload))


def test_only_python_and_version_extracted(tmp_path):
    archive = tmp_path / "archive.tar.gz"
    make_tar(
        archive,
        [
            ("Rasa-2/TTS/__init__.py", b"safe"),
            ("Rasa-2/TTS/VERSION", b"1"),
            ("Rasa-2/TTS/training.pickle", b"never"),
            ("Rasa-2/example.wav", b"never"),
            ("Rasa-2/trainer/__init__.py", b"safe"),
        ],
    )
    path = r._extract_code(archive, tmp_path / "source")
    assert {x.relative_to(path).as_posix() for x in path.rglob("*") if x.is_file()} == {
        "TTS/__init__.py",
        "TTS/VERSION",
        "trainer/__init__.py",
    }


def test_source_traversal_and_duplicate_fail(tmp_path):
    bad = tmp_path / "bad.tar.gz"
    make_tar(bad, [("Rasa-2/TTS/../../outside.py", b"no")])
    with pytest.raises(SpeechError, match="Unsafe path"):
        r._extract_code(bad, tmp_path / "bad")
    duplicate = tmp_path / "duplicate.tar.gz"
    make_tar(duplicate, [("Rasa-2/TTS/a.py", b"safe"), ("Rasa-2/TTS/a.py", b"again")])
    with pytest.raises(SpeechError, match="Duplicate"):
        r._extract_code(duplicate, tmp_path / "dup")


def test_readiness_does_not_start_inference(bundle, monkeypatch):
    root, _ = bundle
    monkeypatch.setattr(r.importlib.util, "find_spec", lambda name: object())
    info = asyncio.run(r.RasaTamilLocal(root).readiness())
    assert info["ready"] and not info["inference_verified_in_this_readiness_call"]
    assert info["emotions"] == list(r.EMOTIONS)
    assert info["selected_emotion"] is None and not info["neutral_available"]
    with pytest.raises(ValueError, match="CPU"):
        r.RasaTamilLocal(root, device="cuda")


def test_unapproved_and_unselected_emotion_never_spawn(bundle, monkeypatch):
    root, _ = bundle

    async def forbidden(*args, **kwargs):
        raise AssertionError("worker invoked")

    monkeypatch.setattr(r, "_run", forbidden)
    with pytest.raises(SpeechError, match="authorization"):
        asyncio.run(r.RasaTamilLocal(root, emotion="sad").synthesize(cue(), job_id="x", approved=False))
    with pytest.raises(ValueError, match="explicit Rasa emotion"):
        asyncio.run(r.RasaTamilLocal(root).synthesize(cue(), job_id="x", approved=True))


def test_emotion_receipt_is_explicit(bundle, monkeypatch):
    root, _ = bundle
    monkeypatch.setattr(r.importlib.util, "find_spec", lambda name: object())

    async def run(*args, **kwargs):
        assert b'"emotion": "happy"' in kwargs["prompt"]
        return b""

    monkeypatch.setattr(r, "_run", run)
    monkeypatch.setattr(r, "_local_wav", lambda _: (b"fixture", 1.0, 22050))
    take = asyncio.run(r.RasaTamilLocal(root, emotion="happy").synthesize(cue(), job_id="x", approved=True))
    assert "happy (ID 3)" in take.style_control and take.direction == "excited"
    assert take.sample_rate == 22050 and take.provider == "rasa-tamil"


def test_network_block():
    with pytest.raises(SpeechError):
        r._deny_network("socket.connect", (None,))
    r._deny_network("open", (Path("fixture"),))


def test_legacy_dataclass_patch_is_exact_and_no_pickle_runtime(tmp_path):
    from freefall.rasa_runtime import _forbid_pickle, _patch_legacy_dataclass

    source = tmp_path / "TTS/tts/configs/fast_pitch_config.py"
    source.parent.mkdir(parents=True)
    source.write_text("    model_args: ForwardTTSArgs = ForwardTTSArgs()\n")
    _patch_legacy_dataclass(tmp_path)
    assert source.read_text() == "    model_args: ForwardTTSArgs = field(default_factory=ForwardTTSArgs)\n"
    with pytest.raises(SpeechError, match="Unexpected pinned"):
        _patch_legacy_dataclass(tmp_path)
    with pytest.raises(SpeechError, match="forbidden"):
        _forbid_pickle("untrusted.pth", weights_only=False)
