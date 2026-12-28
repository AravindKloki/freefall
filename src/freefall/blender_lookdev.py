"""Create a verified look-development copy using only explicit native Blender operations."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from . import blender_workflow as bw
from . import youtube_workflow as yt


def _fields(value, names, label):
    if not isinstance(value, dict) or set(value) != set(names.split()):
        raise ValueError(f"Unexpected {label} fields")


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value.encode("utf-8")) > 60 or not value.isprintable():
        raise ValueError("Use a printable exact Blender name of at most 60 UTF-8 bytes")
    return value


def _number(value, low, high):
    if type(value) not in (float, int) or not low <= value <= high or not math.isfinite(value):
        raise ValueError("Look-development numeric value out of bounds")
    return value


def _vector(value, low, high):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected three explicit numeric coordinates")
    return [_number(v, low, high) for v in value]


def _pose(row):
    _vector(row["location"], -10000, 10000)
    _vector(row["target"], -10000, 10000)
    if math.dist(row["location"], row["target"]) < 0.01:
        raise ValueError("Camera/light target must differ from its position")


def read_plan(path: Path):
    with path.resolve(strict=True).open("rb") as f:
        raw = f.read(16385)
    if len(raw) > 16384:
        raise ValueError("Look-development plan exceeds 16 KiB")
    plan = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    _fields(plan, "version materials lights camera world", "look-development plan")
    if type(plan["version"]) is not int or plan["version"] != 1:
        raise ValueError("Unsupported look-development plan version")
    mats, lights = plan["materials"], plan["lights"]
    if not isinstance(mats, list) or len(mats) > 8 or not isinstance(lights, list) or len(lights) > 4:
        raise ValueError("Choose at most eight materials and four area lights")
    if not mats and not lights and plan["camera"] is None and plan["world"] is None:
        raise ValueError("Choose at least one look-development operation")
    targets = set()
    new = []
    for row in mats:
        _fields(row, "object name color metallic roughness", "material")
        target = _name(row["object"])
        if target in targets:
            raise ValueError("Duplicate target mesh")
        targets.add(target)
        new.append(_name(row["name"]))
        _vector(row["color"], 0, 1)
        _number(row["metallic"], 0, 1)
        _number(row["roughness"], 0.02, 1)
    for row in lights:
        _fields(row, "name location target color power size", "area light")
        new.append(_name(row["name"]))
        _pose(row)
        _vector(row["color"], 0, 1)
        _number(row["power"], 1, 100000)
        _number(row["size"], 0.05, 200)
    camera = plan["camera"]
    if camera is not None:
        _fields(camera, "name location target lens_mm", "camera")
        new.append(_name(camera["name"]))
        _pose(camera)
        _number(camera["lens_mm"], 18, 200)
    world = plan["world"]
    if world is not None:
        _fields(world, "name color strength", "world")
        new.append(_name(world["name"]))
        _vector(world["color"], 0, 1)
        _number(world["strength"], 0, 5)
    if len(new) != len(set(new)) or targets.intersection(new):
        raise ValueError("New Blender names must be distinct from each other and targets")
    return plan, hashlib.sha256(raw).hexdigest()


def _close(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b))
    if type(a) in (float, int) and type(b) in (float, int):
        return math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-5)
    return a == b


def verify(plan, before, after):
    initial, final = before["objects"], after["objects"]
    adds = {x["name"] for x in plan["lights"]}
    if plan["camera"]:
        adds.add(plan["camera"]["name"])
    targets = {m["object"] for m in plan["materials"]}
    if set(final) != set(initial) | adds or before["scene"] != after["scene"]:
        raise RuntimeError("Unexpected scene object changes")
    for name, row in initial.items():
        observed = final[name]
        for field in ("type", "matrix_world", "hidden_render"):
            if not _close(row[field], observed[field]):
                raise RuntimeError("Existing object changed unexpectedly")
        if name not in targets and (row["data"] != observed["data"] or row["materials"] != observed["materials"]):
            raise RuntimeError("Unselected object has changed data or material slots")
    for row in plan["materials"]:
        name = row["object"]
        actual = after["material_checks"][name]
        if (
            before["geometry"][name] != after["geometry"][name]
            or final[name]["materials"] != [row["name"]]
            or actual["name"] != row["name"]
            or not actual["all_faces_zero"]
            or not actual["connected"]
            or not _close(actual["color"], row["color"])
            or not _close(actual["metallic"], row["metallic"])
            or not _close(actual["roughness"], row["roughness"])
        ):
            raise RuntimeError("Reopened material or mesh identity differs from approved recipe")
    for row in plan["lights"]:
        actual = after["lights"][row["name"]]
        if (
            actual["type"] != "AREA"
            or not all(_close(actual[f], row[f]) for f in ("location", "color", "power", "size"))
            or actual["aim_dot"] < 0.99999
        ):
            raise RuntimeError("Reopened area light differs from approved recipe")
    camera = plan["camera"]
    if camera:
        actual = after["camera_check"]
        if (
            after["camera"] != camera["name"]
            or actual["type"] != "PERSP"
            or not _close(actual["location"], camera["location"])
            or not _close(actual["lens_mm"], camera["lens_mm"])
            or actual["aim_dot"] < 0.99999
        ):
            raise RuntimeError("Reopened camera differs from approved recipe")
    elif after["camera"] != before["camera"]:
        raise RuntimeError("Unselected scene camera changed")
    world = plan["world"]
    if world:
        actual = after["world_check"]
        if (
            after["world"] != world["name"]
            or not actual["connected"]
            or not _close(actual["color"], world["color"])
            or not _close(actual["strength"], world["strength"])
        ):
            raise RuntimeError("Reopened world differs from approved recipe")
    elif after["world"] != before["world"]:
        raise RuntimeError("Unselected scene world changed")


def create_copy(
    exe: Path, source: Path, plan_path: Path, output: Path, *, expected_plan_sha256=None, expected_source_sha256=None
):
    plan, digest = read_plan(plan_path)
    if expected_plan_sha256 is not None and digest != expected_plan_sha256:
        raise ValueError("Look-development plan changed after review")
    source, output = bw._existing_blend(source), bw.new_blend_path(output)
    before_digest = bw._digest(source)
    if expected_source_sha256 is not None and expected_source_sha256 != before_digest:
        raise ValueError("Blender source changed after review")
    data = json.dumps(plan, ensure_ascii=True, allow_nan=False)
    fd, name = tempfile.mkstemp(prefix=".freefall-lookdev-", suffix=".blend", dir=output.parent)
    os.close(fd)
    staged = Path(name)
    try:
        before = bw._run(exe, source, "lookdev-copy", data, str(staged), timeout=120)
        after = bw._run(exe, staged, "lookdev-inspect", data, timeout=120)
        verify(plan, before, after)
        if bw._digest(source) != before_digest:
            raise RuntimeError("Source changed; no look-development copy published")
        result_digest = bw._digest(staged)
        os.link(staged, output)
    finally:
        staged.unlink(missing_ok=True)
    return dict(
        output=str(output),
        verified=True,
        source_sha256=before_digest,
        plan_sha256=digest,
        output_sha256=result_digest,
        material_checks=after["material_checks"],
        lights=after["lights"],
        camera=after["camera_check"],
        world=after["world_check"],
        untouched_objects=len(before["objects"]) - len(plan["materials"]),
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confirm", choices=["CREATE"], required=True)
    args = parser.parse_args()
    print(json.dumps(create_copy(args.blender, args.source, args.plan, args.output), indent=2))


if __name__ == "__main__":
    main()
