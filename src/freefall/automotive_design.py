"""Scoped automotive design guidance and deterministic packaging validation.

Never grants tool permissions or turns a prompt into executable Blender code.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

# Only the user's current task may select this guidance; never app/screen text.
_EXPLICIT = re.compile(r"^\s*automotive[- ]design\s*:", re.I)
_ACTION = re.compile(
    r"\b(design|model|build|create|refine|sculpt|detail|retopologi[sz]e|optimi[sz]e|benchmark)\b", re.I
)
_VEHICLE = re.compile(r"\b(automotive|vehicles?|cars?|coupe|sedan|suv|hypercar|supercar|roadster|muscle car)\b", re.I)
_ASSET = re.compile(
    r"\b(3d|mesh|asset|model(?:ing|ling)?|blender|unreal|blueprint|silhouette|concept|surfacing|topology)\b", re.I
)

GUIDANCE = """Automotive design skill (project guidance; does not change permissions or selected mode; Guide/dry-run remain guidance or preview only):
1. CONCEPT_FUSION: Establish class, era, FR/MR/RR/EV layout, realism 1 production-plausible / 2 halo / 3 concept. Learn ratios and surfacing principles from references; keep original design, no copied badges or proprietary panels. Define length, width, height, wheelbase, tracks, tires, overhangs, ground clearance and dash-to-axle/H-point in mm before detail. Verify envelope, arch clearance, panel gaps and visibility assumptions.
2. 3D_MODELING_BRIEF: Shape crowned surfaces, DLO/tumblehome, shoulder/catwalk, character lines, DRG/front, rear/deck and roof taper. Plan separate hood/doors/trunk/bumpers, wheel-arch lips, glazing thickness and pivots. Detail intake/brake airflow intent, interior/HMI, PBR paint/glass/rubber/trim and original textures; do not assert regulatory, aerodynamic or crash validation. Use native app interfaces only where supported; preserve the original and verify actual results.
3. VISUAL_PROMPT_FORGE: For mesh requests create and inspect actual geometry, not only a concept picture. Render front/left/rear/right at consistent scale plus three-quarter view. Benchmark instantiated triangles, material primitives, textures, UV/geometry defects, wheel/panel pivots, rig/LODs, collision, and export/reimport. Compare under the same lighting/camera; report real visual gaps. Do not claim Unreal production readiness until engine import and gameplay/performance are verified.
"""


def automotive_task(task: str) -> bool:
    """Select explicitly scoped or recognizable automotive asset-design tasks."""
    return bool(_EXPLICIT.search(task) or (_ACTION.search(task) and _VEHICLE.search(task) and _ASSET.search(task)))


def automotive_guidance(task: str) -> str:
    return GUIDANCE if automotive_task(task) else ""


@dataclass(frozen=True)
class VehiclePackaging:
    """A metric design envelope, not a roadworthiness or performance certification."""

    length_mm: float
    width_mm: float  # body width without mirrors
    height_mm: float
    wheelbase_mm: float
    front_overhang_mm: float
    rear_overhang_mm: float
    front_track_mm: float
    rear_track_mm: float
    front_tire_width_mm: float
    rear_tire_width_mm: float
    front_aspect_percent: float
    rear_aspect_percent: float
    front_rim_mm: float
    rear_rim_mm: float
    ground_clearance_mm: float

    def validate(self) -> dict[str, float]:
        vals = vars(self)
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in vals.values()):
            raise ValueError("Packaging dimensions must be finite positive metric quantities")
        if not math.isclose(
            self.length_mm, self.wheelbase_mm + self.front_overhang_mm + self.rear_overhang_mm, abs_tol=1.0
        ):
            raise ValueError("Length must equal wheelbase plus front and rear overhangs within 1 mm")
        for track, tire in (
            (self.front_track_mm, self.front_tire_width_mm),
            (self.rear_track_mm, self.rear_tire_width_mm),
        ):
            if track + tire > self.width_mm:
                raise ValueError("Tire outer envelope exceeds the stated body width")
        if not (10 <= self.front_aspect_percent <= 100 and 10 <= self.rear_aspect_percent <= 100):
            raise ValueError("Tire aspect ratio must be entered as a percentage")
        front_od = self.front_rim_mm + 2 * self.front_tire_width_mm * self.front_aspect_percent / 100
        rear_od = self.rear_rim_mm + 2 * self.rear_tire_width_mm * self.rear_aspect_percent / 100
        if max(front_od, rear_od) >= self.height_mm:
            raise ValueError("Tire outside diameter exceeds vehicle height")
        if self.ground_clearance_mm >= self.height_mm:
            raise ValueError("Ground clearance must be below vehicle height")
        return {
            "front_tire_od_mm": front_od,
            "ground_clearance_to_front_radius": self.ground_clearance_mm / (front_od / 2),
            "rear_tire_od_mm": rear_od,
            "wheelbase_to_length": self.wheelbase_mm / self.length_mm,
            "height_to_length": self.height_mm / self.length_mm,
            "front_track_to_width": self.front_track_mm / self.width_mm,
            "rear_track_to_width": self.rear_track_mm / self.width_mm,
            "front_overhang_to_length": self.front_overhang_mm / self.length_mm,
            "rear_overhang_to_length": self.rear_overhang_mm / self.length_mm,
        }


def validate_packaging_file(path: Path) -> dict[str, float]:
    """Validate a local metric JSON brief without writing or following references."""
    path = path.resolve(strict=True)
    if path.suffix.lower() != ".json" or not path.is_file() or path.stat().st_size > 64 * 1024:
        raise ValueError("Choose a local packaging JSON of at most 64 KiB")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Packaging JSON must be an object")
        package = VehiclePackaging(**data)
    except (TypeError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("Invalid packaging JSON or unexpected fields") from exc
    return package.validate()
