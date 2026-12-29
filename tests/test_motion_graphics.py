"""Motion design: native local render, validation, frame-level movement and cleanup."""

import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

from freefall import motion_graphics as mg
from freefall import youtube_workflow as yt
from freefall import editorial_timeline as ed


def key(frame, x, y, **changes):
    return dict(frame=frame, x=x, y=y, scale=1, rotation=0, opacity=1, ease="smooth", **{}) | changes


def fixture(root):
    asset = root / "tile.png"
    Image.new("RGB", (100, 80), "#CB6048").save(asset)
    return {
        "version": 1,
        "format": "landscape",
        "frames": 30,
        "background": "#102534",
        "layers": [
            dict(
                kind="rect",
                width=160,
                height=120,
                color="#51E5D5",
                radius=12,
                keyframes=[key(0, 140, 300), key(29, 620, 300, scale=1.2, rotation=8)],
            ),
            dict(
                kind="image",
                width=100,
                height=100,
                asset=dict(file=asset.name, sha256=yt.sha256(asset), rights="owned", rights_note="Original fixture"),
                keyframes=[key(0, 1050, 300, opacity=0), key(29, 1000, 300)],
            ),
            dict(
                kind="text",
                text="Motion",
                size=54,
                color="#FFFFFF",
                font=None,
                keyframes=[key(0, 380, 100, opacity=0), key(29, 380, 100)],
            ),
            dict(
                kind="counter",
                start=0,
                end=1200,
                prefix="",
                suffix=" units",
                size=38,
                font=None,
                color="#FFFFFF",
                keyframes=[key(0, 1000, 550), key(29, 1000, 550)],
            ),
        ],
    }


def save(root, scene):
    path = root / "scene.json"
    path.write_text(json.dumps(scene), encoding="utf-8")
    return path


def test_motion_eases_and_changes_pixels(tmp_path):
    data = fixture(tmp_path)
    plan = mg.read_scene(save(tmp_path, data))
    keys = plan["layers"][0]["keyframes"]
    assert mg.state_at(keys, 0)["x"] == 140
    assert mg.state_at(keys, 29)["x"] == 620
    assert mg.state_at(keys, 4)["x"] < 140 + 480 * 4 / 29  # smooth start
    layers = [mg._prepare(x) for x in plan["layers"]]
    a, b = mg.compose(plan, layers, 0), mg.compose(plan, layers, 29)
    assert a.getpixel((140, 300)) == (81, 229, 213)
    assert b.getpixel((140, 300)) == (16, 37, 52)
    assert b.getpixel((620, 300)) == (81, 229, 213)
    assert b.getpixel((1000, 300)) == (203, 96, 72)
    assert a.tobytes() != b.tobytes()


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.update(frames=361),
        lambda d: d["layers"][0].update(kind="exec"),
        lambda d: d["layers"][0]["keyframes"][1].update(frame=0),
        lambda d: d["layers"][0]["keyframes"][1].update(opacity=2),
        lambda d: d["layers"][0]["keyframes"][1].update(ease="eval"),
        lambda d: d["layers"][1]["asset"].update(file="../tile.png"),
        lambda d: d["layers"][0].update(color="url(http://x)"),
        lambda d: d["layers"][2].update(text="a\nb"),
    ],
)
def test_rejected_motion_manifests(tmp_path, edit):
    data = fixture(tmp_path)
    edit(data)
    with pytest.raises(ValueError):
        mg.read_scene(save(tmp_path, data))


def test_actual_motion_and_transition(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    ffmpeg, ffprobe = Path(ffmpeg), Path(ffprobe)
    data = fixture(tmp_path)
    manifest = save(tmp_path, data)
    original = yt.sha256(tmp_path / "tile.png")
    out = tmp_path / "clip"
    result = mg.render(manifest, out, ffmpeg, ffprobe)
    assert result["frames"] == 30 and result["duration"] == 1 and result["render_seconds"] > 0
    assert not result["uploaded"] and result["sha256"] == yt.sha256(out / "motion.mp4")
    assert yt.sha256(tmp_path / "tile.png") == original
    with pytest.raises(ValueError, match="fresh"):
        mg.render(manifest, out, ffmpeg, ffprobe)
    clip = tmp_path / "motion.mp4"
    shutil.copyfile(out / "motion.mp4", clip)
    asset = dict(file=clip.name, sha256=yt.sha256(clip), rights="owned", rights_note="Original rendered fixture")
    shots = [
        dict(
            asset=asset,
            frames=20,
            start_frame=i % 2 * 5,
            transition_frames=5 if i else 0,
            transition_style=style,
            framing="fit",
            grade="neutral",
            purpose=style,
        )
        for i, style in enumerate(("cut", "wipe", "slide", "aperture", "diagonal", "dip", "dissolve"))
    ]
    timeline = tmp_path / "timeline.json"
    timeline.write_text(json.dumps(dict(version=1, format="landscape", shots=shots, narration=None)))
    final = ed.render(timeline, tmp_path / "film", ffmpeg, ffprobe)
    assert final["frames"] == 110
    assert [x["transition_style"] for x in final["shots"]] == [x["transition_style"] for x in shots]
    # Changed bytes must not be accepted as a previously approved asset.
    (tmp_path / "tile.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        mg.render(manifest, tmp_path / "not-created", ffmpeg, ffprobe)
    assert not (tmp_path / "not-created").exists()


def test_menu_cancel(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import motion_graphics_menu

    file = save(tmp_path, fixture(tmp_path))
    answers = iter([str(file), "ffmpeg", "ffprobe", str(tmp_path / "no"), "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    motion_graphics_menu()
    assert "Cancelled" in capsys.readouterr().out
    assert not (tmp_path / "no").exists()


def test_trusted_backdrop_keeps_live_frame_and_existing_layers(tmp_path):
    plan = mg.read_scene(save(tmp_path, fixture(tmp_path)))
    prepared = [mg._prepare(layer) for layer in plan["layers"]]
    cache = {}
    a = Image.new("RGB", (1280, 720), "#1428A0")
    b = Image.new("RGB", (1280, 720), "#A02814")
    original = a.tobytes()
    first = mg.compose(plan, prepared, 0, cache, backdrop=a)
    later = mg.compose(plan, prepared, 0, cache, backdrop=b)
    assert first.getpixel((10, 10)) == (20, 40, 160)
    assert later.getpixel((10, 10)) == (160, 40, 20)
    assert first.getpixel((140, 300)) == later.getpixel((140, 300)) == (81, 229, 213)
    assert a.tobytes() == original
    assert mg.compose(plan, prepared, 0, cache).getpixel((10, 10)) == (16, 37, 52)
    with pytest.raises(ValueError, match="exact canvas"):
        mg.compose(plan, prepared, 0, backdrop=Image.new("RGB", (640, 360)))
    with pytest.raises(ValueError, match="decoded RGB"):
        mg.compose(plan, prepared, 0, backdrop=Image.new("RGBA", (1280, 720)))


def test_original_gradient_mask_and_kinetic_stretch(tmp_path):
    n = 30
    base = dict(kind="gradient", width=720, height=1280, color="#102034", end_color="#304060", direction="vertical",
                keyframes=[key(0, 360, 640), key(n - 1, 360, 640)])
    rect = dict(kind="rect", width=200, height=100, color="#E9D050", radius=16,
                keyframes=[key(0, 360, 640), key(n - 1, 360, 640)],
                reveal=dict(direction="left", start_frame=0, end_frame=20, ease="linear"))
    title = dict(kind="text", text="Signal", size=55, color="#FFFFFF", font=None,
                 keyframes=[dict(key(0, 360, 250), stretch_x=.4, stretch_y=1.6),
                            dict(key(14, 360, 250), stretch_x=1.2, stretch_y=.8),
                            dict(key(n - 1, 360, 250), stretch_x=1, stretch_y=1)])
    data = dict(version=1, format="vertical", frames=n, background="#000000", layers=[base, rect, title])
    plan = mg.read_scene(save(tmp_path, data))
    prepared = [mg._prepare(x) for x in plan["layers"]]
    original = prepared[1].tobytes()
    cache = {}
    a, b, c = (mg.compose(plan, prepared, i, cache=cache) for i in (0, 10, 29))
    assert a.getpixel((10, 10)) != a.getpixel((10, 1270))
    assert a.getpixel((330, 640)) != (233, 208, 80)
    assert b.getpixel((330, 640)) == (233, 208, 80)
    assert b.getpixel((410, 640)) != (233, 208, 80)
    assert c.getpixel((410, 640)) == (233, 208, 80)
    assert prepared[1].tobytes() == original
    assert mg.state_at(plan["layers"][2]["keyframes"], 14)["stretch_x"] == 1.2
    assert mg.compose(plan, prepared, 10).tobytes() == b.tobytes()


@pytest.mark.parametrize("invalid", [
    {"direction": "eval", "start_frame": 0, "end_frame": 20, "ease": "linear"},
    {"direction": "left", "start_frame": 20, "end_frame": 20, "ease": "linear"},
    {"direction": "left", "start_frame": 0, "end_frame": 20, "ease": "hold"},
])
def test_invalid_reveal_refused(tmp_path, invalid):
    data = fixture(tmp_path)
    data["layers"][0]["reveal"] = invalid
    with pytest.raises(ValueError):
        mg.read_scene(save(tmp_path, data))


def test_gear_schematic_rotation_and_limits(tmp_path):
    from freefall import motion_graphics as mg
    import json

    keys = [dict(frame=i, x=360, y=640, scale=1, rotation=r, opacity=1, ease="linear")
            for i, r in [(0, 0), (29, 90)]]
    layer = dict(kind="gear", pitch_radius=90, teeth=12, color="#20D4B7", hub_color="#114554",
                 bore_ratio=.22, keyframes=keys)
    data = dict(version=1, format="vertical", frames=30, layers=[layer], background="#0B1022")
    p = tmp_path / "gear.json"
    p.write_text(json.dumps(data))
    plan = mg.read_scene(p)
    surface = mg._prepare(plan["layers"][0])
    assert surface.getpixel((surface.width // 2, surface.height // 2))[3] == 0
    assert mg.compose(plan, [surface], 0).tobytes() != mg.compose(plan, [surface], 29).tobytes()
    for field, invalid in [("teeth", 400), ("pitch_radius", 10000), ("bore_ratio", 1.0)]:
        bad = dict(layer, **{field: invalid})
        p.write_text(json.dumps(dict(data, layers=[bad])))
        with pytest.raises(ValueError):
            mg.read_scene(p)
