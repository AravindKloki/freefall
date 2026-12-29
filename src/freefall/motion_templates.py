"""Original reusable motion-design templates, not copied third-party artwork.

All results are bounded native scene data. No external asset fetch, visible
claims invented from a brief, arbitrary code, or automatic publication.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import motion_graphics as mg
from .media_profiles import get_profile

CATALOG = {
    "editorial": ("Editorial cover", "Asymmetric magazine hierarchy; cream paper, dramatic serif, sweeping rule."),
    "broadcast": ("News bulletin", "Full-width broadcast strap, sliding headline, lower-third and metric panel."),
    "kinetic": (
        "Kinetic typography",
        "Oversized display type, elastic reveal, diagonal accent and hard directional movement.",
    ),
    "data": ("Data comparison", "Honest zero-based animated comparison with a visible supplied source."),
    "sports": ("Sports scoreboard", "Angled field stripes, two-sided score layout and animated divider."),
    "product": ("Product spotlight", "Dark radial stage, isolated geometric emblem and compact left-aligned copy."),
    "blueprint": (
        "Technical schematic",
        "Precision grid motifs, datum lines, small monospaced annotations, schematic cog.",
    ),
    "dashboard": ("Dashboard metrics", "Modular asymmetric panels and independent staggered metric entrances."),
    "story": (
        "Narrative chapter",
        "Layered warm organic shapes; chapter label and large lower-third editorial typography.",
    ),
    "poster": (
        "Graphic poster",
        "Strong split-screen blocks, vertical rhythm, off-center circular badge and bold type.",
    ),
}
FONT_ROLES = ("body", "display", "mono", "serif")
FIELDS = "eyebrow headline subtitle metric_a label_a metric_b label_b source value_a value_b"


# Compatible choices, deliberately not round-robin random styles. The model
# or local operator can select a different approved layout where appropriate.
CONTENT_TEMPLATES = {
    "news": ("broadcast", "editorial", "data", "dashboard", "kinetic"),
    "sports": ("sports", "broadcast", "data", "kinetic", "poster"),
    "technical": ("blueprint", "data", "dashboard", "editorial", "kinetic"),
    "product": ("product", "editorial", "poster", "kinetic", "dashboard"),
    "story": ("story", "editorial", "kinetic", "poster", "product"),
    "general": ("editorial", "poster", "kinetic", "dashboard", "story"),
}
SCENE_PREFERENCES = {
    "hook": ("kinetic", "poster", "broadcast", "editorial"),
    "evidence": ("data", "blueprint", "sports", "dashboard", "broadcast"),
    "detail": ("blueprint", "dashboard", "product", "editorial"),
    "payoff": ("story", "poster", "kinetic", "product", "sports"),
}


def select_template(content_type, scene_role, *, previous=None):
    if content_type not in CONTENT_TEMPLATES or scene_role not in SCENE_PREFERENCES:
        raise ValueError("Select an explicit content type and narrative scene role")
    if previous is not None and previous not in CATALOG:
        raise ValueError("Unknown prior template")
    approved = CONTENT_TEMPLATES[content_type]
    specific = {
        ("news", "hook"): "broadcast",
        ("news", "evidence"): "data",
        ("sports", "hook"): "sports",
        ("sports", "evidence"): "sports",
        ("technical", "detail"): "blueprint",
        ("product", "detail"): "product",
        ("story", "payoff"): "story",
    }.get((content_type, scene_role))
    ranked = (specific,) if specific is not None else ()
    ranked += tuple(x for x in SCENE_PREFERENCES[scene_role] if x in approved and x not in ranked)
    ranked += tuple(x for x in approved if x not in ranked)
    choice = next(x for x in ranked if x != previous)
    return {
        "template": choice,
        "content_type": content_type,
        "scene_role": scene_role,
        "avoided_adjacent_repeat": previous is not None,
        "description": CATALOG[choice][1],
    }


def _brief(brief):
    mg._fields(brief, FIELDS, "template brief")
    for key in FIELDS.split():
        if key not in ("value_a", "value_b"):
            mg._text(brief[key], key, 64 if key in ("headline", "subtitle", "source") else 24)
    for key in ("value_a", "value_b"):
        mg._int(brief[key], 0, 999_999, key)
    if max(brief["value_a"], brief["value_b"]) == 0:
        raise ValueError("Supply a positive observation for the chart template")
    return brief


def create(template, brief, *, format="vertical-hd", frames=None, fonts=None):
    if not isinstance(template, str) or template not in CATALOG:
        raise ValueError("Choose a known original motion template")
    b = _brief(brief)
    w, h, fps = get_profile(format)
    if format not in ("vertical", "vertical-hd"):
        raise ValueError("The first template library supports native portrait formats")
    frames = frames if frames is not None else fps * 4
    mg._int(frames, fps * 3, fps * 8, "template frames")
    fonts = fonts or {}
    if not isinstance(fonts, dict) or not set(fonts) <= set(FONT_ROLES):
        raise ValueError("Use only explicit local font asset roles")
    s = w / 1080

    def p(x):
        return round(x * s)

    layers = []

    def k(t, x, y, scale=1, opacity=1, rot=0, ease="linear", sx=1, sy=1):
        return dict(
            frame=round((frames - 1) * t),
            x=p(x),
            y=p(y),
            scale=scale,
            opacity=opacity,
            rotation=rot,
            ease=ease,
            stretch_x=sx,
            stretch_y=sy,
        )

    def fixed(x, y, rot=0):
        return [k(0, x, y, rot=rot), k(1, x, y, rot=rot)]

    def enter(x, y, t=0.05, *, dx=0, dy=55, rot=0, sx=0.95, sy=1):
        # On each supported timebase these intentional ranges are separated.
        keys = [k(0, x + dx, y + dy, 0.94, 0, rot, ease="hold", sx=sx, sy=sy)]
        if t > 0:
            keys.append(k(t, x + dx, y + dy, 0.94, 0, rot, ease="hold", sx=sx, sy=sy))
        keys.extend([k(t + 0.16, x, y, 1, 1, rot, ease="ease-out"), k(1, x, y, 1, 1, rot, ease="hold")])
        return keys

    def txt(value, x, y, size, color, role="body", start=0.04, max_width=900, dx=0, dy=40, rot=0, stretch=1):
        # Conservatively size arbitrary user words; read_scene/render additionally
        # validates exact configured font metrics, rather than clipping text.
        size = max(24, min(size, int(max_width / max(1, len(value)) / 0.74)))
        layers.append(
            dict(
                kind="text",
                text=value,
                size=max(14, p(size)),
                color=color,
                font=fonts.get(role),
                keyframes=enter(x, y, start, dx=dx, dy=dy, rot=rot, sx=stretch),
            )
        )

    def shape(kind, x, y, width, height, c, *, radius=0, start=None, rot=0, dx=0, dy=55, opacity=None):
        keys = fixed(x, y, rot) if start is None else enter(x, y, start, dx=dx, dy=dy, rot=rot)
        if opacity is not None:
            for a in keys:
                a["opacity"] *= opacity
        d = dict(kind=kind, width=p(width), height=p(height), color=c, keyframes=keys)
        if kind == "rect":
            d["radius"] = min(p(radius), p(min(width, height)) // 2)
        layers.append(d)

    def rect(*args, **kw):
        shape("rect", *args, **kw)

    def ellipse(*args, **kw):
        shape("ellipse", *args, **kw)

    def gradient(c1, c2, direction="vertical"):
        layers.append(
            dict(
                kind="gradient",
                width=w,
                height=h,
                color=c1,
                end_color=c2,
                direction=direction,
                keyframes=fixed(540, 960),
            )
        )

    def rule(x, y, width, color, start=0.11):
        rect(x, y, width, 7, color, radius=3)
        layers[-1]["reveal"] = dict(
            direction="left",
            start_frame=round(start * (frames - 1)),
            end_frame=round((start + 0.18) * (frames - 1)),
            ease="ease-out",
        )

    def title(value, x, y, size, color, **kw):
        txt(value, x, y, size, color, "display", **kw)

    def metric(value, x, y, size, color, **kw):
        txt(value, x, y, size, color, "mono", **kw)

    def labels(x, y, a=True, color="#F1F5F9", start=0.40, width=420):
        txt(b["label_a" if a else "label_b"], x, y, 37, color, "body", start, max_width=width)

    def foot(color="#B8C5D0", y=1700):
        txt(b["source"], 540, y, 29, color, "mono", 0.62, max_width=940)

    a, c = b["metric_a"], b["metric_b"]
    if template == "editorial":
        bg = "#F3EBDD"
        ink = "#151B1A"
        accent = "#DC4B38"
        rect(104, 960, 16, 1680, accent)
        txt(b["eyebrow"], 330, 180, 38, ink, "mono", 0.03, max_width=470, dx=-100)
        txt(b["headline"], 541, 420, 130, ink, "serif", 0.08, max_width=890, dx=-100)
        rule(540, 557, 860, accent)
        txt(b["subtitle"], 540, 640, 48, ink, "serif", 0.16, max_width=860)
        metric(a, 315, 980, 222, accent, start=0.22, max_width=500, dy=-80)
        labels(325, 1110, True, ink, 0.37, 500)
        rect(764, 1235, 340, 320, ink, radius=0, start=0.28, dx=150)
        metric(c, 764, 1200, 105, "#F3EBDD", start=0.39, max_width=280)
        labels(764, 1320, False, "#F3EBDD", 0.48, 280)
        foot(ink)
    elif template == "broadcast":
        bg = "#081A2E"
        ink = "#F5F9FD"
        accent = "#D42C41"
        rect(540, 235, 1080, 110, accent, start=0, dx=-540, dy=0)
        txt(b["eyebrow"], 540, 235, 42, ink, "display", 0.10, max_width=860, dx=-280, dy=0)
        rect(540, 690, 920, 620, "#122E4A", radius=18, start=0.04)
        title(b["headline"], 540, 490, 110, ink, start=0.11, max_width=840, dx=220, dy=0)
        txt(b["subtitle"], 540, 610, 45, "#CBDCED", "body", 0.23, max_width=780)
        metric(a, 540, 820, 202, "#81DDFA", start=0.22, max_width=620)
        labels(540, 957, True, ink, 0.39, 660)
        rect(540, 1260, 920, 275, ink, start=0.30, dx=-540, dy=0)
        metric(c, 342, 1260, 108, accent, start=0.43, max_width=360)
        labels(690, 1260, False, bg, 0.50, 330)
        rule(540, 1485, 920, accent, 0.54)
        foot("#D6E4F3")
    elif template == "kinetic":
        bg = "#101010"
        ink = "#F8F5E9"
        accent = "#F1E82E"
        rect(540, 334, 1300, 175, accent, rot=-12, start=0.02, dx=-430, dy=0)
        title(b["eyebrow"], 540, 334, 60, bg, start=0.12, max_width=900, rot=-12, dx=-240, dy=0)
        title(b["headline"], 540, 590, 155, ink, start=0.09, max_width=930, dx=240, dy=0, stretch=0.35)
        metric(a, 540, 940, 245, accent, start=0.23, max_width=880, dy=-120)
        title(b["label_a"], 540, 1115, 72, ink, start=0.37, max_width=900, dx=-220, dy=0)
        rect(540, 1290, 900, 8, ink, start=0.39, dx=350, dy=0)
        metric(c, 315, 1440, 108, ink, start=0.44, max_width=450)
        title(b["label_b"], 730, 1440, 60, accent, start=0.54, max_width=390, dx=150)
        txt(b["subtitle"], 540, 1595, 41, ink, "body", 0.58, max_width=900)
        foot("#CBC7B0", 1750)
    elif template == "data":
        bg = "#0B1525"
        gradient(bg, "#18394D")
        txt(b["eyebrow"], 540, 175, 36, "#99C8D4", "mono")
        title(b["headline"], 540, 310, 98, "#F3F7FE", max_width=900)
        txt(b["subtitle"], 540, 416, 42, "#B5C5DC", "body", 0.18, max_width=900)
        # The chart validator requires its exact labels and source to be ASCII.
        layers.append(
            dict(
                kind="bar-chart",
                width=p(930),
                height=p(760),
                title="ORIGINAL DATA",
                unit="Units",
                source=b["source"],
                rows=[dict(label=b["label_a"], value=b["value_a"]), dict(label=b["label_b"], value=b["value_b"])],
                reveal_start=round(0.21 * (frames - 1)),
                reveal_end=round(0.70 * (frames - 1)),
                keyframes=fixed(540, 970),
            )
        )
        metric(f"{b['value_a']:,}", 330, 1490, 100, "#42D9CB", start=0.46, max_width=390)
        metric(f"{b['value_b']:,}", 755, 1490, 100, "#80A9FF", start=0.52, max_width=390)
        labels(330, 1600, True, "#F3F7FE", 0.57, 390)
        labels(755, 1600, False, "#F3F7FE", 0.62, 390)
    elif template == "sports":
        bg = "#0B1B18"
        ink = "#F7FAE8"
        accent = "#C6F432"
        rect(155, 960, 330, 1800, "#29483C", rot=-13)
        rect(920, 1100, 300, 1750, "#1C382E", rot=-13)
        txt(b["eyebrow"], 540, 210, 52, accent, "display", 0.03)
        title(b["headline"], 540, 400, 130, ink, max_width=900)
        rect(540, 850, 950, 435, "#0E281E", radius=26, start=0.08)
        metric(a, 320, 810, 156, ink, start=0.21, max_width=420, dx=-180)
        metric(c, 760, 810, 156, accent, start=0.31, max_width=420, dx=180)
        labels(320, 1030, True, ink, 0.40, 420)
        labels(760, 1030, False, accent, 0.43, 420)
        rect(540, 850, 6, 335, accent, start=0.35)
        txt(b["subtitle"], 540, 1260, 49, ink, "display", 0.48, max_width=900)
        foot("#A9C3AD")
    elif template == "product":
        bg = "#050914"
        gradient(bg, "#0E2138", "radial")
        ellipse(540, 810, 790, 790, "#174465")
        ellipse(540, 810, 585, 585, "#081020")
        ellipse(540, 810, 355, 355, "#347BA0", start=0.10)
        ellipse(540, 810, 280, 280, "#05121D", start=0.22)
        txt(b["eyebrow"], 540, 175, 33, "#95C7E4", "mono")
        metric(a, 540, 810, 106, "#F0F8FF", start=0.30, max_width=290)
        labels(540, 1210, True, "#B8D7EB", 0.42, 680)
        txt(c + " " + b["label_b"], 540, 1330, 49, "#95C7E4", "mono", 0.47, max_width=800)
        title(b["headline"], 540, 1450, 92, "#F2F5FA", start=0.48, max_width=900)
        txt(b["subtitle"], 540, 1550, 40, "#B9CDE0", "body", 0.57, max_width=900)
        foot("#7EABC8", 1740)
    elif template == "blueprint":
        bg = "#0D2845"
        ink = "#B3E1F5"
        accent = "#F8CF79"
        rect(540, 960, 940, 1580, "#153957", radius=14)
        rule(540, 270, 850, ink)
        txt(b["eyebrow"], 355, 210, 34, ink, "mono", 0.04, max_width=520)
        title(b["headline"], 540, 420, 96, "#F1FAFF", max_width=850)
        layers.append(
            dict(
                kind="gear",
                pitch_radius=p(200),
                teeth=24,
                color=accent,
                hub_color="#204F6F",
                bore_ratio=0.35,
                keyframes=[k(0, 395, 860, rot=-90), k(1, 395, 860, rot=270)],
            )
        )
        metric(a, 795, 760, 100, accent, start=0.22, max_width=290)
        labels(795, 875, True, ink, 0.37, 290)
        rect(540, 1170, 840, 5, ink)
        metric(c, 330, 1330, 110, "#F1FAFF", start=0.44, max_width=400)
        labels(738, 1330, False, ink, 0.50, 380)
        txt(b["subtitle"], 540, 1480, 40, ink, "mono", 0.52, max_width=850)
        foot(ink)
    elif template == "dashboard":
        bg = "#E9EBF4"
        ink = "#181C36"
        accent = "#675CCC"
        txt(b["eyebrow"], 540, 180, 38, accent, "mono", 0.03)
        title(b["headline"], 540, 336, 98, ink, max_width=900)
        rect(365, 745, 570, 580, "#FFFFFF", radius=35, start=0.07, dx=-200)
        rect(815, 620, 320, 330, accent, radius=35, start=0.19, dx=220)
        rect(815, 952, 320, 290, "#BBC3EA", radius=35, start=0.30, dx=220)
        metric(a, 365, 730, 168, ink, start=0.25, max_width=500)
        labels(365, 927, True, ink, 0.40, 500)
        metric(c, 815, 620, 88, "#FFFFFF", start=0.39, max_width=270)
        labels(815, 952, False, ink, 0.47, 270)
        rect(540, 1330, 930, 290, "#181C36", radius=30, start=0.37)
        txt(b["subtitle"], 540, 1330, 50, "#F3F4FF", "body", 0.55, max_width=840)
        foot(ink)
    elif template == "story":
        bg = "#F7DAC0"
        ink = "#392E39"
        accent = "#A74044"
        ellipse(275, 585, 820, 820, "#E8A06D", start=0, dx=-200, dy=-150)
        ellipse(815, 790, 735, 735, "#C86668", start=0.08, dx=230)
        ellipse(520, 830, 675, 675, "#F2C18F")
        txt(b["eyebrow"], 540, 200, 35, accent, "mono")
        metric(a, 500, 810, 180, ink, start=0.20, max_width=610)
        labels(515, 1000, True, ink, 0.36, 750)
        txt(b["headline"], 540, 1300, 108, ink, "serif", 0.37, max_width=950, dx=-100)
        txt(b["subtitle"], 540, 1440, 47, ink, "serif", 0.54, max_width=900)
        metric(c, 380, 1590, 76, accent, start=0.57, max_width=330)
        labels(695, 1590, False, accent, 0.62, 370)
        foot(ink, 1760)
    else:
        bg = "#F9F6EE"
        ink = "#152129"
        accent = "#2162CC"
        rect(540, 670, 1080, 1340, accent, start=0, dy=-900)
        rect(155, 650, 86, 1100, "#FFE26E", start=0.05, dx=-180)
        txt(b["eyebrow"], 580, 215, 42, "#FFFFFF", "mono", 0.04)
        title(b["headline"], 580, 420, 135, "#FFFFFF", start=0.12, max_width=790, dx=220)
        ellipse(680, 960, 680, 680, "#FFE26E", start=0.18, dx=200)
        metric(a, 680, 930, 176, ink, start=0.28, max_width=600)
        labels(680, 1090, True, ink, 0.42, 590)
        metric(c, 300, 1460, 120, accent, start=0.42, max_width=390)
        labels(715, 1460, False, ink, 0.49, 420)
        txt(b["subtitle"], 540, 1640, 48, ink, "body", 0.56, max_width=880)
        foot(ink, 1780)
    return dict(version=1, format=format, frames=frames, background=bg, layers=layers)


def _read_json(path, limit=16_384):
    with Path(path).open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Template input exceeds byte budget")
    return json.loads(raw, object_pairs_hook=mg.yt._unique_pairs)


def prepare_manifest(template, brief_path, output, *, format="vertical-hd", font_map=None):
    """Create a fresh validated, editable local manifest; never render it."""
    output = Path(output)
    if output.suffix.lower() != ".json":
        raise ValueError("Choose a new local JSON manifest")
    brief = _read_json(brief_path)
    fonts = _read_json(font_map) if font_map is not None else None
    result = create(template, brief, format=format, fonts=fonts)
    with output.open("x", encoding="utf-8") as out:
        json.dump(result, out, indent=2, ensure_ascii=False)
    try:
        plan = mg.read_scene(output)
        for layer in plan["layers"]:
            mg._prepare(layer)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return {
        "template": template,
        "layers": len(plan["layers"]),
        "frames": plan["frames"],
        "fps": plan["fps"],
        "rendered": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--template", choices=tuple(CATALOG) + ("auto",))
    parser.add_argument("--content-type", choices=CONTENT_TEMPLATES)
    parser.add_argument("--scene-role", choices=SCENE_PREFERENCES)
    parser.add_argument("--previous", choices=CATALOG)
    parser.add_argument("--brief", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--font-map", type=Path)
    parser.add_argument("--format", choices=("vertical", "vertical-hd"), default="vertical-hd")
    args = parser.parse_args(argv)
    if args.list:
        print(json.dumps(CATALOG, indent=2))
        return 0
    if not (args.template and args.brief and args.output):
        parser.error("Select a template, local brief and new output manifest")
    try:
        selection = (
            select_template(args.content_type, args.scene_role, previous=args.previous)
            if args.template == "auto"
            else None
        )
        result = prepare_manifest(
            selection["template"] if selection else args.template,
            args.brief,
            args.output,
            format=args.format,
            font_map=args.font_map,
        )
        if selection:
            result["selection"] = selection
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.exit(2, f"Template preparation stopped: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
