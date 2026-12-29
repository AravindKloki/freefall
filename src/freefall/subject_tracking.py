"""Optional local, first-box-seeded CSRT crop suggestions for reviewed edit plans.

No automatic identity detection, automatic approval, network or source edits.
Lost/cut/unstable tracks withhold keys rather than silently center crop.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from . import editorial_timeline as ed
from . import youtube_workflow as yt


def _analysis_size(sw, sh):
    scale = min(1., 384 / max(sw, sh))
    return max(2, round(sw * scale) // 2 * 2), max(2, round(sh * scale) // 2 * 2)


def _box(values, sw, sh):
    if not isinstance(values, (tuple, list)) or len(values) != 4 or any(type(v) is not int for v in values):
        raise ValueError("Seed must be four integer source-pixel coordinates: x y width height")
    x, y, w, h = values
    if min(x, y) < 0 or min(w, h) < 1 or x + w > sw or y + h > sh:
        raise ValueError("Seed box must be inside the source frame")
    return x, y, w, h


def _position(box, travel, cw, ch):
    x, y, w, h = box
    return tuple(round(1000 * max(0., min(t, c - d / 2)) / t) if t else 500
                 for c, d, t in ((x + w / 2, cw, travel[0]), (y + h / 2, ch, travel[1])))


def _fit(boxes, sw, sh, cw, ch):
    travel = sw - cw, sh - ch
    points = [_position(b, travel, cw, ch) for b in boxes]
    selected = [0, len(points) - 1]
    tolerance = max(4., min(cw, ch) * .025)

    def interp(i, a, b, axis):
        return points[a][axis] + (points[b][axis] - points[a][axis]) * (i - a) / (b - a)

    def error(i, a, b):
        return max(abs(points[i][j] - interp(i, a, b, j)) * travel[j] / 1000 for j in range(2))

    while True:
        worst = (0., None)
        for a, b in zip(selected, selected[1:]):
            for i in range(a + 1, b):
                e = error(i, a, b)
                if e > worst[0]:
                    worst = (e, i)
        if worst[0] <= tolerance:
            break
        if len(selected) == 12:
            return None, "Track needs more than twelve smooth crop keys; split or guide manually"
        selected.append(worst[1])
        selected.sort()

    # Check the complete rectangle on each frame, not just selected centers.
    # Allow for chroma-aligned rounding only at the source's physical edge.
    for a, b in zip(selected, selected[1:]):
        for i in range(a, b + 1):
            left, top = [math.floor(travel[j] * interp(i, a, b, j) / 1000 / 2) * 2 for j in range(2)]
            x, y, w, h = boxes[i]
            if x < left - 2 or y < top - 2 or x + w > left + cw + 2 or y + h > top + ch + 2:
                return None, "Tracked subject does not fit the proposed crop; guide manually"
    keys = [{"frame": i, "x": points[i][0], "y": points[i][1]} for i in selected]
    ed.validate_crop_keyframes("guided-crop", keys, len(points))
    return keys, None


def _track(raw, width, height, count, seed, source_size, cv2, np):
    sw, sh = source_size
    sx, sy = width / sw, height / sh
    x, y, w, h = seed
    x0, y0 = round(x * sx), round(y * sy)
    x1, y1 = round((x + w) * sx), round((y + h) * sy)
    first_box = (x0, y0, x1 - x0, y1 - y0)
    if min(first_box[2:]) < 12:
        return [], 0, "Seed is too small at bounded analysis resolution"

    def frame(f):
        data = f.read(width * height * 3)
        if len(data) != width * height * 3:
            raise ValueError("Incomplete decoded tracking frame")
        return np.frombuffer(data, np.uint8).reshape(height, width, 3).copy()

    def hist(im, r):
        x, y, w, h = r
        roi = im[y:y+h, x:x+w]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        # Hue, saturation and value; coarse color appearance, not identity.
        hst = cv2.calcHist([hsv], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256])
        return cv2.normalize(hst, hst, alpha=1, norm_type=cv2.NORM_L1)

    def small(im):
        return cv2.resize(im, (64, 64), interpolation=cv2.INTER_AREA)

    boxes = [tuple(float(v) for v in seed)]
    with raw.open("rb") as f:
        im = frame(f)
        tracker = cv2.TrackerCSRT_create()
        tracker.init(im, first_box)
        reference_hist = hist(im, first_box)
        prev_box = first_box
        prev = small(im)
        deadline = time.monotonic() + 120
        for i in range(1, count):
            if time.monotonic() > deadline:
                return boxes, i, "Tracking time budget exceeded; guide manually"
            im = frame(f)
            cur = small(im)
            if float(np.mean(cv2.absdiff(prev, cur))) > 60:
                return boxes, i, "Possible hard cut; split shot and re-seed"
            prev = cur
            ok, r = tracker.update(im)
            if not ok:
                return boxes, i, "Tracker lost the subject; re-seed or guide manually"
            x, y, w, h = map(int, r)
            if min(x, y) < 0 or min(w, h) < 8 or x+w > width or y+h > height:
                return boxes, i, "Tracked subject left the source frame; guide manually"
            px, py, pw, ph = prev_box
            shift = math.hypot(x+w/2-px-pw/2, y+h/2-py-ph/2)
            if shift > max(12, max(pw, ph)*.7) or not .5 <= w*h/(pw*ph) <= 2:
                return boxes, i, "Unstable tracking jump or scale change; guide manually"
            if cv2.compareHist(reference_hist, hist(im, (x,y,w,h)), cv2.HISTCMP_BHATTACHARYYA) > .62:
                return boxes, i, "Target appearance changed substantially; re-seed or guide manually"
            prev_box = x, y, w, h
            boxes.append((x/sx, y/sy, w/sx, h/sy))
    return boxes, count, None


def propose(manifest: Path, shot_index: int, seed_box, ffmpeg: Path, ffprobe: Path) -> dict:
    """Return a hash-bound candidate using the exact renderer's frame grid."""
    plan = ed.read_timeline(manifest)
    if type(shot_index) is not int or not 0 <= shot_index < len(plan["shots"]):
        raise ValueError("Select an existing shot with a zero-based index")
    shot = plan["shots"][shot_index]
    asset = shot["asset"]
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError("Optional local opencv-contrib-python-headless and numpy required") from exc
    if not hasattr(cv2, "TrackerCSRT_create"):
        raise ValueError("Installed OpenCV lacks CSRT; use the reviewed contrib package")
    with TemporaryDirectory(prefix="freefall-track-") as tmp:
        work = Path(tmp)
        source = work / ("source" + asset["path"].suffix.lower())
        ed._copy(asset, source, yt.MAX_BYTES)
        info = yt.probe(ffprobe, source)
        video = info["video"]
        if video.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
            raise ValueError("Convert anamorphic footage to square pixels first")
        ed._check_guided_orientation(ffprobe, source)
        fps, width, height = plan["fps"], plan["width"], plan["height"]
        count, start = shot["frames"], shot["start_frame"]
        if (start + count) / fps > info["duration"] + .001:
            raise ValueError("Shot exceeds source duration")
        if fps == 60 and start + count > ed._verify_native_hd(ffprobe, source, info, width, height):
            raise ValueError("Shot exceeds actual native source frames")
        _, (cw, ch) = ed._guided_crop(video, width, height, fps,
                                      [{"frame": 0, "x": 500, "y": 500},
                                       {"frame": count-1, "x": 500, "y": 500}])
        sw, sh = video["width"], video["height"]
        seed = _box(seed_box, sw, sh)
        result = {"status": "manual-review-required", "auto_applied": False,
                  "manifest_sha256": plan["manifest_sha256"], "asset_sha256": asset["sha256"],
                  "shot_index": shot_index, "start_frame": start, "frames": count,
                  "seed_box_source_pixels": list(seed), "crop_keyframes": None}
        aw, ah = _analysis_size(sw, sh)
        raw = work / "frames.bgr"
        yt._run(ffmpeg, [
            "-nostdin", "-v", "error", "-n", "-protocol_whitelist", "file",
            "-format_whitelist", "mov,matroska,webm", "-threads", "2", "-noautorotate",
            "-i", str(source), "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "2",
            "-vf", f"setpts=PTS-STARTPTS,fps={fps},trim=start_frame={start}:end_frame={start+count},setpts=PTS-STARTPTS,scale={aw}:{ah}:flags=area",
            "-frames:v", str(count), "-fps_mode", "passthrough", "-pix_fmt", "bgr24", "-f", "rawvideo", str(raw)
        ], timeout=120)
        if raw.stat().st_size != aw * ah * 3 * count:
            raise ValueError("Decoded frame count does not match the shot")
        try:
            boxes, scanned, reason = _track(raw, aw, ah, count, seed, (sw, sh), cv2, np)
        except cv2.error:
            return {**result, "reason": "OpenCV could not finish this track; re-seed or guide manually",
                    "opencv_version": cv2.__version__, "tracked_frames": None, "scanned_frames": None,
                    "source_pixels": [sw, sh], "crop_source_pixels": [cw, ch], "analysis_pixels": [aw, ah]}
        if reason is None:
            keys, reason = _fit(boxes, sw, sh, cw, ch)
        else:
            keys = None
        return {**result, "status": "candidate" if keys else "manual-review-required",
                "reason": reason or "Review every frame before approving a new guided-crop timeline",
                "opencv_version": cv2.__version__, "tracked_frames": len(boxes), "scanned_frames": scanned,
                "source_pixels": [sw, sh], "crop_source_pixels": [cw, ch], "analysis_pixels": [aw, ah],
                "crop_keyframes": keys}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--shot", required=True, type=int)
    parser.add_argument("--box", nargs=4, type=int, required=True, metavar=("X", "Y", "W", "H"))
    for name in ("ffmpeg", "ffprobe"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(propose(args.manifest, args.shot, args.box, args.ffmpeg, args.ffprobe), indent=2))


if __name__ == "__main__":
    main()
