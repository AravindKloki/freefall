"""Read-only, bounded GLB metadata benchmark; never imports or runs asset code.

This counts declared triangles and scene instances. It does not validate binary
vertices, visual fidelity, topology, licensing or engine runtime behavior.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

MAX_FILE = 256 * 1024 * 1024
MAX_JSON = 8 * 1024 * 1024
MAX_ITEMS = 100_000


def _array(data: dict, name: str) -> list:
    values = data.get(name, [])
    if not isinstance(values, list) or len(values) > MAX_ITEMS:
        raise ValueError(f"Invalid or oversized {name} array")
    return values


def _index(items: list, idx: int, name: str):
    if type(idx) is not int or idx < 0 or idx >= len(items):
        raise ValueError(f"Invalid {name} index")
    return items[idx]


def load_glb_metadata(path: Path) -> dict:
    """Read and validate the GLB header and JSON chunk, not the binary payload."""
    path = path.resolve(strict=True)
    size = path.stat().st_size
    if path.suffix.lower() != ".glb" or not path.is_file() or not 20 <= size <= MAX_FILE:
        raise ValueError("Choose a GLB file between 20 bytes and 256 MiB")
    with path.open("rb") as f:
        magic, version, declared = struct.unpack("<4sII", f.read(12))
        if magic != b"glTF" or version != 2 or declared != size:
            raise ValueError("Invalid GLB 2 header or file length")
        length, kind = struct.unpack("<I4s", f.read(8))
        if kind != b"JSON" or not 0 < length <= MAX_JSON or length % 4 or 20 + length > size:
            raise ValueError("Invalid, unaligned or oversized GLB JSON chunk")
        try:
            data = json.loads(f.read(length).decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ValueError("Invalid GLB JSON metadata") from exc
        # Validate chunk boundaries without reading binary data.
        offset = 20 + length
        while offset < size:
            if size - offset < 8:
                raise ValueError("Truncated GLB chunk header")
            chunk_size, _ = struct.unpack("<I4s", f.read(8))
            if chunk_size % 4 or offset + 8 + chunk_size > size:
                raise ValueError("Invalid GLB chunk length")
            f.seek(chunk_size, 1)
            offset += 8 + chunk_size
    if not isinstance(data, dict) or not isinstance(data.get("asset"), dict) or data["asset"].get("version") != "2.0":
        raise ValueError("Missing GLB 2 asset metadata")
    return data


def _reject_constant(value):
    raise ValueError(f"Invalid JSON numeric constant {value}")


def benchmark_glb(path: Path) -> dict:
    data = load_glb_metadata(path)
    meshes, nodes, scenes, accessors = (_array(data, k) for k in ("meshes", "nodes", "scenes", "accessors"))
    materials, images, textures, skins, anims = (
        _array(data, k) for k in ("materials", "images", "textures", "skins", "animations")
    )
    buffers = _array(data, "buffers")
    for arr in (meshes, nodes, scenes, accessors, materials, images, textures, skins, anims, buffers):
        if any(not isinstance(item, dict) for item in arr):
            raise ValueError("GLB metadata array contains a non-object")
    counts, primitives, attrs = [], [], set()
    used_materials = set()
    for mesh in meshes:
        mesh_tris = 0
        ps = _array(mesh, "primitives")
        primitives.append(len(ps))
        for p in ps:
            if not isinstance(p, dict) or not isinstance(p.get("attributes"), dict):
                raise ValueError("Malformed primitive")
            attributes = p["attributes"]
            attrs.update(attributes)
            accessor = _index(accessors, p.get("indices", attributes.get("POSITION")), "accessor")
            count = accessor.get("count")
            if type(count) is not int or not 0 <= count <= 100_000_000:
                raise ValueError("Invalid accessor count")
            mode = p.get("mode", 4)
            if type(mode) is not int or mode not in range(7):
                raise ValueError("Invalid primitive mode")
            if mode == 4:
                if count % 3:
                    raise ValueError("Triangle index count is not divisible by three")
                mesh_tris += count // 3
            elif mode in (5, 6):
                mesh_tris += max(0, count - 2)
            if "material" in p:
                _index(materials, p["material"], "material")
                used_materials.add(p["material"])
        counts.append(mesh_tris)
    if scenes:
        roots = _array(_index(scenes, data.get("scene", 0), "scene"), "nodes")
    else:
        children = {child for n in nodes for child in _array(n, "children") if type(child) is int}
        roots = [i for i in range(len(nodes)) if i not in children]
    seen: set[int] = set()
    stack = list(roots)
    scene_meshes = []
    while stack:
        idx = stack.pop()
        node = _index(nodes, idx, "node")
        if idx in seen:
            raise ValueError("GLB scene has a repeated or cyclic node")
        seen.add(idx)
        if "mesh" in node:
            mi = node["mesh"]
            _index(meshes, mi, "mesh")
            scene_meshes.append(mi)
        stack.extend(_array(node, "children"))
    if nodes and not seen:
        raise ValueError("No valid root nodes in the GLB scene")
    # External paths are counted only; never read or fetch a URI.
    external = sum(
        isinstance(item.get("uri"), str) and not item["uri"].startswith("data:") for item in [*buffers, *images]
    )
    return {
        "asset_version": data["asset"]["version"],
        "declared_unique_meshes": len(meshes),
        "active_scene_mesh_instances": len(scene_meshes),
        "unique_triangles": sum(counts),
        "active_scene_triangles": sum(counts[i] for i in scene_meshes),
        "unique_primitives": sum(primitives),
        "active_scene_primitives": sum(primitives[i] for i in scene_meshes),
        "material_slots": len(materials),
        "used_material_slots": len(used_materials),
        "image_count": len(images),
        "texture_count": len(textures),
        "skin_count": len(skins),
        "animation_count": len(anims),
        "external_resource_count": external,
        "has_uv0": "TEXCOORD_0" in attrs,
        "has_normals": "NORMAL" in attrs,
        "has_vertex_colors": "COLOR_0" in attrs,
        "has_tangents": "TANGENT" in attrs,
        "note": "Metadata counts only; binary geometry and visual quality require actual import checks.",
    }
