"""Optional pinned detector to suggest a first-frame subject box for a local edit.

Generic visible-object classes only; no identity matching, camera or network.
Outputs are candidates for review, never automatic edit or render approval.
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
from . import subject_tracking as tracking
from . import youtube_workflow as yt

MODEL_SHA256 = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
MODEL_SIZE = 35858002
CATEGORIES = {
    "person": 0,
    "bicycle": 1,
    "car": 2,
    "motorcycle": 3,
    "airplane": 4,
    "bus": 5,
    "train": 6,
    "truck": 7,
    "boat": 8,
    "dog": 16,
    "horse": 17,
    "sports ball": 32,
    "skateboard": 36,
    "surfboard": 37,
    "tennis racket": 38,
}


def _model_copy(model: Path, target: Path):
    if model.is_symlink() or not model.is_file() or model.suffix.lower() != ".onnx":
        raise ValueError("Select the pinned local ONNX model")
    with model.open("rb") as f:
        raw = f.read(MODEL_SIZE + 1)
    if len(raw) != MODEL_SIZE or hashlib.sha256(raw).hexdigest() != MODEL_SHA256:
        raise ValueError("Pinned YOLOX model hash mismatch")
    with target.open("xb") as f:
        f.write(raw)


def _worker(model, image, w, h, category):
    from .windows_workflow import desktop_app_env

    script = Path(__file__).with_name("_subject_detector_worker.py").resolve(strict=True)
    try:
        r = subprocess.run(
            [sys.executable, "-I", "-B", str(script), str(model), str(image), str(w), str(h), str(category)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=desktop_app_env(dict(os.environ)),
            shell=False,
            timeout=90,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError("Detector worker unavailable or timed out; select the box manually") from e
    if r.returncode or len(r.stdout) > 65536:
        raise ValueError("Detector worker failed; check optional OpenCV contrib installation or select manually")
    try:
        return json.loads(r.stdout, object_pairs_hook=yt._unique_pairs)
    except (ValueError, UnicodeError) as e:
        raise ValueError("Malformed detector output; select manually") from e


def _source_candidates(result, aw, ah, sw, sh):
    if not isinstance(result, dict) or set(result) != {"version", "candidates"}:
        raise ValueError("Invalid detector worker response")
    rows = result["candidates"]
    if not isinstance(result["version"], str) or not 1 <= len(result["version"]) <= 40:
        raise ValueError("Invalid detector version")
    if not isinstance(rows, list) or len(rows) > 200:
        raise ValueError("Invalid detector candidate count")
    checked = []
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"box", "score"}:
            raise ValueError("Invalid detector candidate")
        box, score = row["box"], row["score"]

        def finite(v):
            return type(v) in (int, float) and math.isfinite(v)

        if not isinstance(box, list) or len(box) != 4 or not all(finite(v) for v in box):
            raise ValueError("Invalid detector box")
        if not finite(score) or not 0.35 <= score <= 1:
            raise ValueError("Invalid detection score")
        x, y, w, h = box
        if min(x, y) < -1e-4 or min(w, h) <= 0 or x + w > aw + 1e-4 or y + h > ah + 1e-4:
            raise ValueError("Detector box outside decoded image")
        left = max(0, math.floor(x * sw / aw))
        top = max(0, math.floor(y * sh / ah))
        right = min(sw, math.ceil((x + w) * sw / aw))
        bottom = min(sh, math.ceil((y + h) * sh / ah))
        if right <= left or bottom <= top:
            raise ValueError("Empty detector box")
        checked.append({"box_source_pixels": [left, top, right - left, bottom - top], "score": round(score, 6)})
    return sorted(checked, key=lambda c: -c["score"])


def _pick(candidates, sw, sh):
    # Never choose a person/vehicle among competing same-class objects, even
    # if the strongest score is high. Scores are not calibrated certainty.
    if len(candidates) != 1:
        return (
            None,
            "No matching subject; select manually"
            if not candidates
            else "Multiple matching subjects; choose a box explicitly",
        )
    c = candidates[0]
    if c["score"] < 0.60:
        return None, "Detection score below the proposal threshold; select manually"
    _, _, w, h = c["box_source_pixels"]
    aw, ah = tracking._analysis_size(sw, sh)
    if min(w * aw / sw, h * ah / sh) < 12:
        return None, "Subject is too small for bounded crop tracking; select manually"
    return c["box_source_pixels"], "Review the proposed source box before rendering"


def detect(
    manifest: Path, shot_index: int, category: str, model: Path, ffmpeg: Path, ffprobe: Path, *, follow=False
) -> dict:
    if not isinstance(category, str) or category not in CATEGORIES or type(follow) is not bool:
        raise ValueError("Choose an explicit supported subject class")
    plan = ed.read_timeline(manifest)
    if type(shot_index) is not int or not 0 <= shot_index < len(plan["shots"]):
        raise ValueError("Select an existing shot by zero-based index")
    shot = plan["shots"][shot_index]
    asset = shot["asset"]
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    with TemporaryDirectory(prefix="freefall-detect-") as tmp:
        work = Path(tmp)
        safe_model = work / "detector.onnx"
        _model_copy(model, safe_model)
        source = work / ("source" + asset["path"].suffix.lower())
        ed._copy(asset, source, yt.MAX_BYTES)
        info = yt.probe(ffprobe, source)
        video = info["video"]
        if video.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
            raise ValueError("Convert anamorphic footage to square pixels first")
        ed._check_guided_orientation(ffprobe, source)
        sw, sh = video["width"], video["height"]
        if any(type(v) is not int or not 2 <= v <= 8192 for v in (sw, sh)) or sw * sh > 16_000_000:
            raise ValueError("Bounded source dimensions required")
        fps, start, count = plan["fps"], shot["start_frame"], shot["frames"]
        if (start + count) / fps > info["duration"] + 0.001:
            raise ValueError("Shot exceeds source duration")
        if fps == 60 and start + count > ed._verify_native_hd(ffprobe, source, info, plan["width"], plan["height"]):
            raise ValueError("Shot exceeds actual native source frames")
        r = min(1.0, 1280 / max(sw, sh))
        aw, ah = max(2, round(sw * r) // 2 * 2), max(2, round(sh * r) // 2 * 2)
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
                f"setpts=PTS-STARTPTS,fps={fps},trim=start_frame={start}:end_frame={start + 1},setpts=PTS-STARTPTS,scale={aw}:{ah}:flags=area",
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
        if first.stat().st_size != aw * ah * 3:
            raise ValueError("First frame missing or incomplete")
        result = _worker(safe_model, first, aw, ah, CATEGORIES[category])
        candidates = _source_candidates(result, aw, ah, sw, sh)
        seed, reason = _pick(candidates, sw, sh)
    report = {
        "status": "candidate" if seed else "manual-review-required",
        "auto_applied": False,
        "reason": reason,
        "category": category,
        "manifest_sha256": plan["manifest_sha256"],
        "asset_sha256": asset["sha256"],
        "model_sha256": MODEL_SHA256,
        "opencv_version": result["version"],
        "shot_index": shot_index,
        "source_frame": start,
        "source_pixels": [sw, sh],
        "analysis_pixels": [aw, ah],
        "candidates": candidates,
        "seed_box_source_pixels": seed,
        "tracking": None,
    }
    if follow and seed:
        proposal = tracking.propose(manifest, shot_index, seed, ffmpeg, ffprobe)
        if any(proposal[k] != report[k] for k in ("manifest_sha256", "asset_sha256", "shot_index")):
            raise ValueError("Timeline or source changed; repeat detection and review")
        report["tracking"] = proposal
        if proposal["status"] != "candidate":
            report["status"] = "manual-review-required"
            report["reason"] = proposal["reason"]
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--shot", required=True, type=int)
    p.add_argument("--category", required=True, choices=sorted(CATEGORIES))
    for name in ("model", "ffmpeg", "ffprobe"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--follow", action="store_true", help="Also draft crop keys for an unambiguous detection")
    a = p.parse_args()
    print(json.dumps(detect(a.manifest, a.shot, a.category, a.model, a.ffmpeg, a.ffprobe, follow=a.follow), indent=2))


if __name__ == "__main__":
    main()
