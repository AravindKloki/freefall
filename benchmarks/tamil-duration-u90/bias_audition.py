# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Audition-only evaluation of the candidate bias head; production stays pinned."""

import os
import sys
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network, EMOTIONS
from freefall.rasa_runtime import load_runtime, infer, write_wav

root = Path(__file__).resolve().parent
out = root / "robust-pilot"
bundle = root.parent / "rasa-u89/prepared-verified"
sys.addaudithook(_deny_network)
import torch
from safetensors.torch import load_file

candidate = load_file(str(out / "experimental_bias_head.safetensors"))
with TemporaryDirectory(prefix="u90-bias-audition-") as tmp:
    scratch = Path(tmp)
    prev = Path.cwd()
    os.chdir(scratch)
    try:
        snap = _copy_verified(bundle, scratch / "bundle")
        code = _extract_code(snap / "source-v2.tar.gz", scratch / "source")
        model, vocoder = load_runtime(snap, code, scratch)
        assert torch.equal(candidate["duration_predictor.proj.weight"], model.duration_predictor.proj.weight)
        with torch.no_grad():
            model.duration_predictor.proj.bias.copy_(candidate["duration_predictor.proj.bias"])
        rows = []
        text = "நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்."
        for emotion in ("happy", "sad", "surprise"):
            pcm, meta = infer(model, vocoder, text, EMOTIONS[emotion])
            p = out / f"emotion-phrase-{emotion}.wav"
            write_wav(p, pcm)
            rows.append(
                dict(
                    case="emotion-phrase",
                    emotion=emotion,
                    text=text,
                    duration_s=len(pcm) / 22050,
                    wav_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                    **meta,
                )
            )
        (out / "results.json").write_text(json.dumps(dict(rows=rows), ensure_ascii=False, indent=2))
        print(rows)
    finally:
        os.chdir(prev)
