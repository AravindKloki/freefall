"""Optional, explicit Tamil Rasa FastPitch + matching Indic-TTS HiFi-GAN.

Pinned public pretrained weights only, no reference voice, cloning, automatic
emotion mapping, download, paid API, arbitrary model code or acoustic training.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import tarfile
import unicodedata
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .local_speech import _base_env, _job, _local_wav, _run
from .narration_speech import Cue, SpeechError, Take

PROVIDER = "rasa-tamil"
VOICE = "expressive_female"
EMOTIONS = {"angry": 0, "disgust": 1, "fear": 2, "happy": 3, "sad": 4, "surprise": 5}
MODEL_FILES = {
    "source-v2.tar.gz": (608648, "21144445edcf063086564eed5530534122328d37fa1f7949da378c7bc38fa1a0"),
    "fastpitch-config.json": (9889, "ab88945f58820ddea91ba4c8fdaf80480828560661c59838e62f02acf5b9bc2b"),
    "hifigan-config.json": (4599, "afd040930417c93ae05456d8da5780a99d5bdd4e407dd761a3cf2b6adae7c0a0"),
    "fastpitch.safetensors": (223877184, "ead8c1696795295eec9e6d2384d308abb6555f5ebfe0ae1d66cfb2429bc2fef5"),
    "hifigan-generator.safetensors": (55767240, "b37326dfccee835e760a83456ce4c68f32b419e722a39b3d2f83c601a54e6e47"),
    "speakers.json": (28, "8fb4070078470724b9baa5e1af2331b490e7ff702a26ebf482b87e61f70e2fe9"),
    "languages.json": (13, "faf4ce645ee249147f6a6f42386fcb4dbcebacc0c168e1a5b0ba358781e6c911"),
    "emotions.json": (88, "3a284abfd5f62abea51c2314818b6953069bba5d32a8fdbac1157f649abb791e"),
}
DEPENDENCIES = (
    "torch",
    "torchaudio",
    "safetensors",
    "numpy",
    "soundfile",
    "coqpit",
    "librosa",
    "pyworld",
    "pandas",
    "matplotlib",
    "pysbd",
    "anyascii",
    "inflect",
    "fsspec",
    "yaml",
    "tqdm",
)


def validate_cue(cue: Cue, emotion: str | None):
    cue.validate(languages=("ta",))
    if cue.profile_id != VOICE:
        raise ValueError("Select the documented built-in Rasa Tamil voice")
    if not isinstance(emotion, str) or emotion not in EMOTIONS:
        raise ValueError("Select an explicit Rasa emotion; neutral and automatic mapping are unavailable")
    if len(cue.text.strip()) > 160 or cue.seed is not None or cue.temperature is not None:
        raise ValueError("Use a short deterministic Tamil cue, no sampling controls")
    if unicodedata.normalize("NFC", cue.text) != cue.text or not any(
        "\u0b80" <= c <= "\u0bff" and unicodedata.category(c).startswith("L") for c in cue.text
    ):
        raise ValueError("Use normalized Tamil script")
    if any(
        not ("\u0b80" <= c <= "\u0bff" or c in " .,!?" or c in "\n\t\r")
        or unicodedata.category(c) in {"Cf", "Cs", "Cn", "Cc"}
        and c not in "\n\t\r"
        for c in cue.text
    ):
        raise ValueError("Use Tamil-script text and basic punctuation only; mixed/Romanized text is not supported")


def _bundle_path(folder: Path):
    if not folder.is_absolute() or folder.is_symlink() or not folder.is_dir():
        raise ValueError("Choose an absolute, trusted prepared Rasa model directory")
    folder = folder.resolve(strict=True)
    for name, (size, _) in MODEL_FILES.items():
        p = folder / name
        if p.is_symlink() or not p.is_file() or p.resolve(strict=True) != p or p.stat().st_size != size:
            raise SpeechError("Missing, linked or wrong-sized pinned Rasa file")
    return folder


def _copy_verified(folder: Path, snapshot: Path):
    folder = _bundle_path(folder)
    snapshot.mkdir(mode=0o700)
    for name, (size, expected) in MODEL_FILES.items():
        digest = hashlib.sha256()
        remaining = size
        with (folder / name).open("rb") as src, (snapshot / name).open("xb") as dst:
            while remaining:
                block = src.read(min(1024 * 1024, remaining))
                if not block:
                    raise SpeechError("Truncated pinned Rasa file")
                digest.update(block)
                dst.write(block)
                remaining -= len(block)
            if src.read(1) or digest.hexdigest() != expected:
                raise SpeechError("Pinned Rasa file checksum mismatch")
    return snapshot


def _extract_code(archive: Path, destination: Path):
    """Extract only source modules from the already hash-verified official tag."""
    destination.mkdir(mode=0o700)
    total = count = 0
    seen = set()
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            p = PurePosixPath(member.name)
            parts = p.parts
            if p.is_absolute() or ".." in parts or "\\" in member.name:
                raise SpeechError("Unsafe path in pinned source archive")
            if not (member.isfile() or member.isdir()):
                raise SpeechError("Unexpected nonregular member in source archive")
            if member.isdir() or len(parts) < 3 or parts[:1] != ("Rasa-2",) or parts[1] not in {"TTS", "trainer"}:
                continue
            if p.suffix != ".py" and p.name != "VERSION":
                continue
            rel = PurePosixPath(*parts[1:])
            if rel in seen or member.size > 1024 * 1024 or count >= 400 or total + member.size > 4 * 1024 * 1024:
                raise SpeechError("Duplicate or oversized pinned source member")
            seen.add(rel)
            count += 1
            total += member.size
            target = destination.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(member)
            if src is None:
                raise SpeechError("Could not read pinned source")
            with src, target.open("xb") as dst:
                data = src.read(member.size + 1)
                if len(data) != member.size:
                    raise SpeechError("Truncated pinned source")
                dst.write(data)
    return destination


def _deny_network(event, _args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    }:
        raise SpeechError("Network unavailable in local Rasa inference")


class RasaTamilLocal:
    def __init__(self, model_dir: Path, *, emotion=None, device="cpu"):
        if device != "cpu":
            raise ValueError("Rasa preview is currently CPU only")
        if emotion is not None and (not isinstance(emotion, str) or emotion not in EMOTIONS):
            raise ValueError("Select one of the six documented emotion labels")
        self.model_dir, self.emotion = model_dir, emotion

    async def readiness(self):
        missing = [name for name in DEPENDENCIES if importlib.util.find_spec(name) is None]
        try:
            _bundle_path(self.model_dir)
        except (OSError, ValueError, SpeechError):
            available = False
        else:
            available = True
        return {
            "ready": available and not missing,
            "provider": PROVIDER,
            "device": "cpu",
            "model": "AI4Bharat/Rasa v2 Tamil",
            "vocoder": "AI4Bharat/Indic-TTS v1 Tamil HiFi-GAN",
            "missing_dependencies": missing,
            "model_files_present": available,
            "full_hash_verified_before_inference": True,
            "inference_verified_in_this_readiness_call": False,
            "voices": [VOICE],
            "languages": ["ta"],
            "emotions": list(EMOTIONS),
            "neutral_available": False,
            "mixed_language_supported": False,
            "selected_emotion": self.emotion,
        }

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        if approved is not True:
            raise SpeechError("Explicit local authorization required for synthesis")
        _job(job_id)
        validate_cue(cue, self.emotion)
        if not (await self.readiness())["ready"]:
            raise SpeechError("Provide the exact prepared local Rasa bundle and trusted optional dependencies")
        with TemporaryDirectory(prefix="freefall-rasa-") as tmp:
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
                OMP_NUM_THREADS="4",
                MKL_NUM_THREADS="4",
                OPENBLAS_NUM_THREADS="4",
                TMPDIR=str(folder),
                TEMP=str(folder),
                TMP=str(folder),
                MPLCONFIGDIR=str(folder / "mpl"),
                NUMBA_CACHE_DIR=str(folder / "numba"),
            )
            payload = json.dumps(
                {"cue": asdict(cue), "model": str(self.model_dir), "emotion": self.emotion}, ensure_ascii=False
            ).encode()
            await _run(
                [sys.executable, "-I", "-B", "-m", "freefall.rasa_speech"],
                env,
                cwd=str(folder),
                prompt=payload,
                timeout=180,
            )
            raw, duration, rate = _local_wav(folder / "take.wav")
        if rate != 22050 or not 0.25 <= duration <= 30:
            raise SpeechError("Unexpected Rasa sample rate or duration")
        ident = hashlib.sha256((job_id + "\n" + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()
        style = (
            f"explicit built-in Rasa emotion: {self.emotion} (ID {EMOTIONS[self.emotion]}); listening review required"
        )
        return Take(raw, PROVIDER, ident, VOICE, cue.direction, cue.language, duration, rate, False, style)


def _worker(request):
    if (
        not isinstance(request, dict)
        or set(request) != {"cue", "model", "emotion"}
        or not isinstance(request["model"], str)
    ):
        raise ValueError("Unexpected Rasa worker request")
    if os.environ.get("HF_HUB_OFFLINE") != "1" or os.environ.get("TRANSFORMERS_OFFLINE") != "1":
        raise ValueError("Rasa worker requires offline settings")
    cue = Cue(**request["cue"])
    validate_cue(cue, request["emotion"])
    root = Path.cwd()
    sys.addaudithook(_deny_network)
    snapshot = _copy_verified(Path(request["model"]), root / "verified-model")
    code = _extract_code(snapshot / "source-v2.tar.gz", root / "verified-source")
    from .rasa_runtime import render

    render(snapshot, code, root, cue.text, EMOTIONS[request["emotion"]])


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(16385)
    if len(raw) > 16384:
        raise ValueError("Rasa request exceeds byte budget")
    _worker(json.loads(raw))
