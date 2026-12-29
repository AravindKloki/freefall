"""Bounded English Nano audition adapter: no model required in unit tests."""

import asyncio
import hashlib
import io
import tarfile
import wave

import pytest

from freefall import nano_speech as n
from freefall.narration_speech import Cue, SpeechError


def cue(text="A short cue [chuckle].", language="en", voice=n.VOICE, **kw):
    return Cue(text, "excited", language, voice, **kw)


def test_explicit_english_and_tag_only():
    n.validate_cue(cue())
    n.validate_cue(cue("Simple English!"))
    n.validate_cue(cue("[angry] A short cue."))
    n.validate_cue(cue("[happy] A short cue."))
    for bad in (
        cue("தமிழ்"),
        cue(language="ta"),
        cue(voice="cloned"),
        cue(seed=3),
        cue(temperature=0.5),
        cue("[sad] Hello."),
        cue("[angry] [happy] Hello."),
        cue("[chuckle] [chuckle] [chuckle] Hi"),
        cue("[chuckle]"),
        cue("x" * 161),
        cue("Hello\u200b"),
        cue("a [file]"),
    ):
        with pytest.raises(ValueError):
            n.validate_cue(bad)


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    folder = tmp_path / "bundle"
    folder.mkdir()
    files = {"a.safetensors": b"fixture", "source.tar.gz": b"source"}
    monkeypatch.setattr(n, "MODEL_FILES", {k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in files.items()})
    for k, v in files.items():
        (folder / k).write_bytes(v)
    return folder, files


def test_exact_snapshot_and_same_size_tamper(bundle, tmp_path):
    folder, files = bundle
    (folder / "evil.py").write_text("raise Exception")
    snapshot = n._copy_verified(folder, tmp_path / "snapshot")
    assert {x.name: x.read_bytes() for x in snapshot.iterdir()} == files
    (folder / "a.safetensors").write_bytes(b"x" * len(files["a.safetensors"]))
    with pytest.raises(SpeechError, match="checksum"):
        n._copy_verified(folder, tmp_path / "tampered")


def test_missing_and_linked_file(bundle, tmp_path):
    folder, files = bundle
    target = folder / "a.safetensors"
    target.unlink()
    with pytest.raises(SpeechError, match="Missing"):
        n._bundle_path(folder)
    other = tmp_path / "other"
    other.write_bytes(files["a.safetensors"])
    try:
        target.symlink_to(other)
    except OSError:
        pytest.skip("symlink unavailable")
    with pytest.raises(SpeechError, match="linked"):
        n._bundle_path(folder)


def archive(path, rows):
    with tarfile.open(path, "w:gz") as f:
        for member, payload in rows:
            info = tarfile.TarInfo(member)
            info.size = len(payload)
            f.addfile(info, io.BytesIO(payload))


def test_extract_only_official_code_and_watermark(tmp_path):
    a = tmp_path / "archive.tar.gz"
    p = f"{n.PERTH}/src/perth/"
    archive(
        a,
        [
            (p + "__init__.py", b"safe"),
            (p + "bad.pickle", b"never"),
            (p + "perth_net/pretrained/implicit/perth_net_250000.pth.tar", b"watermark"),
            (p + "perth_net/pretrained/implicit/hparams.yaml", b"cfg"),
            (p + "perth_net/pretrained/implicit/id.txt", b"id"),
            (n.PERTH + "/test.wav", b"never"),
        ],
    )
    destination = tmp_path / "extracted"
    n._extract(a, destination, n.PERTH, "perth")
    assert sorted(x.name for x in destination.rglob("*") if x.is_file()) == [
        "__init__.py",
        "hparams.yaml",
        "id.txt",
        "perth_net_250000.pth.tar",
    ]


def test_archive_traversal_duplicate_and_no_source_fail(tmp_path):
    p = f"{n.SOURCE}/src/chatterbox/"
    for i, (rows, match) in enumerate(
        (
            ([(p + "../../outside.py", b"bad")], "Unsafe path"),
            ([(p + "__init__.py", b"safe"), (p + "__init__.py", b"again")], "Duplicate"),
            ([(p + "model.pickle", b"bad")], "Missing verified"),
        )
    ):
        a = tmp_path / f"bad{i}.tar.gz"
        archive(a, rows)
        with pytest.raises(SpeechError, match=match):
            n._extract(a, tmp_path / f"dst{i}", n.SOURCE, "chatterbox")


def test_readiness_not_inference(bundle, monkeypatch):
    folder, _ = bundle
    monkeypatch.setattr(n, "_dependencies", lambda: [])
    r = asyncio.run(n.NanoLocal(folder).readiness())
    assert r["ready"] and not r["inference_verified_in_this_readiness_call"]
    assert r["official_watermark_required"] and not r["voice_cloning"]
    assert r["voices"] == ["builtin"] and r["paralinguistic_tags"] == ["[chuckle]", "[happy]", "[angry]"]
    with pytest.raises(ValueError, match="CPU"):
        n.NanoLocal(folder, device="cuda")


def test_explicit_approval_fixed_worker_and_no_fallback(bundle, monkeypatch):
    folder, _ = bundle
    provider = n.NanoLocal(folder)
    monkeypatch.setattr(n, "_dependencies", lambda: [])
    calls = []

    async def run(command, env, *, cwd, prompt, timeout):
        calls.append(command)
        assert command[-3:] == ["-B", "-m", "freefall.nano_speech"]
        assert env["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] == "1"
        assert env["HF_HUB_OFFLINE"] == "1" and env["TRANSFORMERS_OFFLINE"] == "1"
        assert b"chuckle" in prompt and timeout == 180
        with wave.open(str(n.Path(cwd) / "take.wav"), "wb") as w:
            w.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            w.writeframes(b"\x00\x10" * 24000)

    monkeypatch.setattr(n, "_run", run)
    with pytest.raises(SpeechError, match="Explicit"):
        asyncio.run(provider.synthesize(cue(), job_id="fixture", approved=False))
    assert calls == []
    result = asyncio.run(provider.synthesize(cue(), job_id="fixture", approved=True))
    assert len(calls) == 1 and result.provider == n.PROVIDER and result.sample_rate == 24000
    assert result.profile_id == "builtin" and not result.sandbox


def test_worker_rejects_missing_offline_and_bad_fields(monkeypatch):
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    request = {"cue": {"text": "test"}, "model": "/tmp/example"}
    with pytest.raises(ValueError, match="offline"):
        n._worker(request)
    with pytest.raises(ValueError, match="Unexpected"):
        n._worker({**request, "voice_reference": "untrusted.wav"})
