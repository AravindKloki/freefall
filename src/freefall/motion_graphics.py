"""Bounded, offline keyframed 2D motion layers for original graphics clips.

No code execution, external URLs, model calls, uploads, or opaque filter strings.
The clip can be used as an input to the separately reviewed editorial timeline.
"""

from __future__ import annotations

import hashlib
from contextlib import closing
import io
import json
import math
import re
import shutil
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from . import data_chart as dc
from . import editorial_timeline as ed
from . import youtube_workflow as yt
from . import video_backdrop as vb
from .media_profiles import PROFILES, get_profile
from .raw_video import encode_frames

FPS = 30
FORMATS = {name: profile[:2] for name, profile in PROFILES.items()}
MAX_FRAMES = 360
MAX_LAYERS = 12
MAX_ASSET = 12 * 1024 * 1024
MAX_ASSET_TOTAL = 48 * 1024 * 1024
MAX_FRAME_BYTES = 420 * 1024 * 1024
EASES = {"linear", "smooth", "ease-in", "ease-out", "hold"}
COLORS = re.compile(r"#[0-9a-fA-F]{6}")


def _fields(obj, expected, label):
    if not isinstance(obj, dict) or set(obj) != set(expected.split()):
        raise ValueError(f"Unexpected {label} fields")


def _num(value, lo, hi, label):
    if type(value) not in (float, int) or not lo <= value <= hi or not math.isfinite(value):
        raise ValueError(f"Invalid {label}")
    return float(value)


def _int(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f"Invalid {label}")
    return value


def _color(value):
    if not isinstance(value, str) or not COLORS.fullmatch(value):
        raise ValueError("Color must be #RRGGBB")
    return tuple(bytes.fromhex(value[1:]))


def _text(value, label, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError(f"Invalid {label}")
    return value


def _load_asset(raw, root, suffixes):
    a = ed._asset(raw, root, suffixes)
    if not 0 < a["path"].stat().st_size <= MAX_ASSET:
        raise ValueError("Motion asset exceeds byte budget")
    return a


def _keyframes(raw, frames, extent=1280):
    if not isinstance(raw, list) or not 2 <= len(raw) <= 24:
        raise ValueError("Each layer needs 2–24 keyframes")
    keys = []
    for key in raw:
        if not isinstance(key, dict):
            raise ValueError("Invalid keyframe")
        extras = set(key) & {"stretch_x", "stretch_y"}
        _fields(key, "frame x y scale rotation opacity ease " + " ".join(sorted(extras)), "keyframe")
        frame = _int(key["frame"], 0, frames - 1, "keyframe index")
        if keys and frame <= keys[-1]["frame"]:
            raise ValueError("Keyframes must increase strictly")
        if not isinstance(key["ease"], str) or key["ease"] not in EASES:
            raise ValueError("Unsupported easing")
        keys.append(
            dict(
                frame=frame,
                x=_num(key["x"], -extent, extent * 2, "x"),
                y=_num(key["y"], -extent, extent * 2, "y"),
                scale=_num(key["scale"], 0.05, 2, "scale"),
                stretch_x=_num(key.get("stretch_x", 1), 0.25, 2, "horizontal stretch"),
                stretch_y=_num(key.get("stretch_y", 1), 0.25, 2, "vertical stretch"),
                rotation=_num(key["rotation"], -360, 360, "rotation"),
                opacity=_num(key["opacity"], 0, 1, "opacity"),
                ease=key["ease"],
            )
        )
    if keys[0]["frame"] != 0 or keys[-1]["frame"] != frames - 1:
        raise ValueError("Keyframes must span the complete clip")
    return keys


def read_scene(manifest: Path) -> dict:
    manifest = manifest.resolve(strict=True)
    with manifest.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Motion manifest exceeds 64 KiB")
    plan = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    version = plan.get("version") if isinstance(plan, dict) else None
    _fields(plan, "version format frames background layers" + (" backdrop" if version == 2 else ""), "scene")
    if (
        type(plan["version"]) is not int
        or plan["version"] not in (1, 2)
        or not isinstance(plan["format"], str)
        or plan["format"] not in FORMATS
    ):
        raise ValueError("Unsupported motion scene format")
    width, height, fps = get_profile(plan["format"])
    extent = max(width, height)
    frames = _int(plan["frames"], fps, fps * 12, "frame count")
    if not isinstance(plan["layers"], list) or not 1 <= len(plan["layers"]) <= MAX_LAYERS:
        raise ValueError("Provide 1–12 ordered motion layers")
    layers = []
    budget = 0
    for layer in plan["layers"]:
        if not isinstance(layer, dict):
            raise ValueError("Invalid motion layer")
        kind = layer.get("kind")
        if not isinstance(kind, str):
            raise ValueError("Unsupported motion layer")
        extra = {
            "rect": "width height color radius",
            "ellipse": "width height color",
            "gradient": "width height color end_color direction",
            "gear": "pitch_radius teeth color hub_color bore_ratio",
            "text": "text size color font",
            "counter": "start end prefix suffix size color font",
            "image": "asset width height",
            "bar-chart": "width height title unit source rows reveal_start reveal_end",
        }.get(kind)
        if extra is None:
            raise ValueError("Unsupported motion layer")
        _fields(layer, "kind keyframes " + extra + (" reveal" if "reveal" in layer else ""), "layer")
        item = {**layer, "keyframes": _keyframes(layer["keyframes"], frames, extent)}
        if kind in {"rect", "ellipse", "image", "gradient"}:
            item["width"] = _int(layer["width"], 1, extent, "layer width")
            item["height"] = _int(layer["height"], 1, extent, "layer height")
        if kind not in {"image", "bar-chart"}:
            item["color"] = _color(layer["color"])
        if kind == "gear":
            item["pitch_radius"] = _int(layer["pitch_radius"], 24, min(480, extent // 2 - 50), "gear pitch radius")
            item["teeth"] = _int(layer["teeth"], 8, 72, "gear teeth")
            item["hub_color"] = _color(layer["hub_color"])
            item["bore_ratio"] = _num(layer["bore_ratio"], 0.12, 0.5, "gear bore ratio")
        if kind == "gradient":
            item["end_color"] = _color(layer["end_color"])
            if layer["direction"] not in ("horizontal", "vertical", "radial"):
                raise ValueError("Unsupported gradient direction")
        if "reveal" in layer:
            reveal = layer["reveal"]
            _fields(reveal, "direction start_frame end_frame ease", "reveal mask")
            if reveal["direction"] not in ("left", "right", "top", "bottom", "center"):
                raise ValueError("Unsupported reveal direction")
            first = _int(reveal["start_frame"], 0, frames - 2, "reveal start")
            last = _int(reveal["end_frame"], first + 1, frames - 1, "reveal end")
            if reveal["ease"] not in ("linear", "smooth", "ease-in", "ease-out"):
                raise ValueError("Unsupported reveal easing")
            item["reveal"] = dict(direction=reveal["direction"], start_frame=first, end_frame=last, ease=reveal["ease"])
        if kind == "bar-chart":
            item = dc.validate(item, frames, extent)
        elif kind == "rect":
            item["radius"] = _int(layer["radius"], 0, min(item["width"], item["height"]) // 2, "corner radius")
        elif kind == "image":
            item["asset"] = _load_asset(layer["asset"], manifest.parent, {".png", ".jpg", ".jpeg"})
            budget += item["asset"]["path"].stat().st_size
        elif kind in {"counter", "text"}:
            item["size"] = _int(layer["size"], 14, 270 if fps == 60 else 180, "font size")
            item["text_limit"] = (1920, 1080) if fps == 60 else (1280, 720)
            if layer["font"] is not None:
                item["font"] = _load_asset(layer["font"], manifest.parent, {".ttf", ".otf"})
                budget += item["font"]["path"].stat().st_size
            if kind == "text":
                item["text"] = _text(layer["text"], "layer text")
            else:
                item["start"] = _int(layer["start"], -9_999_999, 9_999_999, "counter start")
                item["end"] = _int(layer["end"], -9_999_999, 9_999_999, "counter end")
                for field in ("prefix", "suffix"):
                    value = layer[field]
                    if not isinstance(value, str) or len(value) > 24 or any(ord(c) < 32 for c in value):
                        raise ValueError("Invalid counter affix")
        if budget > MAX_ASSET_TOTAL:
            raise ValueError("Motion asset budget exceeded")
        layers.append(item)
    backdrop = None
    if version == 2:
        spec = plan["backdrop"]
        _fields(spec, "asset start_frame framing playback", "backdrop")
        if (
            not isinstance(spec["framing"], str)
            or spec["framing"] not in vb.FRAMINGS
            or spec["playback"] != "frame-for-frame"
        ):
            raise ValueError("Choose fixed backdrop framing and explicit frame-for-frame playback")
        asset = ed._asset(spec["asset"], manifest.parent, yt.VIDEO_SUFFIXES)
        if not 0 < asset["path"].stat().st_size <= vb.MAX_VIDEO:
            raise ValueError("Backdrop exceeds byte budget")
        backdrop = {
            **spec,
            "asset": asset,
            "start_frame": _int(spec["start_frame"], 0, vb.MAX_START, "backdrop source in-point"),
        }
    return dict(
        backdrop=backdrop,
        format=plan["format"],
        frames=frames,
        fps=fps,
        background=_color(plan["background"]),
        layers=layers,
        manifest_sha256=hashlib.sha256(raw).hexdigest(),
    )


def _checked_bytes(asset):
    with asset["path"].open("rb") as handle:
        data = handle.read(MAX_ASSET + 1)
    if len(data) > MAX_ASSET or hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ValueError("Motion asset changed; re-review source")
    return data


def _eased(t, ease):
    if ease == "smooth":
        return t * t * (3 - 2 * t)
    if ease == "ease-in":
        return t * t
    if ease == "ease-out":
        return 1 - (1 - t) ** 2
    if ease == "hold":
        return float(t == 1)
    return t


def state_at(keys, frame):
    for a, b in zip(keys, keys[1:]):
        if frame <= b["frame"]:
            t = _eased((frame - a["frame"]) / (b["frame"] - a["frame"]), b["ease"])
            return {k: a.get(k, 1) + (b.get(k, 1) - a.get(k, 1)) * t
                    for k in ("x", "y", "scale", "rotation", "opacity", "stretch_x", "stretch_y")}
    raise ValueError("Frame outside scene")


def _text_surface(text, font, color, limit=(1280, 720)):
    # Check bounds before creating the surface (malformed or huge font metrics).
    box = font.getbbox(text)
    w, h = box[2] - box[0], box[3] - box[1]
    if not 0 < w <= limit[0] or not 0 < h <= limit[1]:
        raise ValueError("Text exceeds motion-layer bounds; shorten or resize it")
    surface = Image.new("RGBA", (w + 8, h + 8))
    ImageDraw.Draw(surface).text((4 - box[0], 4 - box[1]), text, font=font, fill=(*color, 255))
    return surface


def _prepare(layer):
    kind = layer["kind"]
    if kind == "bar-chart":
        return dc.prepare(layer)
    if kind in {"text", "counter"}:
        font = (
            ImageFont.truetype(io.BytesIO(_checked_bytes(layer["font"])), layer["size"])
            if layer["font"]
            else ImageFont.load_default(size=layer["size"])
        )
        if kind == "counter":
            # Verify both endpoint strings before rendering the first frame.
            for n in (layer["start"], layer["end"]):
                _text_surface(f"{layer['prefix']}{n:,}{layer['suffix']}", font, layer["color"], layer["text_limit"])
            return font
        return _text_surface(layer["text"], font, layer["color"], layer["text_limit"])
    if kind == "gradient":
        ramp = Image.radial_gradient("L") if layer["direction"] == "radial" else Image.linear_gradient("L")
        if layer["direction"] == "horizontal":
            ramp = ramp.transpose(Image.Transpose.ROTATE_90)
        return ImageOps.colorize(ramp, layer["color"], layer["end_color"]).resize(
            (layer["width"], layer["height"]), Image.Resampling.BILINEAR).convert("RGBA")
    if kind == "gear":
        # Diagrammatic spur gear, not a manufactured involute tooth profile.
        pitch, teeth = layer["pitch_radius"], layer["teeth"]
        module = 2 * pitch / teeth
        outside, root = pitch + module, pitch - 1.25 * module
        extent = math.ceil(outside) + 3
        size = extent * 4 + 1
        if size * size > 16_000_000:
            raise ValueError("Gear surface exceeds pixel budget")
        surface = Image.new("RGBA", (size, size))
        draw = ImageDraw.Draw(surface)
        center = (size - 1) / 2
        points = []
        for tooth in range(teeth):
            for fraction, radius in ((-.5, root), (-.24, root), (-.15, outside),
                                     (.15, outside), (.24, root), (.5, root)):
                angle = 2 * math.pi * (tooth + fraction) / teeth
                points.append((center + radius * 2 * math.cos(angle), center + radius * 2 * math.sin(angle)))
        draw.polygon(points, fill=(*layer["color"], 255))
        def disk(radius, color):
            r = 2 * radius
            draw.ellipse((center - r, center - r, center + r, center + r), fill=color)
        disk(pitch * .72, (*layer["hub_color"], 255))
        disk(pitch * .60, (*layer["color"], 255))
        disk(pitch * .50, (*layer["hub_color"], 255))
        disk(pitch * layer["bore_ratio"], (0, 0, 0, 0))
        # An asymmetric witness mark visibly indicates angular speed.
        r = pitch * .62 * 2
        mark = max(3, pitch * .055 * 2)
        draw.ellipse((center + r - mark, center - mark, center + r + mark, center + mark),
                     fill=(255, 255, 255, 255))
        return surface.resize((extent * 2 + 1, extent * 2 + 1), Image.Resampling.LANCZOS)
    if kind == "image":
        with Image.open(io.BytesIO(_checked_bytes(layer["asset"]))) as im:
            if im.format not in {"PNG", "JPEG"} or im.width * im.height > 16_000_000 or getattr(im, "n_frames", 1) != 1:
                raise ValueError("Select one bounded PNG or JPEG image")
            source = im.convert("RGBA")
        source.thumbnail((layer["width"], layer["height"]), Image.Resampling.LANCZOS)
        return source
    surface = Image.new("RGBA", (layer["width"], layer["height"]))
    draw = ImageDraw.Draw(surface)
    box = (0, 0, surface.width - 1, surface.height - 1)
    if kind == "rect":
        draw.rounded_rectangle(box, radius=layer["radius"], fill=(*layer["color"], 255))
    else:
        draw.ellipse(box, fill=(*layer["color"], 255))
    return surface



def _reveal_progress(layer, frame):
    spec = layer.get("reveal")
    if spec is None:
        return 1.0
    t = min(1.0, max(0.0, (frame - spec["start_frame"]) / (spec["end_frame"] - spec["start_frame"])))
    return _eased(t, spec["ease"])


def _mask_surface(surface, direction, progress):
    # Multiply existing transparency rather than replacing it; never reveal
    # transparent lettering or rounded-image corners as opaque pixels.
    if progress >= 1.0:
        return surface
    w, h = surface.size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    if direction == "left":
        right = round(w * progress) - 1
        if right >= 0:
            draw.rectangle((0, 0, right, h - 1), fill=255)
    elif direction == "right":
        left = w - round(w * progress)
        if left < w:
            draw.rectangle((left, 0, w - 1, h - 1), fill=255)
    elif direction == "top":
        bottom = round(h * progress) - 1
        if bottom >= 0:
            draw.rectangle((0, 0, w - 1, bottom), fill=255)
    elif direction == "bottom":
        top = h - round(h * progress)
        if top < h:
            draw.rectangle((0, top, w - 1, h - 1), fill=255)
    else:
        width = round(w * progress)
        start = (w - width) // 2
        if width:
            draw.rectangle((start, 0, start + width - 1, h - 1), fill=255)
    surface = surface.copy()
    surface.putalpha(ImageChops.multiply(surface.getchannel("A"), mask))
    return surface


def compose(plan, prepared, frame, cache=None, *, backdrop=None):
    """Draw layers over a solid canvas or an already decoded trusted RGB frame.

    Backdrops are only accepted from an in-process caller, not manifest JSON.
    The caller is responsible for source rights, identity, decoding and timebase.
    The canvas is independent of the supplied image; the latter is never mutated.
    """
    size = FORMATS[plan["format"]]
    if backdrop is None:
        canvas = Image.new("RGBA", size, (*plan["background"], 255))
    else:
        if not isinstance(backdrop, Image.Image) or backdrop.mode != "RGB" or backdrop.size != size:
            raise ValueError("Motion backdrop must be a decoded RGB image at the exact canvas size")
        canvas = backdrop.convert("RGBA")
    for index, (layer, surface) in enumerate(zip(plan["layers"], prepared)):
        state = state_at(layer["keyframes"], frame)
        reveal = _reveal_progress(layer, frame)
        if state["opacity"] <= 0 or reveal <= 0:
            continue
        value = None
        if layer["kind"] == "counter":
            t = _eased(frame / (plan["frames"] - 1), "smooth")
            value = round(layer["start"] + (layer["end"] - layer["start"]) * t)
        elif layer["kind"] == "bar-chart":
            value = min(layer["reveal_end"], max(layer["reveal_start"], frame))
        key = (value, state["scale"], state["stretch_x"], state["stretch_y"], state["rotation"], state["opacity"], reveal)
        saved = cache.get(index) if cache is not None else None
        if saved is not None and saved[0] == key:
            surface = saved[1]
        else:
            if layer["kind"] == "bar-chart":
                surface = dc.surface_at(layer, surface, value)
            elif value is not None:
                surface = _text_surface(
                    f"{layer['prefix']}{value:,}{layer['suffix']}", surface, layer["color"], layer["text_limit"]
                )
            w = max(1, round(surface.width * state["scale"] * state["stretch_x"]))
            h = max(1, round(surface.height * state["scale"] * state["stretch_y"]))
            # Bound the worst-case rotated RGBA surface before allocation.
            if w * h > 16_000_000 or (state["rotation"] % 360 and (w + h) ** 2 > 32_000_000):
                raise ValueError("Transformed layer exceeds pixel budget")
            if (w, h) != surface.size:
                surface = surface.resize((w, h), Image.Resampling.LANCZOS)
            if reveal < 1:
                surface = _mask_surface(surface, layer["reveal"]["direction"], reveal)
            if state["rotation"] % 360:
                surface = surface.rotate(-state["rotation"], resample=Image.Resampling.BICUBIC, expand=True)
            if state["opacity"] < 1:
                surface = surface.copy()
                surface.putalpha(surface.getchannel("A").point([round(n * state["opacity"]) for n in range(256)]))
            # One recent surface per layer; don't accumulate cached animation frames.
            if cache is not None:
                if surface.width * surface.height <= 2_000_000:
                    cache[index] = (key, surface)
                else:
                    cache.pop(index, None)
        x = round(state["x"] - surface.width / 2)
        y = round(state["y"] - surface.height / 2)
        canvas.alpha_composite(surface, dest=(x, y))
    return canvas.convert("RGB")


def render(manifest: Path, output: Path, ffmpeg: Path, ffprobe: Path) -> dict:
    started = time.monotonic()
    plan = read_scene(manifest)
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh output directory")
    output = output.parent.resolve(strict=True) / output.name
    output.mkdir()
    try:
        prepared = [_prepare(layer) for layer in plan["layers"]]
        with TemporaryDirectory(prefix=".motion-", dir=output) as tmp:
            work = Path(tmp)
            # Compose at the requested resolution and cadence, streaming
            # one full RGB frame at a time. No intermediate PNG sequence.
            width, height, fps = get_profile(plan["format"])
            tw, th = width // 4, height // 4
            contact = Image.new("RGB", (tw * 3, (th + 24) * 2), (18, 24, 30))
            draw = ImageDraw.Draw(contact)
            selected = [round((plan["frames"] - 1) * i / 5) for i in range(6)]
            cache = {}
            backdrop = plan["backdrop"]
            if backdrop:
                asset = backdrop["asset"]
                source = work / ("backdrop" + asset["path"].suffix.lower())
                ed._copy(asset, source, vb.MAX_VIDEO)
                decoded = vb.decode_frames(
                    ffmpeg,
                    ffprobe,
                    source,
                    start=backdrop["start_frame"],
                    count=plan["frames"],
                    size=(width, height),
                    framing=backdrop["framing"],
                )
            else:
                decoded = (None for _ in range(plan["frames"]))

            def frames():
                for f, bg in enumerate(decoded):
                    frame = compose(plan, prepared, f, cache, backdrop=bg)
                    if f in selected:
                        image = frame.copy()
                        image.thumbnail((tw, th), Image.Resampling.LANCZOS)
                        for i, chosen in enumerate(selected):
                            if chosen == f:
                                x, y = (i % 3) * tw, (i // 3) * (th + 24)
                                contact.paste(image, (x, y))
                                draw.text((x + 6, y + th + 4), f"Frame {f} | {f / fps:.2f}s", fill="white")
                    yield frame

            target = work / "motion.mp4"
            budget = 0
            duration = plan["frames"] / fps
            with closing(decoded):
                if fps == 60:
                    # Full-HD motion can generate gigabytes of intermediate
                    # PNGs. The bounded direct pipe avoids those disk writes.
                    timing = encode_frames(
                        ffmpeg, target, width, height, fps, plan["frames"], (f.tobytes() for f in frames()), timeout=720
                    )
                    frame_seconds = timing["feed_seconds"]
                    streamed = timing["streamed_bytes"]
                    encoder = "streamed-rgb"
                else:
                    # The baseline on the CI/cloud CPU is faster via staged
                    # 720p PNGs than an uncompressed pipe. Keep the proven
                    # legacy path, now with reuse of unchanged layer surfaces.
                    # Keep fast PNG compression: uncompressed staging used
                    # considerably more disk and was slower on the measured fixture.
                    for f, image in enumerate(frames()):
                        if time.monotonic() - started > 240:
                            raise ValueError("Motion frame rendering timed out")
                        path = work / f"frame-{f:05d}.png"
                        image.save(path, compress_level=1)
                        budget += path.stat().st_size
                        if budget > MAX_FRAME_BYTES:
                            raise ValueError("Motion frame disk budget exceeded")
                    frame_seconds = time.monotonic() - started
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
                            str(fps),
                            "-i",
                            str(work / "frame-%05d.png"),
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
                            str(plan["frames"]),
                            "-movflags",
                            "+faststart",
                            str(target),
                        ],
                        timeout=120,
                    )
                    streamed = 0
                    encoder = "staged-png"
            contact_path = work / "contact.png"
            contact.save(contact_path)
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
            encoded = json.loads(frames)["streams"][0]
            if (
                int(encoded["nb_read_frames"]) != plan["frames"]
                or encoded["avg_frame_rate"] != f"{fps}/1"
                or info["audio"]
                or (info["video"]["width"], info["video"]["height"]) != FORMATS[plan["format"]]
                or abs(info["duration"] - duration) > 0.05
            ):
                raise ValueError("Motion clip verification failed")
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
            report = dict(
                version=1,
                format=plan["format"],
                frames=plan["frames"],
                duration=duration,
                fps=fps,
                width=width,
                height=height,
                layers=len(plan["layers"]),
                sha256=yt.sha256(target),
                manifest_sha256=plan["manifest_sha256"],
                render_seconds=round(time.monotonic() - started, 3),
                frame_render_seconds=round(frame_seconds, 3),
                encode_review_seconds=round(time.monotonic() - started - frame_seconds, 3),
                temporary_frame_bytes=budget,
                streamed_frame_bytes=streamed,
                encoder=encoder,
                contact_sheet_sha256=yt.sha256(contact_path),
                uploaded=False,
                backdrop=({**backdrop, "asset": ed._public_asset(backdrop["asset"])} if backdrop else None),
            )
            contact_path.rename(output / "contact.png")
            target.rename(output / "motion.mp4")
            (output / "review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            return report
    except BaseException:
        shutil.rmtree(output)
        raise
