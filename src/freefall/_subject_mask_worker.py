"""Isolated pinned EfficientSAM inference on one reviewed video frame."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main():
    import cv2
    import numpy as np

    if len(sys.argv) != 11:
        raise ValueError("Private mask worker arguments")
    model, raw, out = map(Path, sys.argv[1:4])
    width, height, x, y, w, h = map(int, sys.argv[4:10])
    excluded = json.loads(sys.argv[10])
    if (
        not isinstance(excluded, list)
        or len(excluded) > 4
        or any(
            not isinstance(pt, list)
            or len(pt) != 2
            or any(type(v) is not int for v in pt)
            or not (0 <= pt[0] < width and 0 <= pt[1] < height)
            for pt in excluded
        )
    ):
        raise ValueError("Invalid exclusion prompts")
    if min(width, height, w, h) < 2 or width * height > 16_000_000 or min(x, y) < 0 or x + w > width or y + h > height:
        raise ValueError("Invalid frame or prompt box")
    image = raw.read_bytes()
    if len(image) != width * height * 3:
        raise ValueError("Incomplete raw frame")
    bgr = np.frombuffer(image, np.uint8).reshape(height, width, 3)
    rgb = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), (1024, 1024)).astype(np.float32) / 255
    # EfficientSAM's box prompt is two labeled corners (2,3), padded
    # with -1 labels to the export's six-coordinate input.
    points = np.zeros((1, 1, 6, 2), np.float32)
    labels = np.full((1, 1, 6, 1), -1, np.float32)
    points[0, 0, 0] = (x * 1024 / width, y * 1024 / height)
    points[0, 0, 1] = ((x + w - 1) * 1024 / width, (y + h - 1) * 1024 / height)
    labels[0, 0, 0, 0] = 2
    labels[0, 0, 1, 0] = 3
    for idx, (ex, ey) in enumerate(excluded, start=2):
        points[0, 0, idx] = (ex * 1024 / width, ey * 1024 / height)
        labels[0, 0, idx, 0] = 0
    net = cv2.dnn.readNetFromONNX(str(model))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    net.setInput(cv2.dnn.blobFromImage(rgb), "batched_images")
    net.setInput(points, "batched_point_coords")
    net.setInput(labels, "batched_point_labels")
    masks, scores = net.forward(["output_masks", "iou_predictions"])
    if (
        masks.shape != (1, 1, 3, 1024, 1024)
        or scores.shape != (1, 1, 3)
        or not np.isfinite(masks).all()
        or not np.isfinite(scores).all()
    ):
        raise ValueError("Unexpected EfficientSAM output")
    results = []
    for i, score in enumerate(scores[0, 0]):
        # The publisher exports an unconstrained IoU regressor; retain its
        # finite raw output rather than pretending it is a probability.
        binary = cv2.resize(
            (masks[0, 0, i] >= 0).astype(np.uint8) * 255, (width, height), interpolation=cv2.INTER_NEAREST
        )
        p = out / f"mask-{i}.bin"
        with p.open("xb") as f:
            f.write(binary.tobytes())
        results.append({"index": i, "predicted_iou": float(score)})
    print(json.dumps({"opencv_version": cv2.__version__, "candidates": results}, allow_nan=False))


if __name__ == "__main__":
    main()
