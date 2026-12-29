"""Descriptive native PCM metrics only; no listening, emotion, or dryness claim."""

import hashlib
import json
import math
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import correlate

root = Path(__file__).resolve().parent
raw = json.loads((root / "auditions/proof.json").read_text())
rows = []
for row in raw["rows"]:
    p = root / "auditions" / (row["case"] + ".wav")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == row["sha256"]
    a, sr = sf.read(p, dtype="float64")
    assert sr == 24000 and a.ndim == 1
    peak = float(np.max(np.abs(a)))
    rms = float(np.sqrt(np.mean(a * a)))
    clip = int(np.sum(np.abs(a) >= 32760 / 32768))
    chunk = sr // 50
    frames = [float(np.sqrt(np.mean(a[i : i + chunk] ** 2))) for i in range(0, len(a) - chunk + 1, chunk)]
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
        lag = lo + int(np.argmax(ac[lo : hi + 1]))
        if ac[lag] / ac[0] >= 0.45:
            f0.append(sr / lag)
    metrics = dict(
        case=row["case"],
        peak_dbfs=round(20 * math.log10(max(peak, 1e-12)), 3),
        rms_dbfs=round(20 * math.log10(max(rms, 1e-12)), 3),
        clipped_samples=clip,
        quiet_frame_fraction=round(sum(x < 10 ** (-45 / 20) for x in frames) / max(1, len(frames)), 4),
        pitch_voiced_estimates=len(f0),
        f0_median_hz=round(float(np.median(f0)), 2) if f0 else None,
        f0_p10_hz=round(float(np.percentile(f0, 10)), 2) if f0 else None,
        f0_p90_hz=round(float(np.percentile(f0, 90)), 2) if f0 else None,
    )
    rows.append(metrics)
    print(metrics)
(root / "auditions/metrics.json").write_text(
    json.dumps(
        {"method": "same 40ms autocorrelation and level thresholds as U88; descriptive only", "rows": rows}, indent=2
    )
    + "\n"
)
