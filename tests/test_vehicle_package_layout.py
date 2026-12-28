"""Hard-point envelope checks and non-overwriting SVG export."""

import json
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest

from freefall.automotive_design import VehiclePackaging, automotive_guidance
from freefall.vehicle_package_layout import Hardpoints, create_package_drawing

EXAMPLE = Path(__file__).resolve().parents[1] / "docs" / "vehicle-hardpoint-example.json"


def fixtures():
    data = json.loads(EXAMPLE.read_text())
    return VehiclePackaging(**data["packaging"]), Hardpoints(**data["hardpoints"])


def test_six_uploaded_modes_route_without_unrelated_task_context():
    guidance = automotive_guidance("DNA_DECONSTRUCT + HOMOLOGATE_CONCEPT + CMF_AND_TRIM_PACKAGE")
    assert "Requested automotive modes" in guidance
    assert "not established" in guidance
    assert "launch/track/bespoke" in guidance


def test_package_hardpoints_calculates_and_flags_sweep():
    p, h = fixtures()
    result = h.validate(p)
    assert result["front_axle_x_mm"] == 1000
    assert result["rear_axle_x_mm"] == 3760
    assert result["windshield_base_x_mm"] == 1640
    assert result["illustrative_head_clearance_mm"] == 75
    assert result["front_arch_required_top_mm"] == pytest.approx(740.6)
    assert result["projected_front_sweep_width_mm"] > p.width_mm
    assert result["warnings"]


@pytest.mark.parametrize(
    "change",
    [
        {"inner_roof_z_mm": 1170},
        {"front_arch_top_mm": 700},
        {"powertrain_x_max_mm": 5000},
        {"front_steer_deg": 91},
        {"h_point_z_mm": float("nan")},
        {"layout": "invalid"},
    ],
)
def test_hardpoints_reject_invalid_envelopes(change):
    p, h = fixtures()
    with pytest.raises(ValueError):
        replace(h, **change).validate(p)


def test_svg_is_parseable_and_no_overwrite(tmp_path):
    target = tmp_path / "hardpoints.svg"
    result = create_package_drawing(EXAMPLE, target)
    assert result["front_axle_x_mm"] == 1000
    root = ET.parse(target).getroot()
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert "<script" not in target.read_text()
    before = target.read_bytes()
    with pytest.raises(FileExistsError):
        create_package_drawing(EXAMPLE, target)
    assert target.read_bytes() == before
