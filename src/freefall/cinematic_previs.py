"""Inert camera-first reference planning for original, rights-reviewed projects.

Compile only bounded camera transform data for the existing Blender copy
workflow. No arbitrary code, Blender execution, external calls, uploads or
credit spending. Visual generation is an optional separately approved step.
"""

from __future__ import annotations

import math

from .creative_training import _fields, _id, _int, _sha, _text, digest

MOVES = {"static", "dolly", "truck", "orbit", "crane", "pan", "tilt", "tracking"}


def _vector(value):
    if (
        not isinstance(value, list)
        or len(value) != 3
        or any(type(v) not in (int, float) or not math.isfinite(v) or not -10000 <= v <= 10000 for v in value)
    ):
        raise ValueError("Supply bounded three-dimensional coordinates")
    return tuple(float(v) for v in value)


def _cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a):
    norm = math.sqrt(sum(v * v for v in a))
    if norm < 1e-5:
        raise ValueError("Degenerate camera position/target or vertical camera up axis")
    return tuple(v / norm for v in a)


def look_at_degrees(position, target):
    # Blender camera: local -Z aims at target; local Y is up relative to
    # world Z. Avoid singular top-down axis instead of guessing roll.
    z = _unit(tuple(p - t for p, t in zip(position, target)))
    x = _unit(_cross((0, 0, 1), z))
    y = _cross(z, x)
    pitch = math.asin(max(-1, min(1, -x[2])))
    roll = math.atan2(y[2], z[2])
    yaw = math.atan2(x[1], x[0])
    return [round(math.degrees(v), 7) for v in (roll, pitch, yaw)]


def review(plan):
    _fields(plan, "schema title fps frames aspect shots subjects style_reference", "camera previs")
    if (
        type(plan["schema"]) is not int
        or plan["schema"] != 1
        or type(plan["fps"]) is not int
        or plan["fps"] not in (30, 60)
    ):
        raise ValueError("Use a supported native scene timebase")
    fps = plan["fps"]
    total = _int(plan["frames"], fps * 4, fps * 30, "previs duration")
    if plan["aspect"] not in ("16:9", "9:16"):
        raise ValueError("Choose portrait or landscape")
    _text(plan["title"], 120, "title")
    _text(plan["style_reference"], 400, "original visual style direction")
    if not isinstance(plan["subjects"], list) or not 1 <= len(plan["subjects"]) <= 8:
        raise ValueError("Provide 1–8 original subject descriptions")
    subjects = {}
    for item in plan["subjects"]:
        _fields(item, "id description color", "subject")
        key = _id(item["id"])
        if key in subjects:
            raise ValueError("Duplicate subject ID")
        _text(item["description"], 160, "subject description")
        if item["color"] not in (
            "red",
            "green",
            "blue",
            "yellow",
            "white",
            "black",
            "orange",
            "purple",
            "teal",
            "gray",
        ):
            raise ValueError("Choose a consistent blocking color")
        subjects[key] = item
    if not isinstance(plan["shots"], list) or not 1 <= len(plan["shots"]) <= 8:
        raise ValueError("Provide one to eight original shot plans")
    transforms = []
    prior_end = 0
    camera_ids = set()
    for shot in plan["shots"]:
        _fields(shot, "camera_id start_frame end_frame lens_mm move subject_ids action keyframes", "shot")
        name = _id(shot["camera_id"])
        if name in camera_ids:
            raise ValueError("Use a distinct camera for each shot")
        camera_ids.add(name)
        start = _int(shot["start_frame"], prior_end, prior_end, "shot start")
        end = _int(shot["end_frame"], start + fps // 2, total, "shot end")
        prior_end = end
        lens = _int(shot["lens_mm"], 18, 100, "lens focal length")
        if shot["move"] not in MOVES:
            raise ValueError("Unsupported camera motion")
        ids = shot["subject_ids"]
        if (
            not isinstance(ids, list)
            or not ids
            or len(ids) > 8
            or len(set(ids)) != len(ids)
            or not set(ids) <= set(subjects)
        ):
            raise ValueError("Refer to explicit original subjects")
        _text(shot["action"], 400, "visible action")
        keys = shot["keyframes"]
        if not isinstance(keys, list) or not 2 <= len(keys) <= 12:
            raise ValueError("Use 2–12 camera keys spanning each shot")
        frames = []
        last = start - 1
        last_rotation = None
        for key in keys:
            _fields(key, "frame position target", "camera key")
            f = _int(key["frame"], last + 1, end - 1, "camera key frame")
            last = f
            a, b = _vector(key["position"]), _vector(key["target"])
            rot = look_at_degrees(a, b)
            # Unwrap each Euler angle along the shortest path before linear
            # interpolation. Keep intent explicit; not guaranteed tracking.
            if last_rotation is not None:
                rot = [round(old + (new - old + 180) % 360 - 180, 7) for old, new in zip(last_rotation, rot)]
            last_rotation = rot
            frames.append(dict(frame=f + 1, location=list(a), rotation_degrees=rot, scale=[1, 1, 1]))
        if frames[0]["frame"] != start + 1 or frames[-1]["frame"] != end:
            raise ValueError("Camera keys must span the complete shot")
        transforms.append(
            {
                "camera_id": name,
                "lens_mm": lens,
                "marker_frame": start + 1,
                "transform_plan": {"version": 1, "object": name, "interpolation": "LINEAR", "keys": frames},
            }
        )
    if prior_end != total:
        raise ValueError("Camera shots must cover the complete planned timeline")
    return {
        "plan_sha256": digest(plan),
        "frames": total,
        "fps": fps,
        "aspect": plan["aspect"],
        "camera_plans": transforms,
        "previs_built": False,
        "rendered": False,
        "reference_uploaded": False,
        "note": "Review camera framing, lens configuration and subject blocking before applying plans to an editable Blender copy.",
    }


def reference_handoff(plan, reference):
    checked = review(plan)
    _fields(reference, "asset_sha256 rights asset_description", "reviewed reference")
    sha = _sha(reference["asset_sha256"])
    if reference["rights"] not in ("owned", "licensed"):
        raise ValueError("Use an authorized original or licensed reference")
    _text(reference["asset_description"], 200, "reference description")
    seconds = checked["frames"] / checked["fps"]
    if not seconds.is_integer():
        raise ValueError("Reference model expects a whole-second duration")
    # Intent only; never include external URLs, credentials, arbitrary local
    # paths or model-generated media IDs.
    return {
        "provider": "Higgsfield",
        "model": "seedance_2_5",
        "mode": "omni_reference",
        "reference_role": "video_references",
        "reference_sha256": sha,
        "duration": int(seconds),
        "aspect_ratio": checked["aspect"],
        "resolution": "1080p",
        "generate_audio": False,
        "camera_plan_sha256": checked["plan_sha256"],
        "subject_descriptions": plan["subjects"],
        "style_direction": plan["style_reference"],
        "shot_intents": [
            {
                "start_frame": s["start_frame"],
                "end_frame": s["end_frame"],
                "action": s["action"],
                "camera_move": s["move"],
                "lens_mm": s["lens_mm"],
            }
            for s in plan["shots"]
        ],
        "requires_reference_review_and_account_authorization": True,
        "submitted": False,
        "note": "Reference-guided generation does not guarantee exact camera motion or native 60fps. Verify separately.",
    }
