# ruff: noqa: E402 -- install the offline audit hook before model imports
"""Local original speech benchmark; no training, network or cloned voices."""

import sys
import os
import json
import time
import hashlib
import math
import importlib.util
from pathlib import Path

root = Path(__file__).resolve().parent
(root / "output").mkdir(exist_ok=True)
assert os.environ.get("HF_HUB_OFFLINE") == "1"


def no_network(event, args):
    if event in (
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    ):
        raise RuntimeError("Network denied in local inference")


sys.addaudithook(no_network)
import numpy as np
import torch
import soundfile as sf
from scipy.signal import correlate

torch.set_num_threads(4)
torch.set_num_interop_threads(1)
mode = sys.argv[1]
assert mode in ("flash", "edge")
model_dir = root / mode
spec = importlib.util.spec_from_file_location("mithi_runner", model_dir / "run.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
from mithi_tts import frontend

started = time.monotonic()
tts = mod.Mithi(str(model_dir), device="cpu")
load_s = time.monotonic() - started
cases = [
    dict(id="punct-ta-period", lang="ta", text="நாம் அதை முடித்துவிட்டோம்.", direction="period"),
    dict(id="punct-ta-question", lang="ta", text="நாம் அதை முடித்துவிட்டோம்?", direction="question"),
    dict(id="punct-ta-exclamation", lang="ta", text="நாம் அதை முடித்துவிட்டோம்!", direction="exclamation"),
    dict(id="punct-en-period", lang="en", text="We finished it.", direction="period"),
    dict(id="punct-en-question", lang="en", text="We finished it?", direction="question"),
    dict(id="punct-en-exclamation", lang="en", text="We finished it!", direction="exclamation"),
]
rows = []


def metrics(audio, sr):
    a = np.asarray(audio, dtype=np.float64)
    peak = float(np.max(np.abs(a)))
    rms = float(np.sqrt(np.mean(a * a)))
    clip = int(np.sum(np.abs(a) >= 32760 / 32768))
    frames = []
    # Simple energy-based active speech estimate, not VAD, intelligibility, or RT60.
    chunk = sr // 50
    for i in range(0, len(a) - chunk + 1, chunk):
        frames.append(float(np.sqrt(np.mean(a[i : i + chunk] ** 2))))
    silence = sum(x < 10 ** (-45 / 20) for x in frames) / max(1, len(frames))
    # Descriptive voiced F0, autocorrelation with minimum peak confidence.
    f0 = []
    win = sr * 40 // 1000
    hop = sr * 20 // 1000
    for i in range(0, len(a) - win + 1, hop):
        b = a[i : i + win]
        if np.sqrt(np.mean(b * b)) < 0.018:
            continue
        b = (b - b.mean()) * np.hanning(win)
        ac = correlate(b, b, mode="full", method="fft")[win - 1 :]
        if ac[0] <= 0:
            continue
        lo, hi = sr // 500, min(sr // 65, len(ac) - 1)
        span = ac[lo : hi + 1]
        lag = lo + int(np.argmax(span))
        if ac[lag] / ac[0] >= 0.45:
            f0.append(sr / lag)
    return dict(
        peak_dbfs=round(20 * math.log10(max(peak, 1e-12)), 3),
        rms_dbfs=round(20 * math.log10(max(rms, 1e-12)), 3),
        clipped_samples=clip,
        quiet_frame_fraction=round(silence, 4),
        pitch_voiced_estimates=len(f0),
        f0_median_hz=round(float(np.median(f0)), 2) if f0 else None,
        f0_p10_hz=round(float(np.percentile(f0, 10)), 2) if f0 else None,
        f0_p90_hz=round(float(np.percentile(f0, 90)), 2) if f0 else None,
    )


def run(case, voice):
    ident = case["id"]
    lang = case["lang"]
    text = case["text"]
    t = time.monotonic()
    row = dict(model=mode, voice=voice, case=ident, lang=lang, text=text, direction=case["direction"], seed=0)
    try:
        norm, phones = frontend.phonemes(text, lang)
        row.update(normalized_text=norm, phonemes=phones)
        audio = tts.synthesize(text, lang=lang, voice=voice, seed=0)
        elapsed = time.monotonic() - t
        assert audio.ndim == 1 and np.all(np.isfinite(audio)) and 0 < len(audio) <= 24000 * 30
        p = root / "output" / f"{mode}-{voice}-{ident}.wav"
        sf.write(p, audio, 24000, subtype="PCM_16")
        pcm, sr = sf.read(p, dtype="float64")
        assert sr == 24000 and pcm.ndim == 1
        row.update(
            status="ok",
            seconds=round(elapsed, 3),
            duration_s=round(len(pcm) / sr, 3),
            rtf=round(elapsed / (len(pcm) / sr), 3),
            wav_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
            **metrics(pcm, sr),
        )
    except Exception as exc:
        row.update(status="error", error=f"{type(exc).__name__}: {str(exc)[:300]}")
    rows.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
    (root / f"{mode}-prosody-results.json").write_text(
        json.dumps(
            dict(model=mode, load_seconds=round(load_s, 3), voices=list(tts.voices), rows=rows),
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


for case in cases:
    run(case, "charvi")
