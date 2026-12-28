"""Create explicit transform animation copies and export selected native camera intervals."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw

from . import blender_workflow as bw
from . import youtube_workflow as yt

PRESETS = {
    "draft": (320, 180),
    "preview": (640, 360),
    "landscape": (1280, 720),
    "vertical-preview": (360, 640),
    "vertical": (720, 1280),
    "landscape-hd": (1920, 1080),
    "vertical-hd": (1080, 1920),
}


def read_plan(path: Path) -> dict:
    with path.resolve(strict=True).open("rb") as file:
        raw = file.read(16385)
    if len(raw) > 16384:
        raise ValueError("Animation plan exceeds 16 KiB")
    plan = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    if not isinstance(plan, dict) or set(plan) != {"version", "object", "interpolation", "keys"}:
        raise ValueError("Unexpected animation plan fields")
    if type(plan["version"]) is not int or plan["version"] != 1 or plan["interpolation"] not in ("LINEAR", "BEZIER"):
        raise ValueError("Unsupported animation plan")
    name = plan["object"]
    if not isinstance(name, str) or not name.strip() or len(name) > 1024 or "\0" in name:
        raise ValueError("Choose an exact local object")
    keys = plan["keys"]
    if not isinstance(keys, list) or not 2 <= len(keys) <= 12:
        raise ValueError("Supply 2–12 ordered transform keyframes")
    last = 0
    for k in keys:
        if not isinstance(k, dict) or set(k) != {"frame", "location", "rotation_degrees", "scale"}:
            raise ValueError("Unexpected keyframe fields")
        f = k["frame"]
        if type(f) is not int or not last < f <= 100000:
            raise ValueError("Keyframe numbers must strictly increase")
        last = f
        for prop, low, high in (("location", -10000, 10000), ("rotation_degrees", -3600, 3600), ("scale", 0.001, 1000)):
            vals = k[prop]
            if (
                not isinstance(vals, list)
                or len(vals) != 3
                or any(type(v) not in (int, float) or not low <= v <= high or not math.isfinite(v) for v in vals)
            ):
                raise ValueError("Invalid transform keyframe values")
    return plan


def _same_key(got, want):
    return (
        got["frame"] == want["frame"]
        and all(len(got[p]) == len(want[p]) == 3 for p in ("location", "rotation_degrees", "scale"))
        and all(
            math.isclose(x, y, rel_tol=1e-5, abs_tol=1e-4)
            for p in ("location", "rotation_degrees", "scale")
            for x, y in zip(got[p], want[p])
        )
    )


def create_copy(exe: Path, source: Path, plan_path: Path, output: Path, reviewed_plan: dict | None = None) -> dict:
    plan = read_plan(plan_path)
    if reviewed_plan is not None and plan != reviewed_plan:
        raise ValueError("Animation plan changed after review")
    source, output = bw._existing_blend(source), bw.new_blend_path(output)
    before = bw._digest(source)
    data = json.dumps(plan, ensure_ascii=True, allow_nan=False)
    fd, name = tempfile.mkstemp(prefix=".freefall-animation-", suffix=".blend", dir=output.parent)
    os.close(fd)
    staged = Path(name)
    try:
        bw._run(exe, source, "animate-copy", data, str(staged), timeout=120)
        observed = bw._run(exe, staged, "inspect-keys", data, timeout=120)
        if bw._digest(source) != before:
            raise RuntimeError("Original project changed during animation; no output published")
        if len(observed["keys"]) != len(plan["keys"]) or not all(
            _same_key(got, want) for got, want in zip(observed["keys"], plan["keys"])
        ):
            raise RuntimeError("Reopened project did not preserve requested animation")
        if plan["interpolation"] == "LINEAR":
            a, b = plan["keys"][:2]
            expected = {
                "frame": (a["frame"] + b["frame"]) / 2,
                **{p: [(x + y) / 2 for x, y in zip(a[p], b[p])] for p in ("location", "rotation_degrees", "scale")},
            }
            if not _same_key(observed["midpoint"], expected):
                raise RuntimeError("Reopened animation did not preserve linear interpolation")
        os.link(staged, output)
        return {**observed, "verified": True, "output": str(output), "source_sha256": before}
    finally:
        staged.unlink(missing_ok=True)


def render_clip(
    exe: Path,
    source: Path,
    camera: str,
    first: int,
    last: int,
    preset: str,
    samples: int,
    ffmpeg: Path,
    ffprobe: Path,
    output: Path,
) -> dict:
    if not isinstance(camera, str) or not camera.strip() or len(camera) > 1024 or "\0" in camera:
        raise ValueError("Choose an exact camera name")
    if (
        type(first) is not int
        or type(last) is not int
        or not 1 <= first <= last <= 100000
        or last - first >= (180 if preset in ("landscape-hd", "vertical-hd") else 90)
    ):
        raise ValueError("Choose 1–90 consecutive source frames (1–180 for HD)")
    if preset not in PRESETS or type(samples) is not int or not 4 <= samples <= 64:
        raise ValueError("Invalid render preset or sample count")
    source = bw._existing_blend(source)
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh output directory")
    output = output.parent.resolve(strict=True) / output.name
    before = bw._digest(source)
    output.mkdir()
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix=".native-animation-", dir=output) as temp:
            folder = Path(temp)
            frames_dir = folder / "frames"
            frames_dir.mkdir()
            w, h = PRESETS[preset]
            native = bw._run(
                exe,
                source,
                "render-frames",
                camera,
                str(first),
                str(last),
                str(w),
                str(h),
                str(samples),
                str(frames_dir),
                timeout=900,
            )
            native_seconds = time.monotonic() - started
            count = last - first + 1
            expected = [frames_dir / f"frame-{i:04d}.png" for i in range(count)]
            if (
                sorted(frames_dir.iterdir()) != expected
                or native["first"] != first
                or native["last"] != last
                or native["camera"] != camera
            ):
                raise RuntimeError("Blender did not return the exact requested camera frames")
            rate = Fraction(native["fps"]).limit_denominator(1001)
            if not 12 <= float(rate) <= 60:
                raise ValueError("Invalid source frame rate")
            # Verify native images by decoded pixel content, not file metadata.
            pixels = set()
            uniform = []
            tw, th = w // 3, h // 3
            sheet = Image.new("RGB", (tw * 3, (th + 24) * 2), (20, 27, 32))
            draw = ImageDraw.Draw(sheet)
            selects = [round((count - 1) * i / 5) for i in range(6)]
            for i, p in enumerate(expected):
                with Image.open(p) as im:
                    if im.format != "PNG" or im.size != (w, h) or getattr(im, "n_frames", 1) != 1:
                        raise RuntimeError("Invalid native render frame")
                    im = im.convert("RGB")
                    pixels.add(hashlib.sha256(im.tobytes()).hexdigest())
                    if all(a == b for a, b in im.getextrema()):
                        uniform.append(first + i)
                    for j in (j for j, selected in enumerate(selects) if selected == i):
                        thumb = im.copy()
                        thumb.thumbnail((tw, th))
                        x, y = j % 3 * tw, j // 3 * (th + 24)
                        sheet.paste(thumb, (x, y))
                        draw.text((x + 4, y + th + 3), f"Frame {first + i}", fill="white")
            if len(uniform) == count:
                raise RuntimeError("All native frames are uniform; review camera and lighting")
            contact = folder / "contact.png"
            sheet.save(contact)
            target = folder / "animation.mp4"
            yt._run(
                ffmpeg,
                [
                    "-nostdin",
                    "-v",
                    "error",
                    "-n",
                    "-protocol_whitelist",
                    "file",
                    "-framerate",
                    str(rate),
                    "-i",
                    str(frames_dir / "frame-%04d.png"),
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-threads",
                    "2",
                    "-frames:v",
                    str(count),
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                timeout=120,
            )
            info = yt.probe(ffprobe, target)
            frames = yt._run(
                ffprobe,
                [
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov",
                    "-select_streams",
                    "v:0",
                    "-count_frames",
                    "-show_entries",
                    "stream=nb_read_frames,avg_frame_rate",
                    "-of",
                    "json",
                    str(target),
                ],
                timeout=60,
            )
            duration = count / float(rate)
            encoded = json.loads(frames)["streams"][0]
            if (
                int(encoded["nb_read_frames"]) != count
                or Fraction(encoded["avg_frame_rate"]) != rate
                or info["audio"]
                or (info["video"]["width"], info["video"]["height"]) != (w, h)
                or abs(info["duration"] - duration) > 0.05
            ):
                raise RuntimeError("Encoded native animation failed verification")
            yt._run(
                ffmpeg,
                [
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov",
                    "-i",
                    str(target),
                    "-f",
                    "null",
                    "-",
                ],
                timeout=60,
            )
            if bw._digest(source) != before:
                raise RuntimeError("Original project changed during rendering; discard output")
            report = {
                **native,
                "frames": count,
                "duration": duration,
                "fps_exact": str(rate),
                "unique_pixel_frames": len(pixels),
                "uniform_frames": uniform,
                "source_sha256": before,
                "sha256": yt.sha256(target),
                "contact_sheet_sha256": yt.sha256(contact),
                "native_render_seconds": round(native_seconds, 3),
                "total_seconds": round(time.monotonic() - started, 3),
                "uploaded": False,
                "verified": True,
            }
            target.rename(output / "animation.mp4")
            contact.rename(output / "contact.png")
            (output / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            return report
    except BaseException:
        shutil.rmtree(output)
        raise
