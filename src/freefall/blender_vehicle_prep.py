"""Fixed production-candidate preparation for the original Sora 98 template.

Native Blender operations only; no arbitrary code, external assets, or network.
"""

from __future__ import annotations

import math

import bpy
import bmesh
from mathutils import Matrix, Vector

COLLECTION = "SORA_98"
NAME = "Sora98"
BONES = ("root", "Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR")
LODS = ("Sora98_LOD0", "Sora98_LOD1", "Sora98_LOD2")
RIG = "Sora98_VehicleRig"


def _select(objects, active):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objects:
        ob.hide_set(False)
        ob.select_set(True)
    bpy.context.view_layer.objects.active = active


def _collection(name):
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def _move(ob, coll):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)


def _triangles(mesh):
    mesh.calc_loop_triangles()
    return len(mesh.loop_triangles)


def _clean_triangles(data):
    """Remove degenerate evaluated faces, retaining rigid weights and UV layers."""
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=list(bm.edges))
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    zero = [f for f in bm.faces if f.calc_area() < 1e-12]
    if zero:
        bmesh.ops.delete(bm, geom=zero, context="FACES_ONLY")
    loose = [e for e in bm.edges if not e.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="EDGES")
    loose_vertices = [v for v in bm.verts if not v.link_faces]
    if loose_vertices:
        bmesh.ops.delete(bm, geom=loose_vertices, context="VERTS")
    bm.to_mesh(data)
    bm.free()
    data.update()


def _uv_degenerates(data):
    uv = data.uv_layers.get("UV0")
    if uv is None:
        return -1
    data.calc_loop_triangles()
    total = 0
    for tri in data.loop_triangles:
        a, b, c = (uv.data[i].uv for i in tri.loops)
        if abs((b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)) < 1e-12:
            total += 1
    return total


def _unwrap(ob):
    while ob.data.uv_layers:
        ob.data.uv_layers.remove(ob.data.uv_layers[0])
    ob.data.uv_layers.new(name="UV0")
    _select([ob], ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.002)
    bpy.ops.object.mode_set(mode="OBJECT")


def _create_rig(coll, pivots):
    data = bpy.data.armatures.new(RIG)
    rig = bpy.data.objects.new(RIG, data)
    coll.objects.link(rig)
    _select([rig], rig)
    bpy.ops.object.mode_set(mode="EDIT")
    for name in BONES:
        bone = data.edit_bones.new(name)
        bone.head = pivots[name]
        bone.tail = pivots[name] + Vector((0, 0.22, 0))
        bone.roll = 0
        if name != "root":
            bone.parent = data.edit_bones["root"]
            bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    rig.data.display_type = "STICK"
    return rig


def _weight_mesh(ob, name):
    vg = ob.vertex_groups.new(name=name)
    vg.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")


def _check_source():
    source = bpy.data.collections.get(COLLECTION)
    if not source or not all(source.objects.get(key) for key in ("Body | sculpted shell", *BONES[1:])):
        raise ValueError("Expected the original Sora 98 benchmark project")
    if bpy.data.objects.get(RIG):
        raise ValueError("Source is already a prepared production candidate")
    return source


def prepare():
    source = _check_source()
    bpy.context.view_layer.update()
    # Rotate the complete asset around Z: Blender working source nose -X;
    # prepared skeleton and asset nose +X, world Z up.
    rotate = Matrix.Rotation(math.pi, 4, "Z")
    pivots = {"root": Vector((0, 0, 0))}
    for name in BONES[1:]:
        pivots[name] = rotate @ source.objects[name].matrix_world.translation

    vehicle = _collection("Sora98 | Skeletal meshes")
    proxies = _collection("Sora98 | Collision references")
    rig = _create_rig(vehicle, pivots)
    deps = bpy.context.evaluated_depsgraph_get()
    parts = []
    for original in list(source.objects):
        if original.type not in {"MESH", "CURVE"}:
            continue
        eval_ob = original.evaluated_get(deps)
        data = bpy.data.meshes.new_from_object(eval_ob, preserve_all_data_layers=True, depsgraph=deps)
        if not data or not len(data.polygons):
            raise RuntimeError(f"Empty model component: {original.name}")
        data.transform(rotate @ original.matrix_world)
        data.update()
        ob = bpy.data.objects.new(original.name + " | baked", data)
        vehicle.objects.link(ob)
        parent = original.parent
        bone = parent.name if parent and parent.name in BONES else "root"
        _weight_mesh(ob, bone)
        parts.append(ob)

    # Baked geometry is joined into one skeletal mesh, with original material slots.
    _select(parts, parts[0])
    bpy.ops.object.join()
    main = bpy.context.object
    main.name = LODS[0]
    main.data.name = LODS[0] + " mesh"
    main.data.validate(verbose=False)
    # Triangulate before UV unwrap to make the exported runtime topology explicit.
    tri = main.modifiers.new("Runtime triangulation", "TRIANGULATE")
    bpy.ops.object.modifier_apply(modifier=tri.name)
    # One packed UV0 across the asset. Source PBR materials are retained; this
    # unwrap is for runtime mapping/baking, it does not claim artist-authored textures.
    _clean_triangles(main.data)
    _unwrap(main)

    # LODs are independent, rigid-skinned copies sharing the same armature.
    for name, ratio in zip(LODS[1:], (0.55, 0.25)):
        ob = main.copy()
        ob.data = main.data.copy()
        ob.name = name
        ob.data.name = name + " mesh"
        vehicle.objects.link(ob)
        _select([ob], ob)
        mod = ob.modifiers.new("LOD simplified geometry", "DECIMATE")
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        _clean_triangles(ob.data)
        if _uv_degenerates(ob.data):
            _unwrap(ob)
    for name in LODS:
        ob = bpy.data.objects[name]
        ob.parent = rig
        arm = ob.modifiers.new("Vehicle rigid wheel skin", "ARMATURE")
        arm.object = rig
        # Each connected rigid component belongs to one bone. Decimation can
        # alter interpolated weights; normalize the maximum weight to one.
        if name != LODS[0]:
            assigned = {idx: [] for idx in range(len(ob.vertex_groups))}
            for v in ob.data.vertices:
                if not v.groups:
                    raise RuntimeError("Reduced LOD lost a vertex's rigid bone weight")
                best = max(v.groups, key=lambda g: g.weight).group
                assigned[best].append(v.index)
            for g in ob.vertex_groups:
                g.remove(list(range(len(ob.data.vertices))))
            for i, ids in assigned.items():
                if ids:
                    ob.vertex_groups[i].add(ids, 1.0, "REPLACE")
        ob.hide_render = name != LODS[0]
        ob.hide_set(name != LODS[0])

    # The chassis, greenhouse and axle envelopes are reference geometry for
    # building an Unreal Physics Asset; they are not a pre-built Chaos setup.
    def proxy_box(name, pos, dims):
        bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
        ob = bpy.context.object
        ob.name = name
        ob.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        _move(ob, proxies)
        ob.display_type = "WIRE"
        ob.hide_render = True
        ob.hide_set(True)

    proxy_box("PROXY_Chassis", (0, 0, 0.40), (4.30, 1.63, 0.49))
    proxy_box("PROXY_Cabin", (-0.10, 0, 1.00), (1.48, 1.17, 0.44))
    for name in BONES[1:]:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=0.316, depth=0.234, location=pivots[name], rotation=(math.pi / 2, 0, 0)
        )
        ob = bpy.context.object
        ob.name = "PROXY_" + name
        _move(ob, proxies)
        ob.display_type = "WIRE"
        ob.hide_render = True
        ob.hide_set(True)

    # Retain the editable original separately on disk, remove it only from
    # this staged production copy. Adjust studio camera to follow rotation.
    for ob in list(source.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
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
        raise RuntimeError("Vehicle skeleton is incomplete")
    for name in BONES[1:]:
        if rig.data.bones[name].parent.name != "root":
            raise RuntimeError("Incorrect wheel bone parent")
    result = {
        "bone_names": list(BONES),
        "lod_triangles": {},
        "lod_uvs": {},
        "lod_materials": {},
        "collision_proxies": [],
        "geometry_degenerates": {},
        "uv_degenerates": {},
        "wheel_pivots_m": {},
    }
    for bone in BONES[1:]:
        result["wheel_pivots_m"][bone] = list(rig.data.bones[bone].head_local)
    for name in LODS:
        ob = bpy.data.objects.get(name)
        if not ob or ob.type != "MESH":
            raise RuntimeError(f"Missing {name}")
        data = ob.data
        if len(data.vertices) == 0:
            raise RuntimeError("Empty vehicle LOD")
        if not all(math.isfinite(v) for vert in data.vertices for v in vert.co):
            raise RuntimeError("Non-finite mesh coordinate")
        if any(len(v.groups) != 1 or abs(v.groups[0].weight - 1) > 1e-5 for v in data.vertices):
            raise RuntimeError("Vehicle has non-rigid or unweighted vertices")
        uv = data.uv_layers.get("UV0")
        if not uv or len(uv.data) != len(data.loops):
            raise RuntimeError("Missing complete UV0")
        if any(not math.isfinite(v) or v < -0.0001 or v > 1.0001 for d in uv.data for v in d.uv):
            raise RuntimeError("UV0 outside valid unit range")
        result["lod_triangles"][name] = _triangles(data)
        result["geometry_degenerates"][name] = sum(t.area < 1e-12 for t in data.loop_triangles)
        result["uv_degenerates"][name] = _uv_degenerates(data)
        if result["geometry_degenerates"][name] or result["uv_degenerates"][name]:
            raise RuntimeError(f"{name} contains degenerate geometry or UV triangles")
        result["lod_uvs"][name] = len(uv.data)
        result["lod_materials"][name] = len(data.materials)
        if name == LODS[0]:
            # Mesh extents in meter-scale, engine-oriented asset coordinates.
            result["dimensions_m"] = [
                round(max(v.co[i] for v in data.vertices) - min(v.co[i] for v in data.vertices), 4) for i in range(3)
            ]
            result["weight_vertex_counts"] = {
                g.name: sum(v.groups[0].group == g.index for v in data.vertices) for g in ob.vertex_groups
            }
    counts = list(result["lod_triangles"].values())
    if not counts[0] > counts[1] > counts[2] > 0:
        raise RuntimeError("LOD triangle counts are not descending")
    result["collision_proxies"] = sorted(o.name for o in bpy.data.collections["Sora98 | Collision references"].objects)
    if len(result["collision_proxies"]) != 6:
        raise RuntimeError("Missing collision reference")
    # Actual deformation test: a front-wheel pose must move its vertices, and
    # leave all root-body/other-wheel vertices unchanged. Restore zero pose.
    main = bpy.data.objects[LODS[0]]
    deps = bpy.context.evaluated_depsgraph_get()

    def positions():
        bpy.context.view_layer.update()
        ev = main.evaluated_get(deps)
        return [v.co.copy() for v in ev.data.vertices]

    group = main.vertex_groups["Wheel_FL"].index
    indices = [v.index for v in main.data.vertices if v.groups[0].group == group]
    others = [v.index for v in main.data.vertices if v.groups[0].group != group]
    before = positions()
    p = rig.pose.bones["Wheel_FL"]
    p.rotation_mode = "XYZ"
    try:
        p.rotation_euler.y = 0.65
        p.rotation_euler.z = 0.20
        after = positions()
        moved = max((after[i] - before[i]).length for i in indices)
        still = max((after[i] - before[i]).length for i in others)
        if moved < 0.02 or still > 1e-5:
            raise RuntimeError("Rigid wheel deformation verification failed")
        result["wheel_pose_test"] = {
            "wheel_max_displacement_m": round(moved, 6),
            "other_parts_max_displacement_m": round(still, 8),
        }
    finally:
        p.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()
    return result
