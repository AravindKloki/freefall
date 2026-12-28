"""Original fixed procedural sports coupe benchmark (meters, nose toward -X).

No external assets, scripts, credentials or network. Only factory-empty scene.
"""

from __future__ import annotations

import math

import bpy
from mathutils import Vector


def create_car():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Freefall | Kestrel GT"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    car = bpy.data.collections.new("KESTREL_GT")
    scene.collection.children.link(car)
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)

    def material(name, color, metal=0, rough=0.35, coat=0, glow=0):
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*color, 1)
        m.use_nodes = True
        p = m.node_tree.nodes.get("Principled BSDF")
        for key, val in [
            ("Base Color", (*color, 1)),
            ("Metallic", metal),
            ("Roughness", rough),
            ("Coat Weight", coat),
            ("Coat Roughness", 0.16),
            ("Emission Color", (*color, 1)),
            ("Emission Strength", glow),
        ]:
            p.inputs[key].default_value = val
        return m

    paint = material("01 | Petrol blue metallic", (0.012, 0.19, 0.27), 0.68, 0.25, 0.65)
    black = material("02 | Satin carbon", (0.012, 0.016, 0.022), 0.35, 0.34)
    glass = material("03 | Smoked panoramic glass", (0.018, 0.035, 0.05), 0.55, 0.12, 0.6)
    rubber = material("04 | Performance rubber", (0.015, 0.017, 0.02), 0, 0.78)
    alloy = material("05 | Forged bronze", (0.43, 0.22, 0.075), 0.78, 0.27)
    silver = material("06 | Machined aluminium", (0.44, 0.49, 0.52), 0.85, 0.29)
    orange = material("07 | Copper accents", (0.95, 0.24, 0.035), 0.5, 0.3)
    white = material("08 | Ice LED", (0.65, 0.88, 1), 0.15, 0.16, 0, 2)
    red = material("09 | Ruby LED", (0.76, 0.008, 0.018), 0.15, 0.21, 0, 2)
    brake = material("10 | Caliper vermilion", (0.7, 0.06, 0.018), 0.36, 0.32)

    def move(obj, collection):
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        collection.objects.link(obj)
        return obj

    def mesh(name, verts, faces, mat, smooth=False):
        data = bpy.data.meshes.new(name + " mesh")
        data.from_pydata(verts, [], faces)
        data.update()
        obj = bpy.data.objects.new(name, data)
        car.objects.link(obj)
        obj.data.materials.append(mat)
        for p in data.polygons:
            p.use_smooth = smooth
        return obj

    def bevel(obj, width=0.025, segments=3):
        mod = obj.modifiers.new("Machined edge radius", "BEVEL")
        mod.width = width
        mod.segments = segments
        mod.limit_method = "ANGLE"
        return obj

    def box(name, loc, size, mat, radius=0.025):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        obj = move(bpy.context.object, car)
        obj.name = name
        obj.dimensions = size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.data.materials.append(mat)
        if radius:
            bevel(obj, radius)
        return obj

    def cylinder(name, loc, radius, depth, mat=None, count=64):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=count, radius=radius, depth=depth, location=loc, rotation=(math.pi / 2, 0, 0)
        )
        ob = move(bpy.context.object, car)
        ob.name = name
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        if mat:
            ob.data.materials.append(mat)
        for p in ob.data.polygons:
            p.use_smooth = len(p.vertices) == 4
        return ob

    def tube(name, points, radius, mat):
        data = bpy.data.curves.new(name, "CURVE")
        data.dimensions = "3D"
        data.bevel_depth = radius
        data.bevel_resolution = 3
        s = data.splines.new("POLY")
        s.points.add(len(points) - 1)
        for pt, co in zip(s.points, points):
            pt.co = (*co, 1)
        ob = bpy.data.objects.new(name, data)
        car.objects.link(ob)
        ob.data.materials.append(mat)
        return ob

    # Multiple asymmetric longitudinal stations, one watertight cross-section.
    # x: negative front / positive rear. Cross section has lower sill, shoulder,
    # inset upper edge and crowned hood/deck.
    def loft(name, stations, mat, steps=7):
        # Smooth interpolation with cubic Hermite, clamped against overshoot.
        curves = []
        for i in range(len(stations) - 1):
            a, b = stations[i : i + 2]
            prev = stations[max(0, i - 1)]
            nxt = stations[min(len(stations) - 1, i + 2)]
            for k in range(steps):
                t = k / steps
                row = [a[0] + (b[0] - a[0]) * t]
                for j in range(1, len(a)):
                    m0 = (b[j] - prev[j]) * 0.5
                    m1 = (nxt[j] - a[j]) * 0.5
                    v = (
                        (2 * t**3 - 3 * t * t + 1) * a[j]
                        + (t**3 - 2 * t * t + t) * m0
                        + (-2 * t**3 + 3 * t * t) * b[j]
                        + (t**3 - t * t) * m1
                    )
                    row.append(max(min(a[j], b[j]), min(max(a[j], b[j]), v)))
                curves.append(row)
        curves.append(stations[-1])
        verts, faces = [], []
        for x, w, base, shoulder, top in curves:
            ring = [
                (-0.72, base),
                (-0.95, base + 0.035),
                (-1, shoulder - 0.085),
                (-0.95, shoulder),
                (-0.78, top - 0.023),
                (-0.43, top - 0.007),
                (0, top),
                (0.43, top - 0.007),
                (0.78, top - 0.023),
                (0.95, shoulder),
                (1, shoulder - 0.085),
                (0.95, base + 0.035),
                (0.72, base),
            ]
            verts.extend((x, y * w, z) for y, z in ring)
        n = 13
        for i in range(len(curves) - 1):
            for j in range(n):
                faces.append((i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j))
        faces += [tuple(reversed(range(n))), tuple((len(curves) - 1) * n + j for j in range(n))]
        ob = mesh(name, verts, faces, mat, True)
        # Recalculate normals reliably.
        import bmesh

        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(ob.data)
        bm.free()
        return ob

    body = loft(
        "Body | sculpted shell",
        [
            (-2.29, 0.72, 0.25, 0.46, 0.49),
            (-2.20, 0.89, 0.21, 0.55, 0.56),
            (-1.85, 0.98, 0.19, 0.735, 0.72),
            (-1.40, 1.015, 0.18, 0.895, 0.86),
            (-0.96, 0.96, 0.18, 0.78, 0.81),
            (-0.55, 0.91, 0.19, 0.72, 0.81),
            (0, 0.88, 0.19, 0.735, 0.83),
            (0.67, 0.99, 0.19, 0.79, 0.85),
            (1.36, 1.04, 0.19, 0.925, 0.90),
            (1.85, 1.015, 0.21, 0.82, 0.85),
            (2.2, 0.94, 0.24, 0.73, 0.78),
            (2.29, 0.83, 0.31, 0.72, 0.74),
        ],
        paint,
    )
    # Four real recesses, not wheels merely pushed through a rectangular shell.
    wheel_x = (-1.40, 1.36)
    wheel_z = 0.365
    for x in wheel_x:
        for side in (-1, 1):
            cutter = cylinder("Temporary arch", (x, side * 0.89, wheel_z), 0.394, 0.76, count=80)
            bpy.context.view_layer.objects.active = body
            mod = body.modifiers.new("Wheel arch opening", "BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.solver = "EXACT"
            # Car wheels extend from a closed solid wheel arch cutout.
            mod.object = cutter
            bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(cutter, do_unlink=True)
    bevel(body, 0.012, 3)
    # Separate cabin: curved windshield and roof, graphite wraparound glass.
    cabin = loft(
        "Cabin | panoramic glazing",
        [
            (-0.99, 0.66, 0.77, 0.80, 0.81),
            (-0.77, 0.75, 0.78, 0.89, 0.95),
            (-0.43, 0.71, 0.8, 1.07, 1.20),
            (-0.08, 0.66, 0.82, 1.17, 1.31),
            (0.46, 0.65, 0.84, 1.15, 1.30),
            (0.83, 0.71, 0.85, 1.06, 1.19),
            (1.16, 0.77, 0.86, 0.92, 1.01),
            (1.49, 0.75, 0.85, 0.875, 0.88),
        ],
        glass,
        10,
    )
    cabin.data.materials.append(black)
    # Roof finish on the continuous canopy avoids overlapping panels.
    for polygon in cabin.data.polygons:
        center = polygon.center
        if -0.40 < center.x < 0.78 and center.z > 1.17 and abs(center.y) < 0.59:
            polygon.material_index = 1
    # Carbon chassis, sculpted splitter, diffuser, rocker blades.
    box("Aero | front splitter", (-2.15, 0, 0.19), (0.39, 1.89, 0.075), black, 0.04)
    box("Aero | rear diffuser", (2.10, 0, 0.27), (0.42, 1.78, 0.16), black, 0.06)
    for i in range(5):
        box(f"Diffuser strake {i + 1}", (2.18, (i - 2) * 0.25, 0.19), (0.28, 0.034, 0.16), black, 0.008)
    for side in (-1, 1):
        s = "L" if side < 0 else "R"
        box(f"Rocker blade {s}", (-0.01, side * 0.92, 0.20), (1.9, 0.18, 0.10), black, 0.04)
        box(f"Rocker copper inlay {s}", (-0.08, side * 1.006, 0.22), (1.64, 0.018, 0.022), orange, 0.01)
        # Side intakes: polygon following rear haunch, with lower accent.
        y = side * 0.975
        intake = mesh(
            f"Side intake {s}",
            [
                (0.48, y, 0.42),
                (1.03, side * 1.00, 0.50),
                (1.04, side * 1.005, 0.68),
                (0.69, side * 0.987, 0.70),
                (0.42, side * 0.947, 0.59),
            ],
            [(0, 1, 2, 3, 4)],
            black,
        )
        mod = intake.modifiers.new("Intake depth", "SOLIDIFY")
        mod.thickness = 0.018
        bevel(intake, 0.012)
        tube(
            f"Intake spear {s}",
            [(0.46, side * 0.955, 0.42), (0.75, side * 1.006, 0.47), (1.02, side * 1.015, 0.5)],
            0.014,
            orange,
        )
        tube(
            f"Door shut line {s}",
            [
                (-0.78, side * 0.94, 0.715),
                (-0.69, side * 0.94, 0.48),
                (-0.66, side * 0.93, 0.29),
                (0.43, side * 0.95, 0.29),
                (0.48, side * 0.95, 0.45),
                (0.40, side * 0.94, 0.73),
            ],
            0.009,
            black,
        )
        tube(
            f"Window pillar {s}",
            [(0.33, side * 0.65, 1.29), (0.44, side * 0.69, 1.14), (0.48, side * 0.74, 0.89)],
            0.028,
            black,
        )
        box(f"Flush door handle {s}", (0.24, side * 0.935, 0.705), (0.17, 0.022, 0.032), black, 0.012)
        # Mirrors with stalk and housing.
        tube(f"Mirror stalk {s}", [(-0.75, side * 0.76, 0.91), (-0.78, side * 0.96, 0.93)], 0.025, black)
        box(f"Mirror {s}", (-0.77, side * 1.055, 0.96), (0.22, 0.22, 0.09), paint, 0.044)
        box(f"Mirror glass {s}", (-0.65, side * 1.055, 0.96), (0.012, 0.16, 0.058), silver, 0.005)
        # Lamps trace outer shoulders; layered black bezels under luminous blades.
        points = [
            (-2.225, side * 0.58, 0.55),
            (-2.15, side * 0.75, 0.575),
            (-1.96, side * 0.88, 0.685),
            (-1.79, side * 0.905, 0.745),
        ]
        tube(f"Headlight bezel {s}", points, 0.029, black)
        tube(f"Headlight signature {s}", [(x - 0.012, y, z + 0.032) for x, y, z in points], 0.018, white)
        tube(
            f"Rear lamp {s}",
            [
                (2.27, side * 0.16, 0.72),
                (2.27, side * 0.58, 0.72),
                (2.21, side * 0.86, 0.72),
                (2.11, side * 0.974, 0.74),
            ],
            0.025,
            red,
        )
        vent = mesh(
            f"Front cooling intake {s}",
            [
                (-2.301, side * 0.40, 0.29),
                (-2.301, side * 0.66, 0.29),
                (-2.301, side * 0.64, 0.43),
                (-2.301, side * 0.44, 0.39),
            ],
            [(0, 1, 2, 3)],
            black,
        )
        vent.modifiers.new("Thin fascia insert", "SOLIDIFY").thickness = 0.008
        box(f"Rear exhaust {s}", (2.315, side * 0.47, 0.34), (0.08, 0.22, 0.09), silver, 0.025)
        box(f"Exhaust aperture {s}", (2.359, side * 0.47, 0.34), (0.01, 0.161, 0.05), black, 0.02)
        box(f"Rear wing pylon {s}", (1.89, side * 0.56, 0.93), (0.18, 0.07, 0.30), black, 0.02)
        box(f"Wing endplate {s}", (1.97, side * 0.93, 1.105), (0.43, 0.045, 0.19), black, 0.025)
    box("Aero | rear wing", (1.97, 0, 1.08), (0.40, 1.86, 0.075), paint, 0.035)
    grille = mesh(
        "Front | central grille",
        [(-2.305, -0.36, 0.29), (-2.305, 0.36, 0.29), (-2.305, 0.29, 0.405), (-2.305, -0.29, 0.405)],
        [(0, 1, 2, 3)],
        black,
    )
    grille.modifiers.new("Thin grille panel", "SOLIDIFY").thickness = 0.012
    for i in range(7):
        box(f"Grille vane {i + 1}", (-2.317, (i - 3) * 0.075, 0.347), (0.015, 0.011, 0.102), black, 0.003)

    # Separate wheel assemblies with pivots at axles, rotation about local Y.
    for x, label in zip(wheel_x, ("F", "R")):
        for side in (-1, 1):
            suffix = label + ("L" if side < 0 else "R")
            center = Vector((x, side * 0.89, wheel_z))
            root = bpy.data.objects.new("Wheel_" + suffix, None)
            car.objects.link(root)
            root.location = center
            previous = set(car.objects)
            tire = cylinder("Tire_" + suffix, center, 0.351, 0.255, rubber, 96)
            bevel(tire, 0.046, 5)
            # Rim lip outside tire, dark inner barrel, brake and ten spokes.
            outer_y = side * 1.022
            rim = cylinder("Rim_" + suffix, (x, outer_y, wheel_z), 0.244, 0.036, alloy, 80)
            bevel(rim, 0.010, 3)
            cylinder("Rim barrel_" + suffix, (x, side * 1.045, wheel_z), 0.212, 0.019, black)
            cylinder("Brake disc_" + suffix, (x, side * 1.058, wheel_z), 0.157, 0.012, silver)
            hub = cylinder("Hub_" + suffix, (x, side * 1.081, wheel_z), 0.070, 0.043, alloy)
            bevel(hub, 0.009, 3)
            for k in range(10):
                a = k * math.tau / 10
                spoke = box(
                    f"Spoke_{suffix}_{k + 1}",
                    (x + 0.135 * math.sin(a), side * 1.068, wheel_z + 0.135 * math.cos(a)),
                    (0.039, 0.038, 0.186),
                    alloy,
                    0.013,
                )
                spoke.rotation_euler.y = a
            # A caliper is separate from the rotating assembly.
            for ob in set(car.objects) - previous:
                ob.parent = root
                ob.location -= center
            box("Caliper_" + suffix, (x + 0.12, side * 1.057, wheel_z + 0.09), (0.075, 0.03, 0.13), brake, 0.02)
    # Studio is separate, excluded from game export.
    floor = material("Studio | graphite", (0.027, 0.035, 0.046), 0.22, 0.44)
    ground = box("Studio floor", (0, 0, -0.046), (200, 200, 0.12), floor, 0)
    move(ground, studio)
    scene.world = bpy.data.worlds.new("Soft ambient")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.22, 0.29, 0.39, 1)
    scene.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.35

    def area(name, pos, size, power, color, target=(0, 0, 0.55)):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = power
        data.color = color
        data.shape = "RECTANGLE"
        data.size = size[0]
        data.size_y = size[1]
        ob = bpy.data.objects.new(name, data)
        studio.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()

    area("Key softbox", (-3, -4, 5), (5, 3), 1600, (0.88, 0.95, 1))
    area("Roof strip", (0, 1, 5), (6, 1.4), 1900, (1, 0.98, 0.91))
    area("Rim light", (4, 3, 3), (3, 2), 1500, (0.41, 0.63, 1))
    area("Front fill", (-5, 2, 2), (3, 2), 800, (1, 0.81, 0.60))
    camdata = bpy.data.cameras.new("Hero camera")
    camera = bpy.data.objects.new("Hero camera", camdata)
    studio.objects.link(camera)
    camera.location = (-6.6, -5.5, 2.8)
    camera.rotation_euler = (Vector((0, 0, 0.64)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camdata.lens = 54
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.camera.data.lens = 49
    scene.render.image_settings.file_format = "PNG"
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    return {
        "name": "Kestrel GT",
        "mesh_count": sum(ob.type == "MESH" for ob in car.objects),
        "wheel_pivots": sorted(ob.name for ob in car.objects if ob.name.startswith("Wheel_")),
    }
