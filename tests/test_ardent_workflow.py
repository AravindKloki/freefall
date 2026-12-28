"""Actual Blender package-led vehicle and rigid panel preparation."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from freefall.ardent_package import HARDPOINTS, PACKAGING
from freefall import blender_workflow as workflow


def test_fixed_ardent_matches_validated_example():
    data = json.loads((Path(__file__).resolve().parents[1] / "docs/vehicle-hardpoint-example.json").read_text())
    assert data["packaging"] == PACKAGING
    assert data["hardpoints"] == HARDPOINTS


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
    counts = list(result["triangles"].values())
    assert counts[0] > counts[1] > counts[2] > 0
    assert all(v["other_motion_m"] < 1e-5 and v["moved_m"] > 0.015 for v in result["pose_tests"].values())
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    with pytest.raises(FileExistsError):
        workflow.prepare_ardent_gt(exe, source, prepared)
