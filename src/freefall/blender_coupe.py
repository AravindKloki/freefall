"""Fixed, original late-1990s-inspired coupe benchmark for native Blender.

Metric source, nose toward -X, Z up. No remote assets or arbitrary scripts.
"""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector


def create_coupe():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Freefall | Sora 98"
    scene.unit_settings.system = "METRIC"
    car = bpy.data.collections.new("SORA_98")
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(car)
    scene.collection.children.link(studio)

    def mat(name, rgb, metal=0.0, rough=0.35, coat=0.0, trans=0.0, emission=0.0):
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*rgb, 1)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        for k, v in {
            "Base Color": (*rgb, 1),
            "Metallic": metal,
            "Roughness": rough,
            "Coat Weight": coat,
            "Coat Roughness": 0.22,
            "Transmission Weight": trans,
            "IOR": 1.45,
            "Emission Color": (*rgb, 1),
            "Emission Strength": emission,
        }.items():
            bsdf.inputs[k].default_value = v
        return m

    silver = mat("01 OEM silver metallic", (0.33, 0.35, 0.38), 0.76, 0.26, 0.44)
    trim = mat("02 Dark rubber seals", (0.016, 0.019, 0.023), 0.05, 0.62)
    grille = mat("03 Textured graphite", (0.025, 0.029, 0.034), 0.15, 0.49)
    glass = mat("04 Clear tinted automotive glazing", (0.63, 0.78, 0.83), 0, 0.095, 0.0, 0.96)
    lens = mat("05 Clear optical lens", (0.89, 0.93, 0.97), 0, 0.075, 0, 0.96)
    tire = mat("06 Tire rubber", (0.013, 0.014, 0.015), 0, 0.79)
    wheel = mat("07 Cast silver alloy", (0.58, 0.60, 0.62), 0.83, 0.3, 0.18)
    rotor = mat("08 Machined steel", (0.31, 0.33, 0.35), 0.83, 0.4)
    lamp = mat("09 Headlamp reflector", (0.77, 0.8, 0.83), 0.9, 0.18)
    bulb = mat("10 Warm lamp", (0.96, 0.90, 0.72), 0.08, 0.2, 0, 0, 0.5)
    tail = mat("11 Red molded tail lens", (0.42, 0.009, 0.015), 0.18, 0.23, 0.6, 0, 0.08)
    amber = mat("12 Amber signal", (0.77, 0.22, 0.025), 0.1, 0.25, 0.4, 0, 0.12)
    reverse = mat("13 Clear reverse lens", (0.72, 0.74, 0.76), 0.55, 0.24, 0.4)
    seats = mat("14 Charcoal fabric", (0.045, 0.051, 0.058), 0, 0.78)
    stitching = mat("15 Interior trim", (0.105, 0.11, 0.12), 0, 0.54)
    caliper = mat("16 Dark red caliper", (0.26, 0.036, 0.025), 0.32, 0.42)

    def link(ob, coll=car):
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        coll.objects.link(ob)
        return ob

    def mesh(name, verts, faces, material, smooth=True, closed=False):
        data = bpy.data.meshes.new(name + " mesh")
        data.from_pydata(verts, [], faces)
        data.update()
        if closed:
            bm = bmesh.new()
            bm.from_mesh(data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(data)
            bm.free()
        ob = bpy.data.objects.new(name, data)
        car.objects.link(ob)
        if material:
            data.materials.append(material)
        for p in data.polygons:
            p.use_smooth = smooth
        return ob

    def bevel(ob, r=0.014, segments=3):
        m = ob.modifiers.new("OEM edge radius", "BEVEL")
        m.width = r
        m.segments = segments
        m.limit_method = "ANGLE"
        return m

    def box(name, pos, dims, material, r=0.02):
        bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
        ob = link(bpy.context.object)
        ob.name = name
        ob.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        if material:
            ob.data.materials.append(material)
        if r:
            bevel(ob, r, 4)
        return ob

    def cut(body, cutter):
        bpy.context.view_layer.objects.active = cutter
        for mod in list(cutter.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.objects.active = body
        mod = body.modifiers.new("Recess", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)

    def cyl(name, pos, r, depth, material, axis="Y", steps=64):
        rot = {"Y": (math.pi / 2, 0, 0), "X": (0, math.pi / 2, 0), "Z": (0, 0, 0)}[axis]
        bpy.ops.mesh.primitive_cylinder_add(vertices=steps, radius=r, depth=depth, location=pos, rotation=rot)
        ob = link(bpy.context.object)
        ob.name = name
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        if material:
            ob.data.materials.append(material)
        for f in ob.data.polygons:
            f.use_smooth = len(f.vertices) == 4
        return ob

    def curve(name, points, rad, material, cyclic=False):
        data = bpy.data.curves.new(name, "CURVE")
        data.dimensions = "3D"
        data.bevel_depth = rad
        data.bevel_resolution = 2
        s = data.splines.new("POLY")
        s.points.add(len(points) - 1)
        for p, co in zip(s.points, points):
            p.co = (*co, 1)
        s.use_cyclic_u = cyclic
        ob = bpy.data.objects.new(name, data)
        car.objects.link(ob)
        data.materials.append(material)
        return ob

    def interpolated(rows, steps=6):
        for i in range(len(rows) - 1):
            a, b = rows[i : i + 2]
            prev = rows[max(i - 1, 0)]
            nex = rows[min(i + 2, len(rows) - 1)]
            for k in range(steps):
                t = k / steps
                vals = [a[0] * (1 - t) + b[0] * t]
                for j in range(1, len(a)):
                    m0 = (b[j] - prev[j]) * 0.5
                    m1 = (nex[j] - a[j]) * 0.5
                    v = (
                        (2 * t**3 - 3 * t * t + 1) * a[j]
                        + (t**3 - 2 * t * t + t) * m0
                        + (-2 * t**3 + 3 * t * t) * b[j]
                        + (t**3 - t * t) * m1
                    )
                    vals.append(max(min(a[j], b[j]), min(max(a[j], b[j]), v)))
                yield vals
        yield rows[-1]

    # Half section: broad hood/deck, rounded edge, softly rounded skirt.
    # x, half width, sill height, shoulder and center hood heights.
    stations = [
        (-2.22, 0.759, 0.215, 0.568, 0.596),
        (-2.18, 0.817, 0.18, 0.608, 0.625),
        (-2.04, 0.849, 0.15, 0.65, 0.652),
        (-1.72, 0.869, 0.143, 0.692, 0.688),
        (-1.31, 0.901, 0.137, 0.731, 0.710),
        (-0.91, 0.871, 0.137, 0.737, 0.741),
        (-0.65, 0.852, 0.137, 0.750, 0.778),
        (-0.22, 0.847, 0.137, 0.758, 0.785),
        (0.36, 0.854, 0.138, 0.762, 0.784),
        (0.85, 0.88, 0.142, 0.765, 0.775),
        (1.30, 0.91, 0.148, 0.78, 0.779),
        (1.68, 0.896, 0.16, 0.767, 0.777),
        (2.06, 0.867, 0.186, 0.73, 0.745),
        (2.20, 0.828, 0.22, 0.69, 0.715),
        (2.23, 0.78, 0.248, 0.666, 0.695),
    ]
    sampled = list(interpolated(stations, 8))

    def profile(row):
        _, w, b, s, h = row
        return [
            (0, b),
            (0.52 * w, b),
            (0.76 * w, b + 0.004),
            (0.91 * w, b + 0.027),
            (0.976 * w, b + 0.073),
            (w, b + (s - b) * 0.38),
            (w, b + (s - b) * 0.64),
            (0.985 * w, s - 0.062),
            (0.958 * w, s - 0.018),
            (0.914 * w, s + 0.005),
            (0.81 * w, s + 0.015),
            (0.65 * w, h - 0.008),
            (0.42 * w, h),
            (0, h + 0.006),
        ]

    def ring(row):
        half = list(interpolated(profile(row), 3))
        return half + [(-y, z) for y, z in reversed(half[1:-1])]

    # Ring interpolation is performed directly in Cartesian coordinates.
    sections = [ring(row) for row in sampled]
    n = len(sections[0])
    verts = [(row[0], y, z) for row, section in zip(sampled, sections) for y, z in section]
    faces = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(len(sections) - 1)
        for j in range(n)
    ]
    faces.extend([tuple(range(n)), tuple((len(sections) - 1) * n + j for j in reversed(range(n)))])
    body = mesh("Body | sculpted shell", verts, faces, silver, True, True)
    centers = (-1.31, 1.30)
    wheel_z = 0.316
    for x in centers:
        for side in (-1, 1):
            cut(body, cyl("Temporary wheel void", (x, side * 0.82, wheel_z), 0.347, 0.52, None, steps=96))
    # Open cavity below the separate greenhouse so the cabin has physical volume.
    cut(body, box("Temporary cabin cavity", (0.19, 0, 0.92), (1.64, 1.18, 0.68), None, 0.12))
    # Inset OEM headlight / grille cavities: the lenses are separate meshes.
    for side in (-1, 1):
        cut(body, box("Temporary headlamp", (-2.22, side * 0.454, 0.502), (0.28, 0.535, 0.145), None, 0.032))
        cut(body, box("Temporary fog recess", (-2.22, side * 0.584, 0.283), (0.18, 0.234, 0.095), None, 0.02))
    cut(body, box("Temporary front grille", (-2.22, 0, 0.288), (0.225, 0.745, 0.133), None, 0.023))
    # A softly rounded rear lamp panel is sculpted into the rear face.
    for side in (-1, 1):
        cut(body, box("Temporary tail pocket", (2.22, side * 0.47, 0.567), (0.22, 0.56, 0.125), None, 0.02))
    bevel(body, 0.008, 3)

    # Greenhouse is built from common stations, so glass, metal roof and the
    # frame meet at shared coordinates rather than overlapping box primitives.
    # x, lower width, lower z, roof edge width, roof edge z, roof crown.
    cab = [
        (-0.80, 0.67, 0.781, 0.665, 0.782, 0.786),
        (-0.65, 0.691, 0.789, 0.638, 0.916, 0.934),
        (-0.47, 0.697, 0.791, 0.591, 1.099, 1.132),
        (-0.27, 0.699, 0.791, 0.565, 1.259, 1.30),
        (-0.06, 0.700, 0.792, 0.564, 1.3, 1.337),
        (0.25, 0.703, 0.791, 0.564, 1.299, 1.333),
        (0.51, 0.707, 0.79, 0.566, 1.26, 1.293),
        (0.72, 0.714, 0.789, 0.615, 1.13, 1.168),
        (0.95, 0.725, 0.787, 0.659, 0.967, 0.989),
        (1.15, 0.737, 0.782, 0.726, 0.787, 0.791),
    ]
    cab_rows = list(interpolated(cab, 6))

    # Surface with camber taper on windshield and roof; assigned regions share boundary.
    def top_grid(rows, name, material):
        v = []
        for x, _, _, w, z, c in rows:
            for j in range(17):
                t = -1 + j / 8
                v.append((x, t * w, z + (c - z) * (1 - t * t)))
        f = [
            (i * 17 + j, i * 17 + j + 1, (i + 1) * 17 + j + 1, (i + 1) * 17 + j)
            for i in range(len(rows) - 1)
            for j in range(16)
        ]
        ob = mesh(name, v, f, material)
        solid = ob.modifiers.new("Panel thickness", "SOLIDIFY")
        solid.thickness = 0.004
        return ob

    top_grid(cab_rows[:19], "Glass | windshield", glass)
    top_grid(cab_rows[18:37], "Roof | stamped silver", silver)
    top_grid(cab_rows[36:], "Glass | rear window", glass)

    def side_surface(rows, side, name, material):
        v = []
        for x, w, z, rw, rz, _ in rows:
            for k in range(9):
                t = k / 8
                y = (1 - t) * w + t * rw + 0.012 * math.sin(math.pi * t)
                v.append((x, side * y, (1 - t) * z + t * rz))
        f = [
            (i * 9 + j, i * 9 + j + 1, (i + 1) * 9 + j + 1, (i + 1) * 9 + j)
            for i in range(len(rows) - 1)
            for j in range(8)
        ]
        ob = mesh(name, v, f, material)
        s = ob.modifiers.new("Glazing thickness", "SOLIDIFY")
        s.thickness = 0.004
        return ob

    # Black perimeter follows the actual body/window coordinates.
    for side in (-1, 1):
        label = "L" if side < 0 else "R"
        side_surface(cab_rows, side, "Glass | side " + label, glass)
        curve("Upper window seal " + label, [(x, side * rw, rz) for x, w, z, rw, rz, c in cab_rows], 0.013, trim)
        curve("Lower window seal " + label, [(x, side * w, z) for x, w, z, rw, rz, c in cab_rows], 0.015, trim)
        # Pillars wrap the actual curved window edges, silver A/C and dark B.
        for name, rr, material, width in [("A", cab_rows[:19], silver, 0.022), ("C", cab_rows[36:], silver, 0.028)]:
            curve(name + " pillar " + label, [(x, side * rw, rz) for x, w, z, rw, rz, c in rr], width, material)
        x, w, z, rw, rz, c = cab_rows[30]
        side_surface([(x - 0.031, w, z, rw, rz, c), (x + 0.031, w, z, rw, rz, c)], side, "B pillar " + label, grille)

    # Black cabin tub and simple visible period interior.
    box("Interior | floor", (0.18, 0, 0.595), (1.48, 1.16, 0.07), grille, 0.04)
    box("Interior | dashboard", (-0.54, 0, 0.81), (0.27, 1.25, 0.145), grille, 0.061)
    box("Interior | center console", (0.15, 0, 0.704), (0.72, 0.19, 0.14), stitching, 0.035)
    for side in (-1, 1):
        y = side * 0.35
        box("Seat base " + str(side), (0.11, y, 0.725), (0.48, 0.42, 0.15), seats, 0.068)
        back = box("Seat back " + str(side), (0.38, y, 0.918), (0.14, 0.42, 0.405), seats, 0.07)
        back.rotation_euler.y = -0.15
        box("Seat headrest " + str(side), (0.42, y, 1.114), (0.15, 0.22, 0.17), seats, 0.052)
    box("Rear bench", (0.78, 0, 0.76), (0.32, 1.13, 0.14), seats, 0.065)
    # Right-hand drive rim and three steering spokes (inside the cabin).
    wheel_center = Vector((-0.40, 0.35, 0.918))
    curve(
        "Interior | steering wheel",
        [
            (
                wheel_center.x + 0.025 * math.sin(a),
                wheel_center.y + 0.143 * math.cos(a),
                wheel_center.z + 0.143 * math.sin(a),
            )
            for a in [math.tau * i / 64 for i in range(64)]
        ],
        0.017,
        trim,
        True,
    )
    for a in (0, math.tau / 3, 2 * math.tau / 3):
        curve(
            "Steering spoke",
            [
                wheel_center,
                (
                    wheel_center.x + 0.02 * math.sin(a),
                    wheel_center.y + 0.125 * math.cos(a),
                    wheel_center.z + 0.125 * math.sin(a),
                ),
            ],
            0.016,
            stitching,
        )

    curve("Steering column", [wheel_center, (-0.58, 0.35, 0.865)], 0.033, grille)

    # Body side seam projected along the actual loft profile, not floating trim.
    def surface_y(x, z):
        i = min(range(len(sampled)), key=lambda k: abs(sampled[k][0] - x))
        prof = profile(sampled[i])
        hits = []
        for (ya, za), (yb, zb) in zip(prof, prof[1:]):
            if min(za, zb) <= z <= max(za, zb) and abs(zb - za) > 1e-7:
                hits.append(ya + (yb - ya) * (z - za) / (zb - za))
        return max(hits) if hits else sampled[i][1]

    def seam(side, name, points, rad=0.003):
        dense = []
        for (ax, az), (bx, bz) in zip(points, points[1:]):
            for i in range(9):
                t = i / 9
                x = ax * (1 - t) + bx * t
                z = az * (1 - t) + bz * t
                dense.append((x, side * (surface_y(x, z) + rad * 0.4), z))
        x, z = points[-1]
        dense.append((x, side * (surface_y(x, z) + rad * 0.4), z))
        curve(name, dense, rad, trim)

    def top_z(x, y):
        # Sample exact piecewise roof/hood surface, interpolate across station slices.
        i = next((k for k in range(len(sampled) - 1) if sampled[k][0] <= x <= sampled[k + 1][0]), 0)

        def height(k):
            heights = []
            section = sections[k]
            for (a, za), (b, zb) in zip(section, section[1:] + section[:1]):
                if min(a, b) <= y <= max(a, b) and abs(b - a) > 1e-7:
                    heights.append(za + (zb - za) * (y - a) / (b - a))
            return max(heights)

        a, b = sampled[i][0], sampled[i + 1][0]
        t = (x - a) / (b - a)
        return height(i) * (1 - t) + height(i + 1) * t

    def top_seam(name, points):
        dense = []
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            for i in range(20):
                t = i / 20
                x, y = ax * (1 - t) + bx * t, ay * (1 - t) + by * t
                dense.append((x, y, top_z(x, y) + 0.001))
        x, y = points[-1]
        dense.append((x, y, top_z(x, y) + 0.001))
        curve(name, dense, 0.0026, trim)

    top_seam(
        "Hood panel shut line",
        [
            (-2.08, -0.64),
            (-1.99, -0.65),
            (-1.38, -0.66),
            (-0.87, -0.63),
            (-0.87, 0.63),
            (-1.38, 0.66),
            (-1.99, 0.65),
            (-2.08, 0.64),
            (-2.08, -0.64),
        ],
    )
    top_seam(
        "Trunk panel shut line",
        [(1.19, -0.645), (1.26, -0.675), (2.04, -0.69), (2.04, 0.69), (1.26, 0.675), (1.19, 0.645), (1.19, -0.645)],
    )

    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        seam(
            side,
            "Door shut line " + tag,
            [
                (-0.67, 0.747),
                (-0.60, 0.61),
                (-0.58, 0.24),
                (-0.52, 0.209),
                (0.66, 0.209),
                (0.72, 0.26),
                (0.71, 0.64),
                (0.60, 0.751),
            ],
        )
        seam(side, "OEM side molding " + tag, [(-0.87, 0.43), (-0.35, 0.43), (0.29, 0.43), (0.79, 0.43)], 0.008)
        yh = side * (surface_y(0.47, 0.695) + 0.007)
        box("Inset door handle " + tag, (0.47, yh, 0.695), (0.145, 0.018, 0.026), trim, 0.007)
        # Mounted mirror stalk meets the side-window base.
        curve("Mirror mount " + tag, [(-0.65, side * 0.69, 0.797), (-0.64, side * 0.81, 0.811)], 0.024, grille)
        mirror = box("Mirror shell " + tag, (-0.66, side * 0.867, 0.833), (0.205, 0.227, 0.104), silver, 0.048)
        mirror.rotation_euler.z = side * 0.08
        box("Mirror reflective face " + tag, (-0.552, side * 0.867, 0.836), (0.012, 0.166, 0.070), lamp, 0.027)

        # Housings, individual reflectors and transparent outer lens sit inside recess.
        box("Headlamp backing " + tag, (-2.101, side * 0.454, 0.502), (0.025, 0.515, 0.13), grille, 0.021)
        for y in (0.36, 0.56):
            cyl("Reflector " + tag, (-2.13, side * y, 0.502), 0.054, 0.024, lamp, "X")
            cyl("Bulb " + tag, (-2.149, side * y, 0.502), 0.021, 0.012, bulb, "X")
        box("Glass | headlight " + tag, (-2.216, side * 0.454, 0.502), (0.018, 0.510, 0.128), lens, 0.027)
        box("Signal lens " + tag, (-2.217, side * 0.68, 0.502), (0.02, 0.057, 0.118), amber, 0.013)
        box("Fog pocket " + tag, (-2.15, side * 0.584, 0.283), (0.022, 0.213, 0.081), grille, 0.016)
        cyl("Fog reflector " + tag, (-2.17, side * 0.584, 0.283), 0.031, 0.025, lamp, "X")
        box("Tail housing " + tag, (2.131, side * 0.47, 0.567), (0.025, 0.535, 0.111), grille, 0.014)
        box("Red tail lens " + tag, (2.216, side * 0.497, 0.567), (0.024, 0.474, 0.108), tail, 0.018)
        box("Reverse lamp " + tag, (2.217, side * 0.224, 0.567), (0.024, 0.072, 0.094), reverse, 0.012)
        box("Exhaust recess " + tag, (2.204, side * 0.61, 0.239), (0.035, 0.116, 0.074), grille, 0.02)
    # Grille slats set back from nose, real dark cavity.
    box("Front grille backing", (-2.10, 0, 0.288), (0.026, 0.72, 0.119), grille, 0.013)
    for z in (0.249, 0.281, 0.312, 0.341):
        box("Horizontal grille slat", (-2.183, 0, z), (0.026, 0.687, 0.012), grille, 0.005)
    box("Rear license plate recess", (2.23, 0, 0.411), (0.014, 0.322, 0.119), grille, 0.016)
    box("Blank rear plate", (2.245, 0, 0.411), (0.008, 0.282, 0.087), stitching, 0.012)
    # Small trunk lip integrated with the deck rather than a raised racing wing.
    lip = box("OEM trunk lip", (2.075, 0, 0.746), (0.18, 1.54, 0.052), silver, 0.025)
    lip.rotation_euler.y = -0.06

    # Layered rounded tire section: profile varies radius and lateral offset.
    # Each tire assembly has a separate empty at its rotation pivot.
    def lathe(name, center, profile_points, material, parent=None):
        v = []
        for ax, r in profile_points:
            for i in range(96):
                a = math.tau * i / 96
                v.append((r * math.sin(a), ax, r * math.cos(a)))
        f = [
            (
                j * 96 + i,
                j * 96 + (i + 1) % 96,
                ((j + 1) % len(profile_points)) * 96 + (i + 1) % 96,
                ((j + 1) % len(profile_points)) * 96 + i,
            )
            for j in range(len(profile_points))
            for i in range(96)
        ]
        ob = mesh(name, v, f, material, True, True)
        if parent:
            ob.parent = parent
        else:
            ob.location = center
        return ob

    # Four flush wheel packages. Tire tread ring profile has shallow continuous grooves.
    for x, axle in zip(centers, ("F", "R")):
        for side in (-1, 1):
            tag = axle + ("L" if side < 0 else "R")
            center = Vector((x, side * 0.785, wheel_z))
            root = bpy.data.objects.new("Wheel_" + tag, None)
            car.objects.link(root)
            root.location = center
            tire_profile = [
                (-0.102, 0.22),
                (-0.117, 0.255),
                (-0.115, 0.286),
                (-0.101, 0.306),
                (-0.081, 0.315),
                (-0.051, 0.316),
                (-0.047, 0.312),
                (-0.043, 0.316),
                (-0.018, 0.316),
                (-0.014, 0.312),
                (-0.01, 0.316),
                (0.012, 0.316),
                (0.016, 0.312),
                (0.020, 0.316),
                (0.046, 0.316),
                (0.050, 0.312),
                (0.054, 0.316),
                (0.081, 0.315),
                (0.101, 0.306),
                (0.115, 0.286),
                (0.117, 0.255),
                (0.102, 0.22),
            ]
            lathe("Tire_" + tag, center, tire_profile, tire, root)
            # Real cylindrical rotor and polished rim barrel, five broad OEM spokes.
            sy = side
            lathe(
                "Rim barrel_" + tag,
                center,
                [
                    (sy * 0.058, 0.206),
                    (sy * 0.114, 0.206),
                    (sy * 0.119, 0.218),
                    (sy * 0.119, 0.231),
                    (sy * 0.109, 0.235),
                    (sy * 0.064, 0.229),
                ],
                wheel,
                root,
            )
            disc = cyl("Brake rotor_" + tag, (0, sy * 0.074, 0), 0.175, 0.016, rotor, steps=96)
            disc.parent = root
            for r in (0.137, 0.165):
                lathe(
                    "Rotor face groove_" + tag,
                    center,
                    [(sy * 0.083, r - 0.001), (sy * 0.085, r), (sy * 0.083, r + 0.001)],
                    grille,
                    root,
                )
            # Separate caliper anchored to the car, behind the rotating wheel.
            box(
                "Caliper_" + tag,
                (x + 0.125, side * (0.785 + 0.081), wheel_z + 0.082),
                (0.069, 0.043, 0.103),
                caliper,
                0.018,
            )
            hub = cyl("Hub_" + tag, (0, sy * 0.115, 0), 0.062, 0.032, wheel)
            hub.parent = root
            bevel(hub, 0.008)
            for k in range(5):
                a = math.tau * k / 5
                ca, sa = math.cos(a), math.sin(a)
                coords = [(-0.025, 0.045), (0.025, 0.045), (0.048, 0.205), (-0.039, 0.205)]
                sv = []
                for ax in (sy * 0.089, sy * 0.123):
                    for u, r in coords:
                        sv.append((u * ca + r * sa, ax, r * ca - u * sa))
                spoke = mesh(
                    "Alloy spoke_" + tag,
                    sv,
                    [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
                    wheel,
                    False,
                    True,
                )
                spoke.parent = root
                bevel(spoke, 0.012, 3)
                bolt = cyl("Lug nut_" + tag, (0.037 * sa, sy * 0.134, 0.037 * ca), 0.008, 0.014, rotor, steps=12)
                bolt.parent = root
    # Studio setup, separate collection excluded from exported asset.
    floor = mat("Studio light gray", (0.40, 0.41, 0.43), 0, 0.7)
    ground = box("Studio floor", (0, 0, -0.055), (200, 200, 0.108), floor, 0)
    link(ground, studio)
    scene.world = bpy.data.worlds.new("Neutral studio")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.76, 0.78, 0.8, 1)
    scene.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.30

    def area(name, pos, dims, power, target=(0, 0, 0.6)):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = power * 0.68
        data.color = (1, 1, 1)
        data.shape = "RECTANGLE"
        data.size = dims[0]
        data.size_y = dims[1]
        ob = bpy.data.objects.new(name, data)
        studio.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()

    area("Overhead softbox", (0, 0, 5.5), (6, 4), 1000)
    area("Left fill", (-1, -4, 3), (5, 2.5), 700)
    area("Right fill", (1, 4, 3), (5, 2.5), 700)
    area("Front fill", (-5, 0, 2.8), (3, 3), 650)
    area("Rear fill", (5, 0, 3), (3, 3), 650)
    camera_data = bpy.data.cameras.new("Studio camera")
    camera = bpy.data.objects.new("Studio camera", camera_data)
    studio.objects.link(camera)
    camera.location = (-6.6, -5.1, 2.8)
    camera.rotation_euler = (Vector((0, 0, 0.65)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = 52
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 700
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    return {
        "name": "Sora 98",
        "mesh_count": sum(o.type == "MESH" for o in car.objects),
        "wheel_pivots": sorted(o.name for o in car.objects if o.name.startswith("Wheel_")),
    }
