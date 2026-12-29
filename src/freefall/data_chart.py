"""Original, bounded animated comparison panels for the native motion renderer.

The manifest contains reviewed numeric observations, not executable charts.
A fixed zero baseline and common scale are preserved across every row/frame.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

PALETTE = ("#42D9CB", "#80A9FF", "#F4BF68", "#C8A2FF", "#75DE93", "#F29CA2")
PANEL = "#121E30"
TRACK = "#293A52"
INK = "#F3F7FE"
MUTED = "#B5C5DC"


def validate(layer, frames, extent):
    # Import shared strict primitives only at call time to avoid a module cycle.
    from .motion_graphics import _fields, _int, _text

    item = dict(layer)
    item["width"] = _int(layer["width"], 580, extent, "chart width")
    item["height"] = _int(layer["height"], 360, extent, "chart height")
    if item["width"] * item["height"] > 2_000_000:
        raise ValueError("Chart pixel budget exceeded")
    for name, limit in (("title", 80), ("unit", 24), ("source", 100)):
        item[name] = _text(layer[name], "chart " + name, limit)
        if not item[name].isascii() or not item[name].isprintable():
            raise ValueError(
                "Chart text currently requires printable ASCII; use a separate text layer for other scripts"
            )
    rows = layer["rows"]
    if not isinstance(rows, list) or not 2 <= len(rows) <= 6:
        raise ValueError("Chart needs 2–6 observations")
    seen = set()
    checked = []
    for row in rows:
        _fields(row, "label value", "chart row")
        label = _text(row["label"], "chart label", 36)
        if not label.isascii() or not label.isprintable():
            raise ValueError("Chart labels currently require printable ASCII")
        if label.strip().casefold() in seen:
            raise ValueError("Duplicate chart label")
        seen.add(label.strip().casefold())
        checked.append({"label": label, "value": _int(row["value"], 0, 999_999_999, "chart value")})
    maximum = max(row["value"] for row in checked)
    if maximum == 0:
        raise ValueError("Chart needs a positive observation")
    item["rows"] = checked
    item["maximum"] = maximum
    first = _int(layer["reveal_start"], 0, frames - 2, "chart reveal start")
    last = _int(layer["reveal_end"], first + len(rows), frames - 1, "chart reveal end")
    item["reveal_start"], item["reveal_end"] = first, last
    prepare(item)  # reject impossible layouts before the approval/render step
    return item


def _font(size):
    return ImageFont.load_default(size=size)


def _line(draw, xy, text, font, color, width, *, anchor="lt"):
    # Reject truncation or collision, rather than hiding values or source text.
    box = draw.textbbox((0, 0), text, font=font, anchor="lt")
    if box[2] - box[0] > width:
        raise ValueError("Chart text does not fit; shorten text or enlarge panel")
    draw.text(xy, text, font=font, fill=color, anchor=anchor)


def prepare(layer):
    width, height = layer["width"], layer["height"]
    pad = max(20, round(width * 0.044))
    base = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=pad, fill=PANEL, outline="#344761", width=2)
    title_size = min(62, max(26, width // 18))
    body_size = min(46, max(20, width // 24))
    small_size = min(30, max(16, width // 36))
    title_font, body_font, small_font = map(_font, (title_size, body_size, small_size))
    _line(draw, (pad, pad), layer["title"], title_font, INK, width - 2 * pad)
    _line(
        draw,
        (pad, pad + title_size + 10),
        f"{layer['unit']} | scale 0-{layer['maximum']:,}",
        small_font,
        MUTED,
        width - 2 * pad,
    )
    footer_y = height - pad - small_size
    _line(draw, (pad, footer_y), "Source: " + layer["source"], small_font, MUTED, width - 2 * pad)
    top = pad + title_size + small_size + 35
    bottom = footer_y - 14
    row_height = (bottom - top) // len(layer["rows"])
    if row_height < body_size + 18:
        raise ValueError("Chart rows need more vertical space")
    # Labels and exact values sit above tracks; never use a nonzero baseline.
    track_width = width - 2 * pad
    tracks = []
    for index, row in enumerate(layer["rows"]):
        y = top + index * row_height
        label, value = row["label"], f"{row['value']:,}"
        value_width = round(draw.textlength(value, font=body_font)) + 4
        _line(draw, (pad, y), label, body_font, INK, track_width - value_width - 20)
        bar_y = y + body_size + 6
        bar_h = min(40, row_height - body_size - 12)
        draw.rounded_rectangle((pad, bar_y, width - pad - 1, bar_y + bar_h - 1), radius=bar_h // 2, fill=TRACK)
        tracks.append((pad, bar_y, track_width, bar_h, value, width - pad, y, body_font, PALETTE[index]))
    return base, tracks


def progress(layer, frame, index):
    # Overlapping row reveals, each with a monotonic cubic ease-out.
    span = layer["reveal_end"] - layer["reveal_start"]
    stagger = span * 0.55 / (len(layer["rows"]) - 1)
    start = layer["reveal_start"] + index * stagger
    duration = span * 0.45
    t = min(1.0, max(0.0, (frame - start) / duration))
    return 1 - (1 - t) ** 3


def surface_at(layer, prepared, frame):
    base, tracks = prepared
    surface = base.copy()
    draw = ImageDraw.Draw(surface)
    for i, (x, y, width, height, text, tx, ty, font, color) in enumerate(tracks):
        row = layer["rows"][i]
        p = progress(layer, frame, i)
        shown = round(width * row["value"] / layer["maximum"] * p)
        if shown:
            draw.rounded_rectangle(
                (x, y, x + shown - 1, y + height - 1), radius=min(height // 2, shown // 2), fill=color
            )
        # Final factual label appears only when this observation has finished
        # revealing; intermediate animation is not presented as measured data.
        if p >= 1:
            draw.text((tx, ty), text, font=font, fill=INK, anchor="rt")
    return surface
