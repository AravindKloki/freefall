"""Optional pinned Indic Parler local neural TTS, no download or voice cloning.

User must supply the legally obtained model and its matching description
tokenizer in trusted local folders, and install optional inference libraries.
The gated model was not available for a live inference in the development
environment. Readiness is not evidence of intelligibility or human quality.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict
import importlib.util
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .local_speech import _base_env, _job, _local_wav, _run
from .narration_speech import Cue, SpeechError, Take

MODEL_ID = "ai4bharat/indic-parler-tts"
MODEL_REVISION = "660bc53c64ae83150613264111708a0465211237"
WEIGHT_SIZE = 3751321772
WEIGHT_SHA256 = "c68daecb60f80c8f1faf0a6d2e6ddd6de8e224fb19750f3e9a33bca43c552c90"
# Public model API metadata pins the non-LFS config/tokenizer blob objects.
BLOBS = {
    "config.json": "16b7203d25b7827bf0d3cd2eca43f687638866f1",
    "generation_config.json": "317ab0c2dcb070d9c6b6de9a8bfaea506311c49f",
    "preprocessor_config.json": "6a86814ebf860588057d969d67d7a3e1adacf636",
    "special_tokens_map.json": "8bedc05a6476080d7f473a9da72394f2cee48340",
    "tokenizer.json": "4e69255622d209ad444a019a340bfbab4a602fb5",
    "tokenizer_config.json": "77573bd5e710bb4ceca8d2947788a9bd6d4d75de",
}
TOKENIZER_SHA256 = "bc8fa773221597d09cfadb23a2b1bd717488a0481505469ea56d42cb044de9b5"
SPEAKERS = {"ta": ("Jaya", "Kavitha"), "en": ("Thoma", "Mary")}
STYLES = {
    "neutral": "measured pace, even pitch and lightly expressive delivery",
    "warm": "gentle warmth, relaxed pace and natural pitch variation",
    "energetic": "brisk, animated delivery with lively pitch variation",
    "confident": "steady, assured delivery with clear emphasis",
    "calm": "unhurried, soft and composed delivery",
    "dramatic": "deliberate pacing, dynamic emphasis and meaningful pauses",
    "excited": "fast, enthusiastic delivery with a lively higher pitch",
    "tense": "urgent, concentrated delivery with restrained lower pitch",
    "triumphant": "uplifting, celebratory emphasis and energetic delivery",
    "empathetic": "gentle, compassionate, slower and expressive delivery",
}


def description(cue: Cue):
    cue.validate(languages=SPEAKERS)
    if cue.profile_id not in SPEAKERS[cue.language]:
        raise ValueError("Choose a documented built-in Tamil or English voice")
    if len(cue.text.strip()) > 200 or cue.seed is not None or cue.temperature is not None:
        raise ValueError("Use short neural cues (up to 200 characters), without sampling overrides")
    tamil_present = any("\u0b80" <= c <= "\u0bff" for c in cue.text)
    if (cue.language == "ta" and not tamil_present) or (cue.language == "en" and tamil_present):
        raise ValueError("Use Tamil script for Tamil cues and separate English-language cues")
    return f"{cue.profile_id} speaks with {STYLES[cue.direction]}. Close, clean studio recording."


def _direct_file(folder, name, size_limit):
    p = folder / name
    if p.is_symlink() or not p.is_file() or not 0 < p.stat().st_size <= size_limit:
        raise SpeechError("Missing or invalid local pinned neural model file")
    return p


def validate_bundle(model_dir: Path, tokenizer_dir: Path, *, verify_weights=False):
    if not model_dir.is_absolute() or not tokenizer_dir.is_absolute():
        raise ValueError("Select absolute trusted model and description-tokenizer folders")
    model_dir, tokenizer_dir = model_dir.resolve(strict=True), tokenizer_dir.resolve(strict=True)
    weights = _direct_file(model_dir, "model.safetensors", WEIGHT_SIZE)
    if weights.stat().st_size != WEIGHT_SIZE:
        raise SpeechError("Local model weight size does not match the pinned revision")
    for filename, expected in BLOBS.items():
        p = _direct_file(model_dir, filename, 20 * 1024 * 1024)
        raw = p.read_bytes()
        if hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest() != expected:
            raise SpeechError("Local model config/tokenizer does not match the pinned revision")
    tok = _direct_file(model_dir, "tokenizer.model", 2 * 1024 * 1024)
    if hashlib.sha256(tok.read_bytes()).hexdigest() != TOKENIZER_SHA256:
        raise SpeechError("Local model tokenizer does not match the pinned revision")
    _direct_file(tokenizer_dir, "tokenizer_config.json", 2 * 1024 * 1024)
    if not any(
        (tokenizer_dir / name).is_file() and not (tokenizer_dir / name).is_symlink()
        for name in ("tokenizer.json", "spiece.model", "tokenizer.model")
    ):
        raise SpeechError("Provide a trusted matching local description tokenizer")
    if verify_weights:
        with weights.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != WEIGHT_SHA256:
                raise SpeechError("Local neural weights do not match the pinned SHA-256")
    return model_dir, tokenizer_dir


class IndicParlerLocal:
    def __init__(self, model_dir: Path, tokenizer_dir: Path, *, device="cpu"):
        if device not in ("cpu", "cuda"):
            raise ValueError("Choose CPU or CUDA expressly")
        self.model_dir, self.tokenizer_dir, self.device = model_dir, tokenizer_dir, device

    async def readiness(self):
        missing = [x for x in ("torch", "parler_tts", "transformers", "numpy") if importlib.util.find_spec(x) is None]
        try:
            validate_bundle(self.model_dir, self.tokenizer_dir)
        except (OSError, ValueError, SpeechError):
            bundle = False
        else:
            bundle = True
        return {
            "ready": bundle and not missing,
            "provider": "indic-parler",
            "checkpoint": MODEL_ID,
            "revision": MODEL_REVISION,
            "model_files_present": bundle,
            "missing_dependencies": missing,
            "voices": SPEAKERS,
            "device": self.device,
            "inference_verified": False,
            "style_control": "descriptive neural prompt; listening review required",
            "mixed_language_automatic": False,
        }

    async def synthesize(self, cue: Cue, *, job_id: str, approved: bool) -> Take:
        if approved is not True:
            raise SpeechError("Explicit local authorization required for neural synthesis")
        _job(job_id)
        description(cue)
        ready = await self.readiness()
        if not ready["ready"]:
            raise SpeechError("Provide the pinned authorized local model and optional neural dependencies")
        env = _base_env()
        env.update(
            HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false"
        )
        with TemporaryDirectory(prefix="freefall-indic-speech-") as tmp:
            out = Path(tmp) / "take.wav"
            request = {
                "cue": asdict(cue),
                "model": str(self.model_dir),
                "tokenizer": str(self.tokenizer_dir),
                "device": self.device,
                "output": str(out),
            }
            await _run(
                [sys.executable, "-I", "-B", "-m", "freefall.indic_speech"],
                env,
                cwd=tmp,
                prompt=json.dumps(request, ensure_ascii=False).encode(),
                timeout=360,
            )
            raw, duration, rate = _local_wav(out)
        ident = hashlib.sha256((job_id + "\n" + hashlib.sha256(raw).hexdigest()).encode()).hexdigest()
        return Take(
            raw,
            "indic-parler",
            ident,
            cue.profile_id,
            cue.direction,
            cue.language,
            duration,
            rate,
            False,
            "descriptive neural prompt; listening review required",
        )


def _worker(request):
    """Only called in the owned offline process; no download or arbitrary code."""
    if not isinstance(request, dict) or set(request) != {"cue", "model", "tokenizer", "device", "output"}:
        raise ValueError("Unexpected local inference fields")
    if os.environ.get("HF_HUB_OFFLINE") != "1" or os.environ.get("TRANSFORMERS_OFFLINE") != "1":
        raise ValueError("Local inference requires offline library settings")
    cue = Cue(**request["cue"])
    style = description(cue)
    model_dir, tokenizer_dir = validate_bundle(Path(request["model"]), Path(request["tokenizer"]), verify_weights=True)
    import numpy as np
    import torch
    import wave
    from parler_tts import ParlerTTSForConditionalGeneration
    from transformers import AutoTokenizer

    device = request["device"]
    if device not in ("cpu", "cuda") or (device == "cuda" and not torch.cuda.is_available()):
        raise SpeechError("Selected neural inference device unavailable")
    torch.set_num_threads(2)
    dtype = torch.float16 if device == "cuda" else torch.float32
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True, trust_remote_code=False)
    desc_tokenizer = AutoTokenizer.from_pretrained(str(tokenizer_dir), local_files_only=True, trust_remote_code=False)
    model = (
        ParlerTTSForConditionalGeneration.from_pretrained(
            str(model_dir), local_files_only=True, use_safetensors=True, torch_dtype=dtype
        )
        .to(device)
        .eval()
    )
    text = tokenizer(cue.text, return_tensors="pt").to(device)
    voice = desc_tokenizer(style, return_tensors="pt").to(device)
    with torch.inference_mode():
        speech = model.generate(
            input_ids=voice.input_ids,
            attention_mask=voice.attention_mask,
            prompt_input_ids=text.input_ids,
            prompt_attention_mask=text.attention_mask,
            max_new_tokens=2048,
            return_dict_in_generate=False,
        )
    pcm = speech.detach().float().cpu().numpy().squeeze()
    rate = int(model.config.sampling_rate)
    if pcm.ndim != 1 or not 8000 <= rate <= 96000 or not 0 < len(pcm) < rate * 18 or not np.isfinite(pcm).all():
        raise SpeechError("Invalid or overlong neural take; shorten the cue")
    peak = float(np.max(np.abs(pcm)))
    if peak < 0.001:
        raise SpeechError("Neural synthesis produced no usable signal")
    pcm = np.rint(pcm * min(1.0, 0.98 / peak) * 32767).astype("<i2")
    path = Path(request["output"])
    if path.parent.resolve(strict=True) != Path.cwd().resolve() or path.name != "take.wav" or path.exists():
        raise ValueError("Unexpected local inference output location")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm.tobytes())


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(16385)
    if len(raw) > 16384:
        raise ValueError("Local inference request exceeds byte budget")
    _worker(json.loads(raw))
