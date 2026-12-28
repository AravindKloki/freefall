"""Actual Blender package-led vehicle and rigid panel preparation."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall.ardent_package import HARDPOINTS, PACKAGING
from freefall import blender_workflow as workflow


def test_fixed_ardent_matches_validated_example():
    data = json.loads((Path(__file__).resolve().parents[1] / "docs/vehicle-hardpoint-example.json").read_text())
    assert data["packaging"] == PACKAGING
    assert data["hardpoints"] == HARDPOINTS


# Multiple independent Blender processes (generation, preparation, three
# audits and export/reimport) each retain their own subprocess deadlines.
@pytest.mark.timeout_s(420)
@pytest.mark.skipif(not shutil.which("blender"), reason="native Blender is not installed")
def test_native_ardent_package_mesh_and_rig(tmp_path):
    exe = Path(shutil.which("blender"))
    source = tmp_path / "ardent.blend"
    report = workflow.create_ardent_gt(exe, source)
    assert report["verified"]
    assert len(report["wheel_pivots"]) == 4
    assert report["package_checks"]["front_axle_x_mm"] == 1000
    samples = report["clearance_checks"]["samples"]
    assert sum(len(v) for v in samples.values()) == 16
    assert all(t["body_tire_surface_intersections"] == 0 for values in samples.values() for t in values)
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    prepared = tmp_path / "prepared.blend"
    result = workflow.prepare_ardent_gt(exe, source, prepared)
    assert result["verified"] and len(result["bones"]) == 9
    assert result["texture_images"] == 4 and result["proxies"] == 6
    assert all(v == 0 for v in result["geometry_degenerates"].values())
    assert all(v == 0 for v in result["packed_uv_degenerates"].values())
    assert all(v == 0 for v in result["texture_uv_degenerates"].values())
    for lod in range(3):
        audit = workflow.audit_mesh(exe, prepared, f"ArdentGT_LOD{lod}")["objects"][0]
        assert audit["degenerate_triangles"] == 0
        assert all(layer["degenerate_triangles"] == 0 for layer in audit["uv_layers"])
        assert audit["armature_weight_check"]["unweighted_vertices"] == 0
    counts = list(result["triangles"].values())
    assert counts[0] > counts[1] > counts[2] > 0
    assert all(v["other_motion_m"] < 1e-5 and v["moved_m"] > 0.015 for v in result["pose_tests"].values())
    # Independent real export/reimport: a UV that is noncollapsed in the
    # blend can still collapse under GLB's float32 V-axis inversion.
    glb = tmp_path / "roundtrip.glb"
    script = tmp_path / "verify_glb.py"
    script.write_text(
        "import bpy\n"
        "bpy.ops.object.select_all(action='DESELECT')\n"
        "mesh=bpy.data.objects['ArdentGT_LOD0']\n"
        "rig=bpy.data.objects['ArdentGT_Rig']\n"
        "mesh.hide_set(False)\n"
        "mesh.select_set(True)\n"
        "rig.select_set(True)\n"
        "bpy.context.view_layer.objects.active=mesh\n"
        f"bpy.ops.export_scene.gltf(filepath={str(glb)!r},export_format='GLB',use_selection=True,"
        "export_animations=False,export_skins=True)\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        f"bpy.ops.import_scene.gltf(filepath={str(glb)!r})\n"
        "mesh=next(ob.data for ob in bpy.context.scene.objects if ob.type=='MESH' "
        "and any(m.type=='ARMATURE' for m in ob.modifiers))\n"
        "mesh.calc_loop_triangles()\n"
        f"assert len(mesh.loop_triangles)=={counts[0]}\n"
        "assert len(mesh.uv_layers)>=2\n"
        "for uv in mesh.uv_layers:\n"
        "    for tri in mesh.loop_triangles:\n"
        "        a,b,c=(uv.data[i].uv for i in tri.loops)\n"
        "        assert abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x))>1e-12\n",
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
            str(prepared),
            "--python",
            str(script),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=120,
    )
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    with pytest.raises(FileExistsError):
        workflow.prepare_ardent_gt(exe, source, prepared)
