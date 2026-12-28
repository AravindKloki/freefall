"""Original package-led Ardent GT surface/assembly benchmark.

Fixed design, no external mesh, texture, arbitrary script, or model API.
"""

from __future__ import annotations

import array
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from ardent_package import HARDPOINTS, PACKAGING


def create_ardent():
    p, h = PACKAGING, HARDPOINTS
    length = p["length_mm"] / 1000
    front = p["front_overhang_mm"] / 1000 - length / 2
    rear = front + p["wheelbase_mm"] / 1000
    tracks = [p["front_track_mm"] / 2000, p["rear_track_mm"] / 2000]
    radii = [
        (p[f"{a}_rim_mm"] + 2 * p[f"{a}_tire_width_mm"] * p[f"{a}_aspect_percent"] / 100) / 2000
        for a in ("front", "rear")
    ]
    widths = [p["front_tire_width_mm"] / 1000, p["rear_tire_width_mm"] / 1000]
    dash = front + h["dash_to_axle_mm"] / 1000
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = "Freefall | Ardent GT"
    scene.unit_settings.system = "METRIC"
    car = bpy.data.collections.new("ARDENT_GT")
    scene.collection.children.link(car)
    studio = bpy.data.collections.new("Studio")
    scene.collection.children.link(studio)

    def mat(name, rgb, metal=0, rough=0.33, coat=0, trans=0, emit=0):
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*rgb, 1)
        m.use_nodes = True
        n = m.node_tree.nodes.get("Principled BSDF")
        for k, v in {
            "Base Color": (*rgb, 1),
            "Metallic": metal,
            "Roughness": rough,
            "Coat Weight": coat,
            "Coat Roughness": 0.19,
            "Transmission Weight": trans,
            "IOR": 1.45,
            "Emission Color": (*rgb, 1),
            "Emission Strength": emit,
        }.items():
            n.inputs[k].default_value = v
        return m

    paint = mat("01 Titanium silver", (0.17, 0.22, 0.29), 0.74, 0.25, 0.48)
    graphite = mat("02 Graphite satin", (0.022, 0.026, 0.033), 0.45, 0.36)
    rubber = mat("03 Rubber", (0.012, 0.014, 0.017), 0, 0.79)
    seal = mat("04 Seals", (0.011, 0.014, 0.017), 0.05, 0.55)
    glass = mat("05 Clear tinted glazing", (0.24, 0.34, 0.40), 0, 0.09, 0, 0.94)
    clear = mat("06 Optical polycarbonate", (0.20, 0.28, 0.35), 0, 0.075, 0, 0.94)
    clear.node_tree.nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value = 0.18
    glass.node_tree.nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value = 0.25
    polished = mat("07 Gunmetal alloy", (0.44, 0.47, 0.5), 0.87, 0.25, 0.25)
    rotor = mat("08 Brake steel", (0.28, 0.30, 0.31), 0.84, 0.4)
    copper = mat("09 Copper caliper", (0.43, 0.12, 0.028), 0.45, 0.31)
    lamp = mat("10 Ice light", (0.65, 0.84, 1), 0.12, 0.19, 0, 0, 1.6)
    tail = mat("11 Red lamp", (0.48, 0.009, 0.019), 0.25, 0.23, 0.42, 0, 0.3)
    amber = mat("12 Amber reflector", (0.78, 0.23, 0.035), 0.25, 0.27, 0.3)
    fabric = mat("13 Charcoal upholstery", (0.046, 0.05, 0.058), 0, 0.75)
    cabin_trim = mat("14 Interior trim", (0.11, 0.12, 0.14), 0.25, 0.43)
    metal = mat("15 Brushed aluminum", (0.55, 0.57, 0.6), 0.9, 0.32)

    def texture(name, size, pattern):
        im = bpy.data.images.new(name, width=size, height=size, alpha=False)
        buf = array.array("f")
        for y in range(size):
            for x in range(size):
                v = pattern(x, y)
                buf.extend((*v, 1))
        im.pixels.foreach_set(buf)
        im.pack()
        return im

    def noise(x, y):
        return ((x * 73856093 ^ y * 19349663) & 255) / 255

    def grille_pattern(x, y):
        u = x % 18
        v = y % 16
        line = u < 2 or v < 2 or ((x + (y // 16) * 9) % 18 < 2 and y % 16 < 9)
        q = 0.12 if line else 0.012 + 0.007 * noise(x, y)
        return q, q * 1.02, q * 1.04

    def cloth_pattern(x, y):
        q = 0.038 + 0.022 * noise(x, y) + 0.015 * ((x + y) % 4 == 0)
        return q, q * 1.04, q * 1.1

    def rubber_pattern(x, y):
        q = 0.012 + 0.009 * noise(x, y) + 0.012 * ((x + 2 * y) % 19 < 3)
        return q, q, q

    def lens_pattern(x, y):
        q = 0.32 + 0.16 * (x % 13 < 3) + 0.045 * (y % 10 < 2)
        return q, 0.009 + 0.008 * (x % 13 < 3), 0.017

    def textured(base, name, pattern):
        m = base.copy()
        m.name = name
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = texture(name + " image", 256, pattern)
        m.node_tree.links.new(t.outputs["Color"], m.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
        return m

    grille = textured(graphite, "16 Authored grille pattern", grille_pattern)
    grille.node_tree.nodes.get("Principled BSDF").inputs["Metallic"].default_value = 0
    grille.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.68
    cloth = textured(fabric, "17 Authored fabric pattern", cloth_pattern)
    tread = textured(rubber, "18 Authored rubber pattern", rubber_pattern)
    redglass = textured(tail, "19 Authored tail pattern", lens_pattern)

    def link(ob, collection=car):
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        collection.objects.link(ob)
        return ob

    def active(ob):
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob

    def apply(ob):
        active(ob)
        for m in list(ob.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)

    def mesh(name, verts, faces, m, smooth=True, closed=False):
        d = bpy.data.meshes.new(name + " mesh")
        d.from_pydata(verts, [], faces)
        d.update()
        if closed:
            bm = bmesh.new()
            bm.from_mesh(d)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(d)
            bm.free()
        ob = bpy.data.objects.new(name, d)
        car.objects.link(ob)
        if m:
            d.materials.append(m)
        for f in d.polygons:
            f.use_smooth = smooth
        return ob

    def bevel(ob, r=0.012, n=3):
        m = ob.modifiers.new("Edge radius", "BEVEL")
        m.width = r
        m.segments = n
        m.limit_method = "ANGLE"
        return m

    def solidify(ob, t=0.012):
        m = ob.modifiers.new("Panel thickness", "SOLIDIFY")
        m.thickness = t
        m.offset = -1
        return m

    def box(name, pos, dims, m, r=0.015):
        bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
        ob = link(bpy.context.object)
        ob.name = name
        ob.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        if m:
            ob.data.materials.append(m)
        if r:
            bevel(ob, r, 3)
        return ob

    def cyl(name, pos, r, dep, m, axis="Y", steps=48):
        rot = {"Y": (math.pi / 2, 0, 0), "X": (0, math.pi / 2, 0), "Z": (0, 0, 0)}[axis]
        bpy.ops.mesh.primitive_cylinder_add(vertices=steps, radius=r, depth=dep, location=pos, rotation=rot)
        ob = link(bpy.context.object)
        ob.name = name
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        if m:
            ob.data.materials.append(m)
        for f in ob.data.polygons:
            f.use_smooth = len(f.vertices) == 4
        return ob

    def curve(name, pts, r, m, cyclic=False):
        d = bpy.data.curves.new(name, "CURVE")
        d.dimensions = "3D"
        d.bevel_depth = r
        d.bevel_resolution = 2
        s = d.splines.new("POLY")
        s.points.add(len(pts) - 1)
        for q, co in zip(s.points, pts):
            q.co = (*co, 1)
        s.use_cyclic_u = cyclic
        ob = bpy.data.objects.new(name, d)
        car.objects.link(ob)
        d.materials.append(m)
        return ob

    def uv_planar(ob, a, b):
        d = ob.data
        uv = d.uv_layers.get("UVMap") or d.uv_layers.new(name="UVMap")
        lo = [min(v.co[k] for v in d.vertices) for k in (a, b)]
        hi = [max(v.co[k] for v in d.vertices) for k in (a, b)]
        for l in d.loops:
            v = d.vertices[l.vertex_index].co
            uv.data[l.index].uv = ((v[a] - lo[0]) / max(1e-8, hi[0] - lo[0]), (v[b] - lo[1]) / max(1e-8, hi[1] - lo[1]))

    def interpolate(rows, steps):
        for i in range(len(rows) - 1):
            a, b = rows[i : i + 2]
            prev = rows[max(0, i - 1)]
            nex = rows[min(len(rows) - 1, i + 2)]
            for k in range(steps):
                t = k / steps
                row = [a[0] * (1 - t) + b[0] * t]
                for j in range(1, len(a)):
                    q = (
                        (2 * t**3 - 3 * t * t + 1) * a[j]
                        + (t**3 - 2 * t * t + t) * (b[j] - prev[j]) * 0.5
                        + (-2 * t**3 + 3 * t * t) * b[j]
                        + (t**3 - t * t) * (nex[j] - a[j]) * 0.5
                    )
                    row.append(max(min(a[j], b[j]), min(max(a[j], b[j]), q)))
                yield row
        yield rows[-1]

    # Longitudinal surface stations keyed to real package axle/dash positions.
    # x, halfwidth, sill, shoulder, hood/deck crown. Separate from adornment.
    stations = [
        (-2.4, 0.82, 0.235, 0.635, 0.64),
        (-2.31, 0.9, 0.197, 0.685, 0.675),
        (-2.12, 0.93, 0.15, 0.744, 0.718),
        (-1.75, 0.94, 0.127, 0.805, 0.756),
        (front, 0.94, 0.12, 0.845, 0.788),
        (-1.02, 0.928, 0.125, 0.833, 0.821),
        (dash, 0.906, 0.125, 0.819, 0.84),
        (-0.35, 0.91, 0.124, 0.817, 0.846),
        (0.18, 0.914, 0.124, 0.836, 0.852),
        (0.75, 0.932, 0.13, 0.875, 0.872),
        (rear, 0.94, 0.133, 0.905, 0.89),
        (1.82, 0.931, 0.15, 0.886, 0.882),
        (2.126, 0.912, 0.18, 0.849, 0.85),
        (2.31, 0.884, 0.218, 0.806, 0.808),
        (2.4, 0.82, 0.253, 0.764, 0.78),
    ]
    sampled = list(interpolate(stations, 6))

    def section(row):
        x, w, b, s, t = row
        half = [
            (0, b),
            (0.55 * w, b),
            (0.81 * w, b + 0.007),
            (0.93 * w, b + 0.038),
            (0.98 * w, b + 0.083),
            (w, b + (s - b) * 0.39),
            (0.999 * w, b + (s - b) * 0.64),
            (0.978 * w, s - 0.045),
            (0.932 * w, s + 0.005),
            (0.82 * w, s + 0.022),
            (0.64 * w, t - 0.005),
            (0.39 * w, t + 0.004),
            (0, t + 0.009),
        ]
        side = list(interpolate(half, 3))
        return side + [(-y, z) for y, z in reversed(side[1:-1])]

    sections = [section(r) for r in sampled]
    n = len(sections[0])

    def endcurve(x, y, width):
        # Front & rear bumper corner setback, gradually vanishing along length.
        v = abs(y) / width
        return x + (0.11 * v * v * max(0, (-x - 2.02) / 0.38) if x < 0 else -0.11 * v * v * max(0, (x - 2.02) / 0.38))

    def sculpt_z(row, y, z):
        # Shallow integrated twin bonnet power ridges, blending into the crown.
        x = row[0]
        if -2.16 < x < -0.90 and z > row[3] - 0.025 and abs(y) < 0.67:
            envelope = math.sin(math.pi * (x + 2.16) / 1.26) ** 2
            return z + 0.036 * envelope * math.exp(-(((abs(y) - 0.30) / 0.13) ** 2))
        return z

    verts = [
        (endcurve(row[0], y, row[1]), y, sculpt_z(row, y, z)) for row, sect in zip(sampled, sections) for y, z in sect
    ]
    faces = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(len(sampled) - 1)
        for j in range(n)
    ]
    # Fan caps at nose and tail are slightly crowned rather than coplanar faces.
    for at, rev in [(0, True), (len(sampled) - 1, False)]:
        row = sampled[at]
        idx = len(verts)
        verts.append((row[0], 0, (row[2] + row[4]) / 2))
        for j in range(n):
            a, b = at * n + j, at * n + (j + 1) % n
            faces.append((idx, b, a) if rev else (idx, a, b))
    body = mesh("Body | main shell", verts, faces, paint, True, True)

    def bool_apply(obj, cut, op):
        active(obj)
        m = obj.modifiers.new("Functional recess", "BOOLEAN")
        m.operation = op
        m.solver = "EXACT"
        m.object = cut
        bpy.ops.object.modifier_apply(modifier=m.name)

    def cut(obj, cutter):
        apply(cutter)
        bool_apply(obj, cutter, "DIFFERENCE")
        bpy.data.objects.remove(cutter, do_unlink=True)

    def prism(name, pts, lo, hi, axis, scale=1):
        c1 = sum(a for a, b in pts) / len(pts)
        c2 = sum(b for a, b in pts) / len(pts)
        pts = [(c1 + (a - c1) * scale, c2 + (b - c2) * scale) for a, b in pts]
        v = []
        for k in (lo, hi):
            for a, b in pts:
                v.append((k, a, b) if axis == "X" else (a, k, b) if axis == "Y" else (a, b, k))
        k = len(pts)
        f = [tuple(range(k)), tuple(range(2 * k - 1, k - 1, -1))] + [
            (i, (i + 1) % k, (i + 1) % k + k, i + k) for i in range(k)
        ]
        return mesh(name, v, f, None, False, True)

    for x, r, w, tr, arch in zip(
        (front, rear), radii, widths, tracks, (h["front_arch_top_mm"] / 1000, h["rear_arch_top_mm"] / 1000)
    ):
        # Use the explicit arch top rather than arbitrarily oversizing the wheel.
        arch_radius = arch - r
        for side in (-1, 1):
            cut(body, cyl("Arch cutter", (x, side * tr, r), arch_radius, w + 0.28, None, steps=72))
    cut(body, box("Cabin void", (0.34, 0, 0.94), (2.02, 1.34, 0.77), None, 0.12))

    def physical_panel(name, pts, lo, hi, axis, pivot, normal_axis, sign, thickness, parent=None):
        keep = prism("panel tool", pts, lo, hi, axis, 0.997)
        gap = prism("clearance tool", pts, lo, hi, axis, 1.002)
        ob = body.copy()
        ob.data = body.data.copy()
        ob.name = name
        car.objects.link(ob)
        bool_apply(ob, keep, "INTERSECT")
        bool_apply(body, gap, "DIFFERENCE")
        bpy.data.objects.remove(keep, do_unlink=True)
        bpy.data.objects.remove(gap, do_unlink=True)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.normal_update()
        drop = [f for f in bm.faces if f.normal[normal_axis] * sign < 0.28]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
        if not ob.data.polygons:
            raise RuntimeError("Missing panel geometry: " + name)
        solidify(ob, thickness)
        apply(ob)
        ob.data.transform(Matrix.Translation(-Vector(pivot)))
        ob.location = pivot
        if parent:
            ob.parent = parent
        return ob

    hood = physical_panel(
        "Hood",
        [(-2.17, -0.63), (-2.06, -0.69), (-0.80, -0.665), (-0.80, 0.665), (-2.06, 0.69), (-2.17, 0.63)],
        0.56,
        1.1,
        "Z",
        (dash - 0.045, 0, 0.83),
        2,
        1,
        0.014,
    )
    trunk = physical_panel(
        "Trunk",
        [(1.44, -0.61), (1.57, -0.70), (2.22, -0.69), (2.22, 0.69), (1.57, 0.70), (1.44, 0.61)],
        0.67,
        1.1,
        "Z",
        (1.46, 0, 0.87),
        2,
        1,
        0.014,
    )
    doors = {}
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        pts = [
            (-0.77, 0.814),
            (-0.72, 0.58),
            (-0.65, 0.235),
            (-0.57, 0.194),
            (0.79, 0.195),
            (0.87, 0.26),
            (0.82, 0.66),
            (0.72, 0.843),
        ]
        doors[tag] = physical_panel(
            "Door_" + tag,
            pts,
            min(side * 0.625, side * 1.2),
            max(side * 0.625, side * 1.2),
            "Y",
            (-0.738, side * 0.88, 0.52),
            1,
            side,
            0.036,
        )

    # Original functional-looking, recessed bonnet extractors follow the actual
    # curved panel surface. Model openings before adding textured inserts.
    bpy.context.view_layer.update()
    for side in (-1, 1):
        pts = [(-1.65, side * 0.22), (-1.28, side * 0.22), (-1.26, side * 0.39), (-1.60, side * 0.39)]
        inv = hood.matrix_world.inverted()
        locations = []
        for x, y in pts:
            hit, loc, _, _ = hood.ray_cast(inv @ Vector((x, y, 1.6)), Vector((0, 0, -1)))
            if not hit:
                raise RuntimeError("Bonnet vent missed the package-led hood surface")
            v = hood.matrix_world @ loc
            locations.append((x, y, v.z - 0.015))
        cut(hood, prism("Bonnet vent opening", pts, 0.5, 1.2, "Z"))
        vent = mesh("Bonnet extractor grille " + str(side), locations, [(0, 1, 2, 3)], grille, False)
        uv_planar(vent, 0, 1)
        solidify(vent, 0.008)
        bpy.context.view_layer.update()
        world = vent.matrix_world.copy()
        vent.parent = hood
        vent.matrix_parent_inverse = hood.matrix_world.inverted()
        vent.matrix_world = world

    # Nose / tail pocket geometry: exact extruded polygon openings, not floating decals.
    def fascia(name, pts, m, front_side=True, depth=0.008, offset=0):
        # Derived from the cap's lateral nose/rear curvature at the face.
        vs = []
        for y, z in pts:
            face = (
                (-length / 2 + 0.11 * (abs(y) / 0.82) ** 2)
                if front_side
                else (length / 2 - 0.11 * (abs(y) / 0.82) ** 2)
            )
            vs.append((face + offset, y, z))
        ob = mesh(name, vs, [tuple(range(len(vs)))], m, False)
        uv_planar(ob, 1, 2)
        solidify(ob, depth)
        return ob

    def opening(name, pts, front_side=True):
        cut(body, prism("Pocket tool", pts, -2.49 if front_side else 2.17, -2.17 if front_side else 2.49, "X"))

    # Original narrow, trapezoidal lamp split and wide lower air inlet.
    upper = [(-0.43, 0.45), (-0.36, 0.585), (0.36, 0.585), (0.43, 0.45), (0.34, 0.424), (-0.34, 0.424)]
    lower = [(-0.61, 0.282), (-0.55, 0.361), (0.55, 0.361), (0.61, 0.282), (0.50, 0.251), (-0.50, 0.251)]
    for name, pts in [("Upper intake", upper), ("Lower radiator inlet", lower)]:
        opening(name, pts)
        fascia(name + " | recessed textured grille", pts, grille, True, 0.01, 0.035)
    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        lamp_pts = [
            (side * 0.48, 0.574),
            (side * 0.76, 0.646),
            (side * 0.845, 0.602),
            (side * 0.79, 0.538),
            (side * 0.51, 0.529),
        ]
        opening("Headlamp " + tag, lamp_pts)
        fascia("Headlamp housing " + tag, lamp_pts, graphite, True, 0.015, 0.075)
        # Two compact recessed lens elements and a single sharp white signature.
        for yy in (0.60, 0.742):
            loc = (-2.372 + 0.11 * (yy / 0.82) ** 2, side * yy, 0.575 if yy < 0.7 else 0.594)
            cyl("Projector " + tag, loc, 0.024, 0.018, metal, "X", 32)
            cyl("Projector light " + tag, (loc[0] - 0.014, loc[1], loc[2]), 0.015, 0.008, lamp, "X", 24)
        pts = [(-2.4 + 0.11 * (abs(y) / 0.82) ** 2 + 0.008, y, z - 0.014) for y, z in lamp_pts[:3]]
        curve("DRL blade " + tag, pts, 0.011, lamp)
        fascia("Headlight glass " + tag, lamp_pts, clear, True, 0.004, -0.004)
        vent = [(side * 0.65, 0.289), (side * 0.774, 0.353), (side * 0.782, 0.284), (side * 0.72, 0.258)]
        opening("Brake cooling " + tag, vent)
        fascia("Brake duct texture " + tag, vent, grille, True, 0.012, 0.055)
        # Original rear horizontal segmented signature follows tapered tail.
        tail_pts = [
            (side * 0.15, 0.686),
            (side * 0.70, 0.721),
            (side * 0.815, 0.688),
            (side * 0.782, 0.607),
            (side * 0.17, 0.605),
        ]
        opening("Rear lamp " + tag, tail_pts, False)
        fascia("Tail black housing " + tag, tail_pts, graphite, False, 0.014, -0.038)
        for i in range(3):
            a = 0.19 + i * 0.188
            b = a + 0.166
            q = [(side * a, 0.625), (side * b, 0.633), (side * b, 0.686), (side * a, 0.68)]
            fascia("Tail lens segment " + tag, q, redglass, False, 0.008, -0.006)
        # Amber side reflector fits inside lower front shoulder.
        fascia(
            "Front amber marker " + tag,
            [(side * 0.805, 0.424), (side * 0.847, 0.445), (side * 0.845, 0.413), (side * 0.807, 0.398)],
            amber,
            True,
            0.006,
            0.002,
        )
    plate_pts = [(-0.18, 0.377), (0.18, 0.377), (0.18, 0.50), (-0.18, 0.50)]
    opening("Rear number plate pocket", plate_pts, False)
    fascia("Rear plate recess", plate_pts, graphite, False, 0.012, -0.038)
    fascia(
        "Blank number plate",
        [(-0.146, 0.395), (0.146, 0.395), (0.146, 0.480), (-0.146, 0.480)],
        metal,
        False,
        0.006,
        -0.013,
    )
    # Clean edges at recesses without rounding out the designed surface.
    bevel(body, 0.008, 3)

    # Greenhouse shares stations for the metal roof and side/glass contours.
    # Height and dash are explicitly tied to the package. Roof flows back into broad deck.
    cabin = [
        (dash, 0.704, 0.836, 0.702, 0.838, 0.845),
        (-0.56, 0.72, 0.843, 0.655, 1.018, 1.04),
        (-0.32, 0.724, 0.847, 0.589, 1.214, 1.249),
        (-0.09, 0.725, 0.85, 0.569, 1.309, 1.354),
        (0.13, 0.725, 0.853, 0.574, 1.326, 1.37),
        (0.39, 0.728, 0.858, 0.578, 1.319, 1.362),
        (0.62, 0.732, 0.864, 0.597, 1.287, 1.328),
        (0.84, 0.743, 0.871, 0.642, 1.203, 1.24),
        (1.09, 0.759, 0.882, 0.692, 1.062, 1.088),
        (1.34, 0.767, 0.891, 0.747, 0.914, 0.931),
        (1.47, 0.768, 0.894, 0.765, 0.897, 0.902),
    ]
    rows = list(interpolate(cabin, 5))

    def top_patch(name, rr, m):
        v = [(x, w * t, z + (c - z) * (1 - t * t)) for x, _, _, w, z, c in rr for t in [j / 6 - 1 for j in range(13)]]
        f = [
            (i * 13 + j, i * 13 + j + 1, (i + 1) * 13 + j + 1, (i + 1) * 13 + j)
            for i in range(len(rr) - 1)
            for j in range(12)
        ]
        ob = mesh(name, v, [tuple(reversed(q)) for q in f], m)
        solidify(ob, 0.005)
        uv_planar(ob, 0, 1)
        return ob

    top_patch("Front windscreen", rows[:16], glass)
    top_patch("Roof | crowned skin", rows[15:31], paint)
    top_patch("Rear windscreen", rows[30:], glass)

    def side_patch(name, rr, side, m):
        v = [
            (x, side * ((1 - t) * w + t * rw + 0.009 * math.sin(math.pi * t)), (1 - t) * z + t * rz)
            for x, w, z, rw, rz, c in rr
            for t in [j / 6 for j in range(7)]
        ]
        f = [
            (i * 7 + j, i * 7 + j + 1, (i + 1) * 7 + j + 1, (i + 1) * 7 + j)
            for i in range(len(rr) - 1)
            for j in range(6)
        ]
        ob = mesh(name, v, f if side > 0 else [tuple(reversed(q)) for q in f], m)
        solidify(ob, 0.004)
        uv_planar(ob, 0, 2)
        return ob

    def parent_keep(ob, parent):
        bpy.context.view_layer.update()
        m = ob.matrix_world.copy()
        ob.parent = parent
        ob.matrix_parent_inverse = parent.matrix_world.inverted()
        ob.matrix_world = m

    for side in (-1, 1):
        tag = "L" if side < 0 else "R"
        window = side_patch("Door glass " + tag, rows[:34], side, glass)
        parent_keep(window, doors[tag])
        side_patch("Rear quarter glass " + tag, rows[33:], side, glass)
        curve("Upper DLO surround " + tag, [(x, side * rw, rz) for x, w, z, rw, rz, c in rows], 0.015, seal)
        belt = curve("Door belt seal " + tag, [(x, side * w, z) for x, w, z, rw, rz, c in rows[:34]], 0.012, seal)
        parent_keep(belt, doors[tag])
        curve("Rear lower window seal " + tag, [(x, side * w, z) for x, w, z, rw, rz, c in rows[33:]], 0.014, seal)
        for label, rr, m, rad in [("A pillar", rows[:16], paint, 0.023), ("C pillar", rows[30:], paint, 0.046)]:
            curve(label + " " + tag, [(x, side * rw, rz) for x, w, z, rw, rz, c in rr], rad, m)
        r = rows[33]
        x, w, z, rw, rz, c = r
        side_patch("B pillar " + tag, [(x - 0.035, w, z, rw, rz, c), (x + 0.035, w, z, rw, rz, c)], side, graphite)
        # Mirrors physically mounted at the door A-pillar base.
        st = curve(
            "Mirror mount " + tag,
            [(dash + 0.12, side * 0.73, 0.863), (dash + 0.105, side * 0.9, 0.888)],
            0.025,
            graphite,
        )
        parent_keep(st, doors[tag])
        mir = box("Mirror cap " + tag, (dash + 0.075, side * 0.983, 0.91), (0.211, 0.224, 0.10), paint, 0.042)
        mir.rotation_euler.z = side * 0.08
        parent_keep(mir, doors[tag])
        mg = box("Mirror glass " + tag, (dash + 0.18, side * 0.983, 0.908), (0.010, 0.16, 0.061), metal, 0.016)
        parent_keep(mg, doors[tag])
        handle = box("Door flush handle " + tag, (0.58, side * 0.91, 0.792), (0.146, 0.017, 0.028), graphite, 0.009)
        parent_keep(handle, doors[tag])
        # Low rocker panel and sculpted sill, attached to main chassis.
        box("Rocker insert " + tag, (0.0, side * 0.893, 0.17), (1.72, 0.10, 0.08), graphite, 0.028)
    # Restrained deck lip attached to actual trunk; dark lower aero / twin tips.
    lip = box("Deck trailing lip", (2.12, 0, 0.844), (0.19, 1.55, 0.049), paint, 0.023)
    parent_keep(lip, trunk)
    # Small contoured lower lip follows the actual nose setback.
    splitter_verts = []
    for j in range(17):
        y = -0.835 + 1.67 * j / 16
        face = -2.4 + 0.11 * (abs(y) / 0.82) ** 2
        splitter_verts += [(face - 0.003, y, 0.164), (face + 0.16, y, 0.170)]
    splitter = mesh(
        "Front integrated lower lip",
        splitter_verts,
        [(2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2) for j in range(16)],
        graphite,
    )
    solidify(splitter, 0.030)
    bevel(splitter, 0.008, 2)
    box("Rear valance", (2.26, 0, 0.25), (0.20, 1.66, 0.15), graphite, 0.04)
    for side in (-1, 1):
        cyl("Exhaust metallic tip", (2.345, side * 0.58, 0.29), 0.058, 0.085, metal, "X", 40)
        cyl("Exhaust aperture", (2.391, side * 0.58, 0.29), 0.043, 0.012, graphite, "X", 32)
    for i in range(4):
        box("Rear diffuser fin", (2.20, (i - 1.5) * 0.22, 0.187), (0.25, 0.022, 0.12), graphite, 0.009)
    # Actual interior volume with modest visible textures and dashboard.
    box("Cabin floor", (0.32, 0, 0.55), (1.94, 1.31, 0.072), graphite, 0.035)
    box("Dashboard", (-0.51, 0, 0.865), (0.40, 1.34, 0.154), graphite, 0.065)
    box("Center console", (0.12, 0, 0.704), (0.84, 0.205, 0.165), cabin_trim, 0.035)
    box("Instrument hood", (-0.43, 0.34, 0.96), (0.18, 0.35, 0.12), graphite, 0.033)
    box("Instrument screen", (-0.322, 0.34, 0.974), (0.014, 0.275, 0.083), graphite, 0.009)
    for side in (-1, 1):
        y = side * 0.346
        seat = box("Seat base " + str(side), (0.20, y, 0.72), (0.49, 0.43, 0.16), cloth, 0.067)
        uv_planar(seat, 0, 1)
        back = box("Seat bolster " + str(side), (0.41, y, 0.945), (0.155, 0.42, 0.39), cloth, 0.072)
        back.rotation_euler.y = -0.13
        uv_planar(back, 1, 2)
        box("Headrest " + str(side), (0.443, y, 1.14), (0.147, 0.225, 0.162), fabric, 0.052)
    box("Rear bench", (0.90, 0, 0.755), (0.39, 1.12, 0.15), cloth, 0.065)
    wc = Vector((-0.34, 0.34, 0.99))
    curve(
        "Steering wheel",
        [
            wc + Vector((0.02 * math.sin(a), 0.145 * math.cos(a), 0.145 * math.sin(a)))
            for a in [math.tau * k / 48 for k in range(48)]
        ],
        0.016,
        seal,
        True,
    )
    for a in (0, math.tau / 3, 2 * math.tau / 3):
        curve(
            "Steering spoke",
            [wc, wc + Vector((0.02 * math.sin(a), 0.12 * math.cos(a), 0.12 * math.sin(a)))],
            0.014,
            metal,
        )
    curve("Steering column", [wc, (-0.60, 0.34, 0.863)], 0.032, graphite)
    # Packaged engine bay, geometry is a visual engine envelope not mechanical simulation.
    box("Engine bay liner", (-1.28, 0, 0.56), (1.24, 1.24, 0.055), graphite, 0.03)
    box("Engine cover", (-1.31, 0, 0.68), (0.64, 0.58, 0.15), graphite, 0.041)
    for side in (-1, 1):
        box("Engine alloy rail", (-1.31, side * 0.235, 0.758), (0.53, 0.105, 0.04), metal, 0.018)
        curve(
            "Engine intake pipe",
            [(-1.1, side * 0.23, 0.74), (-1.05, side * 0.36, 0.69), (-1.27, side * 0.43, 0.64)],
            0.038,
            graphite,
        )
    box("Radiator envelope", (-2.03, 0, 0.59), (0.10, 1.15, 0.15), graphite, 0.025)
    box("Battery", (-0.94, -0.47, 0.635), (0.20, 0.23, 0.09), graphite, 0.018)

    # Shared wheel proportions derived exactly from package tire radius and track.
    def lathe(name, prof, m, root, steps=48):
        v = [
            (r * math.sin(a), y, r * math.cos(a)) for y, r in prof for a in [math.tau * i / steps for i in range(steps)]
        ]
        f = [
            (
                j * steps + i,
                j * steps + (i + 1) % steps,
                ((j + 1) % len(prof)) * steps + (i + 1) % steps,
                ((j + 1) % len(prof)) * steps + i,
            )
            for j in range(len(prof))
            for i in range(steps)
        ]
        ob = mesh(name, v, f, m, True, True)
        ob.parent = root
        # Per-wheel radial UVs preserve authored rubber detail.
        uv = ob.data.uv_layers.new(name="UVMap")
        for l in ob.data.loops:
            v = ob.data.vertices[l.vertex_index].co
            uv.data[l.index].uv = ((math.atan2(v.x, v.z) / math.tau) % 1, (v.y + 0.15) / 0.3)
        return ob

    for axle, x, r, w, tr in zip(("F", "R"), (front, rear), radii, widths, tracks):
        for side in (-1, 1):
            tag = axle + ("L" if side < 0 else "R")
            root = bpy.data.objects.new("Wheel_" + tag, None)
            car.objects.link(root)
            root.location = (x, side * tr, r)
            half = w / 2
            lathe(
                "Tire_" + tag,
                [
                    (-half * 0.95, 0.243),
                    (-half, 0.282),
                    (-half * 0.94, r - 0.026),
                    (-half * 0.80, r - 0.005),
                    (-half * 0.55, r),
                    (half * 0.55, r),
                    (half * 0.8, r - 0.005),
                    (half * 0.94, r - 0.026),
                    (half, 0.282),
                    (half * 0.95, 0.243),
                ],
                tread,
                root,
                56,
            )
            sy = side
            lathe(
                "Alloy rim_" + tag,
                [
                    (sy * (half - 0.045), 0.207),
                    (sy * (half + 0.003), 0.207),
                    (sy * (half + 0.005), 0.24),
                    (sy * (half - 0.006), 0.247),
                    (sy * (half - 0.057), 0.244),
                ],
                polished,
                root,
                56,
            )
            disc = cyl("Brake rotor_" + tag, (0, sy * (half - 0.034), 0), 0.184, 0.014, rotor, steps=48)
            disc.parent = root
            # Rotor rings and five swept spokes, not generic cylindrical hubs alone.
            lathe(
                "Rotor edge_" + tag,
                [
                    (sy * (half - 0.025), 0.174),
                    (sy * (half - 0.023), 0.174),
                    (sy * (half - 0.023), 0.177),
                    (sy * (half - 0.025), 0.177),
                ],
                metal,
                root,
                40,
            )
            hub = cyl("Hub_" + tag, (0, sy * (half + 0.004), 0), 0.065, 0.032, polished, steps=32)
            hub.parent = root
            bevel(hub, 0.006, 2)
            for i in range(5):
                a = math.tau * i / 5
                ca, sa = math.cos(a), math.sin(a)
                pts = [(-0.022, 0.051), (0.023, 0.052), (0.043, 0.205), (0.007, 0.24), (-0.025, 0.23)]
                v = [
                    (u * ca + d * sa, y, d * ca - u * sa)
                    for y in (sy * (half - 0.025), sy * (half + 0.007))
                    for u, d in pts
                ]
                n2 = len(pts)
                faces = [tuple(range(n2)), tuple(range(2 * n2 - 1, n2 - 1, -1))] + [
                    (j, (j + 1) % n2, (j + 1) % n2 + n2, j + n2) for j in range(n2)
                ]
                spoke = mesh("Swept spoke_" + tag, v, faces, polished, False, True)
                spoke.parent = root
                bevel(spoke, 0.009, 2)
                bolt = cyl("Lug_" + tag, (0.036 * sa, sy * (half + 0.022), 0.036 * ca), 0.008, 0.012, metal, steps=10)
                bolt.parent = root
            box(
                "Brake caliper_" + tag,
                (x + 0.136, side * (tr + half - 0.035), r + 0.087),
                (0.079, 0.04, 0.125),
                copper,
                0.017,
            )
    # Studio only; excluded from vehicle export. Neutral light shapes reveal highlights.
    floor = mat("Studio | pale neutral", (0.32, 0.33, 0.35), 0, 0.68)
    plane = box("Ground", (0, 0, -0.055), (200, 200, 0.107), floor, 0)
    link(plane, studio)
    scene.world = bpy.data.worlds.new("Neutral world")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.74, 0.77, 0.81, 1)
    scene.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.30

    def area(name, pos, size, power):
        d = bpy.data.lights.new(name, "AREA")
        d.energy = power * 0.78
        d.shape = "RECTANGLE"
        d.size = size[0]
        d.size_y = size[1]
        ob = bpy.data.objects.new(name, d)
        studio.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (Vector((0, 0, 0.68)) - ob.location).to_track_quat("-Z", "Y").to_euler()

    area("Top long softbox", (0, 1, 5.1), (7, 1.7), 1300)
    area("Key softbox", (-3, -4, 4.2), (5, 3), 950)
    area("Opposite fill", (2, 4, 3.1), (4, 2.5), 780)
    area("Fascia fill", (-5, 1.5, 2.5), (3, 2), 600)
    area("Rear rim", (5, -3, 3.7), (4, 2), 800)
    cd = bpy.data.cameras.new("Ardent hero")
    cam = bpy.data.objects.new("Ardent hero", cd)
    studio.objects.link(cam)
    scene.camera = cam
    cam.location = (-6.8, -5.5, 2.48)
    cam.rotation_euler = (Vector((0, 0, 0.65)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.lens = 52
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    bpy.context.view_layer.update()
    active(body)
    return {
        "name": "Ardent GT",
        "package_mm": p,
        "hardpoints_mm": h,
        "mesh_count": sum(o.type == "MESH" for o in car.objects),
        "wheel_pivots": sorted(o.name for o in car.objects if o.name.startswith("Wheel_")),
        "panel_names": ["Hood", "Trunk", "Door_L", "Door_R"],
        "texture_images": 4,
    }


def inspect_clearance():
    """Sample tire/main-shell surface intersections at package hard points.

    This checks the visible mesh shell and tire surfaces only, not continuous
    suspension/steering kinematics, hidden parts or a physics simulation.
    """
    from mathutils.bvhtree import BVHTree

    source = bpy.data.collections.get("ARDENT_GT")
    if not source or not source.objects.get("Body | main shell"):
        raise ValueError("Expected an original Ardent GT source")
    body = source.objects["Body | main shell"]
    deps = bpy.context.evaluated_depsgraph_get()

    def tree(ob):
        ev = ob.evaluated_get(deps)
        data = ev.to_mesh()
        try:
            vertices = [ob.matrix_world @ v.co for v in data.vertices]
            faces = [tuple(f.vertices) for f in data.polygons]
            return BVHTree.FromPolygons(vertices, faces, all_triangles=False, epsilon=0)
        finally:
            ev.to_mesh_clear()

    bpy.context.view_layer.update()
    shell = tree(body)
    report = {}
    angle = HARDPOINTS["front_steer_deg"]
    travel = HARDPOINTS["jounce_mm"] / 1000
    for suffix in ("FL", "FR", "RL", "RR"):
        root = source.objects.get("Wheel_" + suffix)
        tire = source.objects.get("Tire_" + suffix)
        if not root or not tire:
            raise RuntimeError("Missing package tire assembly")
        old_location = root.location.copy()
        old_rotation = root.rotation_euler.copy()
        samples = [(0, 0), (0, travel)]
        if suffix.startswith("F"):
            samples += [(-angle, 0), (angle, 0), (-angle, travel), (angle, travel)]
        checks = []
        try:
            for steer, jounce in samples:
                root.rotation_euler = old_rotation
                root.rotation_euler.z += math.radians(steer)
                root.location = old_location
                root.location.z += jounce
                bpy.context.view_layer.update()
                checks.append(
                    {
                        "steer_deg": steer,
                        "jounce_m": jounce,
                        "body_tire_surface_intersections": len(shell.overlap(tree(tire))),
                    }
                )
        finally:
            root.location = old_location
            root.rotation_euler = old_rotation
            bpy.context.view_layer.update()
        report[suffix] = checks
    return {
        "samples": report,
        "scope": "Main shell versus tire surfaces at sampled poses; not collision/roadworthiness certification.",
    }
