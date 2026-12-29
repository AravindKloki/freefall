"""Build deterministic local test clips from one specific CC0 car photograph."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

PHOTO_SHA = "38f8fc2878f59c13f3f16da8dc449a1239591ece8c056da56ea3a4a128d412d1"


def make(photo: Path, output: Path, ffmpeg: Path, *, scene_cuts=False):
    import cv2
    import numpy as np

    if output.exists():
        raise FileExistsError("Use a new output directory")
    if photo.is_symlink() or not photo.is_file():
        raise ValueError("Select the exact authorized local photograph")
    raw = photo.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PHOTO_SHA:
        raise ValueError("Photo hash mismatch")
    ffmpeg = ffmpeg.resolve(strict=True)
    if ffmpeg.name.lower() not in ("ffmpeg", "ffmpeg.exe") or not ffmpeg.is_file():
        raise ValueError("Select trusted FFmpeg")
    im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    h, w = im.shape[:2]
    im = cv2.resize(im, (960, round(h * 960 / w)))
    ok, encoded = cv2.imencode(".jpg", im)
    if not ok:
        raise ValueError("Cannot normalize fixture image")
    car = cv2.resize(cv2.imdecode(encoded, cv2.IMREAD_COLOR), (200, 91), interpolation=cv2.INTER_AREA)
    with TemporaryDirectory(prefix=".detect-fixture-", dir=output.parent) as tmp:
        root = Path(tmp) / "clips"
        root.mkdir()
        names = ("cut-both", "cut-missing", "rapid-cut") if scene_cuts else ("moving", "two", "empty")
        for name in names:
            raw_path = root / (name + ".rgb")
            with raw_path.open("wb") as f:
                for i in range(55 if scene_cuts else 35):
                    frame = np.full((540, 960, 3), 48, np.uint8)
                    frame[280:, :, :] = 72
                    frame[390:397, :, :] = 180
                    if scene_cuts:
                        cut = 5 if name == "rapid-cut" else 25
                        if i < cut:
                            x = 60 + 7 * i
                            frame[200:291, x : x + 200] = car
                        else:
                            frame[:, :, :] = (206, 196, 180)
                            frame[280:, :, :] = (180, 168, 130)
                            frame[400:407, :, :] = (62, 70, 85)
                            if name != "cut-missing":
                                x = 665 - 7 * (i - cut)
                                frame[220:311, x : x + 200] = car
                    if name in ("moving", "two"):
                        x = 60 + 9 * i if name == "moving" else 80
                        frame[200:291, x : x + 200] = car
                    if name == "two":
                        frame[200:291, 600:800] = car
                    f.write(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes())
            p = root / (name + ".mp4")
            subprocess.run(
                [
                    str(ffmpeg),
                    "-nostdin",
                    "-v",
                    "error",
                    "-n",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    "960x540",
                    "-r",
                    "30",
                    "-i",
                    str(raw_path),
                    "-c:v",
                    "libx264",
                    "-threads",
                    "2",
                    "-pix_fmt",
                    "yuv420p",
                    str(p),
                ],
                stdin=subprocess.DEVNULL,
                check=True,
                timeout=60,
            )
            raw_path.unlink()
            asset = {
                "file": p.name,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "rights": "licensed" if name != "empty" else "owned",
                "rights_note": "CC0 OwlCacone via Wikimedia Commons; synthetic translated still photo, original background"
                if name != "empty"
                else "Original empty fixture",
            }
            shot = {
                "asset": asset,
                "start_frame": 5,
                "frames": 25,
                "transition_frames": 0,
                "framing": "center-crop",
                "grade": "neutral",
                "purpose": "Technical detector test",
            }
            if scene_cuts:
                asset["rights_note"] = "CC0 OwlCacone via Wikimedia Commons; translated photo in synthetic scenes"
                shot.update(start_frame=2, frames=50, purpose="Technical cut scene")
                neighbor = {**shot, "frames": 15, "framing": "fit", "purpose": "Unchanged neighboring shot"}
            else:
                neighbor = shot
            (root / (name + ".json")).write_text(
                json.dumps({"version": 1, "format": "vertical", "shots": [shot, neighbor], "narration": None}),
                encoding="utf-8",
            )
        root.rename(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--photo", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--ffmpeg", type=Path, required=True)
    p.add_argument("--scene-cuts", action="store_true")
    a = p.parse_args()
    make(a.photo, a.output, a.ffmpeg, scene_cuts=a.scene_cuts)
