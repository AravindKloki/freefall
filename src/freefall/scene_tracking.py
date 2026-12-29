"""Detect hard cuts on an existing shot's exact frame grid and propose tracking per segment.

No automatic final edits or cross-cut identity association. Each segment is
freshly detected and tracked; ambiguous or missing subjects stay manual.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import editorial_timeline as ed
from . import subject_detection as detector
from . import youtube_workflow as yt

SCAN_SIZE = 64
MAX_SPANS = 4


def _cuts(raw: bytes, count: int):
    """Conservative hard-cut candidates, not semantic shot understanding."""
    import numpy as np

    step = SCAN_SIZE * SCAN_SIZE * 3
    if not 2 <= count <= 900 or len(raw) != count * step:
        raise ValueError("Decoded scan frames do not match shot")
    frames = np.frombuffer(raw, np.uint8).reshape(count, SCAN_SIZE, SCAN_SIZE, 3).astype(np.int16)
    changes = []
    prev = None
    for i, frame in enumerate(frames):
        # Coarse 4x4x4 color distribution helps reject ordinary local motion.
        q = frame // 64
        bins = q[:, :, 0] * 16 + q[:, :, 1] * 4 + q[:, :, 2]
        hist = np.bincount(bins.ravel(), minlength=64).astype(float) / (SCAN_SIZE**2)
        if prev is not None:
            mad = float(np.abs(frame - frames[i - 1]).mean() / 255)
            hist_distance = float(np.abs(hist - prev).sum() / 2)
            if mad >= 0.33 or (mad >= 0.17 and hist_distance >= 0.35):
                changes.append({"frame": i, "pixel_change": round(mad, 6), "histogram_change": round(hist_distance, 6)})
        prev = hist
    return changes


def _segments(cuts, count, start, fps):
    boundaries = [0, *[c["frame"] for c in cuts], count]
    if len(boundaries) - 1 > MAX_SPANS:
        return [], "Too many potential cuts for one proposal; split manually"
    spans = [
        {"relative_start_frame": a, "start_frame": start + a, "frames": b - a}
        for a, b in zip(boundaries, boundaries[1:])
    ]
    if any(s["frames"] < fps // 2 for s in spans):
        return spans, "Potential cuts create subminimum clips; review cut positions manually"
    return spans, None


def _scope(shot, plan, i, spans):
    if len(plan["shots"]) + len(spans) - 1 > ed.MAX_SHOTS:
        return "Split would exceed the bounded timeline shot count"
    incoming = shot["transition_frames"]
    outgoing = plan["shots"][i + 1]["transition_frames"] if i + 1 < len(plan["shots"]) else 0
    if incoming > spans[0]["frames"] // 3 or outgoing > spans[-1]["frames"] // 3:
        return "Split would invalidate a neighboring transition; review manually"
    return None


def propose(manifest: Path, shot_index: int, category: str, model: Path, ffmpeg: Path, ffprobe: Path):
    if not isinstance(category, str) or category not in detector.CATEGORIES:
        raise ValueError("Select an explicit supported object class")
    plan = ed.read_timeline(manifest)
    if type(shot_index) is not int or not 0 <= shot_index < len(plan["shots"]):
        raise ValueError("Select an existing shot by zero-based index")
    shot = plan["shots"][shot_index]
    asset = shot["asset"]
    fps, start, count = plan["fps"], shot["start_frame"], shot["frames"]
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    with TemporaryDirectory(prefix="freefall-scene-track-") as tmp:
        root = Path(tmp)
        source = root / ("source" + asset["path"].suffix.lower())
        ed._copy(asset, source, yt.MAX_BYTES)
        info = yt.probe(ffprobe, source)
        video = info["video"]
        if video.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
            raise ValueError("Convert anamorphic footage to square pixels first")
        ed._check_guided_orientation(ffprobe, source)
        sw, sh = video["width"], video["height"]
        if any(type(v) is not int or not 2 <= v <= 8192 for v in (sw, sh)) or sw * sh > 16_000_000:
            raise ValueError("Bounded source dimensions required")
        if (start + count) / fps > info["duration"] + 0.001:
            raise ValueError("Shot exceeds source duration")
        if fps == 60 and start + count > ed._verify_native_hd(ffprobe, source, info, plan["width"], plan["height"]):
            raise ValueError("Shot exceeds actual native source frames")
        raw = yt._run(
            ffmpeg,
            [
                "-nostdin",
                "-v",
                "error",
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
                f"setpts=PTS-STARTPTS,fps={fps},trim=start_frame={start}:end_frame={start + count},setpts=PTS-STARTPTS,scale={SCAN_SIZE}:{SCAN_SIZE}:flags=area",
                "-frames:v",
                str(count),
                "-fps_mode",
                "passthrough",
                "-pix_fmt",
                "bgr24",
                "-f",
                "rawvideo",
                "pipe:1",
            ],
            timeout=90,
        )
        cuts = _cuts(raw, count)
        spans, reason = _segments(cuts, count, start, fps)
        if reason is None:
            reason = _scope(shot, plan, shot_index, spans)
        report = {
            "status": "manual-review-required",
            "auto_applied": False,
            "category": category,
            "manifest_sha256": plan["manifest_sha256"],
            "asset_sha256": asset["sha256"],
            "shot_index": shot_index,
            "source_start_frame": start,
            "source_frames": count,
            "fps": fps,
            "cut_candidates": cuts,
            "segments": spans,
            "reason": reason,
            "replacement_shots": None,
        }
        if reason:
            return report

        # Reuse the existing detector/tracker with an isolated, exact-asset
        # derived manifest. Do not use the source path directly again.
        local_asset = {**ed._public_asset(asset), "file": source.name}
        scratch = []
        for span in spans:
            scratch.append(
                dict(
                    asset=local_asset,
                    start_frame=span["start_frame"],
                    frames=span["frames"],
                    transition_frames=0,
                    framing="center-crop",
                    grade=shot["grade"],
                    purpose=shot["purpose"],
                )
            )
        # Renderer plans need at least two shots and one second in total.
        # A single span may be duplicated in this scratch analysis plan only;
        # its actual proposed replacement remains a single shot.
        if len(scratch) == 1:
            scratch.append(scratch[0].copy())
        local_manifest = root / "analysis.json"
        local_manifest.write_text(
            json.dumps({"version": 1, "format": plan["format"], "shots": scratch, "narration": None}), encoding="utf-8"
        )
        derived_hash = yt.sha256(local_manifest)
        safe_model = root / "detector.onnx"
        detector._model_copy(model, safe_model)
        replacement = []
        everything = True
        for j, span in enumerate(spans):
            try:
                result = detector.detect(local_manifest, j, category, safe_model, ffmpeg, ffprobe, follow=True)
            except (ValueError, OSError, RuntimeError) as e:
                result = {
                    "status": "manual-review-required",
                    "reason": str(e),
                    "tracking": None,
                    "seed_box_source_pixels": None,
                    "candidates": [],
                }
            if "manifest_sha256" in result and (
                result["manifest_sha256"] != derived_hash
                or result.get("asset_sha256") != asset["sha256"]
                or result.get("shot_index") != j
                or result.get("source_frame") != span["start_frame"]
            ):
                raise ValueError("Derived shot receipt mismatch; review source")
            follow = result.get("tracking")
            if follow and (
                follow.get("manifest_sha256") != derived_hash
                or follow.get("asset_sha256") != asset["sha256"]
                or follow.get("shot_index") != j
                or follow.get("start_frame") != span["start_frame"]
                or follow.get("frames") != span["frames"]
            ):
                raise ValueError("Derived tracking receipt mismatch; review source")
            span["detection"] = {
                "status": result["status"],
                "reason": result["reason"],
                "seed_box_source_pixels": result.get("seed_box_source_pixels"),
                "candidates": result.get("candidates", []),
                "tracked_frames": follow.get("tracked_frames") if follow else None,
                "crop_keyframes": follow.get("crop_keyframes") if follow else None,
            }
            if result["status"] != "candidate" or not follow or follow["status"] != "candidate":
                everything = False
                continue
            keys = follow["crop_keyframes"]
            ed.validate_crop_keyframes("guided-crop", keys, span["frames"])
            replacement.append(
                {
                    **scratch[j],
                    "asset": ed._public_asset(asset),
                    "transition_frames": shot["transition_frames"] if j == 0 else 0,
                    "transition_style": shot["transition_style"] if j == 0 else "cut",
                    "framing": "guided-crop",
                    "crop_keyframes": keys,
                }
            )
        if everything:
            report["status"] = "candidate"
            report["reason"] = "Review cut candidates and each independently tracked segment before replacing the shot"
            report["replacement_shots"] = replacement
        else:
            report["reason"] = "One or more segments need manual subject review; no replacement timeline proposed"
        report["model_sha256"] = detector.MODEL_SHA256
        return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--shot", required=True, type=int)
    p.add_argument("--category", required=True, choices=sorted(detector.CATEGORIES))
    for name in ("model", "ffmpeg", "ffprobe"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(propose(a.manifest, a.shot, a.category, a.model, a.ffmpeg, a.ffprobe), indent=2))


if __name__ == "__main__":
    main()
