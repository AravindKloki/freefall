# ruff: noqa: E402 -- offline guard before model imports
"""Pinned local English speech audition, built-in voice only, official watermark."""

from pathlib import Path
import hashlib
import json
import os
import sys
import time

root = Path(__file__).resolve().parent
os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_DATASETS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    CUDA_VISIBLE_DEVICES="",
    TORCH_FORCE_WEIGHTS_ONLY_LOAD="1",
)
for p in [
    root / "chatterbox-cc812d31d4a9b05452a1b906b086f5417a4cbd4a" / "src",
    root / "Perth-ff1c8ac55a976971245cdd53c18d6131ca00d993" / "src",
]:
    sys.path.insert(0, str(p))


def guard(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise PermissionError("Offline research generation, no network")


sys.addaudithook(guard)
import torch
import numpy as np
import soundfile as sf
from chatterbox.tts_turbo import ChatterboxTurboTTS
from perth import PerthImplicitWatermarker

proof = json.loads((root / "model-proof.json").read_text())
for row in proof["assets"]:
    p = root / "model" / row["name"]
    with p.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    assert p.stat().st_size == row["size"] and digest == row["sha256"], row["name"]
torch.set_num_threads(4)
torch.set_num_interop_threads(1)
start = time.monotonic()
model = ChatterboxTurboTTS.from_local(root / "model", device="cpu", nano=True)
assert model.conds is not None and isinstance(model.watermarker, PerthImplicitWatermarker)
load_seconds = round(time.monotonic() - start, 3)
out = root / "auditions"
out.mkdir(exist_ok=False)
phrases = [
    ("en-neutral", "The final preview is ready. Check the timing before you export."),
    ("en-expressive", "Wait! Did you see that? What a wonderful finish!"),
    ("calm", "Take a breath. There's still time to make the right decision."),
    ("bright", "We finally made it. I knew you could do it!"),
    ("plain", "I didn't expect that to happen, but I'm glad we tried."),
    ("chuckle", "I didn't expect that to happen [chuckle], but I'm glad we tried."),
    ("happy-token", "[happy] I didn't expect that to happen, but I'm glad we tried."),
    ("angry-token", "[angry] I didn't expect that to happen, but I'm glad we tried."),
]
rows = []
for case, text in phrases:
    torch.manual_seed(155)
    t = time.monotonic()
    with torch.inference_mode():
        wav = model.generate(text)
    elapsed = round(time.monotonic() - t, 3)
    a = wav.detach().cpu().numpy().squeeze()
    assert a.ndim == 1 and np.isfinite(a).all() and 0.25 <= len(a) / model.sr <= 30
    peak = float(np.abs(a).max())
    assert 0 < peak < 0.99999, ("clipping or silence", case, peak)
    path = out / (case + ".wav")
    sf.write(path, a, model.sr, subtype="PCM_16")
    waveform, sr = sf.read(path, dtype="float32")
    with torch.inference_mode():
        watermark = float(np.asarray(model.watermarker.get_watermark(waveform, sample_rate=sr, round=False)).item())
    receipt = {
        "case": case,
        "text": text,
        "native_rate": sr,
        "frames": len(a),
        "seconds": len(a) / sr,
        "peak": peak,
        "rms": float(np.sqrt(np.mean(a * a))),
        "elapsed_seconds": elapsed,
        "rtf": elapsed / (len(a) / sr),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "watermark_applied_by_official_model": True,
        "watermark_detection_score": watermark,
        "built_in_conditioning": True,
        "human_quality_review": False,
    }
    rows.append(receipt)
    (out / "partial.json").write_text(json.dumps(rows, indent=2) + "\n")
    print(case, receipt, flush=True)
(out / "proof.json").write_text(
    json.dumps(
        {
            "load_seconds": load_seconds,
            "torch": torch.__version__,
            "rows": rows,
            "model_revision": proof["revision"],
            "network_guard": "Python audit event deny, no OS sandbox",
            "reference_recording_supplied": False,
        },
        indent=2,
    )
    + "\n"
)
