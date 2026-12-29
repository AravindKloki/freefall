"""Explicit local Mithi Flash/Edge auditions, with pinned, isolated model files.

No voice cloning, downloads, account/API calls, automatic fallback, or weight
training. Direction is review metadata, not a model emotion control.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import unicodedata
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .local_speech import _base_env, _job, _local_wav, _run
from .narration_speech import Cue, SpeechError, Take

MODEL_ID = "Oomni/mithi-v2-flash"
MODEL_REVISION = "1fc0dd68496a2483508ec764d310146c41ff90be"
PROVIDER = "mithi-flash"
VOICES = ("satvik", "charvi", "ahana", "vaidehi", "malini", "jahnavi", "anirban", "nakul", "vasant", "siddhant")
LANGUAGES = ("en", "ta")
STYLE = "built-in voice and text punctuation; direction is review metadata, not an emotion control"
# Exact official Hub API metadata. The 40-hex digests are Git blob SHA-1;
# 64-hex digests are LFS SHA-256. Do not execute a model directory's arbitrary code.
FILES = {
    "LICENSE": (11357, "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64"),
    "README.md": (6308, "b6db35db2cae6def4e3735d0f6d71924f768d1af"),
    "config.json": (3812, "1a5bbe2833fc451ab4cc9f2938860641c32aca06"),
    "decoder.safetensors": (117901964, "ac23543e42b771a985dd835faff45549e798cdce6893675681f9f0a872478cf8"),
    "indic_encoder/config.json": (763, "0fe8fea31dd37b575dc1d86ce697ea37ee4da449"),
    "indic_encoder/model.safetensors": (42628896, "839472b327c09e1d68d235c654e20e1ebe9d0101f41b9bc22f31fe9032f6ff9c"),
    "indic_encoder/old2new.npy": (1600128, "5aafbba764e27ff63fad04dbb5a297cc00fb01cb63b29a0efcd4a532a8d3aa54"),
    "indic_encoder/spiece.model": (5646064, "3a1173c2b6e144a02c001e289a05b5dbefddf247c50d4dcf42633158b2968fcb"),
    "run.py": (356050, "0fc0a113de96d16c9ba8ebb819029c150b970e60"),
    "voices.safetensors": (2611992, "8d0fac38a44762260e2177c188328659fc06c549bd3ff1064ea978d050c6c37f"),
    "writer.safetensors": (37711456, "b64ad7c92e8bfe66797f519ad508532a6a314edb51e2c1cc08003d84ea486562"),
}
EDGE_PROVIDER = "mithi-edge"
EDGE_MODEL_ID = "Oomni/mithi-v1-edge"
EDGE_REVISION = "7daa03162a35644293950c8db367d9690e9552ee"
EDGE_FILES = {
    "LICENSE": (11357, "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64"),
    "README.md": (5946, "9d8e1591e50a446a9d44b746af6b6b0ce80e3cbc"),
    "config.json": (3787, "beb10cd00544bb9aa4ebee41a6c4bf91b2541c97"),
    "decoder.safetensors": (19736732, "69b5f20939c3f55b1f239ca029bcd5c316befbf4b60b7b4bf6d1c1b0992f2470"),
    "indic_encoder/config.json": (763, "0fe8fea31dd37b575dc1d86ce697ea37ee4da449"),
    "indic_encoder/model.safetensors": (12011104, "19665613cdaeac7611eb391b56f8183c3737ad640dbb477f08d396cc5b05e96d"),
    "indic_encoder/old2new.npy": (1600128, "5aafbba764e27ff63fad04dbb5a297cc00fb01cb63b29a0efcd4a532a8d3aa54"),
    "indic_encoder/spiece.model": (5646064, "3a1173c2b6e144a02c001e289a05b5dbefddf247c50d4dcf42633158b2968fcb"),
    "run.py": (358174, "07c9eb11b47e4b3641c629cc1c4c68c9b0af5cf8"),
    "voices.safetensors": (5840, "f4412a2acff7e3791369220d1914f084647e44f2e56b6b5fe9682ee75d8311cb"),
    "writer.safetensors": (7020676, "5e477026bb35bca514d6f977eb6fc5c2f8b0561537d77d25f37dbcebfaa6755f"),
}
DEPENDENCIES = (
    "torch",
    "transformers",
    "safetensors",
    "sentencepiece",
    "numpy",
    "soundfile",
    "misaki",
    "espeakng_loader",
    "phonemizer",
    "spacy",
    "en_core_web_sm",
    "num2words",
)


def validate_cue(cue: Cue):
    cue.validate(languages=LANGUAGES)
    if cue.profile_id not in VOICES:
        raise ValueError("Choose an official built-in Mithi voice")
    if len(cue.text.strip()) > 200 or cue.temperature is not None:
        raise ValueError("Use a short Mithi cue, without a temperature override")
    if cue.seed is not None and cue.seed > 2**31 - 1:
        raise ValueError("Mithi seed exceeds the bounded local range")
    if any(unicodedata.category(c) in {"Cf", "Cs"} for c in cue.text):
        raise ValueError("Remove invisible formatting or invalid text")
    tamil = any("\u0b80" <= c <= "\u0bff" and unicodedata.category(c).startswith("L") for c in cue.text)
    if cue.language == "ta" and not tamil:
        raise ValueError("Write Tamil words in Tamil script; do not submit Romanized Tamil as English phonemes")
    if cue.language == "en" and tamil:
        raise ValueError("Choose Tamil for mixed-script Tamil-English cues")
    if not any(c.isalpha() for c in cue.text):
        raise ValueError("Provide spoken words")


def pronunciation_risks(cue: Cue):
    risks = []
    if cue.language == "ta":
        if "ள" in cue.text:
            risks.append("Tamil ள / ɭ lacks a distinct phoneme in both pinned frontends")
        if any(c.isascii() and c.isalpha() for c in cue.text):
            risks.append("mixed Tamil-English words must be reviewed for pronunciation")
    return risks


def _spec(provider):
    if provider == PROVIDER:
        return MODEL_ID, MODEL_REVISION, FILES
    if provider == EDGE_PROVIDER:
        return EDGE_MODEL_ID, EDGE_REVISION, EDGE_FILES
    raise ValueError("Choose an explicit pinned Mithi provider")


def _bundle_path(folder: Path, provider=PROVIDER):
    if not folder.is_absolute() or folder.is_symlink() or not folder.is_dir():
        raise ValueError("Choose an absolute trusted model directory, not a symlink")
    folder = folder.resolve(strict=True)
    for rel, (size, _) in _spec(provider)[2].items():
        file = folder / rel
        if file.is_symlink() or not file.is_file() or file.resolve(strict=True) != file or file.stat().st_size != size:
            raise SpeechError("Missing, linked or wrong-sized pinned Mithi file")
    return folder


def _copy_verified(folder: Path, private: Path, provider=PROVIDER):
    """Copy exactly the pinned bytes before loading. No extra files enter worker."""
    folder = _bundle_path(folder, provider)
    private.mkdir(mode=0o700)
    for rel, (size, expected) in _spec(provider)[2].items():
        src, dst = folder / rel, private / rel
        dst.parent.mkdir(exist_ok=True)
        if len(expected) == 40:
            digest = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
        else:
            digest = hashlib.sha256()
        remaining = size
        with src.open("rb") as inp, dst.open("xb") as out:
            while remaining:
                block = inp.read(min(remaining, 1024 * 1024))
                if not block:
                    raise SpeechError("Truncated pinned Mithi file")
                digest.update(block)
                out.write(block)
                remaining -= len(block)
            if inp.read(1) or digest.hexdigest() != expected:
                raise SpeechError("Pinned Mithi file checksum mismatch")
    return private


class MithiLocal:
    def __init__(self, model_dir: Path, *, device="cpu", provider=PROVIDER):
        # The actual local benchmark is CPU only. Don't silently choose CUDA.
        if device != "cpu":
            raise ValueError("The Mithi previews are currently CPU only")
        self.checkpoint, self.revision, _ = _spec(provider)
        self.provider = provider
        self.model_dir = model_dir

    async def readiness(self):
        missing = [name for name in DEPENDENCIES if importlib.util.find_spec(name) is None]
        try:
            _bundle_path(self.model_dir, self.provider)
        except (OSError, ValueError, SpeechError):
            available = False
        else:
            available = True
        return {
            "ready": available and not missing,
            "provider": self.provider,
            "checkpoint": self.checkpoint,
            "revision": self.revision,
            "model_files_present": available,
            "missing_dependencies": missing,
            "voices": list(VOICES),
            "languages": list(LANGUAGES),
            "device": "cpu",
            "full_hash_verified_before_each_inference": True,
            "inference_verified_in_this_readiness_call": False,
            "style_control": STYLE,
            "romanized_tamil_automatic": False,
            "mixed_script_tamil_english_supported_for_review": True,
            "known_pronunciation_limitations": ["Tamil ள / ɭ is mapped to l by the pinned frontend"],
        }

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        if approved is not True:
            raise SpeechError("Explicit local authorization required for synthesis")
        _job(job_id)
        validate_cue(cue)
        if not (await self.readiness())["ready"]:
            raise SpeechError("Provide the exact trusted local Mithi bundle and optional dependencies")
        with TemporaryDirectory(prefix="freefall-mithi-") as tmp:
            folder = Path(tmp).resolve()
            env = _base_env()
            env.update(
                HOME=str(folder),
                USERPROFILE=str(folder),
                XDG_CACHE_HOME=str(folder / "cache"),
                HF_HOME=str(folder / "hf"),
                HF_HUB_OFFLINE="1",
                TRANSFORMERS_OFFLINE="1",
                HF_HUB_DISABLE_TELEMETRY="1",
                TOKENIZERS_PARALLELISM="false",
                OMP_NUM_THREADS="4",
                MKL_NUM_THREADS="4",
                OPENBLAS_NUM_THREADS="4",
                TMPDIR=str(folder),
                TEMP=str(folder),
                TMP=str(folder),
            )
            payload = json.dumps(
                {"cue": asdict(cue), "model": str(self.model_dir), "provider": self.provider}, ensure_ascii=False
            ).encode()
            await _run(
                [sys.executable, "-I", "-B", "-m", "freefall.mithi_speech"],
                env,
                cwd=str(folder),
                prompt=payload,
                timeout=180,
            )
            raw, duration, rate = _local_wav(folder / "take.wav")
        if rate != 24000 or not 0.25 <= duration <= 30:
            raise SpeechError("Unexpected Mithi sample rate or duration")
        ident = hashlib.sha256((job_id + "\n" + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()
        style = "; ".join([STYLE, *pronunciation_risks(cue)])
        return Take(
            raw, self.provider, ident, cue.profile_id, cue.direction, cue.language, duration, rate, False, style
        )


class MithiFlashLocal(MithiLocal):
    def __init__(self, model_dir: Path, *, device="cpu"):
        super().__init__(model_dir, device=device, provider=PROVIDER)


def _deny_network(event, _args):
    # Defence-in-depth for Python network APIs; not an OS-level native sandbox.
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    }:
        raise SpeechError("Network unavailable in local Mithi synthesis")


def _worker(request):
    if (
        not isinstance(request, dict)
        or set(request) != {"cue", "model", "provider"}
        or not isinstance(request["model"], str)
    ):
        raise ValueError("Unexpected Mithi worker request")
    if os.environ.get("HF_HUB_OFFLINE") != "1" or os.environ.get("TRANSFORMERS_OFFLINE") != "1":
        raise ValueError("Mithi worker requires offline library settings")
    cue = Cue(**request["cue"])
    validate_cue(cue)
    folder = Path.cwd()
    sys.addaudithook(_deny_network)
    bundle = _copy_verified(Path(request["model"]), folder / "verified-model", request["provider"])
    import numpy as np
    import torch
    import wave

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    spec = importlib.util.spec_from_file_location("_pinned_mithi_runner", bundle / "run.py")
    if spec is None or spec.loader is None:
        raise SpeechError("Could not load verified Mithi runner")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    tts = runner.Mithi(str(bundle), device="cpu")
    if set(tts.voices) != set(VOICES) or runner.SR != 24000:
        raise SpeechError("Unexpected pinned model voices or sample rate")
    audio = np.asarray(
        tts.synthesize(cue.text, lang=cue.language, voice=cue.profile_id, seed=0 if cue.seed is None else cue.seed)
    )
    if audio.ndim != 1 or not 6000 <= audio.size <= 720000 or not np.isfinite(audio).all():
        raise SpeechError("Invalid Mithi waveform")
    peak = float(np.max(np.abs(audio)))
    if not 0.0001 < peak < 32760 / 32768:
        raise SpeechError("Silent or clipped Mithi waveform refused")
    # Match PCM16 conversion's floor convention; no normalization, EQ or reverb.
    pcm = np.floor(audio.astype(np.float64) * 32768).astype("<i2")
    output = folder / "take.wav"
    with output.open("xb") as raw:
        with wave.open(raw, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(pcm.tobytes())


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(16385)
    if len(raw) > 16384:
        raise ValueError("Mithi request exceeds byte budget")
    _worker(json.loads(raw))
