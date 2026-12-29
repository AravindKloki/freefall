"""Fixed native look-development worker; no executable or external asset fields."""

from __future__ import annotations

import hashlib
from array import array
from pathlib import Path


def _geometry(mesh):
    # Include stored topology, coordinates and every UV layer, not material
    # indices (the recipe intentionally replaces the selected material slots).
    if (
        len(mesh.vertices) > 400000
        or len(mesh.edges) > 1600000
        or len(mesh.loops) > 1600000
        or len(mesh.polygons) > 400000
        or len(mesh.uv_layers) > 8
    ):
        raise ValueError("Selected mesh exceeds look-development audit budget")
    h = hashlib.sha256()

    def feed(collection, prop, width, code):
        values = array(code, [0]) * (len(collection) * width)
        collection.foreach_get(prop, values)
        h.update(f"{prop}:{len(collection)}:".encode())
        h.update(values.tobytes())

    feed(mesh.vertices, "co", 3, "f")
    feed(mesh.edges, "vertices", 2, "i")
    feed(mesh.loops, "vertex_index", 1, "i")
    feed(mesh.polygons, "loop_start", 1, "i")
    feed(mesh.polygons, "loop_total", 1, "i")
    for uv in mesh.uv_layers:
        h.update(uv.name.encode("utf-8") + b"\0")
        # Blender 4 uses the dedicated float2 UV attribute collection.
        # Avoid the deprecated MeshUVLoopLayer.data compatibility view.
        feed(uv.uv, "vector", 2, "f")
    return h.hexdigest()


def _aim(obj, row):
    from mathutils import Vector

    direction = Vector(row["target"]) - Vector(row["location"])
    obj.location = row["location"]
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = direction.to_track_quat("-Z", "Y")


def _aim_dot(obj, row):
    from mathutils import Vector

    desired = (Vector(row["target"]) - obj.matrix_world.translation).normalized()
    actual = obj.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    return actual.normalized().dot(desired)


def _mesh(scene, row):
    obj = scene.objects.get(row["object"])
    if (
        obj is None
        or obj.type != "MESH"
        or obj.library
        or obj.override_library
        or len(obj.users_scene) != 1
        or obj.data.library
        or obj.data.override_library
        or obj.data.shape_keys
        or obj.data.animation_data
        or not len(obj.data.polygons)
        or any(m.type == "NODES" for m in obj.modifiers)
    ):
        raise ValueError("Select a single-scene local non-linked mesh with faces, no shape keys or geometry nodes")
    return obj


def snapshot(plan, *, final=False):
    import bpy

    scene = bpy.context.scene
    if len(scene.objects) > 1000:
        raise ValueError("Scene object count exceeds look-development audit budget")
    bpy.context.view_layer.update()
    objects = {}
    total_slots = 0
    for obj in scene.objects:
        total_slots += len(obj.material_slots)
        if total_slots > 2048:
            raise ValueError("Scene material-slot count exceeds look-development audit budget")
        objects[obj.name] = dict(
            type=obj.type,
            data=obj.data.name if obj.data else None,
            materials=[s.material.name if s.material else None for s in obj.material_slots],
            matrix_world=[list(row) for row in obj.matrix_world],
            hidden_render=obj.hide_render,
        )
    geometries = {}
    mat_checks = {}
    for row in plan["materials"]:
        obj = _mesh(scene, row)
        geometries[obj.name] = _geometry(obj.data)
        if final:
            material = obj.material_slots[0].material
            shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            mat_checks[obj.name] = dict(
                name=material.name,
                connected=any(
                    link.from_node == shader
                    and link.to_node.type == "OUTPUT_MATERIAL"
                    and link.to_socket.name == "Surface"
                    for link in material.node_tree.links
                ),
                color=list(shader.inputs["Base Color"].default_value)[:3],
                metallic=shader.inputs["Metallic"].default_value,
                roughness=shader.inputs["Roughness"].default_value,
                all_faces_zero=all(p.material_index == 0 for p in obj.data.polygons),
            )
    lights = {}
    cam_check = world_check = None
    if final:
        for row in plan["lights"]:
            light = scene.objects[row["name"]]
            lights[light.name] = dict(
                type=light.data.type,
                location=list(light.location),
                color=list(light.data.color),
                power=light.data.energy,
                size=light.data.size,
                aim_dot=_aim_dot(light, row),
            )
        if plan["camera"]:
            row = plan["camera"]
            cam = scene.objects[row["name"]]
            cam_check = dict(
                name=cam.name,
                type=cam.data.type,
                location=list(cam.location),
                lens_mm=cam.data.lens,
                aim_dot=_aim_dot(cam, row),
            )
        if plan["world"]:
            node = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
            world_check = dict(
                name=scene.world.name,
                connected=any(
                    link.from_node == node and link.to_node.type == "OUTPUT_WORLD" and link.to_socket.name == "Surface"
                    for link in scene.world.node_tree.links
                ),
                color=list(node.inputs["Color"].default_value)[:3],
                strength=node.inputs["Strength"].default_value,
            )
    return dict(
        scene=scene.name,
        objects=objects,
        geometry=geometries,
        material_checks=mat_checks,
        lights=lights,
        camera=scene.camera.name if scene.camera else None,
        camera_check=cam_check,
        world=scene.world.name if scene.world else None,
        world_check=world_check,
    )


def apply(plan, destination):
    import bpy

    scene = bpy.context.scene
    if scene.library or scene.override_library:
        raise ValueError("Choose a local editable scene")
    stage = Path(destination)
    if stage.is_symlink() or not stage.is_file() or stage.stat().st_size:
        raise FileExistsError("Expected an empty host-created staging file")
    # Validate all targets and new names before creating anything.
    before = snapshot(plan)
    for row in plan["materials"]:
        if row["name"] in bpy.data.materials:
            raise ValueError("New material name already exists")
    for row in plan["lights"]:
        if row["name"] in bpy.data.objects or row["name"] in bpy.data.lights:
            raise ValueError("New light name already exists")
    cam_spec = plan["camera"]
    if cam_spec and (cam_spec["name"] in bpy.data.objects or cam_spec["name"] in bpy.data.cameras):
        raise ValueError("New camera name already exists")
    world_spec = plan["world"]
    if world_spec and world_spec["name"] in bpy.data.worlds:
        raise ValueError("New world name already exists")

    for row in plan["materials"]:
        obj = _mesh(scene, row)
        # Always isolate the data even for a single user; other scenes or
        # duplicated meshes must not inherit the replacement material.
        obj.data = obj.data.copy()
        mat = bpy.data.materials.new(row["name"])
        color = (*row["color"], 1.0)
        mat.diffuse_color = color
        mat.metallic, mat.roughness = row["metallic"], row["roughness"]
        mat.use_nodes = True
        shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Base Color"].default_value = color
        shader.inputs["Metallic"].default_value = row["metallic"]
        shader.inputs["Roughness"].default_value = row["roughness"]
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        obj.material_slots[0].link = "DATA"
        obj.material_slots[0].material = mat
        for face in obj.data.polygons:
            face.material_index = 0

    for row in plan["lights"]:
        data = bpy.data.lights.new(row["name"], type="AREA")
        data.shape = "DISK"
        data.energy, data.size, data.color = row["power"], row["size"], row["color"]
        obj = bpy.data.objects.new(row["name"], data)
        scene.collection.objects.link(obj)
        _aim(obj, row)
    if cam_spec:
        data = bpy.data.cameras.new(cam_spec["name"])
        data.type, data.lens = "PERSP", cam_spec["lens_mm"]
        data.clip_start, data.clip_end = 0.01, 100000
        cam = bpy.data.objects.new(cam_spec["name"], data)
        scene.collection.objects.link(cam)
        _aim(cam, cam_spec)
        scene.camera = cam
    if world_spec:
        world = bpy.data.worlds.new(world_spec["name"])
        world.use_nodes = True
        node = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
        node.inputs["Color"].default_value = (*world_spec["color"], 1.0)
        node.inputs["Strength"].default_value = world_spec["strength"]
        scene.world = world
    bpy.context.preferences.filepaths.save_version = 0
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(
        filepath=str(stage), copy=True, relative_remap=True, check_existing=False
    ):
        raise RuntimeError("Blender did not save the look-development copy")
    return before
