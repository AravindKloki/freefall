"""Chart layout, truth-preserving motion, native video and approval receipts."""

import json
import shutil
from pathlib import Path

import pytest

from freefall import companion_media as cm
from freefall import data_chart as dc
from freefall import motion_graphics as mg
from freefall import youtube_workflow as yt


def scene():
    keys = [dict(frame=f, x=540, y=960, opacity=1, scale=1, rotation=0, ease="linear") for f in (0, 119)]
    return dict(
        version=1,
        format="vertical-hd",
        frames=120,
        background="#0A1423",
        layers=[
            dict(
                kind="bar-chart",
                width=940,
                height=880,
                title="Three test runs",
                unit="Frames decoded",
                source="Synthetic benchmark data",
                rows=[dict(label="Run A", value=120), dict(label="Run B", value=60), dict(label="Run C", value=0)],
                reveal_start=4,
                reveal_end=100,
                keyframes=keys,
            )
        ],
    )


def write(root, data):
    path = root / "scene.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_chart_exact_common_scale_and_zero(tmp_path):
    plan = mg.read_scene(write(tmp_path, scene()))
    layer = plan["layers"][0]
    prepared = mg._prepare(layer)
    _, tracks = prepared
    assert layer["maximum"] == 120
    assert dc.progress(layer, 0, 0) == 0
    assert dc.progress(layer, 40, 0) > dc.progress(layer, 40, 1)
    assert all(dc.progress(layer, 100, i) == 1 for i in range(3))
    cache = {}
    before = dc.surface_at(layer, prepared, 0)
    final = dc.surface_at(layer, prepared, 100)
    for i, fraction in enumerate((1.0, 0.5, 0.0)):
        x, y, width, h, *_ = tracks[i]
        center = y + h // 2
        track = before.getpixel((x + width // 4, center))
        assert track == (41, 58, 82, 255)
        if fraction:
            assert final.getpixel((x + width // 4, center)) != track
        else:
            assert final.getpixel((x + width // 4, center)) == track
        if fraction != 1:
            assert final.getpixel((x + 3 * width // 4, center)) == track
    a = mg.compose(plan, [prepared], 0, cache)
    b = mg.compose(plan, [prepared], 40, cache)
    c = mg.compose(plan, [prepared], 119, cache)
    assert len({a.tobytes(), b.tobytes(), c.tobytes()}) == 3
    assert c.tobytes() == mg.compose(plan, [prepared], 110, cache).tobytes()
    assert c.tobytes() == mg.compose(plan, [prepared], 119).tobytes()


@pytest.mark.parametrize(
    "edit",
    [
        lambda p: p.update(rows=[dict(label="One", value=1)]),
        lambda p: p["rows"][1].update(label=" run a "),
        lambda p: p["rows"][0].update(value=-1),
        lambda p: p["rows"][0].update(value=True),
        lambda p: p["rows"][0].update(value=float("nan")),
        lambda p: p.update(rows=[dict(label="One", value=0), dict(label="Two", value=0)]),
        lambda p: p.update(reveal_start=100, reveal_end=100),
        lambda p: p.update(reveal_end=120),
        lambda p: p.update(source=""),
        lambda p: p.update(title="தமிழ்"),
        lambda p: p.update(script="untrusted"),
        lambda p: p.update(width=1920, height=1920),
    ],
)
def test_invalid_chart(tmp_path, edit):
    data = scene()
    edit(data["layers"][0])
    with pytest.raises(ValueError):
        mg.read_scene(write(tmp_path, data))


def test_chart_refuses_overflow_before_render(tmp_path):
    data = scene()
    data["layers"][0].update(width=580, title="W" * 80)
    with pytest.raises(ValueError, match="does not fit"):
        mg.read_scene(write(tmp_path, data))


def test_companion_snapshot_binds_chart(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    snap = tmp_path / "snapshot"
    snap.mkdir()
    data = scene()
    raw = write(job, data).read_bytes()
    hashes, info = cm.snapshot(job, snap, raw, data, "motion")
    assert info["asset_count"] == 0 and info["frames"] == 120
    assert hashes[0] == mg.read_scene(snap / "plan.json")["manifest_sha256"]
    data["layers"][0]["rows"][0]["value"] = 121
    snap2 = tmp_path / "snapshot2"
    snap2.mkdir()
    changed, _ = cm.snapshot(job, snap2, json.dumps(data).encode(), data, "motion")
    assert hashes[0] != changed[0]


def test_native_chart_render(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    path = write(tmp_path, scene())
    original = yt.sha256(path)
    out = tmp_path / "output"
    result = mg.render(path, out, Path(ffmpeg), Path(ffprobe))
    assert (result["width"], result["height"], result["fps"], result["frames"]) == (1080, 1920, 60, 120)
    assert result["sha256"] == yt.sha256(out / "motion.mp4")
    assert result["encoder"] == "streamed-rgb" and result["temporary_frame_bytes"] == 0
    assert yt.sha256(path) == original and not result["uploaded"]
