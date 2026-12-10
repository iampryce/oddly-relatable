"""Text overlays drawn over a panel (format ideas, 2026-12-10): speech bubbles. Plain code, no AI; every overlay is an optional
story field, so a story without it (Video 1) draws exactly as before.

  speech bubble   a step's "say": "a short line" -> panel["bubbles"] = [{"who", "text", "t0", "t1"}]: a white rounded box with a
                  black outline (the panel label's style) above the speaker's head, or beside it when there is no room above, with a
                  tail pointing at the head. Kept inside the panel and clear of the panel label.

head_point(P, spec, t)      the speaker's head centre and radius in scene units (the same formulas as the body drawings)
draw_bubbles(c, p, t, rect) all bubbles of panel p showing at t (call while the panel's camera transform is active)"""
from __future__ import annotations

import math

import cairo

from .draw import FLOOR
from .rig import R, pose

FONT = "Poppins"
SAY_MAX_WORDS = 8
SAY_MAX_CHARS = 48
BUBBLE_GAP = 46            # px between the head (or headwear) and the bubble: the tail's length
BUBBLE_PAD_X, BUBBLE_PAD_Y = 26, 18
BUBBLE_MARGIN = 22         # px kept free at the panel's edges


def head_point(P: dict, spec: dict, t: float) -> tuple:
    """(x, y, r, top) of the head in scene units: centre, drawn radius and the top of the hair or headwear."""
    from .autoframe import head_top
    from .characters import geometry
    hs = spec["body"]["height"]
    x, cr, lean = P["x"], P["crouch"], P["lean"]
    sh = P["sh"] + math.sin(t * 1.9) * 1.2
    hipy = FLOOR - 132 * hs + cr * 60 * hs
    neck = (x + math.sin(lean) * 105 * hs, hipy - math.cos(lean) * 105 * hs + sh)
    ha = lean + P["htilt"]
    hx = neck[0] + math.sin(ha) * 80
    hy = neck[1] - math.cos(ha) * 80 + P["hdy"] + P.get("lift", 0.0)
    return hx, hy, R * geometry(spec)["head_scale"], hy - head_top(spec)


def _wrap(c, text: str, max_w: float) -> list:
    lines, cur = [], ""
    for word in text.split():
        test = (cur + " " + word).strip()
        if cur and c.text_extents(test).x_advance > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = test
    return lines + ([cur] if cur else [])


def _rounded(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def bubble_layout(text: str, head: tuple, rect: tuple, keep_top: float, font_size: float, c=None) -> dict:
    """Where a bubble goes, in frame pixels. head = (x, y, r, top) of the speaker's head in frame pixels; rect = the panel; keep_top =
    the lowest y the panel label uses (the bubble stays below it). -> {"box": (x, y, w, h), "lines", "tail": (base1, base2, tip),
    "side": "above" | "left" | "right"}."""
    px, py, pw, ph = rect
    if c is None:
        c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 4, 4))
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(font_size)
    max_w = min(0.62 * pw, 620)
    lines = _wrap(c, text, max_w)
    while len(lines) > 1 and max_w > 120:                      # balance the lines: the narrowest box with the same line count
        narrower = _wrap(c, text, max_w - 10)
        if len(narrower) != len(lines):
            break
        max_w, lines = max_w - 10, narrower
    tw = max(c.text_extents(ln).x_advance for ln in lines)
    lh = font_size * 1.18
    bw, bh = tw + 2 * BUBBLE_PAD_X, lh * len(lines) + 2 * BUBBLE_PAD_Y - (lh - font_size)
    hx, hy, hr, htop = head
    lo_x, hi_x = px + BUBBLE_MARGIN, px + pw - BUBBLE_MARGIN - bw
    top_min = max(py + BUBBLE_MARGIN, keep_top + 14)
    by = htop - BUBBLE_GAP - bh
    if by >= top_min:                                          # above the head, the tail down to the top of the head
        bx = min(max(hx - bw / 2 + 0.35 * hr, lo_x), hi_x)
        base_x = min(max(hx + 0.15 * hr, bx + 30), bx + bw - 30)
        tail = ((base_x - 16, by + bh - 2), (base_x + 16, by + bh - 2), (hx + 0.25 * hr, htop - 8))
        side = "above"
    else:                                                      # beside the head, on the side with more room
        right = (px + pw) - (hx + hr) >= (hx - hr) - px
        bx = hx + hr + BUBBLE_GAP if right else hx - hr - BUBBLE_GAP - bw
        bx = min(max(bx, lo_x), hi_x)
        by = min(max(hy - bh / 2 - 0.5 * hr, top_min), py + ph - BUBBLE_MARGIN - bh)
        base_y = min(max(hy - 0.3 * hr, by + 24), by + bh - 24)
        ex = bx + 2 if right else bx + bw - 2
        tail = ((ex, base_y - 15), (ex, base_y + 15), (hx + (0.8 if right else -0.8) * hr, hy - 0.2 * hr))
        side = "right" if right else "left"
    return {"box": (bx, by, bw, bh), "lines": lines, "tail": tail, "side": side, "line_h": lh}


def _label_bottom(p: dict, rect: tuple, t: float) -> float:
    """The lowest frame y a top panel label uses (the panel's top edge when there is none)."""
    from .scene import label_at, label_box
    lab = label_at(p, t)
    if not lab or lab.get("position", "top") == "bottom":
        return rect[1]
    c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_RGB24, 4, 4))
    _x, y0, _w, h, _e = label_box(c, lab["text"], rect[2], rect[3], "top")
    return rect[1] + y0 + h


def draw_bubbles(c, p: dict, t: float, rect: tuple) -> None:
    """Every bubble of panel p showing at time t. Call while the panel's camera transform is active (the speaker's head is found in
    scene units and turned into frame pixels with it); the bubbles themselves are drawn in frame pixels at a fixed size."""
    live = [b for b in p.get("bubbles") or [] if b["t0"] <= t < b["t1"]]
    if not live:
        return
    actors = {a["id"]: a for a in p.get("actors", [])}
    heads = []
    for b in live:
        a = actors.get(b["who"])
        if a is None:
            continue
        hx, hy, hr, htop = head_point(pose(a["rig"], t, a.get("blinks", [])), a["spec"], t)
        dx, dy = c.user_to_device(hx, hy)
        rx, _ = c.user_to_device(hx + hr, hy)
        _, dtop = c.user_to_device(hx, htop)
        heads.append((b, (dx, dy, abs(rx - dx), dtop)))
    keep_top = _label_bottom(p, rect, t)
    font = 44 if rect[3] >= 1200 else 38
    c.save()
    c.identity_matrix()
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for b, head in heads:
        lay = bubble_layout(b["text"], head, rect, keep_top, font, c)
        bx, by, bw, bh = lay["box"]
        _rounded(c, bx, by, bw, bh, 26)
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(5)
        c.stroke()
        (ax, ay), (bx2, by2), (tx, ty) = lay["tail"]
        c.move_to(ax, ay)
        c.line_to(tx, ty)
        c.line_to(bx2, by2)
        c.close_path()
        c.set_source_rgb(1, 1, 1)
        c.fill()
        c.move_to(ax, ay)
        c.line_to(tx, ty)
        c.line_to(bx2, by2)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(5)
        c.stroke()
        c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        c.set_font_size(font)
        y = by + BUBBLE_PAD_Y + font * 0.82
        for ln in lay["lines"]:
            e = c.text_extents(ln)
            c.move_to(bx + (bw - e.x_advance) / 2, y)
            c.show_text(ln)
            y += lay["line_h"]
    c.restore()
