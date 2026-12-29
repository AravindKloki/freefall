"""Native Blender copy, PBR/lighting/camera and shared mesh isolation checks."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import blender_lookdev as ld
from freefall import blender_workflow as bw


def recipe():
    return dict(
        version=1,
        materials=[dict(object="Hero", name="FF Copper", color=[0.35, 0.075, 0.025], metallic=0.78, roughness=0.24)],
        lights=[
            dict(name="FF Key", location=[-3, -4, 5], target=[0, 0, 1], color=[1, 0.85, 0.7], power=900, size=4),
            dict(name="FF Fill", location=[4, 1, 3], target=[0, 0, 1], color=[0.55, 0.75, 1], power=650, size=3),
        ],
        camera=dict(name="FF Camera", location=[5, -7, 4], target=[0, 0, 1], lens_mm=48),
        world=dict(name="FF World", color=[0.1, 0.12, 0.18], strength=0.2),
    )


def save(tmp_path, plan):
    f = tmp_path / "look.json"
    f.write_text(json.dumps(plan))
    return f


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.update(version=True),
        lambda d: d.update(lights=[], materials=[], camera=None, world=None),
        lambda d: d["materials"][0].update(color=[1, 2, 1]),
        lambda d: d["materials"][0].update(roughness=float("nan")),
        lambda d: d["materials"][0].update(shader="exec"),
        lambda d: d["materials"].append(d["materials"][0].copy()),
        lambda d: d["lights"][0].update(target=d["lights"][0]["location"]),
        lambda d: d["lights"][0].update(power=-1),
        lambda d: d["lights"][1].update(name="FF Key"),
        lambda d: d["camera"].update(lens_mm=500),
        lambda d: d["world"].update(strength=55),
        lambda d: d["camera"].update(name="Hero"),
    ],
)
def test_bad_recipe(tmp_path, edit):
    p = recipe()
    edit(p)
    with pytest.raises(ValueError):
        ld.read_plan(save(tmp_path, p))


@pytest.fixture
def native_fixture(tmp_path):
    exe = shutil.which("blender")
    if not exe:
        pytest.skip("Native Blender required")
    source = tmp_path / "source.blend"
    script = tmp_path / "fixture.py"
    script.write_text(
        "import bpy\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,1))\n"
        "hero=bpy.context.object; hero.name='Hero'\n"
        "mat=bpy.data.materials.new('Original blue'); mat.diffuse_color=(.1,.2,.8,1); hero.data.materials.append(mat)\n"
        "shared=hero.copy(); shared.name='Shared'; shared.location.x=3; bpy.context.scene.collection.objects.link(shared)\n"
        "bpy.ops.mesh.primitive_plane_add(size=20)\n"
        "bpy.context.object.name='Floor'\n"
        "bpy.ops.object.light_add(type='POINT',location=(0,0,5)); bpy.context.object.name='Old Light'\n"
        "bpy.context.object.data.energy=100\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            exe,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    return Path(exe), source


def test_actual_copy_reopen_and_isolated_material(tmp_path, native_fixture):
    exe, source = native_fixture
    plan, digest = ld.read_plan(save(tmp_path, recipe()))
    source_digest = bw._digest(source)
    out = tmp_path / "new.blend"
    report = ld.create_copy(
        exe, source, tmp_path / "look.json", out, expected_plan_sha256=digest, expected_source_sha256=source_digest
    )
    assert report["verified"] and report["untouched_objects"] == 3
    assert report["source_sha256"] == bw._digest(source) == source_digest
    assert report["output_sha256"] == bw._digest(out)
    assert report["material_checks"]["Hero"]["name"] == "FF Copper"
    assert report["lights"]["FF Fill"]["aim_dot"] > 0.99999
    assert report["camera"]["lens_mm"] == 48
    assert report["world"]["strength"] == pytest.approx(0.2)
    final = bw._run(exe, out, "lookdev-inspect", json.dumps(plan))
    assert final["objects"]["Shared"]["materials"] == ["Original blue"]
    assert final["objects"]["Hero"]["data"] != final["objects"]["Shared"]["data"]
    assert final["objects"]["Old Light"]["type"] == "LIGHT"
    assert final["camera"] == "FF Camera"
    with pytest.raises(FileExistsError):
        ld.create_copy(exe, source, tmp_path / "look.json", out)
    p = recipe()
    p["materials"][0]["name"] = "Original blue"
    with pytest.raises(RuntimeError):
        ld.create_copy(exe, source, save(tmp_path, p), tmp_path / "collision.blend")
    assert not (tmp_path / "collision.blend").exists()
    assert bw._digest(source) == source_digest


def test_plan_change_rejected_before_blender(tmp_path):
    p = recipe()
    manifest = save(tmp_path, p)
    _, digest = ld.read_plan(manifest)
    p["camera"]["lens_mm"] = 50
    save(tmp_path, p)
    with pytest.raises(ValueError, match="changed"):
        ld.create_copy(Path("missing"), Path("missing"), manifest, tmp_path / "no.blend", expected_plan_sha256=digest)
    assert not (tmp_path / "no.blend").exists()


def test_source_change_and_menu_cancel(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import blender_menu

    source = tmp_path / "source.blend"
    source.write_bytes(b"changed")
    path = save(tmp_path, recipe())
    with pytest.raises(ValueError, match="source changed"):
        ld.create_copy(Path("missing"), source, path, tmp_path / "never.blend", expected_source_sha256="0" * 64)
    # Menu path parser normally requires a Windows-installed executable.
    # The cancellation check needs neither an installed Blender nor a launch.
    monkeypatch.setattr("freefall.windows_workflow.local_exe_path", lambda value: value)
    answers = iter(["14", "blender.exe", str(source), str(path), str(tmp_path / "no.blend"), "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    blender_menu()
    assert "Cancelled" in capsys.readouterr().out
    assert not (tmp_path / "no.blend").exists()


def test_object_linked_into_other_scene_rejected(tmp_path, native_fixture):
    exe, source = native_fixture
    linked = tmp_path / "linked.blend"
    script = tmp_path / "link_scene.py"
    script.write_text(
        "import bpy\n"
        "other=bpy.data.scenes.new('Other scene')\n"
        "other.collection.objects.link(bpy.data.objects['Hero'])\n"
        f"bpy.ops.wm.save_as_mainfile(filepath={str(linked)!r})\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            str(exe),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            str(source),
            "--python",
            str(script),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=90,
    )
    before = bw._digest(linked)
    with pytest.raises(RuntimeError):
        ld.create_copy(exe, linked, save(tmp_path, recipe()), tmp_path / "refused.blend")
    assert bw._digest(linked) == before and not (tmp_path / "refused.blend").exists()


def test_uv_attribute_changes_geometry_fingerprint(tmp_path, native_fixture):
    """Use Blender's float2 attribute directly, retaining exact UV audit."""
    exe, source = native_fixture
    worker = Path(ld.__file__).with_name("blender_lookdev_worker.py")
    script = tmp_path / "verify_uv.py"
    script.write_text(
        "import bpy, runpy\n"
        f"geometry=runpy.run_path({str(worker)!r})['_geometry']\n"
        "mesh=bpy.data.objects['Hero'].data\n"
        "layer=mesh.uv_layers.active\n"
        "assert len(layer.uv)==len(mesh.loops)>0\n"
        "assert all(tuple(a.vector)==tuple(b.uv) for a,b in zip(layer.uv,layer.data))\n"
        "before=geometry(mesh)\n"
        "value=layer.uv[0].vector.copy()\n"
        "layer.uv[0].vector.x+=0.125\n"
        "assert geometry(mesh)!=before\n"
        "layer.uv[0].vector=value\n"
        "assert geometry(mesh)==before\n",
        encoding="utf-8",
    )
    before = bw._digest(source)
    subprocess.run(
        [str(exe), "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
         str(source), "--python", str(script)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=90,
    )
    assert bw._digest(source) == before
