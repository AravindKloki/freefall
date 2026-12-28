"""Fixed Blender static GLB export/import worker; never saves source or executes score code."""

from __future__ import annotations

import math
from pathlib import Path


SAFE_MODIFIERS = {"TRIANGULATE", "WEIGHTED_NORMAL"}


def _pbr(material, *, strict):
    if material is None or not material.use_nodes or not material.node_tree or material.library:
        raise ValueError("Selected faces need local Principled materials")
    nodes = material.node_tree.nodes
    shaders = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
    outputs = [n for n in nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output]
    if len(shaders) != 1 or len(outputs) != 1:
        raise ValueError("Use one Principled BSDF and one active output")
    shader, out = shaders[0], outputs[0]
    links = out.inputs["Surface"].links
    if len(links) != 1 or links[0].from_node != shader:
        raise ValueError("Material output must be connected to Principled")
    base = shader.inputs["Base Color"]
    size = None
    packed_bytes = 0
    if base.is_linked:
        link = base.links[0]
        node = link.from_node
        if node.type != "TEX_IMAGE" or link.from_socket.name != "Color" or node.image is None:
            raise ValueError("Only direct base-color image textures are supported")
        image = node.image
        size = list(image.size)
        if strict:
            if (
                image.source != "FILE"
                or image.packed_file is None
                or image.file_format not in {"PNG", "JPEG"}
                or image.colorspace_settings.name != "sRGB"
                or node.inputs["Vector"].is_linked
                or min(size) < 1
                or max(size) > 2048
            ):
                raise ValueError("Base-color texture must be a packed sRGB PNG/JPEG with implicit UV")
            packed_bytes = image.packed_file.size
            if not 0 < packed_bytes <= 8 * 1024 * 1024:
                raise ValueError("Packed image byte budget excessive")
    if strict:
        if material.animation_data or material.node_tree.animation_data:
            raise ValueError("Animated material requires separate review")
        if any(n.type not in {"BSDF_PRINCIPLED", "OUTPUT_MATERIAL", "TEX_IMAGE"} for n in nodes):
            raise ValueError("Complex shader graph is not supported by this bounded exporter")
        if sum(n.type == "TEX_IMAGE" for n in nodes) != int(size is not None):
            raise ValueError("Only a single used base-color image is supported")
        if any(inp.is_linked for inp in shader.inputs if inp.name != "Base Color"):
            raise ValueError("Linked non-base-color shader sockets require separate export review")
        if abs(shader.inputs["Alpha"].default_value - 1) > 1e-6 or any(
            abs(shader.inputs[key].default_value) > 1e-6
            for key in ("Transmission Weight", "Coat Weight", "Subsurface Weight", "Sheen Weight", "Emission Strength")
            if key in shader.inputs
        ):
            raise ValueError("Transparent, emissive or layered materials require separate export review")
    return dict(
        base_color=list(base.default_value),
        metallic=shader.inputs["Metallic"].default_value,
        roughness=shader.inputs["Roughness"].default_value,
        texture_size=size,
    ), packed_bytes


def _static(obj):
    if (
        obj.type != "MESH"
        or obj.library
        or obj.override_library
        or obj.data.library
        or obj.data.override_library
        or obj.data.shape_keys
        or obj.data.animation_data
        or len(obj.data.vertices) > 200000
        or len(obj.data.loops) > 600000
        or len(obj.data.uv_layers) > 2
        or len(obj.modifiers) > 2
        or any(m.type not in SAFE_MODIFIERS for m in obj.modifiers)
    ):
        raise ValueError("Choose bounded local static meshes; unsupported modifiers, rigs or shape keys")
    ancestor = obj
    while ancestor:
        if ancestor.animation_data or ancestor.constraints or ancestor.library or ancestor.override_library:
            raise ValueError("Animated, constrained or linked transforms require a separate export workflow")
        ancestor = ancestor.parent
    if obj.hide_get() or obj.hide_viewport or obj.hide_render:
        raise ValueError("Selected object must be visible and renderable")


def _report(objects, *, strict):
    result = {}
    materials = {}
    texture_budget = 0
    triangle_budget = 0
    for obj in objects:
        mesh = obj.data
        if len(mesh.vertices) > 400000 or len(mesh.loops) > 1200000 or len(mesh.uv_layers) > 2:
            raise ValueError("Native mesh export budget exceeded")
        mesh.calc_loop_triangles()
        if (
            not mesh.loop_triangles
            or len({l.vertex_index for l in mesh.loops}) != len(mesh.vertices)
            or any(e.is_loose for e in mesh.edges)
        ):
            raise ValueError("Export requires face-only meshes without loose geometry")
        triangle_budget += len(mesh.loop_triangles)
        if triangle_budget > 400000:
            raise ValueError("Total triangle export budget exceeded")
        points = [obj.matrix_world @ v.co for v in mesh.vertices]
        if any(not math.isfinite(x) or abs(x) > 100000 for p in points for x in p):
            raise ValueError("Invalid or excessive world geometry in metres")
        bounds = [[min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]]
        used = {}
        centroid = [0.0, 0.0, 0.0]
        area = 0.0
        for tri in mesh.loop_triangles:
            if not 0 <= tri.material_index < len(obj.material_slots):
                raise ValueError("Every triangle needs a supported material")
            material = obj.material_slots[tri.material_index].material
            if material is None:
                raise ValueError("Every triangle needs a supported material")
            if material.name not in materials:
                row, nbytes = _pbr(material, strict=strict)
                materials[material.name] = row
                texture_budget += nbytes
                if texture_budget > 32 * 1024 * 1024:
                    raise ValueError("Packed texture budget exceeded")
            if materials[material.name]["texture_size"] is not None and not mesh.uv_layers:
                raise ValueError("Textured meshes require UVs")
            used[material.name] = used.get(material.name, 0) + 1
            a, b, c = (points[i] for i in tri.vertices)
            tri_area = (b - a).cross(c - a).length * 0.5
            if tri_area <= 1e-12:
                raise ValueError("Degenerate triangle cannot be exported in this workflow")
            area += tri_area
            for k in range(3):
                centroid[k] += (a[k] + b[k] + c[k]) / 3
        uv_stats = []
        for uv in mesh.uv_layers:
            low, high, summed = [math.inf, math.inf], [-math.inf, -math.inf], [0.0, 0.0]
            for tri in mesh.loop_triangles:
                for index in tri.loops:
                    for k, v in enumerate(uv.data[index].uv):
                        if not math.isfinite(v) or abs(v) > 100000:
                            raise ValueError("Invalid or excessive UV coordinate")
                        low[k] = min(low[k], v)
                        high[k] = max(high[k], v)
                        summed[k] += v
            uv_stats.append([low, high, [x / (3 * len(mesh.loop_triangles)) for x in summed]])
        result[obj.name] = dict(
            triangles=len(mesh.loop_triangles),
            uv_sets=len(mesh.uv_layers),
            uv_stats=uv_stats,
            material_triangles=used,
            bounds=bounds,
            pivot=list(obj.matrix_world.translation),
            area=area,
            centroid_mean=[x / len(mesh.loop_triangles) for x in centroid],
        )
    return dict(objects=result, materials=materials, blender_version=__import__("bpy").app.version_string)


def export_selected(plan, destination):
    import bpy
    from mathutils import Matrix

    scene = bpy.context.scene
    units = plan["metres_per_unit"]
    if scene.unit_settings.system != "NONE" and not math.isclose(scene.unit_settings.scale_length, units, rel_tol=1e-5):
        raise ValueError("Declared metres per unit differs from source scene units")
    stage = Path(destination)
    if stage.is_symlink() or not stage.is_file() or stage.stat().st_size:
        raise FileExistsError("Expected empty host-created GLB staging file")
    objects = []
    transforms = []
    bpy.context.view_layer.update()
    for name in plan["objects"]:
        obj = bpy.context.view_layer.objects.get(name)
        if obj is None:
            raise ValueError("Named mesh not in active view layer")
        _static(obj)
        matrix = Matrix.Diagonal((units, units, units, 1)) @ obj.matrix_world
        loc, rot, scale = matrix.decompose()
        reconstructed = Matrix.LocRotScale(loc, rot, scale)
        if (
            min(scale) < 1e-6
            or max(scale) > 1e5
            or matrix.determinant() <= 0
            or any(
                abs(matrix[i][j] - reconstructed[i][j]) > 1e-5 * max(1.0, abs(matrix[i][j]))
                for i in range(4)
                for j in range(4)
            )
        ):
            raise ValueError("Mirrored, singular, sheared or excessive transform cannot be exported")
        objects.append(obj)
        transforms.append(matrix)
    # Snapshot the evaluated mesh before changing any transforms. Only the
    # bounded topology-preserving or triangulation modifiers above are allowed.
    depsgraph = bpy.context.evaluated_depsgraph_get()
    meshes = [
        bpy.data.meshes.new_from_object(
            obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph
        )
        for obj in objects
    ]
    for obj, mesh, matrix in zip(objects, meshes, transforms):
        if any(slot.link != "DATA" for slot in obj.material_slots):
            raise ValueError("Object-level material overrides require separate review")
        obj.data = mesh
        obj.modifiers.clear()
        obj.parent = None
        obj.matrix_parent_inverse.identity()
        obj.matrix_world = matrix
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    bpy.context.view_layer.update()
    for obj, matrix in zip(objects, transforms):
        if any(
            abs(matrix[i][j] - obj.matrix_world[i][j]) > 1e-5 * max(1.0, abs(matrix[i][j]))
            for i in range(4)
            for j in range(4)
        ):
            raise RuntimeError("Unable to preserve flattened world transform")
    report = _report(objects, strict=True)
    for obj in bpy.context.view_layer.objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    status = bpy.ops.export_scene.gltf(
        filepath=str(stage),
        check_existing=False,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_extras=False,
        export_animations=False,
        export_cameras=False,
        export_lights=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    if "FINISHED" not in status or not stage.is_file() or not stage.stat().st_size:
        raise RuntimeError("Blender did not create the GLB")
    return report


def import_glb(path):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    status = bpy.ops.import_scene.gltf(filepath=path)
    if "FINISHED" not in status:
        raise RuntimeError("Blender GLB reimport failed")
    bpy.context.view_layer.update()
    objects = list(bpy.context.scene.objects)
    if not objects or any(o.type != "MESH" or o.animation_data or o.parent for o in objects):
        raise ValueError("Reimport contains unexpected non-static scene nodes")
    return _report(objects, strict=False)
