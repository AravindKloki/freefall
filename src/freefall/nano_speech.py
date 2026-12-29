"""Explicit, offline English Chatterbox Nano audition; pinned built-in voice only.

No user voice conditioning, voice cloning, automatic emotion mapping, account,
downloads or fallback. The official Perth watermark is retained and verified.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import sys
import tarfile
from dataclasses import asdict
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from .local_speech import _base_env, _job, _local_wav, _run
from .narration_speech import Cue, SpeechError, Take

PROVIDER = "chatterbox-nano"
VOICE = "builtin"
REVISION = "71ccd1d0081b430592cea481f4307e764e07bc64"
SOURCE = "chatterbox-cc812d31d4a9b05452a1b906b086f5417a4cbd4a"
PERTH = "Perth-ff1c8ac55a976971245cdd53c18d6131ca00d993"
MODEL_FILES = {
    "source.tar.gz": (1440035, "e6538ec58a623c9cc951944c9794555b9d2e33e4f26992822388ec17b0c2eee1"),
    "perth.tar.gz": (34548910, "00e89ff833f7efc1a0ae0ca3c5420ae108b9adbed9c0fb7b03750b854d30f149"),
    "added_tokens.json": (418, "72e4ab6acb0d9309ac3df4b526ae5fd80a2da5bc5ab7bb02d85096a374f69193"),
    "conds.pt": (169454, "b1852099306fd6a7814eb9d0bd10186caba7249596cc23868f78a0eefbfa5033"),
    "merges.txt": (456318, "1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5"),
    "s3gen_meanflow.safetensors": (1064875036, "d65cb687a2ed581ee6cc297e919ffefa63386944f42364ae13b78a594945514f"),
    "special_tokens_map.json": (470, "92ba8063bf40aa163eadebbfe0de07c2aebe44cf0d4a9e8726580b0781fd2640"),
    "t3_nano_v1.safetensors": (869899204, "72b110185087d945dbdf54dee4e333848e1811bdd5fd6cb16ceb8da50006f0c9"),
    "t3_nano_v1.yaml": (8488, "e1aed076644bb64dbd534dedb6b94cb8ff9a1e30b564036d13fa353a729668eb"),
    "tokenizer_config.json": (3878, "bca16a2ac1ddbd78b8d6228f0031884cc74b6ea54b967d6f6d2ebae9ccde23e6"),
    "ve.safetensors": (5695784, "f0921cab452fa278bc25cd23ffd59d36f816d7dc5181dd1bef9751a7fb61f63c"),
    "vocab.json": (999186, "f6bd25a65e4e63ca31360e9fb11c7e4f9a391a78385d640acd814092dd6eee4f"),
}
DEPENDENCIES = (
    "torch",
    "torchaudio",
    "safetensors",
    "numpy",
    "soundfile",
    "librosa",
    "transformers",
    "diffusers",
    "s3tokenizer",
    "conformer",
    "pyloudnorm",
    "omegaconf",
    "pykakasi",
    "spacy_pkuseg",
    "onnx",
    "pydub",
)
# Only the three exact tokens independently auditioned; no emotion mapping.
TAGS = ("[chuckle]", "[happy]", "[angry]")


def validate_cue(cue: Cue):
    cue.validate(languages=("en",))
    if cue.profile_id != VOICE or cue.seed is not None or cue.temperature is not None:
        raise ValueError("Use only the built-in English voice and fixed sampling controls")
    if len(cue.text.strip()) > 160:
        raise ValueError("Use a short English narration cue")
    if sum(cue.text.count(tag) for tag in TAGS) > 1:
        raise ValueError("At most one explicit auditioned text marker")
    spoken = cue.text
    for tag in TAGS:
        spoken = spoken.replace(tag, "")
    if not re.fullmatch(r"[A-Za-z0-9 .,!?:;\"\-\'\n\t\r]+", spoken) or not re.search(r"[A-Za-z]", spoken):
        raise ValueError("Use English text, basic punctuation and supported explicit tags only")


def _bundle_path(folder: Path):
    if not folder.is_absolute() or folder.is_symlink() or not folder.is_dir():
        raise ValueError("Select an absolute trusted exact Nano bundle directory")
    folder = folder.resolve(strict=True)
    for name, (size, _) in MODEL_FILES.items():
        p = folder / name
        if p.is_symlink() or not p.is_file() or p.resolve(strict=True) != p or p.stat().st_size != size:
            raise SpeechError("Missing, linked or wrong-sized pinned Nano file")
    return folder


def _copy_verified(folder: Path, snapshot: Path):
    folder = _bundle_path(folder)
    snapshot.mkdir(mode=0o700)
    for name, (size, expected) in MODEL_FILES.items():
        digest = hashlib.sha256()
        remaining = size
        with (folder / name).open("rb") as src, (snapshot / name).open("xb") as dst:
            while remaining:
                part = src.read(min(1024 * 1024, remaining))
                if not part:
                    raise SpeechError("Truncated pinned Nano file")
                digest.update(part)
                dst.write(part)
                remaining -= len(part)
            if src.read(1) or digest.hexdigest() != expected:
                raise SpeechError("Pinned Nano checksum mismatch")
    return snapshot


def _extract(archive: Path, destination: Path, prefix: str, package: str):
    """Copy only the verified provider package source and exact bundled watermark assets."""
    destination.mkdir(mode=0o700)
    seen = set()
    total = 0
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            parts = path.parts
            if path.is_absolute() or ".." in parts or "\\" in member.name:
                raise SpeechError("Unsafe path in pinned archive")
            if not (member.isfile() or member.isdir()):
                raise SpeechError("Unexpected nonregular archive member")
            if member.isdir() or parts[:3] != (prefix, "src", package):
                continue
            rel = PurePosixPath(*parts[2:])
            is_perth_asset = (
                package == "perth"
                and rel.parts[1:4] == ("perth_net", "pretrained", "implicit")
                and rel.name in {"perth_net_250000.pth.tar", "hparams.yaml", "id.txt"}
            )
            if path.suffix != ".py" and not is_perth_asset:
                continue
            if rel in seen or len(seen) >= 500 or member.size > (40 * 1024**2 if is_perth_asset else 1024**2):
                raise SpeechError("Duplicate or oversized pinned archive member")
            seen.add(rel)
            total += member.size
            if total > 45 * 1024**2:
                raise SpeechError("Pinned source exceeds extraction budget")
            dst = destination.joinpath(*rel.parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            src = tar.extractfile(member)
            if src is None:
                raise SpeechError("Unreadable pinned archive member")
            with src, dst.open("xb") as f:
                data = src.read(member.size + 1)
                if len(data) != member.size:
                    raise SpeechError("Truncated pinned archive member")
                f.write(data)
    required = destination / package / "__init__.py"
    if not required.is_file():
        raise SpeechError("Missing verified provider source")


def _deny_network(event, _args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    }:
        raise SpeechError("Network unavailable during local Nano inference")


def _dependencies():
    missing = [name for name in DEPENDENCIES if importlib.util.find_spec(name) is None]
    try:
        installed = importlib.metadata.version("chatterbox-tts")
    except importlib.metadata.PackageNotFoundError:
        installed = None
    if installed != "0.1.7":
        missing.append("chatterbox-tts==0.1.7 metadata")
    return missing


class NanoLocal:
    def __init__(self, model_dir: Path, *, device="cpu"):
        if device != "cpu":
            raise ValueError("Nano preview is currently CPU only")
        self.model_dir = model_dir

    async def readiness(self):
        missing = _dependencies()
        try:
            _bundle_path(self.model_dir)
        except (ValueError, OSError, SpeechError):
            available = False
        else:
            available = True
        return {
            "provider": PROVIDER,
            "ready": available and not missing,
            "device": "cpu",
            "revision": REVISION,
            "missing_dependencies": missing,
            "model_files_present": available,
            "full_hash_verified_before_inference": True,
            "inference_verified_in_this_readiness_call": False,
            "voices": [VOICE],
            "languages": ["en"],
            "paralinguistic_tags": list(TAGS),
            "direction_is_review_metadata": True,
            "official_watermark_required": True,
            "voice_cloning": False,
        }

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        if approved is not True:
            raise SpeechError("Explicit local authorization required for synthesis")
        _job(job_id)
        validate_cue(cue)
        if not (await self.readiness())["ready"]:
            raise SpeechError("Provide exact prepared Nano bundle and trusted optional dependencies")
        with TemporaryDirectory(prefix="freefall-nano-") as tmp:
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
                HF_DATASETS_OFFLINE="1",
                CUDA_VISIBLE_DEVICES="",
                TORCH_FORCE_WEIGHTS_ONLY_LOAD="1",
                OMP_NUM_THREADS="4",
                MKL_NUM_THREADS="4",
                OPENBLAS_NUM_THREADS="4",
                TMPDIR=str(folder),
                TEMP=str(folder),
                TMP=str(folder),
                NUMBA_CACHE_DIR=str(folder / "numba"),
                MPLCONFIGDIR=str(folder / "mpl"),
            )
            payload = json.dumps({"cue": asdict(cue), "model": str(self.model_dir)}, ensure_ascii=False).encode()
            await _run(
                [sys.executable, "-I", "-B", "-m", "freefall.nano_speech"],
                env,
                cwd=str(folder),
                prompt=payload,
                timeout=180,
            )
            raw, duration, rate = _local_wav(folder / "take.wav")
        if rate != 24000 or not 0.25 <= duration <= 30:
            raise SpeechError("Unexpected Nano sample rate or duration")
        ident = hashlib.sha256((job_id + "\n" + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()
        marker = next((tag for tag in TAGS if tag in cue.text), "none")
        style = f"Official built-in voice; explicit text marker: {marker}; direction is review metadata, not verified emotion; Perth watermark retained and detected"
        return Take(raw, PROVIDER, ident, VOICE, cue.direction, cue.language, duration, rate, False, style)


def _worker(request):
    if not isinstance(request, dict) or set(request) != {"cue", "model"} or not isinstance(request["model"], str):
        raise ValueError("Unexpected Nano worker request")
    if any(
        os.environ.get(k) != "1" for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "TORCH_FORCE_WEIGHTS_ONLY_LOAD")
    ):
        raise ValueError("Nano worker requires offline and weights-only settings")
    cue = Cue(**request["cue"])
    validate_cue(cue)
    root = Path.cwd()
    sys.addaudithook(_deny_network)
    snapshot = _copy_verified(Path(request["model"]), root / "verified-model")
    code, perth_code = root / "verified-source", root / "verified-perth"
    _extract(snapshot / "source.tar.gz", code, SOURCE, "chatterbox")
    _extract(snapshot / "perth.tar.gz", perth_code, PERTH, "perth")
    sys.path.insert(0, str(code))
    sys.path.insert(0, str(perth_code))
    from .nano_runtime import render

    render(snapshot, root / "take.wav", cue.text)


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(16385)
    if len(raw) > 16384:
        raise ValueError("Nano request exceeds byte budget")
    _worker(json.loads(raw))
