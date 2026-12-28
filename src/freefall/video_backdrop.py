"""Decode bounded, reviewed local footage one frame at a time for motion scenes.

One selected decoded source frame becomes one composited output frame. This
explicitly allows time-lapse or slow-down, not invented/interpolated frames.
Source sound is never decoded into the motion clip.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from PIL import Image

from .media_profiles import PROFILES
from .windows_workflow import desktop_app_env
from . import youtube_workflow as yt

MAX_VIDEO = 128 * 1024 * 1024
MAX_START = 3600
FRAMINGS = {"fit", "center-crop"}


def framing_filter(src_width, src_height, width, height, framing):
    """Crop before scaling, keeping the centered square-pixel composition."""
    if framing not in FRAMINGS:
        raise ValueError("Unsupported backdrop framing")
    if any(type(x) is not int or x < 2 or x > 8192 for x in (src_width, src_height, width, height)):
        raise ValueError("Unsupported backdrop dimensions")
    if src_width * src_height > 16_000_000:
        raise ValueError("Backdrop frame exceeds pixel budget")
    if framing == "fit":
        return (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2:flags=lanczos,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
        )
    # Round crop to the nearest lower even dimension for 4:2:0 sources.
    if src_width * height > src_height * width:
        cw, ch = (src_height * width // height) // 2 * 2, src_height // 2 * 2
    else:
        cw, ch = src_width // 2 * 2, (src_width * height // width) // 2 * 2
    if min(cw, ch) < 2:
        raise ValueError("Backdrop crop is too small")
    return f"crop={cw}:{ch}:(iw-ow)/2:(ih-oh)/2,scale={width}:{height}:flags=lanczos"


def decode_frames(
    ffmpeg: Path,
    ffprobe: Path,
    source: Path,
    *,
    start: int,
    count: int,
    size: tuple[int, int],
    framing: str,
    timeout: float = 720,
):
    """Yield exactly count RGB frames or fail and stop the owned decoder."""
    if (
        type(start) is not int
        or not 0 <= start <= MAX_START
        or type(count) is not int
        or not 1 <= count <= 720
        or not 0 < timeout <= 720
    ):
        raise ValueError("Invalid backdrop frame budget")
    if not 0 < source.stat().st_size <= MAX_VIDEO:
        raise ValueError("Backdrop exceeds byte budget")
    info = yt.probe(ffprobe, source)
    video = info["video"]
    if info["duration"] > 60.05 or video.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
        raise ValueError("Select square-pixel backdrop footage no longer than 60 seconds")
    if size not in {profile[:2] for profile in PROFILES.values()}:
        raise ValueError("Unsupported backdrop output profile")
    width, height = size
    filt = framing_filter(video["width"], video["height"], width, height, framing)
    frame_bytes = width * height * 3
    # The raw pipe carries no timestamps: passthrough explicitly avoids
    # FFmpeg's default cadence conversion/duplication. Coded orientation is
    # preserved (pre-normalize rotating phone footage before selecting it).
    with tempfile.TemporaryFile() as log:
        try:
            decoder = subprocess.Popen(
                [
                    str(ffmpeg),
                    "-nostdin",
                    "-v",
                    "error",
                    "-xerror",
                    "-protocol_whitelist",
                    "file,pipe",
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
                    f"trim=start_frame={start}:end_frame={start + count},{filt},setsar=1",
                    "-frames:v",
                    str(count),
                    "-fps_mode",
                    "passthrough",
                    "-pix_fmt",
                    "rgb24",
                    "-f",
                    "rawvideo",
                    "-threads",
                    "2",
                    "pipe:1",
                ],
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=log,
                env=desktop_app_env(dict(os.environ)),
            )
        except OSError as exc:
            raise ValueError("Could not start trusted backdrop decoder") from exc

        timed_out = threading.Event()

        def stop():
            with contextlib.suppress(OSError):
                decoder.kill()

        def expire():
            if decoder.poll() is None:
                timed_out.set()
                stop()

        timer = threading.Timer(timeout, expire)
        timer.daemon = True
        timer.start()
        try:
            for _ in range(count):
                buf = bytearray(frame_bytes)
                view = memoryview(buf)
                while view:
                    n = decoder.stdout.readinto(view)
                    if timed_out.is_set():
                        raise ValueError("Backdrop decoding timed out")
                    if not n:
                        raise ValueError("Backdrop ended before the requested source range")
                    view = view[n:]
                yield Image.frombytes("RGB", size, bytes(buf))
            if decoder.wait(timeout=10) != 0 or timed_out.is_set():
                raise ValueError("Backdrop decoder failed or timed out")
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError("Backdrop decoder stopped or timed out") from exc
        finally:
            timer.cancel()
            if decoder.poll() is None:
                stop()
            decoder.stdout.close()
            with contextlib.suppress(subprocess.TimeoutExpired):
                decoder.wait(timeout=10)
