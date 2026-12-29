"""Local speech provider contract, real optional eSpeak and mixer integration."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import shutil
import wave
from array import array
from pathlib import Path

import pytest

from freefall import indic_speech as indic
from freefall import local_speech as local
from freefall import narration_mix as mix
from freefall.narration_speech import Cue, SpeechError, write_take

TA = "தமிழில் தெளிவாகப் பேசுவோம்."
EN = "What a remarkable finish!"


def pcm(path):
    samples = array("h", (round(9000 * math.sin(i / 20)) for i in range(22050)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(samples.tobytes())


@pytest.fixture
def engine(tmp_path, monkeypatch):
    exe = tmp_path / "espeak-ng"
    exe.touch()
    calls = []
    monkeypatch.setenv("VOICELABS_API_KEY", "secret-not-in-child")

    async def pretend(cmd, env, *, cwd=None, prompt=None, timeout=30):
        calls.append((cmd, env, prompt))
        if "--voices" in cmd:
            return b"Pty Language Age/Gender VoiceName File\n5 ta --/M Tamil dra/ta\n2 en-gb --/M English gmw/en\n"
        assert "--stdin" in cmd and prompt is not None and "VOICELABS_API_KEY" not in env
        pcm(Path(cmd[cmd.index("-w") + 1]))
        return b""

    monkeypatch.setattr(local, "_run", pretend)
    return local.ESpeakLocal(exe), calls


def test_local_voice_controls_and_mix_ready(engine, tmp_path):
    provider, calls = engine

    async def run():
        ready = await provider.readiness()
        assert ready["ready"] and ready["voices"] == ["en-gb", "ta"] and not ready["neural"]
        return await provider.synthesize(Cue(TA, "excited", "ta", "ta"), job_id="cue1", approved=True)

    take = asyncio.run(run())
    cmd, _, prompt = calls[-1]
    assert cmd[cmd.index("-s") + 1] == "210" and cmd[cmd.index("-p") + 1] == "65"
    assert prompt.decode() == TA and TA not in cmd
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("Trusted local FFmpeg required")
    record = write_take(take, tmp_path / "take", ffmpeg=Path(ffmpeg))
    assert record["mix_ready"]["samples"] == 48000
    assert record["sha256"] == hashlib.sha256((tmp_path / "take/take.wav").read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "cue,approved",
    [
        (Cue(EN, "neutral", "en", "en-gb"), False),
        (Cue(TA, "neutral", "ta", "en-gb"), True),
        (Cue(TA, "neutral", "ta", "ta-IN"), True),
        (Cue(TA, "neutral", "ta", "ta", seed=1), True),
        (Cue(TA, "neutral", "ta", "ta", temperature=0.7), True),
        (Cue(TA, "neutral", "ta", "../evil"), True),
        (Cue("bad\x00cue", "neutral", "ta", "ta"), True),
    ],
)
def test_no_implicit_fallback(engine, cue, approved):
    provider, calls = engine
    with pytest.raises((SpeechError, ValueError)):
        asyncio.run(provider.synthesize(cue, job_id="cue", approved=approved))
    assert not any("--stdin" in cmd for cmd, _, _ in calls)


def test_indic_direction_contract():
    calm = indic.description(Cue(TA, "calm", "ta", "Jaya"))
    excited = indic.description(Cue(TA, "excited", "ta", "Jaya"))
    assert calm != excited and calm.startswith("Jaya") and excited.startswith("Jaya")
    assert "Thoma" in indic.description(Cue(EN, "confident", "en", "Thoma"))
    with pytest.raises(ValueError):
        indic.description(Cue("Vanakkam", "warm", "ta", "Jaya"))
    with pytest.raises(ValueError):
        indic.description(Cue(TA, "warm", "ta", "Thoma"))


def test_neural_unavailable_is_not_advertised_as_real(tmp_path):
    provider = indic.IndicParlerLocal(tmp_path / "missing", tmp_path / "tokenizer")
    report = asyncio.run(provider.readiness())
    assert not report["ready"] and not report["inference_verified"]
    with pytest.raises(SpeechError, match="Provide"):
        asyncio.run(provider.synthesize(Cue(TA, "calm", "ta", "Jaya"), job_id="cue", approved=True))


def test_neural_bundle_verifies_exact_local_assets(tmp_path, monkeypatch):
    model, token = tmp_path / "model", tmp_path / "tokenizer"
    model.mkdir()
    token.mkdir()
    weights = b"fixture-only-weights"
    data = b'{"fixture":true}'

    def blob(value):
        return hashlib.sha1(f"blob {len(value)}\0".encode() + value, usedforsecurity=False).hexdigest()

    (model / "model.safetensors").write_bytes(weights)
    (model / "config.json").write_bytes(data)
    (model / "tokenizer.model").write_bytes(b"test tokenizer")
    (token / "tokenizer_config.json").write_bytes(data)
    (token / "tokenizer.json").write_bytes(data)
    monkeypatch.setattr(indic, "WEIGHT_SIZE", len(weights))
    monkeypatch.setattr(indic, "WEIGHT_SHA256", hashlib.sha256(weights).hexdigest())
    monkeypatch.setattr(indic, "BLOBS", {"config.json": blob(data)})
    monkeypatch.setattr(indic, "TOKENIZER_SHA256", hashlib.sha256(b"test tokenizer").hexdigest())
    assert indic.validate_bundle(model, token, verify_weights=True) == (model, token)
    (model / "model.safetensors").write_bytes(b"x" * len(weights))
    with pytest.raises(SpeechError, match="SHA-256"):
        indic.validate_bundle(model, token, verify_weights=True)
    (model / "config.json").write_bytes(b"changed")
    with pytest.raises(SpeechError, match="config/tokenizer"):
        indic.validate_bundle(model, token)


def test_neural_process_contract(tmp_path, monkeypatch):
    calls = []
    provider = indic.IndicParlerLocal(tmp_path, tmp_path)

    async def ready():
        return {"ready": True}

    async def fake(cmd, env, *, cwd=None, prompt=None, timeout=30):
        calls.append((cmd, env))
        req = json.loads(prompt)
        assert req["cue"]["profile_id"] == "Jaya" and req["cue"]["text"] == TA
        assert env["HF_HUB_OFFLINE"] == "1" and env["TRANSFORMERS_OFFLINE"] == "1"
        assert "VOICELABS_API_KEY" not in env and timeout == 360
        pcm(Path(req["output"]))
        return b""

    monkeypatch.setattr(provider, "readiness", ready)
    monkeypatch.setattr(indic, "_run", fake)
    take = asyncio.run(provider.synthesize(Cue(TA, "calm", "ta", "Jaya"), job_id="cue", approved=True))
    # Contract waveform fixture, not neural inference or speech quality.
    assert take.provider == "indic-parler" and take.duration == 1 and len(calls) == 1


def test_actual_espeak_bilingual_mix(tmp_path):
    exe = os.environ.get("FREEFALL_TEST_ESPEAK")
    ffmpeg = shutil.which("ffmpeg")
    if not exe or not ffmpeg:
        pytest.skip("Opt-in actual local eSpeak executable and FFmpeg fixture")
    data = os.environ.get("FREEFALL_TEST_ESPEAK_DATA")
    libs = os.environ.get("FREEFALL_TEST_ESPEAK_LIBS")
    provider = local.ESpeakLocal(
        Path(exe), data_dir=Path(data) if data else None, library_dir=Path(libs) if libs else None
    )

    async def generate():
        ready = await provider.readiness()
        assert "ta" in ready["voices"] and "en-gb" in ready["voices"]
        results = []
        for language, voice, text in (("ta", "ta", TA), ("en", "en-gb", EN)):
            a = await provider.synthesize(Cue(text, "calm", language, voice), job_id=language + "-calm", approved=True)
            b = await provider.synthesize(
                Cue(text, "excited", language, voice), job_id=language + "-excited", approved=True
            )
            assert a.wav != b.wav and a.duration > b.duration > 0
            r = write_take(b, tmp_path / language, ffmpeg=Path(ffmpeg))
            am = r["mix_ready"]
            file = tmp_path / (language + ".wav")
            shutil.copyfile(tmp_path / language / am["file"], file)
            results.append((language, text, file, am))
        return results

    results = asyncio.run(generate())
    start = 0
    cues = []
    for _lang, text, file, meta in results:
        count = math.ceil(meta["samples"] / 800) + 2
        cues.append(
            dict(
                start_frame=start,
                end_frame=start + count,
                text=text,
                direction="excited",
                asset=dict(
                    file=file.name,
                    sha256=meta["sha256"],
                    rights="owned",
                    rights_note="Original local non-neural test speech",
                ),
            )
        )
        start += count + 1
    p = tmp_path / "plan.json"
    p.write_text(
        json.dumps(
            dict(
                version=1,
                fps=60,
                frames=max(start, 60),
                language="ta+en",
                voice_profile="Separate built-in locale takes",
                cues=cues,
                music=None,
                effects=None,
            )
        )
    )
    record = mix.mix(p, tmp_path / "finished")
    assert record["samples"] == max(start, 60) * 800 and len(record["cues"]) == 2
    assert record["sample_peak"] <= mix.PEAK_LIMIT
