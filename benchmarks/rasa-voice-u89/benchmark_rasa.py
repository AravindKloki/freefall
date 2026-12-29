# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Explicit emotion and matched Tamil pronunciation benchmark using production runtime."""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network, EMOTIONS
from freefall.rasa_runtime import load_runtime, infer, write_wav

p = argparse.ArgumentParser()
p.add_argument("--bundle", required=True, type=Path)
p.add_argument("--output", required=True, type=Path)
a = p.parse_args()
bundle = a.bundle.resolve(strict=True)
out = a.output.absolute()
out.mkdir(exist_ok=False)
sys.addaudithook(_deny_network)
import numpy as np
from scipy.signal import correlate

cases = [
    {"id": "emotion-phrase", "text": "நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்.", "emotions": list(EMOTIONS)},
    {"id": "ta-retroflex", "text": "பள்ளியில் பல பழங்கள் உள்ளன. வாழைப்பழம் மிகவும் இனிப்பு.", "emotions": list(EMOTIONS)},
    {"id": "ta-neutral", "text": "வணக்கம்! இந்த வீடியோவை வெளியிடும் முன் சரிபார்க்கலாம்.", "emotions": ["happy", "sad"]},
    {"id": "ta-expressive", "text": "அடடா! அது எப்படி நடந்தது? என்ன ஒரு அழகான முடிவு!", "emotions": ["happy", "surprise"]},
]


def metrics(pcm, sr):
    x = pcm.astype(np.float64) / 32768
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x * x)))
    pitch = []
    win = sr * 40 // 1000
    hop = sr * 20 // 1000
    for i in range(0, len(x) - win + 1, hop):
        b = x[i : i + win]
        if np.sqrt(np.mean(b * b)) < 0.018:
            continue
        b = (b - b.mean()) * np.hanning(win)
        ac = correlate(b, b, mode="full", method="fft")[win - 1 :]
        if ac[0] <= 0:
            continue
        lo, hi = sr // 500, min(sr // 65, len(ac) - 1)
        lag = lo + int(np.argmax(ac[lo : hi + 1]))
        if ac[lag] / ac[0] >= 0.45:
            pitch.append(sr / lag)
    return dict(
        peak_dbfs=round(20 * np.log10(peak), 3),
        rms_dbfs=round(20 * np.log10(rms), 3),
        clipped_samples=int(np.sum(np.abs(pcm.astype(np.int32)) >= 32760)),
        pitch_voiced_estimates=len(pitch),
        f0_median_hz=round(float(np.median(pitch)), 2) if pitch else None,
        f0_p10_hz=round(float(np.percentile(pitch, 10)), 2) if pitch else None,
        f0_p90_hz=round(float(np.percentile(pitch, 90)), 2) if pitch else None,
    )


rows = []
with TemporaryDirectory(prefix="rasa-bench-") as tmp:
    t = time.monotonic()
    scratch = Path(tmp)
    previous = Path.cwd()
    os.chdir(scratch)
    try:
        snapshot = _copy_verified(bundle, scratch / "bundle")
        code = _extract_code(snapshot / "source-v2.tar.gz", scratch / "source")
        model, generator = load_runtime(snapshot, code, scratch)
        load_seconds = time.monotonic() - t
        for case in cases:
            for emotion in case["emotions"]:
                t = time.monotonic()
                pcm, info = infer(model, generator, case["text"], EMOTIONS[emotion])
                elapsed = time.monotonic() - t
                path = out / f"{case['id']}-{emotion}.wav"
                write_wav(path, pcm)
                duration = len(pcm) / 22050
                row = dict(
                    case=case["id"],
                    text=case["text"],
                    emotion=emotion,
                    seconds=round(elapsed, 4),
                    duration_s=round(duration, 5),
                    rtf=round(elapsed / duration, 4),
                    wav_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    **info,
                    **metrics(pcm, 22050),
                )
                rows.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                (out / "results.json").write_text(
                    json.dumps(
                        dict(
                            load_and_verify_seconds=round(load_seconds, 3),
                            model="AI4Bharat Rasa v2 Tamil",
                            vocoder="AI4Bharat Indic-TTS Tamil HiFi-GAN v1",
                            rows=rows,
                        ),
                        ensure_ascii=False,
                        indent=2,
                    )
                )
    finally:
        os.chdir(previous)
