"""Native original Ardent GT asset preparation, with wheel and body-panel rig.

Preserves authored texture UVs, builds a separate packed UV layer, and checks
the actual mesh and poses. Unreal runtime acceptance is separate.
"""

from __future__ import annotations

import math
import struct

import bmesh
import bpy
from mathutils import Matrix, Vector

from ardent_package import PACKAGING
from blender_vehicle_prep import _clean_triangles, _collection, _move, _select

COLLECTION = "ARDENT_GT"
RIG = "ArdentGT_Rig"
WHEELS = ("Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR")
PANELS = ("Hood", "Trunk", "Door_L", "Door_R")
BONES = ("root", *WHEELS, *PANELS)
LODS = ("ArdentGT_LOD0", "ArdentGT_LOD1", "ArdentGT_LOD2")


def _triangles(data):
    data.calc_loop_triangles()
    return len(data.loop_triangles)


def _texture_uv(data):
    layer = data.uv_layers.get("UVMap")
    if layer:
        layer.active_render = True
        return
    # Constant-material parts still get a finite UV0; textured parts already
    # carry the original authored projection from the generator.
    if data.uv_layers:
        data.uv_layers[0].name = "UVMap"
        data.uv_layers[0].active_render = True
        return
    uv = data.uv_layers.new(name="UVMap")
    v = [v.co for v in data.vertices]
    ext = [max(co[i] for co in v) - min(co[i] for co in v) for i in range(3)]
    a, b = sorted(range(3), key=lambda i: ext[i], reverse=True)[:2]
    amin, bmin = min(co[a] for co in v), min(co[b] for co in v)
    for l in data.loops:
        co = v[l.vertex_index]
        uv.data[l.index].uv = ((co[a] - amin) / max(ext[a], 1e-8), (co[b] - bmin) / max(ext[b], 1e-8))
    uv.active_render = True


def _pack(ob):
    data = ob.data
    if layer := data.uv_layers.get("UV1_Packed"):
        data.uv_layers.remove(layer)
    data.uv_layers.new(name="UV1_Packed")
    data.uv_layers.active_index = len(data.uv_layers) - 1
    _select([ob], ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.002)
    bpy.ops.object.mode_set(mode="OBJECT")
    # Explicitly preserve existing PBR texture projection for export.
    data.uv_layers["UVMap"].active_render = True
    data.uv_layers.active_index = 0


def _uv_determinant(coords):
    (ax, ay), (bx, by), (cx, cy) = coords
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _float32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def _collapsed(coords):
    if any(not math.isfinite(v) for uv in coords for v in uv):
        return True
    # glTF stores float32 UVs with inverted V; near-coincident values
    # can collapse when 1 - V is rounded then inverted on import.
    flipped = [(x, _float32(1.0 - _float32(1.0 - y))) for x, y in coords]
    return min(abs(_uv_determinant(coords)), abs(_uv_determinant(flipped))) <= 1e-12


def _uv_zero(data, name):
    uv = data.uv_layers.get(name)
    if uv is None:
        return -1
    data.calc_loop_triangles()
    zero = 0
    for tri in data.loop_triangles:
        zero += _collapsed([tuple(uv.data[i].uv) for i in tri.loops])
    return zero


def _repair_texture_uv(data):
    """Retain valid authored UVs; give collapsed triangles a packed fallback.

    Only triangular faces are accepted. New UV seams may still need artist
    review, especially on textured surfaces.
    """
    texture = data.uv_layers["UVMap"].data
    packed = data.uv_layers["UV1_Packed"].data
    if _uv_zero(data, "UV1_Packed") != 0:
        raise RuntimeError("Cannot repair UV0 with invalid UV1")
    for tri in data.loop_triangles:
        if len(data.polygons[tri.polygon_index].vertices) != 3:
            raise RuntimeError("Expected triangular faces during UV repair")
        if _collapsed([tuple(texture[i].uv) for i in tri.loops]):
            for i in tri.loops:
                texture[i].uv = packed[i].uv
    if _uv_zero(data, "UVMap") != 0:
        raise RuntimeError("Texture UV repair did not eliminate collapsed triangles")


def _rig(coll, pivots):
    data = bpy.data.armatures.new(RIG)
    rig = bpy.data.objects.new(RIG, data)
    coll.objects.link(rig)
    _select([rig], rig)
    bpy.ops.object.mode_set(mode="EDIT")
    for name in BONES:
        bone = data.edit_bones.new(name)
        bone.head = pivots[name]
        axis = (0, 0, 0.21) if name.startswith("Door_") else (0, 0.21, 0)
        bone.tail = pivots[name] + Vector(axis)
        bone.roll = 0
        if name != "root":
            bone.parent = data.edit_bones["root"]
            bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    rig.data.display_type = "STICK"
    return rig


def _bone_for(obj):
    ob = obj
    while ob:
        if ob.name in BONES:
            return ob.name
        ob = ob.parent
    return "root"


def _budget(name):
    if name == "Body | main shell":
        return 7800
    if name == "Hood":
        return 1550
    if name in {"Trunk", "Door_L", "Door_R"}:
        return 950
    if name.startswith("Tire_"):
        return 720
    if name.startswith("Alloy rim"):
        return 420
    if name.startswith(("Ally spoke", "Swept spoke")):
        return 90
    if name.startswith("Brake rotor"):
        return 192
    if "glass" in name.lower() or "windscreen" in name.lower() or name.startswith("Roof"):
        return 600
    if "DLO" in name or "seal" in name.lower():
        return 180
    if name.startswith(("Front integrated", "Rear valance", "Engine cover", "Mirror cap")):
        return 280
    return 150


def _sharp_faces(data):
    bm = bmesh.new()
    bm.from_mesh(data)
    bm.normal_update()
    for edge in bm.edges:
        if len(edge.link_faces) == 2 and edge.calc_face_angle(0) > math.radians(32):
            edge.smooth = False
    bm.to_mesh(data)
    bm.free()
    data.update()


def prepare():
    source = bpy.data.collections.get(COLLECTION)
    if not source or not all(source.objects.get(n) for n in ("Body | main shell", *WHEELS, *PANELS)):
        raise ValueError("Expected the original Ardent GT project")
    if bpy.data.objects.get(RIG):
        raise ValueError("Ardent asset is already prepared")
    bpy.context.view_layer.update()
    rotate = Matrix.Rotation(math.pi, 4, "Z")
    pivots = {"root": Vector((0, 0, 0))}
    for name in (*WHEELS, *PANELS):
        pivots[name] = rotate @ source.objects[name].matrix_world.translation
    vehicle = _collection("Ardent GT | Skeletal LODs")
    proxies = _collection("Ardent GT | Collision references")
    rig = _rig(vehicle, pivots)
    deps = bpy.context.evaluated_depsgraph_get()
    parts = []
    for original in list(source.objects):
        if original.type not in {"MESH", "CURVE"}:
            continue
        data = bpy.data.meshes.new_from_object(
            original.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps
        )
        if not data or not len(data.polygons):
            raise RuntimeError("Empty source component")
        data.transform(rotate @ original.matrix_world)
        data.update()
        ob = bpy.data.objects.new(original.name + " | optimized", data)
        vehicle.objects.link(ob)
        _clean_triangles(data)
        _texture_uv(data)
        n = _triangles(data)
        target = _budget(original.name)
        if n > target:
            _select([ob], ob)
            dec = ob.modifiers.new("Semantic triangle budget", "DECIMATE")
            dec.ratio = target / n
            dec.use_collapse_triangulate = True
            bpy.ops.object.modifier_apply(modifier=dec.name)
            _clean_triangles(ob.data)
        if original.name == "Body | main shell" or original.name in PANELS:
            _sharp_faces(ob.data)
            _select([ob], ob)
            norm = ob.modifiers.new("Surface normals", "WEIGHTED_NORMAL")
            norm.keep_sharp = True
            bpy.ops.object.modifier_apply(modifier=norm.name)
        vg = ob.vertex_groups.new(name=_bone_for(original))
        vg.add(list(range(len(ob.data.vertices))), 1, "REPLACE")
        parts.append(ob)
    _select(parts, parts[0])
    bpy.ops.object.join()
    main = bpy.context.object
    main.name = LODS[0]
    main.data.name = LODS[0] + " mesh"
    _clean_triangles(main.data)
    _pack(main)
    for name, ratio in zip(LODS[1:], (0.58, 0.29)):
        ob = main.copy()
        ob.data = main.data.copy()
        ob.name = name
        ob.data.name = name + " mesh"
        vehicle.objects.link(ob)
        _select([ob], ob)
        mod = ob.modifiers.new("LOD triangle reduction", "DECIMATE")
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        _clean_triangles(ob.data)
        if _uv_zero(ob.data, "UV1_Packed"):
            _pack(ob)
        # Rigid components retain exactly one normalized group after reduction.
        assigned = {i: [] for i in range(len(ob.vertex_groups))}
        for vert in ob.data.vertices:
            if not vert.groups:
                raise RuntimeError("LOD lost a rigid weight")
            assigned[max(vert.groups, key=lambda g: g.weight).group].append(vert.index)
        ids = list(range(len(ob.data.vertices)))
        for group in ob.vertex_groups:
            group.remove(ids)
        for i, vs in assigned.items():
            if vs:
                ob.vertex_groups[i].add(vs, 1, "REPLACE")
    for name in LODS:
        ob = bpy.data.objects[name]
        _repair_texture_uv(ob.data)
        ob.parent = rig
        mod = ob.modifiers.new("Rigid vehicle skin", "ARMATURE")
        mod.object = rig
        ob.hide_render = name != LODS[0]
        ob.hide_set(name != LODS[0])

    def proxy(name, pos, dims):
        bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
        ob = bpy.context.object
        ob.name = name
        ob.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        _move(ob, proxies)
        ob.display_type = "WIRE"
        ob.hide_render = True
        ob.hide_set(True)

    proxy("PROXY_Chassis", (0, 0, 0.42), (4.5, 1.68, 0.60))
    proxy("PROXY_Cabin", (-0.32, 0, 1.02), (1.75, 1.24, 0.51))
    for name in WHEELS:
        axle = "front" if name[6] == "F" else "rear"
        r = (
            PACKAGING[f"{axle}_rim_mm"]
            + 2 * PACKAGING[f"{axle}_tire_width_mm"] * PACKAGING[f"{axle}_aspect_percent"] / 100
        ) / 2000
        w = PACKAGING[f"{axle}_tire_width_mm"] / 1000
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=r, depth=w, location=pivots[name], rotation=(math.pi / 2, 0, 0)
        )
        ob = bpy.context.object
        ob.name = "PROXY_" + name
        _move(ob, proxies)
        ob.display_type = "WIRE"
        ob.hide_render = True
        ob.hide_set(True)
    for original in list(source.objects):
        bpy.data.objects.remove(original, do_unlink=True)
    bpy.data.collections.remove(source)
    studio = bpy.data.collections.get("Studio")
    if studio:
        for ob in studio.objects:
            ob.matrix_world = rotate @ ob.matrix_world
    _select([main], main)
    bpy.context.view_layer.update()
    return inspect()


def inspect():
    rig = bpy.data.objects.get(RIG)
    if not rig or rig.type != "ARMATURE" or set(rig.data.bones.keys()) != set(BONES):
        raise RuntimeError("Missing Ardent wheel/panel skeleton")
    report = {
        "bones": list(BONES),
        "triangles": {},
        "geometry_degenerates": {},
        "packed_uv_degenerates": {},
        "texture_uv_degenerates": {},
        "materials": {},
        "pivot_locations": {},
        "pose_tests": {},
        "texture_images": 0,
    }
    for name in BONES[1:]:
        b = rig.data.bones[name]
        if not b.parent or b.parent.name != "root":
            raise RuntimeError("Incorrect vehicle bone hierarchy")
        report["pivot_locations"][name] = list(b.head_local)
    expected = {
        "Wheel_FL": (1.4, 0.81, 0.3393),
        "Wheel_FR": (1.4, -0.81, 0.3393),
        "Wheel_RL": (-1.36, 0.805, 0.33405),
        "Wheel_RR": (-1.36, -0.805, 0.33405),
    }
    for name, coords in expected.items():
        if not all(math.isclose(a, b, abs_tol=1e-5) for a, b in zip(report["pivot_locations"][name], coords)):
            raise RuntimeError("Prepared wheel position differs from package")
    for name in LODS:
        ob = bpy.data.objects.get(name)
        if not ob or ob.type != "MESH":
            raise RuntimeError("Missing Ardent LOD")
        data = ob.data
        report["triangles"][name] = _triangles(data)
        zero = sum(t.area < 1e-12 for t in data.loop_triangles)
        uv_zero = _uv_zero(data, "UV1_Packed")
        tex_zero = _uv_zero(data, "UVMap")
        report["geometry_degenerates"][name] = zero
        report["packed_uv_degenerates"][name] = uv_zero
        report["texture_uv_degenerates"][name] = tex_zero
        if zero or uv_zero or tex_zero:
            raise RuntimeError("Degenerate geometry or UV triangle")
        if any(not math.isfinite(v) for vert in data.vertices for v in vert.co):
            raise RuntimeError("Nonfinite vertex")
        for uv_name in ("UVMap", "UV1_Packed"):
            uv = data.uv_layers.get(uv_name)
            if not uv or any(not math.isfinite(v) for item in uv.data for v in item.uv):
                raise RuntimeError("Missing/nonfinite texture or packed UV")
        if any(len(v.groups) != 1 or abs(v.groups[0].weight - 1) > 1e-6 for v in data.vertices):
            raise RuntimeError("Invalid rigid skin weights")
        report["materials"][name] = len(data.materials)
    counts = list(report["triangles"].values())
    if not counts[0] > counts[1] > counts[2] > 0:
        raise RuntimeError("LOD counts not descending")
    main = bpy.data.objects[LODS[0]]
    images = {
        node.image.name
        for mat in main.data.materials
        if mat and mat.use_nodes
        for node in mat.node_tree.nodes
        if node.type == "TEX_IMAGE" and node.image and node.image.packed_file
    }
    report["texture_images"] = len(images)
    if len(images) != 4:
        raise RuntimeError("Expected four authored embedded texture maps")
    # Real rigid deformations: each wheel/panel moves only its assigned group.
    deps = bpy.context.evaluated_depsgraph_get()

    def positions():
        bpy.context.view_layer.update()
        return [v.co.copy() for v in main.evaluated_get(deps).data.vertices]

    before = positions()
    for name, angle in [("Wheel_FL", 0.6), ("Hood", 0.4), ("Door_L", 0.4), ("Trunk", 0.3)]:
        group = main.vertex_groups[name].index
        selected = [v.index for v in main.data.vertices if v.groups[0].group == group]
        if not selected:
            raise RuntimeError("Missing weighted panel or wheel")
        others = [v.index for v in main.data.vertices if v.groups[0].group != group]
        pb = rig.pose.bones[name]
        pb.rotation_mode = "XYZ"
        try:
            pb.rotation_euler.y = angle
            after = positions()
            moved = max((after[i] - before[i]).length for i in selected)
            still = max((after[i] - before[i]).length for i in others)
            if moved < 0.015 or still > 1e-5:
                raise RuntimeError("Ardent rigid pose test failed")
            report["pose_tests"][name] = {"moved_m": round(moved, 6), "other_motion_m": round(still, 8)}
        finally:
            pb.rotation_euler = (0, 0, 0)
            bpy.context.view_layer.update()
    report["dimensions_m"] = [
        round(max(v.co[i] for v in main.data.vertices) - min(v.co[i] for v in main.data.vertices), 4) for i in range(3)
    ]
    report["proxies"] = len(bpy.data.collections["Ardent GT | Collision references"].objects)
    if report["proxies"] != 6:
        raise RuntimeError("Incomplete collision references")
    report["note"] = (
        "Geometry, hard points, both UV layers and Blender rigid poses checked; fallback texture seams need visual review. Actual Unreal/Chaos import remains untested."
    )
    return report
