"""Private subprocess for pinned YOLOX inference; no network, model install or camera."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SIZE = 640
MIN_SCORE = 0.35


def decode(output, category, cv2, np, image_size):
    # YOLOX-S exported head: 80x80, 40x40 and 20x20 grids with 85
    # coordinates/probabilities. The exported head is not pre-decoded.
    if output.shape != (1, 8400, 85) or not np.isfinite(output).all():
        raise ValueError("Unexpected YOLOX output")
    p = output[0]
    if (p[:, 4:] < 0).any() or (p[:, 4:] > 1).any():
        raise ValueError("Unexpected YOLOX probability range")
    all_scores = p[:, 4, None] * p[:, 5:]
    best_class = np.argmax(all_scores, axis=1)
    selected = np.flatnonzero((best_class == category) & (all_scores[:, category] >= MIN_SCORE))
    if not len(selected):
        return []
    centers, scale = [], []
    for stride in (8, 16, 32):
        side = SIZE // stride
        centers.extend((x, y) for y in range(side) for x in range(side))
        scale.extend([stride] * (side * side))
    cell = np.asarray(centers, dtype=float)[selected]
    stride = np.asarray(scale, dtype=float)[selected, None]
    offsets = p[selected, :4].astype(float)
    if (np.abs(offsets[:, 2:]) > 20).any():
        raise ValueError("Unexpected YOLOX box scale")
    xy = (cell + offsets[:, :2]) * stride
    wh = np.exp(offsets[:, 2:]) * stride
    x0y0, x1y1 = xy - wh / 2, xy + wh / 2
    iw, ih = image_size
    # Drop boxes entirely within padding; clip remaining corners to actual content.
    boxes, scores = [], []
    for a, b, idx in zip(x0y0, x1y1, selected):
        a = np.maximum(a, 0)
        b = np.minimum(b, (iw, ih))
        if np.any(b - a < 2):
            continue
        boxes.append([float(v) for v in (*a, *(b - a))])
        scores.append(float(all_scores[idx, category]))
    if not boxes:
        return []
    keep = cv2.dnn.NMSBoxes(boxes, scores, MIN_SCORE, 0.5)
    return [
        {"box": boxes[i], "score": scores[i]}
        for i in sorted((int(i) for i in np.asarray(keep).reshape(-1)), key=lambda i: (-scores[i], i))
    ]


def main():
    import cv2
    import numpy as np

    if len(sys.argv) != 6:
        raise ValueError("Private worker arguments")
    model, raw = map(Path, sys.argv[1:3])
    width, height, category = map(int, sys.argv[3:6])
    if not 2 <= width <= 1280 or not 2 <= height <= 1280 or not 0 <= category < 80:
        raise ValueError("Invalid analysis dimensions or category")
    data = raw.read_bytes()
    if len(data) != width * height * 3:
        raise ValueError("Incomplete first frame")
    image = np.frombuffer(data, np.uint8).reshape(height, width, 3)
    ratio = min(SIZE / width, SIZE / height)
    w, h = max(1, int(width * ratio)), max(1, int(height * ratio))
    letterbox = np.full((SIZE, SIZE, 3), 114, np.uint8)
    letterbox[:h, :w] = cv2.resize(image, (w, h), interpolation=cv2.INTER_LINEAR)
    # Use the exact verified local file, not a Python bytes-as-path overload.
    # The parent owns its scratch copy and places this native importer in a
    # subprocess so a malformed/native runtime error cannot take down Freefall.
    net = cv2.dnn.readNetFromONNX(str(model))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    net.setInput(cv2.dnn.blobFromImage(letterbox, swapRB=True))
    out = net.forward()
    candidates = decode(out, category, cv2, np, (w, h))
    # Coordinates in the decoded first frame; preserve per-axis rounding.
    for candidate in candidates:
        x, y, bw, bh = candidate["box"]
        candidate["box"] = [x * width / w, y * height / h, bw * width / w, bh * height / h]
    print(json.dumps({"version": cv2.__version__, "candidates": candidates}, allow_nan=False))


if __name__ == "__main__":
    main()
