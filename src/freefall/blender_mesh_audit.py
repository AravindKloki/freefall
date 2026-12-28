"""Read-only, bounded inspection of stored mesh geometry in trusted .blend files.

No modifier evaluation, image loading, repair, saving, or arbitrary scripts.
Counts are per mesh object (including hidden objects), not render draw calls.
"""

from __future__ import annotations

import math

MAX_MESHES = 400
MAX_WORK = 4_000_000
MAX_UV_LAYERS = 8


def _audit_object(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    edge_use = [0] * len(mesh.edges)
    for loop in mesh.loops:
        edge_use[loop.edge_index] += 1
    slots = obj.material_slots
    used_slots = {poly.material_index for poly in mesh.polygons}
    empty_material_faces = sum(
        poly.material_index >= len(slots) or slots[poly.material_index].material is None for poly in mesh.polygons
    )
    bad_geometry = thin_geometry = 0
    uv_layers = list(mesh.uv_layers)
    uv_data = [layer.data for layer in uv_layers]
    bad_uv = [0] * len(uv_layers)
    for tri in mesh.loop_triangles:
        a, b, c = (mesh.vertices[i].co for i in tri.vertices)
        # Relative shape metric, invariant under uniform local scale.
        ab, ac, bc = b - a, c - a, c - b
        longest_sq = max(ab.length_squared, ac.length_squared, bc.length_squared)
        double_area = ab.cross(ac).length
        if not math.isfinite(double_area) or not math.isfinite(longest_sq) or double_area <= 1e-12:
            bad_geometry += 1
        elif double_area / longest_sq < 0.005:
            thin_geometry += 1
        for j, layer in enumerate(uv_data):
            p, q, r = (layer[i].uv for i in tri.loops)
            determinant = (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x)
            if not math.isfinite(determinant) or abs(determinant) <= 1e-12:
                bad_uv[j] += 1
    deform = [
        mod for mod in obj.modifiers if mod.type == "ARMATURE" and mod.object is not None and mod.use_vertex_groups
    ]
    weights = None
    if len(deform) == 1:
        bones = {bone.name for bone in deform[0].object.data.bones if bone.use_deform}
        groups = {group.index for group in obj.vertex_groups if group.name in bones}
        missing = nonunit = max_influences = 0
        for vertex in mesh.vertices:
            active = [g.weight for g in vertex.groups if g.group in groups and g.weight > 0]
            if not active:
                missing += 1
            elif not math.isclose(sum(active), 1, abs_tol=1e-4):
                nonunit += 1
            max_influences = max(max_influences, len(active))
        weights = {
            "unweighted_vertices": missing,
            "nonunit_weight_vertices": nonunit,
            "max_influences": max_influences,
            "deform_bones": len(bones),
        }
    return {
        "name": obj.name,
        "mesh": mesh.name,
        "hidden_render": bool(obj.hide_render),
        "vertices": len(mesh.vertices),
        "triangles": len(mesh.loop_triangles),
        "degenerate_triangles": bad_geometry,
        "very_thin_triangles": thin_geometry,
        "boundary_edges": edge_use.count(1),
        "loose_edges": edge_use.count(0),
        "edges_with_more_than_two_faces": sum(v > 2 for v in edge_use),
        "material_slots": len(slots),
        "used_material_indices": len(used_slots),
        "faces_without_material": empty_material_faces,
        "uv_layers": [{"name": layer.name, "degenerate_triangles": count} for layer, count in zip(uv_layers, bad_uv)],
        "modifiers_not_evaluated": len(obj.modifiers),
        "armature_weight_check": weights,
    }


def inspect(object_name: str = "") -> dict:
    import bpy

    scene = bpy.context.scene
    if object_name:
        obj = scene.objects.get(object_name)
        if obj is None or obj.type != "MESH":
            raise ValueError("Choose an exact mesh object in the active scene")
        objects = [obj]
    else:
        objects = sorted((obj for obj in scene.objects if obj.type == "MESH"), key=lambda obj: obj.name)
    if not objects:
        raise ValueError("No mesh objects in the requested scope")
    if len(objects) > MAX_MESHES:
        raise ValueError("Audit scope exceeds 400 meshes; select a single mesh")
    work = 0
    for obj in objects:
        mesh = obj.data
        if len(mesh.uv_layers) > MAX_UV_LAYERS:
            raise ValueError("Audit supports up to eight UV layers per mesh")
        work += len(mesh.vertices) + len(mesh.edges) + len(mesh.loops) * (1 + len(mesh.uv_layers))
        if work > MAX_WORK:
            raise ValueError("Audit scope exceeds work limit; choose a smaller mesh scope")
    rows = [_audit_object(obj) for obj in objects]
    unique = {}
    for obj, row in zip(objects, rows):
        unique[obj.data.as_pointer()] = row["triangles"]
    return {
        "blender_version": bpy.app.version_string,
        "scope": "one mesh object" if object_name else "all active-scene mesh objects including hidden LODs",
        "measurement": "stored mesh geometry before modifiers; no collection instances or render cost estimates",
        "mesh_objects": len(rows),
        "unique_mesh_triangles": sum(unique.values()),
        "object_triangles": sum(row["triangles"] for row in rows),
        "objects": rows,
        "limitations": [
            "Boundary edges and thin triangles can be intentional; inspect their location and visual result.",
            "Geometry threshold: local double-area <= 1e-12; thin threshold: double-area / longest edge squared < 0.005.",
            "UV degeneracy does not measure overlap, seams, distortion, texel density or texture quality.",
            "Weights are checked only for a single vertex-group armature; not a deformation or engine test.",
            "No surface continuity, self-intersection, modifier output, visual realism or Unreal performance certification.",
        ],
    }
