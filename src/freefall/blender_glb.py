"""Native, selected static mesh GLB export with independent Blender reimport."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

from . import blender_workflow as bw
from . import glb_benchmark as gb
from . import youtube_workflow as yt


def read_plan(path: Path):
    with path.resolve(strict=True).open("rb") as f:
        raw = f.read(8193)
    if len(raw) > 8192:
        raise ValueError("Static export plan exceeds 8 KiB")
    p = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    if not isinstance(p, dict) or set(p) != {"version", "objects", "metres_per_unit"}:
        raise ValueError("Unexpected static export fields")
    if type(p["version"]) is not int or p["version"] != 1:
        raise ValueError("Unsupported static export version")
    names = p["objects"]
    if not isinstance(names, list) or not 1 <= len(names) <= 16:
        raise ValueError("Select 1–16 explicit mesh names")
    if any(
        not isinstance(n, str) or not n.strip() or not n.isprintable() or len(n.encode("utf-8")) > 60 for n in names
    ):
        raise ValueError("Select exact local mesh names")
    if len(names) != len(set(names)):
        raise ValueError("Duplicate selected mesh")
    scale = p["metres_per_unit"]
    if type(scale) not in (int, float) or not 0.0001 <= scale <= 100 or not math.isfinite(scale):
        raise ValueError("Declare a valid metres-per-Blender-unit scale")
    return p, hashlib.sha256(raw).hexdigest()


def verify_container(path, names):
    metadata = gb.load_glb_metadata(path)
    report = gb.benchmark_glb(path)
    if (
        report["external_resource_count"]
        or report["skin_count"]
        or report["animation_count"]
        or report["active_scene_mesh_instances"] != len(names)
        or metadata.get("cameras")
        or metadata.get("extensionsRequired")
    ):
        raise ValueError("Export contains unexpected scene features or external resources")
    nodes = metadata.get("nodes", [])
    if (
        len(nodes) != len(names)
        or {n.get("name") for n in nodes} != set(names)
        or any("mesh" not in n or n.get("children") for n in nodes)
    ):
        raise ValueError("GLB does not contain exactly the selected flat mesh nodes")
    if any("uri" in item for item in metadata.get("buffers", []) + metadata.get("images", [])):
        raise ValueError("GLB must embed all buffers and images without URIs")
    if any(
        img.get("mimeType") not in {"image/png", "image/jpeg"} or "bufferView" not in img
        for img in metadata.get("images", [])
    ):
        raise ValueError("GLB contains an unexpected image encoding")
    if any(p.get("mode", 4) != 4 for m in metadata.get("meshes", []) for p in m.get("primitives", [])):
        raise ValueError("Expected triangles only")
    return report


def _close(a, b, *, tol=2e-5):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_close(x, y, tol=tol) for x, y in zip(a, b))
    return math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def verify_roundtrip(before, after):
    if set(before["objects"]) != set(after["objects"]):
        raise RuntimeError("GLB reimport has missing or additional objects")
    for name, row in before["objects"].items():
        got = after["objects"][name]
        if (
            row["triangles"] != got["triangles"]
            or row["uv_sets"] != got["uv_sets"]
            or not _close(row["uv_stats"], got["uv_stats"])
            or row["material_triangles"] != got["material_triangles"]
            or not _close(row["bounds"], got["bounds"])
            or not _close(row["pivot"], got["pivot"])
            or not _close(row["area"], got["area"])
            or not _close(row["centroid_mean"], got["centroid_mean"])
        ):
            raise RuntimeError(f"GLB reimport geometry or material assignment mismatch: {name}")
    if set(before["materials"]) != set(after["materials"]):
        raise RuntimeError("GLB reimport has different used material names")
    for name, row in before["materials"].items():
        got = after["materials"][name]
        if (
            row["texture_size"] != got["texture_size"]
            or not _close(row["metallic"], got["metallic"])
            or not _close(row["roughness"], got["roughness"])
            or (row["texture_size"] is None and not _close(row["base_color"], got["base_color"]))
        ):
            raise RuntimeError("GLB reimport PBR material mismatch")


def export(
    exe: Path, source: Path, plan_file: Path, output: Path, *, expected_plan_sha256=None, expected_source_sha256=None
):
    plan, digest = read_plan(plan_file)
    if expected_plan_sha256 is not None and digest != expected_plan_sha256:
        raise ValueError("Export plan changed after review")
    source = bw._existing_blend(source)
    original = bw._digest(source)
    if expected_source_sha256 is not None and original != expected_source_sha256:
        raise ValueError("Blender source changed after review")
    if output.suffix.lower() != ".glb":
        raise ValueError("Choose a fresh .glb output path")
    output = output.parent.resolve(strict=True) / output.name
    if output.exists() or output.is_symlink():
        raise FileExistsError("Choose a new GLB destination")
    fd, name = tempfile.mkstemp(prefix=".freefall-static-", suffix=".glb", dir=output.parent)
    os.close(fd)
    stage = Path(name)
    try:
        before = bw._run(exe, source, "static-glb-export", json.dumps(plan), str(stage), timeout=180)
        meta = verify_container(stage, plan["objects"])
        after = bw._run(exe, None, "static-glb-import", str(stage), timeout=120)
        verify_roundtrip(before, after)
        if meta["active_scene_triangles"] != sum(r["triangles"] for r in before["objects"].values()):
            raise RuntimeError("GLB metadata triangle count differs from native mesh report")
        if bw._digest(source) != original:
            raise RuntimeError("Original project changed; no export published")
        sha256 = bw._digest(stage)
        size = stage.stat().st_size
        os.link(stage, output)
    finally:
        stage.unlink(missing_ok=True)
    return dict(
        verified=True,
        output=str(output),
        sha256=sha256,
        bytes=size,
        source_sha256=original,
        plan_sha256=digest,
        metres_per_unit=plan["metres_per_unit"],
        metadata=meta,
        source_geometry=before,
        reimport=after,
        target_engine_verified=False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confirm", choices=["EXPORT"], required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.blender, args.source, args.plan, args.output), indent=2))


if __name__ == "__main__":
    main()
