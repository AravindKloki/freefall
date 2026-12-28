"""Real decoded-frame motion compositing and approval-bound source integrity."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import motion_graphics as mg
from freefall import video_backdrop as vb
from freefall import youtube_workflow as yt
from freefall import companion_approval as approval
from test_companion_media import create_motion, local_args, review, invoke


def tools():
    f, p = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not f or not p:
        pytest.skip("FFmpeg required")
    return Path(f), Path(p)


def video(folder, ffmpeg, n=65):
    asset = folder / "original.mp4"
    subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=960x540:rate=30",
            "-frames:v",
            str(n),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            "2",
            str(asset),
        ],
        check=True,
        timeout=30,
    )
    return asset


def add_backdrop(folder, ffmpeg):
    asset = video(folder, ffmpeg)
    p = folder / "plan.json"
    plan = json.loads(p.read_text())
    plan.update(
        version=2,
        backdrop=dict(
            asset=dict(file=asset.name, sha256=yt.sha256(asset), rights="owned", rights_note="Generated test pattern"),
            start_frame=3,
            framing="center-crop",
            playback="frame-for-frame",
        ),
    )
    p.write_text(json.dumps(plan))
    return asset, p, plan


def test_crop_first():
    assert vb.framing_filter(1920, 1080, 1080, 1920, "center-crop").startswith("crop=606:1080")
    assert vb.framing_filter(1080, 1920, 1080, 1920, "center-crop").startswith("crop=1080:1920")
    assert vb.framing_filter(1080, 1920, 1920, 1080, "center-crop").startswith("crop=1080:606")
    with pytest.raises(ValueError, match="pixel budget"):
        vb.framing_filter(8192, 8192, 1080, 1920, "fit")


def test_real_decoder_exact_range_and_no_duplicate(tmp_path):
    ffmpeg, ffprobe = tools()
    p = video(tmp_path, ffmpeg)
    original = yt.sha256(p)

    def hashes(s, n):
        return [
            hashlib.sha256(x.tobytes()).hexdigest()
            for x in vb.decode_frames(ffmpeg, ffprobe, p, start=s, count=n, size=(720, 1280), framing="center-crop")
        ]

    a = hashes(0, 8)
    assert len(set(a)) == 8 and hashes(3, 5) == a[3:]
    with pytest.raises(ValueError, match="ended"):
        hashes(64, 2)
    with pytest.raises(ValueError, match="output profile"):
        list(vb.decode_frames(ffmpeg, ffprobe, p, start=0, count=1, size=(8192, 8192), framing="fit"))
    fit = list(vb.decode_frames(ffmpeg, ffprobe, p, start=0, count=2, size=(720, 1280), framing="fit"))
    assert len(fit) == 2 and fit[0].getpixel((360, 10)) == (0, 0, 0)
    assert yt.sha256(p) == original


def test_backdrop_manifest_and_approval(tmp_path):
    ffmpeg, ffprobe = tools()
    root = tmp_path / "worker"
    job = create_motion(root, fmt="vertical-hd")
    source, manifest, _ = add_backdrop(job, ffmpeg)
    original = yt.sha256(source)
    mr = review(root, "motion", "motion")
    assert mr["asset_count"] == 2 and mr["backdrop"] is True
    code, capabilities = invoke("capabilities", {})
    assert code == 0 and capabilities["result"]["motion_scene_versions"] == [1, 2]
    assert not (job / "output").exists()
    store = tmp_path / "approvals"
    store.mkdir(mode=0o700)
    args = local_args(root, store, ffmpeg, ffprobe)
    code, _ = invoke("render_motion", {"job_id": "motion"}, *args)
    assert code == 2
    approval.issue(root, store, "motion", mr["manifest_sha256"], mr["source_sha256"])
    code, result = invoke("render_motion", {"job_id": "motion"}, *args, timeout=180)
    assert code == 0, result
    r = result["result"]
    assert (r["width"], r["height"], r["fps"], r["frames"]) == (1080, 1920, 60, 60)
    assert r["sha256"] == yt.sha256(job / r["file"]) and yt.sha256(source) == original
    report = json.loads((job / r["review_file"]).read_text())
    assert report["backdrop"]["playback"] == "frame-for-frame"
    assert report["backdrop"]["asset"]["sha256"] == original
    # Real output frames include both the changing source and the composite.
    raw = subprocess.check_output(
        [
            str(ffmpeg),
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(job / r["file"]),
            "-frames:v",
            "4",
            "-vf",
            "scale=108:192",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "-threads",
            "2",
            "-",
        ]
    )
    size = 108 * 192 * 3
    assert len(raw) == size * 4 and len({raw[i : i + size] for i in range(0, len(raw), size)}) == 4
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        mg.render(manifest, tmp_path / "invalid", ffmpeg, ffprobe)
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize(
    "field,value",
    [("start_frame", -1), ("framing", "arbitrary-filter"), ("playback", "duplicate"), ("asset", {"file": "../secret"})],
)
def test_bad_backdrop_manifest(tmp_path, field, value):
    ffmpeg, _ = tools()
    job = create_motion(tmp_path, fmt="vertical")
    _, manifest, plan = add_backdrop(job, ffmpeg)
    plan["backdrop"][field] = value
    manifest.write_text(json.dumps(plan))
    with pytest.raises(ValueError):
        mg.read_scene(manifest)
