"""Native Blender animation against a clean original animated fixture."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import blender_animation as ba
from freefall import youtube_workflow as yt


def plan():
    return dict(
        version=1,
        object="Original Cube",
        interpolation="LINEAR",
        keys=[
            dict(frame=1, location=[-1, 0, 0], rotation_degrees=[0, 0, 0], scale=[1, 1, 1]),
            dict(frame=6, location=[1, 0, 0.25], rotation_degrees=[0, 0, 90], scale=[1, 1, 1]),
        ],
    )


def save(root, data):
    f = root / "plan.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    return f


@pytest.mark.parametrize(
    "edit",
    [
        lambda p: p.update(interpolation="PYTHON"),
        lambda p: p.update(object=""),
        lambda p: p["keys"][1].update(frame=1),
        lambda p: p["keys"][1].update(location=[float("nan"), 0, 0]),
        lambda p: p["keys"][1].update(scale=[1, 0, 1]),
        lambda p: p["keys"][1].update(rotation_degrees=[0, 0, 99999]),
        lambda p: p["keys"][1].update(script="anything"),
    ],
)
def test_invalid_plans(tmp_path, edit):
    p = plan()
    edit(p)
    with pytest.raises(ValueError):
        ba.read_plan(save(tmp_path, p))


def test_changed_reviewed_plan_rejected(tmp_path):
    p = plan()
    f = save(tmp_path, p)
    reviewed = ba.read_plan(f)
    p["keys"][1]["location"][0] = 2
    save(tmp_path, p)
    with pytest.raises(ValueError, match="changed after review"):
        ba.create_copy(Path("blender"), tmp_path / "source.blend", f, tmp_path / "new.blend", reviewed_plan=reviewed)
    assert not (tmp_path / "new.blend").exists()


def test_frame_bounds_cannot_be_bypassed(tmp_path):
    for start, end in [(0, 6), (1, 91), (6, 1), (True, 5)]:
        with pytest.raises(ValueError, match="consecutive"):
            ba.render_clip(
                Path("blender"),
                tmp_path / "source.blend",
                "Camera",
                start,
                end,
                "draft",
                4,
                Path("ffmpeg"),
                Path("ffprobe"),
                tmp_path / "out",
            )


def test_native_animation_copy_and_render(tmp_path):
    blender, ffmpeg, ffprobe = (shutil.which(name) for name in ("blender", "ffmpeg", "ffprobe"))
    if not all((blender, ffmpeg, ffprobe)):
        pytest.skip("Native Blender and FFmpeg required")
    blender, ffmpeg, ffprobe = map(Path, (blender, ffmpeg, ffprobe))
    source = tmp_path / "original.blend"
    fixture = tmp_path / "fixture.py"
    side = tmp_path / "not-written"
    fixture.write_text(
        "import bpy\nfrom mathutils import Vector\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "s=bpy.context.scene; s.frame_start=1; s.frame_end=6; s.render.fps=24\n"
        "bpy.ops.mesh.primitive_cube_add(size=1.4); bpy.context.object.name='Original Cube'\n"
        "bpy.ops.mesh.primitive_plane_add(size=10,location=(0,0,-.8))\n"
        "bpy.ops.object.camera_add(location=(4,-5,3)); c=bpy.context.object; c.name='Main Camera'\n"
        "c.rotation_euler=(Vector((0,0,0))-c.location).to_track_quat('-Z','Y').to_euler(); s.camera=c\n"
        "bpy.ops.object.light_add(type='AREA',location=(2,-2,5)); bpy.context.object.data.energy=800\n"
        "s.world=bpy.data.worlds.new('World'); s.world.use_nodes=True\n"
        "s.world.node_tree.nodes['Background'].inputs[0].default_value=(.2,.25,.3,1)\n"
        "s.use_nodes=True; tree=s.node_tree; node=tree.nodes.new('CompositorNodeOutputFile')\n"
        f"node.base_path={str(side)!r}; tree.links.new(tree.nodes.get('Render Layers').outputs['Image'], node.inputs[0])\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            str(blender),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(fixture),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    original = yt.sha256(source)
    manifest = save(tmp_path, plan())
    animated = tmp_path / "animated.blend"
    report = ba.create_copy(blender, source, manifest, animated)
    assert report["verified"] and report["keys"][0]["location"] == [-1, 0, 0]
    assert report["midpoint"]["location"][0] == pytest.approx(0, abs=1e-5)
    assert report["midpoint"]["rotation_degrees"][2] == pytest.approx(45, abs=1e-4)
    assert yt.sha256(source) == original
    saved = yt.sha256(animated)
    with pytest.raises(RuntimeError):  # existing animation may not be overwritten
        ba.create_copy(blender, animated, manifest, tmp_path / "not-created.blend")
    assert not (tmp_path / "not-created.blend").exists()
    out = tmp_path / "render"
    result = ba.render_clip(blender, animated, "Main Camera", 1, 6, "draft", 4, ffmpeg, ffprobe, out)
    assert result["verified"] and result["frames"] == 6 and result["fps_exact"] == "24"
    assert result["unique_pixel_frames"] == 6 and result["duration"] == 0.25
    assert not result["uniform_frames"] and not result["compositing"] and not result["sequencer"]
    assert isinstance(result["denoising"], bool)
    assert result["sha256"] == yt.sha256(out / "animation.mp4")
    assert result["contact_sheet_sha256"] == yt.sha256(out / "contact.png")
    assert not side.exists()  # native compositor output nodes never ran
    assert yt.sha256(animated) == saved and yt.sha256(source) == original
    with pytest.raises(ValueError, match="fresh"):
        ba.render_clip(blender, animated, "Main Camera", 1, 6, "draft", 4, ffmpeg, ffprobe, out)
    with pytest.raises(RuntimeError):
        ba.render_clip(blender, animated, "missing", 1, 6, "draft", 4, ffmpeg, ffprobe, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_native_blender_hd_60_camera_clip(tmp_path):
    blender, ffmpeg, ffprobe = (shutil.which(name) for name in ("blender", "ffmpeg", "ffprobe"))
    if not all((blender, ffmpeg, ffprobe)):
        pytest.skip("Native Blender and FFmpeg required")
    blender, ffmpeg, ffprobe = map(Path, (blender, ffmpeg, ffprobe))
    source = tmp_path / "native60.blend"
    fixture = tmp_path / "make.py"
    fixture.write_text(
        "import bpy\nfrom mathutils import Vector\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "s=bpy.context.scene; s.frame_start=1; s.frame_end=3; s.render.fps=60\n"
        "bpy.ops.mesh.primitive_cube_add(size=1.4); o=bpy.context.object; o.name='Cube'\n"
        "o.location.x=-.6; o.keyframe_insert(data_path='location',frame=1)\n"
        "o.location.x=.6; o.keyframe_insert(data_path='location',frame=3)\n"
        "bpy.ops.object.camera_add(location=(4,-5,3)); c=bpy.context.object; c.name='Camera'; "
        "c.rotation_euler=(Vector((0,0,0))-c.location).to_track_quat('-Z','Y').to_euler(); s.camera=c\n"
        "bpy.ops.object.light_add(type='AREA',location=(2,-2,5)); bpy.context.object.data.energy=1000\n"
        "s.world=bpy.data.worlds.new('World'); s.world.use_nodes=True\n"
        "s.world.node_tree.nodes['Background'].inputs[0].default_value=(.2,.25,.3,1)\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            str(blender),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(fixture),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    original = yt.sha256(source)
    result = ba.render_clip(blender, source, "Camera", 1, 3, "vertical-hd", 4, ffmpeg, ffprobe, tmp_path / "out")
    assert (result["width"], result["height"]) == (1080, 1920)
    assert result["fps_exact"] == "60" and result["frames"] == 3
    assert result["unique_pixel_frames"] == 3 and yt.sha256(source) == original
