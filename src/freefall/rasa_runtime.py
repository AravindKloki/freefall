"""Owned-process runtime for the verified Rasa/Indic-TTS preview."""

from __future__ import annotations

import hashlib
import json
import sys
import wave
from pathlib import Path

from .narration_speech import SpeechError


def _patch_legacy_dataclass(code: Path):
    """Python 3.11+ rejects mutable defaults. Keep model args structurally identical."""
    path = code / "TTS/tts/configs/fast_pitch_config.py"
    old = "    model_args: ForwardTTSArgs = ForwardTTSArgs()"
    new = "    model_args: ForwardTTSArgs = field(default_factory=ForwardTTSArgs)"
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        raise SpeechError("Unexpected pinned Rasa source for compatibility patch")
    path.write_text(source.replace(old, new), encoding="utf-8")


def _forbid_pickle(*_args, **_kwargs):
    raise SpeechError("Raw PyTorch checkpoint loading is forbidden in Rasa inference")


def load_runtime(bundle: Path, code: Path, scratch: Path):
    # This function is invoked only in the dedicated local worker, after the
    # bundle and source archive have been copied and hash-checked.
    import torch
    from safetensors.torch import load_file

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.load = _forbid_pickle
    _patch_legacy_dataclass(code)
    sys.path.insert(0, str(code))  # verified official source, not arbitrary user code
    from TTS.config import load_config
    from TTS.tts.models import setup_model
    from TTS.vocoder.models.hifigan_generator import HifiganGenerator

    cfg = json.loads((bundle / "fastpitch-config.json").read_text(encoding="utf-8"))
    vocoder_cfg = json.loads((bundle / "hifigan-config.json").read_text(encoding="utf-8"))
    if cfg["audio"] != vocoder_cfg["audio"]:
        raise SpeechError("Acoustic and vocoder audio configurations do not match")
    audio = cfg["audio"]
    if (
        cfg["model"] != "fast_pitch"
        or cfg["base_model"] != "forward_tts"
        or cfg["use_phonemes"]
        or audio["sample_rate"] != 22050
        or audio["num_mels"] != 80
        or audio["hop_length"] != 256
        or audio["signal_norm"] is not False
    ):
        raise SpeechError("Unexpected pinned Rasa acoustic configuration")
    expected = {
        "speakers": {"expressive_female": 0},
        "languages": {"ta": 0},
        "emotions": {"angry": 0, "disgust": 1, "fear": 2, "happy": 3, "sad": 4, "surprise": 5},
    }
    for key, mapping in expected.items():
        mapping_path = bundle / f"{key}.json"
        if json.loads(mapping_path.read_text(encoding="utf-8")) != mapping:
            raise SpeechError("Unexpected Rasa label mapping")
        for config in (cfg, cfg["model_args"]):
            config[f"{key}_file"] = str(mapping_path)
    # Only replace training paths with owned scratch locations. No dataset,
    # speaker reference, remote model path, custom config or training state.
    cfg["datasets"] = []
    for key, name in (("f0_cache_path", "f0"), ("phoneme_cache_path", "phonemes"), ("output_path", "output")):
        cfg[key] = str(scratch / name)
    local_config = scratch / "sanitized-config.json"
    local_config.write_text(json.dumps(cfg), encoding="utf-8")
    model = setup_model(load_config(str(local_config)))
    model.load_state_dict(load_file(str(bundle / "fastpitch.safetensors")), strict=True)
    model.eval()
    if tuple(model.emb_e.weight.shape) != (6, 512) or model.tokenizer.use_phonemes:
        raise SpeechError("Unexpected Rasa emotion embedding or tokenizer")
    generator = HifiganGenerator(in_channels=80, out_channels=1, **vocoder_cfg["generator_model_params"])
    generator.load_state_dict(load_file(str(bundle / "hifigan-generator.safetensors")), strict=True)
    generator.eval()
    generator.remove_weight_norm()
    return model, generator


def infer(model, generator, text: str, emotion_id: int):
    import numpy as np
    import torch

    if type(emotion_id) is not int or not 0 <= emotion_id < 6:
        raise SpeechError("Invalid explicit Rasa emotion ID")
    tokens = model.tokenizer.text_to_ids(text, language="ta")
    clean = " ".join(text.split())
    # The pinned grapheme model has no blank/EOS/BOS insertion. Refuse if
    # any character was discarded or modified rather than silently speaking
    # a different phrase. Ordinary whitespace normalization is intentional.
    if not 1 <= len(tokens) <= 160 or model.tokenizer.not_found_characters or model.tokenizer.decode(tokens) != clean:
        raise SpeechError("Rasa tokenizer changed or omitted spoken text")
    x = torch.LongTensor(tokens)[None]
    with torch.inference_mode():
        aux = {
            "d_vectors": None,
            "speaker_ids": torch.LongTensor([0]),
            "language_ids": torch.LongTensor([0]),
            "emotion_ids": torch.LongTensor([emotion_id]),
            "external_durations": None,
        }
        result = model.inference(x, aux_input=aux)
        mel = result["model_outputs"]
        if (
            mel.ndim != 3
            or mel.shape[0] != 1
            or mel.shape[2] != 80
            or not 1 <= mel.shape[1] <= 2500
            or not torch.isfinite(mel).all()
        ):
            raise SpeechError("Invalid or overlong Rasa mel output")
        pcm = generator.inference(mel.transpose(1, 2)).squeeze().cpu().numpy()
    if pcm.ndim != 1 or not 5513 <= pcm.size <= 661500 or not np.isfinite(pcm).all():
        raise SpeechError("Invalid or overlong Rasa waveform")
    peak = float(np.max(np.abs(pcm)))
    if not 0.0001 < peak < 32760 / 32768:
        raise SpeechError("Silent or clipped Rasa waveform refused")
    # Preserve native sample rate and original amplitudes; no normalization,
    # EQ, dynamics, reverb, or resampling in this synthesis path.
    samples = np.floor(pcm.astype(np.float64) * 32768).astype("<i2")
    return samples, {
        "frames": int(samples.size),
        "mel_frames": int(mel.shape[1]),
        "mel_sha256": hashlib.sha256(mel.cpu().numpy().tobytes()).hexdigest(),
        "peak": peak,
        "emotion_id": emotion_id,
        "tokenizer_exact_normalized_text": True,
    }


def write_wav(path: Path, samples):
    with path.open("xb") as raw, wave.open(raw, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(22050)
        out.writeframes(samples.tobytes())


def render(bundle: Path, code: Path, scratch: Path, text: str, emotion_id: int):
    model, generator = load_runtime(bundle, code, scratch)
    samples, info = infer(model, generator, text, emotion_id)
    write_wav(scratch / "take.wav", samples)
    return info
