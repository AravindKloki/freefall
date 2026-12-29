"""Offline voice preview validation; no actual model weights or API in CI."""

import asyncio
import hashlib
from pathlib import Path

import pytest

from freefall import mithi_speech as m
from freefall.narration_speech import Cue, SpeechError


def cue(text="இந்த video edit முடிந்ததும் preview check பண்ணலாம்.", language="ta", voice="charvi", **kwargs):
    return Cue(text, "excited", language, voice, **kwargs)


def test_cues_refuse_romanized_tamil_and_unreviewed_controls():
    m.validate_cue(cue())
    m.validate_cue(cue("Wait! That was amazing.", "en", "satvik", seed=0))
    for invalid in [
        cue("Indha video edit pannalaam."),
        cue("தமிழ்", "en"),
        cue(voice="clone-someone"),
        cue("தமிழ்" * 100),
        cue("தமிழ்\u200b"),
        cue("123!", "en"),
        cue(temperature=0.5),
        cue(seed=2**31),
    ]:
        with pytest.raises(ValueError):
            m.validate_cue(invalid)


@pytest.fixture
def mock_bundle(monkeypatch, tmp_path):
    data = {"run.py": b"not executed", "indic_encoder/model.safetensors": b"fixture"}
    files = {}
    for name, body in data.items():
        if name == "run.py":
            digest = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
        else:
            digest = hashlib.sha256(body).hexdigest()
        files[name] = (len(body), digest)
    monkeypatch.setattr(m, "FILES", files)
    source = tmp_path / "source"
    source.mkdir()
    for name, body in data.items():
        path = source / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(body)
    return source, data


def test_copy_pins_every_byte_and_ignores_extra_model_overrides(mock_bundle, tmp_path):
    source, data = mock_bundle
    (source / "model").mkdir()
    (source / "model" / "run.py").write_text("raise Exception('never executed')")
    private = tmp_path / "private"
    assert m._copy_verified(source, private) == private
    assert {p.relative_to(private).as_posix(): p.read_bytes() for p in private.rglob("*") if p.is_file()} == data
    assert not (private / "model").exists()
    for name, body in data.items():
        assert (source / name).read_bytes() == body


def test_size_correct_mutation_rejected_and_no_unpinned_code_runs(mock_bundle, tmp_path):
    source, data = mock_bundle
    target = source / "run.py"
    target.write_bytes(b"x" * len(data["run.py"]))
    with pytest.raises(SpeechError, match="checksum"):
        m._copy_verified(source, tmp_path / "private")


def test_linked_encoder_refused(mock_bundle, tmp_path):
    source, _ = mock_bundle
    moved = tmp_path / "moved"
    (source / "indic_encoder").rename(moved)
    try:
        (source / "indic_encoder").symlink_to(moved, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(SpeechError, match="linked"):
        m._bundle_path(source)


def test_readiness_no_inference_and_cpu_only(mock_bundle, monkeypatch):
    source, _ = mock_bundle
    monkeypatch.setattr(m.importlib.util, "find_spec", lambda name: object())
    status = asyncio.run(m.MithiFlashLocal(source).readiness())
    assert status["ready"]
    assert not status["inference_verified_in_this_readiness_call"]
    assert status["romanized_tamil_automatic"] is False
    assert len(status["voices"]) == 10
    with pytest.raises(ValueError, match="CPU only"):
        m.MithiFlashLocal(source, device="cuda")


def test_unapproved_and_bad_cue_never_spawn(mock_bundle, monkeypatch):
    source, _ = mock_bundle

    async def forbidden(*args, **kwargs):
        raise AssertionError("worker started")

    monkeypatch.setattr(m, "_run", forbidden)
    provider = m.MithiFlashLocal(source)
    with pytest.raises(SpeechError, match="authorization"):
        asyncio.run(provider.synthesize(cue(), job_id="one", approved=False))
    with pytest.raises(ValueError, match="Tamil script"):
        asyncio.run(provider.synthesize(cue("pannalaam"), job_id="one", approved=True))


def test_network_audit_rejects_connection():
    with pytest.raises(SpeechError, match="Network unavailable"):
        m._deny_network("socket.connect", (None,))
    m._deny_network("open", (Path("local.txt"),))


def test_explicit_variant_uses_independent_pins(mock_bundle, monkeypatch):
    source, _ = mock_bundle
    monkeypatch.setattr(m.importlib.util, "find_spec", lambda name: object())
    edge = asyncio.run(m.MithiLocal(source, provider=m.EDGE_PROVIDER).readiness())
    assert edge["revision"] == m.EDGE_REVISION and not edge["ready"]
    assert asyncio.run(m.MithiLocal(source, provider=m.PROVIDER).readiness())["ready"]
    with pytest.raises(ValueError, match="explicit pinned"):
        m.MithiLocal(source, provider="auto")


def test_known_tamil_frontend_risks_are_reported_without_silent_rewrite():
    original = cue("பள்ளியில் video check பண்ணலாம்.")
    m.validate_cue(original)
    risks = m.pronunciation_risks(original)
    assert len(risks) == 2 and "ɭ" in risks[0]
    assert original.text == "பள்ளியில் video check பண்ணலாம்."
    assert not m.pronunciation_risks(cue("Check the final preview.", "en"))


def test_receipt_carries_pronunciation_warnings(mock_bundle, monkeypatch):
    source, _ = mock_bundle
    monkeypatch.setattr(m.importlib.util, "find_spec", lambda name: object())

    async def run(*args, **kwargs):
        assert b"pinned" not in kwargs["prompt"]  # no arbitrary model instructions
        return b""

    monkeypatch.setattr(m, "_run", run)
    monkeypatch.setattr(m, "_local_wav", lambda _: (b"fixture", 1.0, 24000))
    take = asyncio.run(
        m.MithiFlashLocal(source).synthesize(cue("பள்ளியில் video check பண்ணலாம்."), job_id="one", approved=True)
    )
    assert "ɭ" in take.style_control and "mixed Tamil-English" in take.style_control
