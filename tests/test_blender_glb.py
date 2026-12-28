"""Native selected GLB export, meter conversion, packed texture and reimport safeguards."""

import json
import shutil
import struct
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from freefall import blender_glb as bg
from freefall import blender_workflow as bw


def plan():
    return dict(version=1, objects=["Sample", "Second"], metres_per_unit=0.01)


def save(root, data):
    path = root / "export.json"
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize(
    "edit",
    [
        lambda p: p.update(version=True),
        lambda p: p.update(objects=[]),
        lambda p: p.update(objects=["Sample", "Sample"]),
        lambda p: p.update(objects=["\0"]),
        lambda p: p.update(metres_per_unit=float("nan")),
        lambda p: p.update(metres_per_unit=0),
        lambda p: p.update(script="exec"),
    ],
)
def test_plan_validation(tmp_path, edit):
    data = plan()
    edit(data)
    with pytest.raises(ValueError):
        bg.read_plan(save(tmp_path, data))


def write_glb(path, metadata):
    data = json.dumps(metadata).encode()
    data += b" " * (-len(data) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(data)) + struct.pack("<I4s", len(data), b"JSON") + data)


def test_container_rejects_external_uri_and_extra_nodes(tmp_path):
    metadata = dict(
        asset=dict(version="2.0"),
        buffers=[dict(byteLength=4, uri="file:///private.bin")],
        meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])],
        accessors=[dict(count=3)],
        nodes=[dict(name="Sample", mesh=0)],
        scenes=[dict(nodes=[0])],
        scene=0,
    )
    path = tmp_path / "bad.glb"
    write_glb(path, metadata)
    with pytest.raises(ValueError, match="external resources"):
        bg.verify_container(path, ["Sample"])
    del metadata["buffers"][0]["uri"]
    metadata["nodes"].append(dict(name="Extra", mesh=0))
    metadata["scenes"][0]["nodes"].append(1)
    write_glb(path, metadata)
    with pytest.raises(ValueError):
        bg.verify_container(path, ["Sample"])


@pytest.fixture
def source_fixture(tmp_path):
    exe = shutil.which("blender")
    if not exe:
        pytest.skip("Native Blender required")
    source = tmp_path / "source.blend"
    texture = tmp_path / "original.png"
    im = Image.new("RGB", (8, 8), "#3377AA")
    for y in range(8):
        for x in range(8):
            if (x // 2 + y // 2) % 2:
                im.putpixel((x, y), (230, 190, 70))
    im.save(texture)
    script = tmp_path / "fixture.py"
    script.write_text(
        "import bpy\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "s=bpy.context.scene; s.unit_settings.system='METRIC'; s.unit_settings.scale_length=.01\n"
        "parent=bpy.data.objects.new('Not exported parent',None); s.collection.objects.link(parent); parent.location=(100,200,0)\n"
        "bpy.ops.mesh.primitive_cube_add(size=100,location=(50,0,0)); obj=bpy.context.object; obj.name='Sample'; obj.parent=parent\n"
        "obj.rotation_euler.z=.22; obj.scale=(1,1.5,1); obj.modifiers.new('Triangulate','TRIANGULATE')\n"
        "m=bpy.data.materials.new('Fixture PBR'); m.use_nodes=True; obj.data.materials.append(m)\n"
        "n=m.node_tree.nodes.get('Principled BSDF'); n.inputs['Metallic'].default_value=.25; n.inputs['Roughness'].default_value=.4\n"
        f"img=bpy.data.images.load({str(texture)!r}); img.pack()\n"
        "node=m.node_tree.nodes.new('ShaderNodeTexImage'); node.image=img; m.node_tree.links.new(node.outputs['Color'],n.inputs['Base Color'])\n"
        "bpy.ops.mesh.primitive_cube_add(size=30,location=(-50,0,0)); other=bpy.context.object; other.name='Second'\n"
        "m2=bpy.data.materials.new('Plain'); m2.use_nodes=True; other.data.materials.append(m2); m2.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=(.2,.4,.6,1)\n"
        "bpy.ops.mesh.primitive_cube_add(size=30); unsupported=bpy.context.object; unsupported.name='Unsupported'; unsupported.modifiers.new('Subdivide','SUBSURF'); unsupported.data.materials.append(m2)\n"
        "bpy.ops.mesh.primitive_cube_add(size=20); external=bpy.context.object; external.name='Unpacked'\n"
        "m3=bpy.data.materials.new('Unpacked material'); m3.use_nodes=True; external.data.materials.append(m3)\n"
        f"external_img=bpy.data.images.load({str(texture)!r},check_existing=False)\n"
        "n3=m3.node_tree.nodes.new('ShaderNodeTexImage'); n3.image=external_img; m3.node_tree.links.new(n3.outputs['Color'],m3.node_tree.nodes.get('Principled BSDF').inputs['Base Color'])\n"
        "bpy.ops.object.camera_add(); bpy.context.object.name='Not exported camera'\n"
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
    texture.unlink()  # actual packed texture must be sufficient
    return Path(exe), source


def test_native_selected_roundtrip_with_packed_texture(tmp_path, source_fixture):
    exe, source = source_fixture
    digest = bw._digest(source)
    path = save(tmp_path, plan())
    _, phash = bg.read_plan(path)
    output = tmp_path / "result.glb"
    result = bg.export(exe, source, path, output, expected_plan_sha256=phash, expected_source_sha256=digest)
    assert result["verified"] and not result["target_engine_verified"]
    assert bw._digest(source) == digest and result["sha256"] == bw._digest(output)
    assert result["metadata"]["active_scene_triangles"] == 24
    assert result["metadata"]["active_scene_mesh_instances"] == 2
    assert result["metadata"]["external_resource_count"] == 0
    assert result["metadata"]["image_count"] == 1
    assert result["reimport"]["objects"]["Sample"]["pivot"] == pytest.approx([1.5, 2, 0])
    assert result["reimport"]["materials"]["Fixture PBR"]["texture_size"] == [8, 8]
    assert result["reimport"]["objects"]["Sample"]["uv_sets"] == 1
    assert set(result["reimport"]["objects"]) == {"Sample", "Second"}
    with pytest.raises(FileExistsError):
        bg.export(exe, source, path, output)
    with pytest.raises(RuntimeError):
        bg.export(exe, source, save(tmp_path, plan() | {"objects": ["Unsupported"]}), tmp_path / "unsupported.glb")
    assert not (tmp_path / "unsupported.glb").exists()
    with pytest.raises(RuntimeError):
        bg.export(exe, source, save(tmp_path, plan() | {"objects": ["Unpacked"]}), tmp_path / "external.glb")
    assert not (tmp_path / "external.glb").exists()
    with pytest.raises(RuntimeError):
        bg.export(exe, source, save(tmp_path, plan() | {"metres_per_unit": 1}), tmp_path / "wrong-units.glb")
    assert not (tmp_path / "wrong-units.glb").exists()
    assert bw._digest(source) == digest


def test_review_and_source_hash_guard(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import blender_menu

    source = tmp_path / "source.blend"
    source.write_bytes(b"source")
    path = save(tmp_path, plan())
    _, digest = bg.read_plan(path)
    with pytest.raises(ValueError, match="source changed"):
        bg.export(Path("missing"), source, path, tmp_path / "bad.glb", expected_source_sha256="0" * 64)
    save(tmp_path, plan() | {"objects": ["Second"]})
    with pytest.raises(ValueError, match="plan changed"):
        bg.export(Path("missing"), source, path, tmp_path / "bad.glb", expected_plan_sha256=digest)
    monkeypatch.setattr("freefall.windows_workflow.local_exe_path", lambda value: value)
    answers = iter(["15", "blender.exe", str(source), str(path), str(tmp_path / "no.glb"), "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    blender_menu()
    assert "Cancelled" in capsys.readouterr().out
    assert not (tmp_path / "no.glb").exists()
