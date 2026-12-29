"""Actual local FFmpeg pixel checks on an original synthetic moving subject."""
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from freefall import creative_training as ct, editorial_timeline as ed


def keys():
    return [{"frame": 0, "x": 0, "y": 500}, {"frame": 29, "x": 1000, "y": 500}]


def plan(asset):
    a = {"asset": asset, "start_frame": 8, "frames": 30, "transition_frames": 0,
         "framing": "guided-crop", "crop_keyframes": keys(), "grade": "neutral", "purpose": "Follow subject"}
    b = {**a, "framing": "center-crop"}
    del b["crop_keyframes"]
    return {"version": 1, "format": "vertical", "shots": [a, b], "narration": None}


def test_real_guided_crop_tracks_reviewed_motion(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    raw = tmp_path / "source.rgb"
    with raw.open("wb") as stream:
        for n in range(60):
            # Exact largest even 9:16 crop is 198x352. Travel is 442 px.
            cx = 99 + round(442 * min(29, max(0, n - 8)) / 29)
            im = Image.new("RGB", (640, 360), (20, 20, 20))
            ImageDraw.Draw(im).rectangle((cx - 12, 150, cx + 12, 210), fill=(30, 235, 60))
            stream.write(im.tobytes())
    source = tmp_path / "moving.mp4"
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "rawvideo", "-pixel_format", "rgb24",
                    "-video_size", "640x360", "-framerate", "30", "-i", str(raw),
                    "-c:v", "libx264", "-crf", "15", "-threads", "2", "-pix_fmt", "yuv420p", str(source)],
                   check=True, timeout=30)
    sha = hashlib.sha256(source.read_bytes()).hexdigest()
    asset = {"file": source.name, "sha256": sha, "rights": "owned", "rights_note": "Original technical fixture"}
    manifest = tmp_path / "timeline.json"
    manifest.write_text(json.dumps(plan(asset)))
    result = ed.render(manifest, tmp_path / "out", Path(ffmpeg), Path(ffprobe))
    assert result["frames"] == 60
    assert result["shots"][0]["crop_keyframes"] == keys()
    assert result["shots"][0]["crop_source_pixels"] == [198, 352]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == sha
    # Decode actual encoded sampled frames, not filter strings.
    film = tmp_path / "out" / "film.mp4"
    frames = subprocess.check_output([ffmpeg, "-nostdin", "-v", "error", "-i", str(film),
                                     "-vf", "select='eq(n,0)+eq(n,14)+eq(n,29)+eq(n,30)+eq(n,59)',scale=90:160",
                                     "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-threads", "1", "-"],
                                    timeout=30)
    size = 90 * 160 * 3
    assert len(frames) == 5 * size
    def green_x(chunk):
        im = Image.frombytes("RGB", (90, 160), chunk)
        pixels = im.load()
        return [x for y in range(160) for x in range(90)
                if pixels[x, y][1] > 100 and pixels[x, y][1] > pixels[x, y][0] * 2
                and pixels[x, y][1] > pixels[x, y][2] * 2]
    for i in range(3):
        xs = green_x(frames[i * size:(i + 1) * size])
        assert len(xs) > 100 and abs(sum(xs) / len(xs) - 44.5) <= 3
    # Fixed center framing loses the moving subject at both extremities.
    assert not green_x(frames[3 * size:4 * size])
    assert not green_x(frames[4 * size:])


@pytest.mark.parametrize("bad", [
    [],
    [{"frame": 0, "x": 0, "y": 500}],
    [{"frame": 1, "x": 0, "y": 500}, {"frame": 29, "x": 1000, "y": 500}],
    [{"frame": 0, "x": 0, "y": 500}, {"frame": 28, "x": 1000, "y": 500}],
    [{"frame": 0, "x": True, "y": 500}, {"frame": 29, "x": 1000, "y": 500}],
    [{"frame": 0, "x": 0, "y": "0;movie=x"}, {"frame": 29, "x": 1000, "y": 500}],
    [{"frame": 0, "x": 0, "y": 500}, {"frame": 0, "x": 100, "y": 500}, {"frame": 29, "x": 1000, "y": 500}],
    [{"frame": 0, "x": -1, "y": 500}, {"frame": 29, "x": 1001, "y": 500}],
])
def test_bad_keyframes(bad):
    with pytest.raises(ValueError):
        ed.validate_crop_keyframes("guided-crop", bad, 30)
    with pytest.raises(ValueError):
        ed.validate_crop_keyframes("center-crop", bad, 30)


def test_cutter_uses_same_guided_contract():
    prompt = {"brief": "Follow an original moving subject", "format": "vertical",
              "target_frames": 60, "clips": [{"id": "src", "sha256": "a" * 64, "frames": 60,
                                             "description": "Original fixture", "transcript": []}],
              "speech_beats": [], "beat_frames": []}
    shots = plan({})["shots"]
    for s in shots:
        del s["asset"]
        s.update(source_id="src", transition_style="cut")
    assert "src" in ct.validate_cutter(prompt, {"shots": shots})
    shots[0]["crop_keyframes"][1]["frame"] = 28
    with pytest.raises(ValueError):
        ct.validate_cutter(prompt, {"shots": shots})


def test_native_hd_guided_crop_actual_frames(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    source = tmp_path / "hd.mp4"
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=green:s=2160x1920:r=60,drawbox=x=1080:y=0:w=1080:h=1920:color=red:t=fill",
                    "-frames:v", "30", "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                    "-pix_fmt", "yuv420p", str(source)], check=True, timeout=60)
    asset = {"file": source.name, "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
             "rights": "owned", "rights_note": "Original technical fixture"}
    data = plan(asset)
    data["format"] = "vertical-hd"
    for shot in data["shots"]:
        shot["start_frame"] = 0
    manifest = tmp_path / "timeline.json"
    manifest.write_text(json.dumps(data))
    result = ed.render(manifest, tmp_path / "out", Path(ffmpeg), Path(ffprobe))
    assert (result["width"], result["height"], result["fps"], result["frames"]) == (1080, 1920, 60, 60)
    assert result["shots"][0]["crop_source_pixels"] == [1080, 1920]
    samples = subprocess.check_output([ffmpeg, "-nostdin", "-v", "error", "-i",
                                      str(tmp_path / "out" / "film.mp4"),
                                      "-vf", "select='eq(n,0)+eq(n,29)',scale=2:2",
                                      "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                      "-threads", "1", "-"], timeout=30)
    assert len(samples) == 24
    assert samples[1] > samples[0] + 80  # Green far-left crop.
    assert samples[12] > samples[13] + 80  # Red far-right crop.
    assert hashlib.sha256(source.read_bytes()).hexdigest() == asset["sha256"]


def test_guided_hd_rejects_insufficient_crop_resolution():
    with pytest.raises(ValueError, match="required source resolution"):
        ed._guided_crop({"width": 1920, "height": 1080}, 1080, 1920, 60, keys())


def test_crop_change_requires_fresh_manifest_receipt(tmp_path):
    from freefall import companion_media

    source = tmp_path / "source.mp4"
    source.write_bytes(b"fixture bytes for hash-only approval review")
    asset = {"file": source.name, "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
             "rights": "owned", "rights_note": "Hash-only review fixture"}
    data = plan(asset)
    first, second = tmp_path / "one", tmp_path / "two"
    first.mkdir()
    second.mkdir()
    a, _ = companion_media.snapshot(tmp_path, first, json.dumps(data).encode(), data, "timeline")
    data["shots"][0]["crop_keyframes"][1]["x"] = 900
    b, _ = companion_media.snapshot(tmp_path, second, json.dumps(data).encode(), data, "timeline")
    assert a[0] != b[0] and a[1] == b[1]
    assert json.loads((first / "plan.json").read_text())["shots"][0]["crop_keyframes"][-1]["x"] == 1000


def test_guided_crop_refuses_rotated_source(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    original, rotated = tmp_path / "original.mp4", tmp_path / "rotated.mp4"
    subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=green:s=320x180:r=30",
                    "-frames:v", "45", "-c:v", "libx264", "-threads", "2", str(original)], check=True, timeout=30)
    attempt = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-display_rotation", "90", "-i",
                              str(original), "-c", "copy", str(rotated)], capture_output=True, timeout=30)
    if attempt.returncode:
        rotated.unlink(missing_ok=True)
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(original), "-c", "copy",
                        "-metadata:s:v:0", "rotate=90", str(rotated)], check=True, timeout=30)
    probe = subprocess.check_output([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream_side_data=side_data_type", "-of", "json", str(rotated)], timeout=30)
    assert b"Display Matrix" in probe
    asset = {"file": rotated.name, "sha256": hashlib.sha256(rotated.read_bytes()).hexdigest(),
             "rights": "owned", "rights_note": "Original technical fixture"}
    manifest = tmp_path / "timeline.json"
    manifest.write_text(json.dumps(plan(asset)))
    with pytest.raises(ValueError, match="display orientation"):
        ed.render(manifest, tmp_path / "out", Path(ffmpeg), Path(ffprobe))
    assert not (tmp_path / "out").exists()
