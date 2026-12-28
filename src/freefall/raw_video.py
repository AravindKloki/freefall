"""Bounded sequential RGB frame feed to a trusted local FFmpeg executable.

Avoids materializing hundreds of intermediate PNGs. A watchdog kills the
specific encoder on timeout even when a pipe write is blocked.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .windows_workflow import desktop_app_env


def encode_frames(
    ffmpeg: Path, target: Path, width: int, height: int, fps: int, count: int, frames, timeout: float = 480
) -> dict:
    if (width, height, fps) not in {(720, 1280, 30), (1280, 720, 30), (1080, 1920, 60), (1920, 1080, 60)}:
        raise ValueError("Unsupported raw-video profile")
    if type(count) is not int or not fps <= count <= fps * 12 or not 0 < timeout <= 720:
        raise ValueError("Invalid raw-video render budget")
    if target.exists() or target.is_symlink():
        raise ValueError("Choose a fresh encoder output")
    frame_size = width * height * 3
    written = 0
    start = time.monotonic()
    timed_out = threading.Event()
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(
                [
                    str(ffmpeg),
                    "-nostdin",
                    "-v",
                    "error",
                    "-n",
                    "-protocol_whitelist",
                    "pipe,file",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    f"{width}x{height}",
                    "-framerate",
                    str(fps),
                    "-i",
                    "pipe:0",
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
                    "-fs",
                    str(512 * 1024 * 1024),
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                shell=False,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=log,
                env=desktop_app_env(dict(os.environ)),
            )
        except OSError as exc:
            raise ValueError("Could not launch trusted FFmpeg encoder") from exc

        def expire():
            if process.poll() is None:
                timed_out.set()
                with contextlib.suppress(OSError):
                    process.kill()

        watchdog = threading.Timer(timeout, expire)
        watchdog.daemon = True
        watchdog.start()
        try:
            for frame in frames:
                if time.monotonic() - start > timeout or timed_out.is_set():
                    raise ValueError("Motion frame encoding timed out")
                if written >= count or len(frame) != frame_size:
                    raise ValueError("Unexpected native RGB frame")
                if process.stdin is None:
                    raise ValueError("Encoder input pipe unavailable")
                view = memoryview(frame)
                while view:
                    sent = process.stdin.write(view)
                    if not sent:
                        raise ValueError("Encoder input pipe closed")
                    view = view[sent:]
                written += 1
            if written != count:
                raise ValueError("Not all native frames were supplied")
            process.stdin.close()
            feed = time.monotonic() - start
            try:
                returncode = process.wait(timeout=max(0.1, timeout - feed))
            except subprocess.TimeoutExpired as exc:
                raise ValueError("Motion frame encoding timed out") from exc
            if timed_out.is_set() or returncode or not target.is_file():
                raise ValueError("Motion frame encoder failed or timed out")
            return dict(feed_seconds=feed, streamed_bytes=written * frame_size)
        except (BrokenPipeError, OSError) as exc:
            raise ValueError("Motion frame encoder stopped before completion") from exc
        finally:
            watchdog.cancel()
            if process.poll() is None:
                with contextlib.suppress(OSError):
                    process.kill()
            if process.stdin is not None:
                with contextlib.suppress(OSError):
                    process.stdin.close()
            with contextlib.suppress(subprocess.TimeoutExpired):
                process.wait(timeout=10)
