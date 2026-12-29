"""Local, first-frame foreground cutout draft using a pinned promptable mask model.

The original frame and timeline stay intact. A predicted mask is not temporal
segmentation or proof of edge quality; independently review the PNG alpha.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import editorial_timeline as ed
from . import subject_detection as detection
from . import subject_tracking as tracking
from . import youtube_workflow as yt

MODEL_SHA256 = "4eb496e0a7259d435b49b66faf1754aa45a5c382a34558ddda9a8c6fe5915d77"
MODEL_SIZE = 48312857


def _copy_model(model: Path, target: Path):
    if model.is_symlink() or not model.is_file() or model.suffix.lower() != ".onnx":
        raise ValueError("Select the pinned local EfficientSAM ONNX model")
    with model.open("rb") as f:
        raw = f.read(MODEL_SIZE + 1)
    if len(raw) != MODEL_SIZE or hashlib.sha256(raw).hexdigest() != MODEL_SHA256:
        raise ValueError("Pinned EfficientSAM model hash mismatch")
    with target.open("xb") as f:
        f.write(raw)


def _worker(model, raw, out, w, h, box, excluded):
    from .windows_workflow import desktop_app_env

    script = Path(__file__).with_name("_subject_mask_worker.py").resolve(strict=True)
    try:
        r = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                str(script),
                str(model),
                str(raw),
                str(out),
                str(w),
                str(h),
                *(str(v) for v in box),
                json.dumps(excluded),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=desktop_app_env(dict(os.environ)),
            shell=False,
            timeout=150,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("Mask worker unavailable or timed out; review manually") from e
    if r.returncode or len(r.stdout) > 65536:
        raise ValueError("Mask worker failed; no cutout created")
    try:
        return json.loads(r.stdout, object_pairs_hook=yt._unique_pairs)
    except (ValueError, UnicodeError) as e:
        raise ValueError("Malformed mask worker output") from e


def _exclusions(points, w, h):
    if not isinstance(points, (tuple, list)) or len(points) > 4:
        raise ValueError("Choose up to four background exclusion points")
    checked = []
    for point in points:
        if (
            not isinstance(point, (list, tuple))
            or len(point) != 2
            or any(type(v) is not int for v in point)
            or not (0 <= point[0] < w and 0 <= point[1] < h)
            or list(point) in checked
        ):
            raise ValueError("Exclusion points must be unique source-pixel coordinates")
        checked.append(list(point))
    return checked


def _choose(result, root, width, height, box, excluded=()):
    import numpy as np

    if (
        not isinstance(result, dict)
        or set(result) != {"opencv_version", "candidates"}
        or not isinstance(result["opencv_version"], str)
    ):
        raise ValueError("Invalid mask worker response")
    rows = result["candidates"]
    if not isinstance(rows, list) or len(rows) != 3:
        raise ValueError("Expected three mask candidates")
    x, y, w, h = box
    margin = max(2, round(max(w, h) * 0.025))
    left, top = max(0, x - margin), max(0, y - margin)
    right, bottom = min(width, x + w + margin), min(height, y + h + margin)
    checked = []
    selected = None
    best = -1.0
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"index", "predicted_iou"}:
            raise ValueError("Malformed mask candidate")
        i, score = row["index"], row["predicted_iou"]
        if (
            type(i) is not int
            or not 0 <= i < 3
            or i in seen
            or type(score) not in (float, int)
            or not math.isfinite(score)
            or not -10 <= score <= 10
        ):
            raise ValueError("Invalid mask candidate")
        seen.add(i)
        p = root / f"mask-{i}.bin"
        if p.is_symlink() or p.stat().st_size != width * height:
            raise ValueError("Invalid mask dimensions")
        mask = np.frombuffer(p.read_bytes(), np.uint8).reshape(height, width)
        if not np.isin(mask, (0, 255)).all():
            raise ValueError("Expected binary mask")
        area = int(np.count_nonzero(mask))
        inside = int(np.count_nonzero(mask[top:bottom, left:right]))
        ratio = area / max(1, w * h)
        containment = inside / max(1, area)
        exclusions_clear = all(mask[ey, ex] == 0 for ex, ey in excluded)
        quality = (
            0.70 <= score <= 1.5
            and 0.12 <= ratio <= 1.35
            and containment >= 0.90
            and area < 0.95 * width * height
            and exclusions_clear
        )
        m = {
            "index": i,
            "predicted_iou": round(score, 6),
            "score_outside_unit_interval": not 0 <= score <= 1,
            "foreground_pixels": area,
            "box_area_ratio": round(ratio, 6),
            "within_expanded_box_fraction": round(containment, 6),
            "exclusions_clear": exclusions_clear,
            "passes_geometry": quality,
        }
        checked.append(m)
        if quality and score > best:
            best = score
            selected = (mask.copy(), m)
    return selected, checked


def isolate(
    manifest: Path,
    shot_index: int,
    model: Path,
    output: Path,
    ffmpeg: Path,
    ffprobe: Path,
    *,
    seed_box=None,
    detector_model=None,
    category=None,
    exclude_points=(),
):
    """Produce an alpha PNG, mask PNG and hash receipt only on validation."""
    try:
        import cv2
        import numpy as np
    except ImportError as e:
        raise ValueError("Optional local OpenCV contrib and numpy required") from e
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh cutout output directory")
    output = output.parent.resolve(strict=True) / output.name
    plan = ed.read_timeline(manifest)
    if type(shot_index) is not int or not 0 <= shot_index < len(plan["shots"]):
        raise ValueError("Select an existing shot by zero-based index")
    if (seed_box is not None and (detector_model is not None or category is not None)) or (
        seed_box is None and (detector_model is None or category is None)
    ):
        raise ValueError("Choose a source-pixel box or an explicit detector model and class")
    shot = plan["shots"][shot_index]
    asset = shot["asset"]
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    with TemporaryDirectory(prefix=".freefall-mask-", dir=output.parent) as tmp:
        work = Path(tmp)
        pinned = work / "sam.onnx"
        _copy_model(model, pinned)
        source = work / ("source" + asset["path"].suffix.lower())
        ed._copy(asset, source, yt.MAX_BYTES)
        info = yt.probe(ffprobe, source)
        video = info["video"]
        if video.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
            raise ValueError("Convert anamorphic footage to square pixels first")
        ed._check_guided_orientation(ffprobe, source)
        w, h = video["width"], video["height"]
        if any(type(v) is not int or not 2 <= v <= 8192 for v in (w, h)) or w * h > 16_000_000:
            raise ValueError("Bounded source dimensions required")
        fps, start, count = plan["fps"], shot["start_frame"], shot["frames"]
        if (start + count) / fps > info["duration"] + 0.001:
            raise ValueError("Shot exceeds source duration")
        if fps == 60 and start + count > ed._verify_native_hd(ffprobe, source, info, plan["width"], plan["height"]):
            raise ValueError("Shot exceeds native frame inventory")
        first = work / "frame.bgr"
        yt._run(
            ffmpeg,
            [
                "-nostdin",
                "-v",
                "error",
                "-n",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm",
                "-threads",
                "2",
                "-noautorotate",
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-an",
                "-sn",
                "-dn",
                "-filter_threads",
                "2",
                "-vf",
                f"setpts=PTS-STARTPTS,fps={fps},trim=start_frame={start}:end_frame={start + 1},setpts=PTS-STARTPTS",
                "-frames:v",
                "1",
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "bgr24",
                "-f",
                "rawvideo",
                str(first),
            ],
            timeout=90,
        )
        if first.stat().st_size != w * h * 3:
            raise ValueError("First frame missing or incomplete")
        seed_receipt = None
        if seed_box is None:
            seed_receipt = detection.detect(manifest, shot_index, category, detector_model, ffmpeg, ffprobe)
            if (
                seed_receipt["manifest_sha256"] != plan["manifest_sha256"]
                or seed_receipt["asset_sha256"] != asset["sha256"]
                or seed_receipt["source_frame"] != start
                or seed_receipt["shot_index"] != shot_index
            ):
                raise ValueError("Detector receipt changed; repeat review")
            if seed_receipt["status"] != "candidate":
                raise ValueError("No unique reliable subject; select a box manually")
            seed_box = seed_receipt["seed_box_source_pixels"]
        box = tracking._box(seed_box, w, h)
        if min(box[2:]) < 8:
            raise ValueError("Prompt box is too small")
        excluded = _exclusions(exclude_points, w, h)
        result = _worker(pinned, first, work, w, h, box, excluded)
        selected, candidates = _choose(result, work, w, h, box, excluded)
        if selected is None:
            raise ValueError("No mask met the geometry and model-score review gate; no cutout saved")
        mask, metrics = selected
        original = np.frombuffer(first.read_bytes(), np.uint8).reshape(h, w, 3)
        rgba = cv2.cvtColor(original, cv2.COLOR_BGR2BGRA)
        rgba[:, :, 3] = mask
        rgba[mask == 0, :3] = 0
        package = work / "package"
        package.mkdir()
        if not cv2.imwrite(str(package / "subject.png"), rgba) or not cv2.imwrite(str(package / "mask.png"), mask):
            raise ValueError("Could not write cutout")
        reopened = cv2.imread(str(package / "subject.png"), cv2.IMREAD_UNCHANGED)
        reopened_mask = cv2.imread(str(package / "mask.png"), cv2.IMREAD_UNCHANGED)
        if (
            reopened is None
            or reopened_mask is None
            or not np.array_equal(reopened, rgba)
            or not np.array_equal(reopened_mask, mask)
        ):
            raise ValueError("Cutout PNG verification failed")
        receipt = {
            "status": "candidate",
            "auto_applied": False,
            "manifest_sha256": plan["manifest_sha256"],
            "asset_sha256": asset["sha256"],
            "source_frame": start,
            "shot_index": shot_index,
            "source_pixels": [w, h],
            "source_frame_sha256": yt.sha256(first),
            "model_sha256": MODEL_SHA256,
            "opencv_version": result["opencv_version"],
            "seed_box_source_pixels": list(box),
            "detector_receipt": seed_receipt,
            "background_exclusions_source_pixels": excluded,
            "selected_mask": metrics,
            "mask_candidates": candidates,
            "subject_sha256": yt.sha256(package / "subject.png"),
            "mask_sha256": yt.sha256(package / "mask.png"),
            "alpha_verified": True,
            "note": "Binary single-frame alpha draft; inspect boundaries before effects or rendering",
        }
        (package / "review.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        package.rename(output)
        return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--shot", required=True, type=int)
    p.add_argument("--box", type=int, nargs=4)
    p.add_argument("--category", choices=sorted(detection.CATEGORIES))
    p.add_argument("--exclude", action="append", type=int, nargs=2, default=[])
    p.add_argument("--detector-model", type=Path)
    for name in ("model", "output", "ffmpeg", "ffprobe"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    print(
        json.dumps(
            isolate(
                a.manifest,
                a.shot,
                a.model,
                a.output,
                a.ffmpeg,
                a.ffprobe,
                seed_box=a.box,
                category=a.category,
                detector_model=a.detector_model,
                exclude_points=a.exclude,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
