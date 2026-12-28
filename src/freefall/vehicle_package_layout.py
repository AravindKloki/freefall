"""Original technical hard-point underlay for automotive asset design.

Illustrative metric envelope checks; no legal, mechanical or ergonomic certification.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from .automotive_design import VehiclePackaging


@dataclass(frozen=True)
class Hardpoints:
    layout: str
    dash_to_axle_mm: float
    h_point_x_mm: float
    h_point_z_mm: float
    seated_head_envelope_mm: float
    inner_roof_z_mm: float
    powertrain_x_min_mm: float
    powertrain_x_max_mm: float
    powertrain_z_min_mm: float
    powertrain_z_max_mm: float
    powertrain_width_mm: float
    front_steer_deg: float
    jounce_mm: float
    arch_clearance_mm: float
    front_arch_top_mm: float
    rear_arch_top_mm: float

    def validate(self, package: VehiclePackaging) -> dict:
        ratios = package.validate()
        if self.layout not in {"FR", "FF", "MR", "RR", "EV"}:
            raise ValueError("Layout must be FR, FF, MR, RR or EV")
        numbers = [v for k, v in vars(self).items() if k != "layout"]
        if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 1_000_000 for v in numbers):
            raise ValueError("Hard points must be finite metric quantities")
        front = package.front_overhang_mm
        rear = front + package.wheelbase_mm
        dash = front + self.dash_to_axle_mm
        if not 0 < dash < package.length_mm or not 0 < self.h_point_x_mm < package.length_mm:
            raise ValueError("Dash and occupant hard points must be inside the vehicle length")
        if not 0 < self.h_point_z_mm < self.inner_roof_z_mm <= package.height_mm:
            raise ValueError("H-point and inner roof heights are not inside the vertical envelope")
        if self.seated_head_envelope_mm <= 0:
            raise ValueError("Seated head envelope must be positive")
        head_top = self.h_point_z_mm + self.seated_head_envelope_mm
        if head_top > self.inner_roof_z_mm:
            raise ValueError("Illustrative seated head envelope intersects the inner roof")
        if not (
            0 <= self.powertrain_x_min_mm < self.powertrain_x_max_mm <= package.length_mm
            and package.ground_clearance_mm <= self.powertrain_z_min_mm < self.powertrain_z_max_mm <= package.height_mm
            and 0 < self.powertrain_width_mm <= package.width_mm
        ):
            raise ValueError("Powertrain bounding box is outside the given package")
        if not 0 <= self.front_steer_deg < 90 or min(self.jounce_mm, self.arch_clearance_mm) < 0:
            raise ValueError("Invalid steering, jounce or arch clearance")
        front_od, rear_od = ratios["front_tire_od_mm"], ratios["rear_tire_od_mm"]
        front_need = front_od + self.jounce_mm + self.arch_clearance_mm
        rear_need = rear_od + self.jounce_mm + self.arch_clearance_mm
        if not front_need <= self.front_arch_top_mm <= package.height_mm:
            raise ValueError("Front arch hard point does not cover the proposed tire travel envelope")
        if not rear_need <= self.rear_arch_top_mm <= package.height_mm:
            raise ValueError("Rear arch hard point does not cover the proposed tire travel envelope")
        angle = math.radians(self.front_steer_deg)
        # Conservative rectangle projection, centered on the wheel: not a
        # steering kinematics simulation or a fender collision certification.
        radius, half_tire = front_od / 2, package.front_tire_width_mm / 2
        lat_angle = min(angle, math.atan2(radius, half_tire))
        long_angle = min(angle, math.atan2(half_tire, radius))
        front_lateral_half = radius * math.sin(lat_angle) + half_tire * math.cos(lat_angle)
        front_longitudinal_half = radius * math.cos(long_angle) + half_tire * math.sin(long_angle)
        sweep_width = package.front_track_mm + 2 * front_lateral_half
        warnings = []
        if sweep_width > package.width_mm:
            warnings.append(
                "Projected front tire sweep extends beyond the nominal body width; inspect wheelhouse and steering geometry."
            )
        if self.layout in {"FR", "FF"} and self.powertrain_x_max_mm > dash:
            warnings.append(
                "The assumed front powertrain extends behind the dash hard point; verify package and firewall fit."
            )
        if self.layout in {"MR", "RR"} and self.powertrain_x_min_mm < self.h_point_x_mm:
            warnings.append(
                "The assumed rear powertrain begins ahead of the occupant H-point; inspect actual seat and bulkhead volume."
            )
        return {
            **ratios,
            "front_axle_x_mm": front,
            "rear_axle_x_mm": rear,
            "windshield_base_x_mm": dash,
            "front_wheel_center_z_mm": front_od / 2,
            "rear_wheel_center_z_mm": rear_od / 2,
            "head_top_z_mm": head_top,
            "illustrative_head_clearance_mm": self.inner_roof_z_mm - head_top,
            "front_arch_required_top_mm": front_need,
            "rear_arch_required_top_mm": rear_need,
            "front_sweep_half_width_mm": front_lateral_half,
            "front_sweep_half_length_mm": front_longitudinal_half,
            "projected_front_sweep_width_mm": sweep_width,
            "warnings": warnings,
            "note": "Bounding-envelope checks only; verify actual steering, crash, airflow, visibility and ergonomics independently.",
        }


def _read(path: Path) -> tuple[VehiclePackaging, Hardpoints]:
    path = path.resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".json" or path.stat().st_size > 64 * 1024:
        raise ValueError("Choose a local hard-point JSON of at most 64 KiB")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or set(data) != {"packaging", "hardpoints"}:
            raise ValueError("Expected packaging and hardpoints JSON objects")
        return VehiclePackaging(**data["packaging"]), Hardpoints(**data["hardpoints"])
    except (TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Malformed hard-point brief") from exc


def _svg(p: VehiclePackaging, h: Hardpoints, r: dict) -> str:
    # Use the same cartesian length scale in side and plan; no invented body
    # surface. Ground line and geometric datum are explicitly labeled.
    scale = min(960 / p.length_mm, 274 / p.height_mm, 440 / max(p.width_mm, r["projected_front_sweep_width_mm"]))
    x0, ground, plan = 105, 391, 720

    def x(v):
        return x0 + v * scale

    def z(v):
        return ground - v * scale

    def y(v):
        return plan - v * scale

    el = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1170" height="1080" viewBox="0 0 1170 1080">',
        '<rect width="100%" height="100%" fill="#f4f7fa"/>',
        '<g font-family="Arial, sans-serif" font-size="13" fill="#263343">',
        '<text x="36" y="40" font-size="26" font-weight="700">VEHICLE PACKAGE | HARD-POINT UNDERLAY</text>',
        f'<text x="36" y="65">Original {h.layout} design envelope • millimeters • side and plan share scale • nose at x=0</text>',
        '<text x="36" y="94" font-size="18" font-weight="700">SIDE VIEW — package before surfacing</text>',
        f'<rect x="{x(0)}" y="{z(p.height_mm)}" width="{p.length_mm * scale}" height="{p.height_mm * scale}" fill="none" stroke="#8b9bac" stroke-dasharray="7 5"/>',
        f'<line x1="{x(0)}" y1="{z(0)}" x2="{x(p.length_mm)}" y2="{z(0)}" stroke="#263343" stroke-width="2"/>',
        f'<line x1="{x(0)}" y1="{z(p.ground_clearance_mm)}" x2="{x(p.length_mm)}" y2="{z(p.ground_clearance_mm)}" stroke="#8796a4" stroke-dasharray="5 5"/>',
        f'<text x="{x(0)}" y="{z(p.ground_clearance_mm) - 5}">Ground clearance {p.ground_clearance_mm:g}</text>',
        f'<rect x="{x(h.powertrain_x_min_mm)}" y="{z(h.powertrain_z_max_mm)}" width="{(h.powertrain_x_max_mm - h.powertrain_x_min_mm) * scale}" height="{(h.powertrain_z_max_mm - h.powertrain_z_min_mm) * scale}" fill="#d3e5f7" stroke="#3275ae"/>',
        f'<text x="{x(h.powertrain_x_max_mm) + 10}" y="{z(h.powertrain_z_max_mm) + 16}">Powertrain bounds</text>',
        f'<line x1="{x(r["windshield_base_x_mm"])}" y1="{z(0)}" x2="{x(r["windshield_base_x_mm"])}" y2="{z(p.height_mm)}" stroke="#d08338" stroke-dasharray="5 4"/>',
        f'<text x="{x(r["windshield_base_x_mm"]) + 5}" y="{z(p.height_mm) + 15}">Dash / screen base</text>',
        f'<line x1="{x(h.h_point_x_mm)}" y1="{z(h.h_point_z_mm)}" x2="{x(h.h_point_x_mm)}" y2="{z(r["head_top_z_mm"])}" stroke="#14816f" stroke-width="2"/>',
        f'<circle cx="{x(h.h_point_x_mm)}" cy="{z(h.h_point_z_mm)}" r="5" fill="#14816f"/>',
        f'<text x="{x(h.h_point_x_mm) + 8}" y="{z(h.h_point_z_mm) - 6}">H-point</text>',
        f'<rect x="{x(h.h_point_x_mm - 130)}" y="{z(r["head_top_z_mm"])}" width="{260 * scale}" height="{220 * scale}" rx="10" fill="#d8eee6" stroke="#14816f"/>',
        f'<text x="{x(h.h_point_x_mm) + 36}" y="{z(r["head_top_z_mm"]) + 15}">Head envelope</text>',
        f'<line x1="{x(h.h_point_x_mm - 300)}" y1="{z(h.inner_roof_z_mm)}" x2="{x(h.h_point_x_mm + 500)}" y2="{z(h.inner_roof_z_mm)}" stroke="#14816f" stroke-dasharray="4 4"/>',
        f'<text x="{x(h.h_point_x_mm + 520)}" y="{z(h.inner_roof_z_mm) + 5}">Inner roof | {r["illustrative_head_clearance_mm"]:g} mm head envelope margin</text>',
    ]
    for tag, axle, od, arch in (
        ("Front", r["front_axle_x_mm"], r["front_tire_od_mm"], h.front_arch_top_mm),
        ("Rear", r["rear_axle_x_mm"], r["rear_tire_od_mm"], h.rear_arch_top_mm),
    ):
        radius = od / 2
        el.extend(
            [
                f'<circle cx="{x(axle)}" cy="{z(radius)}" r="{radius * scale}" fill="#dce4ed" stroke="#435a72" stroke-width="2"/>',
                f'<circle cx="{x(axle)}" cy="{z(radius + h.jounce_mm)}" r="{(radius + h.arch_clearance_mm) * scale}" fill="none" stroke="#d08338" stroke-dasharray="4 4"/>',
                f'<line x1="{x(axle)}" y1="{z(0)}" x2="{x(axle)}" y2="{z(arch)}" stroke="#64748b" stroke-dasharray="4 4"/>',
                f'<circle cx="{x(axle)}" cy="{z(radius)}" r="4" fill="#263343"/>',
                f'<path d="M{x(axle - radius)} {z(arch)} H{x(axle + radius)}" stroke="#14816f" fill="none"/>',
                f'<text x="{x(axle - radius)}" y="{z(arch) - 6}">{tag} arch top {arch:g}</text>',
                f'<text x="{x(axle - radius)}" y="{ground + 17}">{tag} axle • Ø{od:.1f}</text>',
            ]
        )
    el.extend(
        [
            f'<path d="M{x(0)} {ground + 35} H{x(p.length_mm)} M{x(0)} {ground + 29} V{ground + 41} M{x(p.length_mm)} {ground + 29} V{ground + 41}" stroke="#263343" fill="none"/>',
            f'<text x="{x(p.length_mm / 2) - 65}" y="{ground + 31}" font-weight="700">L {p.length_mm:g} mm</text>',
            f'<text x="{x(p.length_mm / 2) - 140}" y="{ground + 55}">Wheelbase {p.wheelbase_mm:g} | Overhangs {p.front_overhang_mm:g}/{p.rear_overhang_mm:g}</text>',
            '<text x="36" y="480" font-size="18" font-weight="700">PLAN VIEW — wheel sweep and package envelope</text>',
            f'<rect x="{x(0)}" y="{y(p.width_mm / 2)}" width="{p.length_mm * scale}" height="{p.width_mm * scale}" fill="none" stroke="#8b9bac" stroke-dasharray="7 5"/>',
            f'<line x1="{x(0)}" y1="{plan}" x2="{x(p.length_mm)}" y2="{plan}" stroke="#8b9bac" stroke-dasharray="4 4"/>',
            f'<rect x="{x(h.powertrain_x_min_mm)}" y="{y(h.powertrain_width_mm / 2)}" width="{(h.powertrain_x_max_mm - h.powertrain_x_min_mm) * scale}" height="{h.powertrain_width_mm * scale}" fill="#d3e5f7" stroke="#3275ae"/>',
            f'<text x="{x(h.powertrain_x_min_mm) + 6}" y="{plan + 5}">Powertrain</text>',
        ]
    )
    for tag, axle, od, width, track in (
        ("Front", r["front_axle_x_mm"], r["front_tire_od_mm"], p.front_tire_width_mm, p.front_track_mm),
        ("Rear", r["rear_axle_x_mm"], r["rear_tire_od_mm"], p.rear_tire_width_mm, p.rear_track_mm),
    ):
        for side in (-1, 1):
            cy = side * track / 2
            el.append(
                f'<rect x="{x(axle - od / 2)}" y="{y(cy + width / 2)}" width="{od * scale}" height="{width * scale}" rx="6" fill="#dce4ed" stroke="#435a72" stroke-width="2"/>'
            )
            if tag == "Front":
                half_w, half_l = r["front_sweep_half_width_mm"], r["front_sweep_half_length_mm"]
                el.append(
                    f'<rect x="{x(axle - half_l)}" y="{y(cy + half_w)}" width="{2 * half_l * scale}" height="{2 * half_w * scale}" fill="none" stroke="#d08338" stroke-dasharray="5 4"/>'
                )
        el.append(f'<text x="{x(axle) + (150 if tag == "Front" else -60)}" y="{plan + 7}">{tag} track {track:g}</text>')
    el.append(
        f'<text x="36" y="970">Projected front sweep width {r["projected_front_sweep_width_mm"]:.1f} mm | Nominal body {p.width_mm:g} mm | Steering input {h.front_steer_deg:g}°</text>'
    )
    for i, warning in enumerate(r["warnings"]):
        # Split long warnings deliberately; fixed strings only, never user text/XML.
        el.append(f'<text x="36" y="{990 + i * 18}" fill="#945017" font-size="12">{warning}</text>')
    el.append(
        '<text x="36" y="1065" font-size="11" fill="#526477">Illustrative design underlay, not a mechanical or roadworthiness certification. Model and verify actual geometry.</text></g></svg>'
    )
    return "\n".join(el)


def create_package_drawing(source: Path, output: Path) -> dict:
    package, hardpoints = _read(source)
    result = hardpoints.validate(package)
    if output.suffix.lower() != ".svg":
        raise ValueError("The new drawing must have an .svg extension")
    target = output.parent.resolve(strict=True) / output.name
    if target.is_symlink():
        raise FileExistsError("Choose a fresh non-symlink drawing")
    content = _svg(package, hardpoints, result)
    with target.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return {**result, "output": str(target)}
