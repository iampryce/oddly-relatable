"""The generic scene renderer (M1). Draws any scene the compiler (or a hand-written story) produces:

scene = {
  "id": str, "fps": 24, "seconds": 32.0, "size": [1080, 1920],
  "layout": {"type": "stack" | "side" | "single", "divider": 10},     # stack = panels on top of each other
  "panels": [{
      "id": "top", "set": "<set id>",
      "label": {"text": "PERFECTIONIST", "position": "top" | "bottom"} | None,
      "camera": {"fit": "cover" | "width", "zoom": 1.0, "x": 540, "y": 480},  # see _placement
      "actors":  [{"id", "spec" (characters.resolve), "rig" (timeline.Rig), "blinks": [s, ...]}],
      "objects": [{"id", "prop" (props id), "rig" (Rig with bx, by, br, bf and the state channel bs), "z": float,
                   "holds": [(actor_id, t0, t1), ...]}],               # when an actor has it in their hands
      "furniture": [{"id", "prop" (a furniture prop), "x"}]}           # chairs, desks, beds: back layer before the actors,
                                                                       # front layer (desk front, blanket) after them
  }],
  "end_card": {"start": 30.0, "fade": 0.4, "dim": 0.62, "y": None,
               "lines": [{"text", "size", "colour"}]} | None,          # panels freeze at "start"
}

Every panel is a 1080x960 STAGE (the set's design size) fitted to its rectangle by the panel's camera (_placement). A 1080x960 panel with the default camera is drawn 1:1, which is how Video 1 stays
pixel-identical to anim.py v6. Draw order per panel: set, furniture (back layer), resting objects (never-touched ones by z, then the others in
the order they were first picked up), actors (each with the object in their hands), furniture (front layer), label.
On a lit set (sets.py "lighting") the foreground layers are drawn into one group and lit by lighting.light_foreground."""
from __future__ import annotations

import math

import cairo

from .characters import draw_char
from .draw import rgb
from .rig import pose
from .sets import SETS, STAGE_H, STAGE_W, set_id, set_view, zoom
from .timeline import ss

FONT = 'Poppins'


BAR_H = 104               # a caption bar between stacked panels (layout "bars"), frame pixels
BAR_FILL = "#0B0F14"      # the end card band's dark


def bar_rects(layout: dict, n: int, W: int, H: int) -> list[tuple]:
    """(x, y, w, h, text) of each caption bar of a stacked layout ("bars": [{"after": panel index, "text"}]); [] when there are none."""
    bars = {b["after"]: b["text"] for b in (layout or {}).get("bars") or []}
    if not bars:
        return []
    ph = (H - len(bars) * BAR_H) / n
    out, y = [], 0.0
    for i in range(n):
        y += ph
        if i in bars:
            out.append((0, round(y), W, BAR_H, bars[i]))
            y += BAR_H
    return out


def panel_rects(layout: dict, n: int, W: int, H: int) -> list[tuple]:
    kind = (layout or {}).get("type") or ("single" if n == 1 else "stack")
    if kind == "stack" and (layout or {}).get("bars") and n > 1:     # caption bars take their height out of the panels
        after = {b["after"] for b in layout["bars"]}
        ph = (H - len(after) * BAR_H) / n
        rects, y = [], 0.0
        for i in range(n):
            y0, y = round(y), y + ph
            rects.append((0, y0, W, round(y) - y0))
            if i in after:
                y += BAR_H
        return rects
    if kind == "single" or n == 1:
        return [(0, 0, W, H)][:n] if n == 1 else [(0, 0, W, H)] * n
    if kind == "side":
        edges = [round(W * i / n) for i in range(n + 1)]
        return [(edges[i], 0, edges[i + 1] - edges[i], H) for i in range(n)]
    edges = [round(H * i / n) for i in range(n + 1)]
    return [(0, edges[i], W, edges[i + 1] - edges[i]) for i in range(n)]


def label_box(c, text, w, h, position="top"):
    """(x0, y0, width, height, text extents) of a panel label in panel coordinates (shared by drawing and the end card)."""
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(46)
    ext = c.text_extents(text)
    pw, ph_ = ext.width + 60, 74
    return (w - pw) / 2, (36 if position != "bottom" else h - 36 - ph_), pw, ph_, ext


def label_at(p: dict, t: float):
    """The panel label showing at time t: the panel's one label, or with per-beat labels ("labels": [{"text", "t0", "position"}],
    a story's beat "label"), the last one that has started (a hard cut; text None = no label from then on)."""
    labels = p.get("labels")
    if not labels:
        return p.get("label")
    cur = None
    for lab in labels:
        if lab["t0"] <= t + 1e-9:
            cur = lab
    return {"text": cur["text"], "position": cur.get("position", "top")} if cur and cur.get("text") else None


def draw_label(c, text, w, h, position="top"):
    x0, y0, pw, ph_, ext = label_box(c, text, w, h, position)
    c.new_sub_path()
    r = 18
    c.arc(x0 + pw - r, y0 + r, r, -math.pi / 2, 0)
    c.arc(x0 + pw - r, y0 + ph_ - r, r, 0, math.pi / 2)
    c.arc(x0 + r, y0 + ph_ - r, r, math.pi / 2, math.pi)
    c.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    c.close_path()
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
    c.move_to((w - ext.width) / 2 - ext.x_bearing, y0 + ph_ / 2 - ext.height / 2 - ext.y_bearing)
    c.show_text(text)


_BG_CACHE: dict = {}


def _placement(cam: dict | None, w: float, h: float, floor_y: float):
    """Where the 1080x960 stage goes in a w x h panel: (scale, tx, ty) with panel = stage * scale + (tx, ty), or None
    for 1:1 (a 1080x960 panel with the default camera: Video 1).
    camera: {"fit": "cover" | "width", "zoom": 1.0, "x": stage x at the panel centre, "y": stage y at the centre}
      cover  the stage fills the panel (cropped to the camera point); default when the panel is not taller than the stage
      width  the stage spans the panel's width x zoom; the floor sits at 82 % of the panel height unless "y" is given,
             and the set's edge pixels extend to fill the rest; default for panels taller than the stage."""
    cam = cam or {}
    zoom = max(float(cam.get("zoom", 1.0)), 0.1)
    if (w, h) == (STAGE_W, STAGE_H) and not cam.get("x") and not cam.get("y") and zoom == 1.0:
        return None
    fit = cam.get("fit") or ("width" if h / w > STAGE_H / STAGE_W + 1e-6 else "cover")
    cx = float(cam.get("x", STAGE_W / 2))
    if fit == "width":
        s = w / STAGE_W * zoom
        cy = float(cam["y"]) if cam.get("y") is not None else floor_y - (0.82 * h - h / 2) / s
    else:
        s = max(w / STAGE_W, h / STAGE_H) * zoom
        cy = float(cam.get("y", STAGE_H / 2))
        hw, hh = w / (2 * s), h / (2 * s)
        cx = min(max(cx, hw), STAGE_W - hw) if hw <= STAGE_W / 2 else STAGE_W / 2
        cy = min(max(cy, hh), STAGE_H - hh) if hh <= STAGE_H / 2 else STAGE_H / 2
    if fit == "width":
        hw = w / (2 * s)
        cx = min(max(cx, hw), STAGE_W - hw) if hw <= STAGE_W / 2 else STAGE_W / 2
    return s, w / 2 - cx * s, h / 2 - cy * s


def _scaled_bg(sid: str, s: float):
    """The set drawn at scale s into a cached surface (so scaled sets stay sharp and their edges can extend)."""
    key = (sid, round(s, 4))
    if key not in _BG_CACHE:
        if len(_BG_CACHE) > 16:
            _BG_CACHE.clear()
        surf = cairo.ImageSurface(cairo.FORMAT_RGB24, int(math.ceil(STAGE_W * s)), int(math.ceil(STAGE_H * s)))
        cc = cairo.Context(surf)
        # fill the whole surface (the last, partial pixel row and column included: left unpainted they are black and the
        # pad extension would stretch that black into a dark band)
        cc.scale(surf.get_width() / STAGE_W, surf.get_height() / STAGE_H)
        SETS[set_id(sid)]["draw"](cc)
        _BG_CACHE[key] = surf
    return _BG_CACHE[key]


def _holder(o: dict, t: float):
    who = None
    for aid, t0, t1 in o.get("holds", []):
        if t0 <= t <= t1:
            who = aid
    return who


def _first_hold(o: dict):
    starts = [h[1] for h in o.get("holds", [])]
    return min(starts) if starts else None


def draw_panel(c, p: dict, t: float, rect: tuple):
    x, y, w, h = rect
    c.save()
    c.translate(x, y)
    c.rectangle(0, 0, w, h)
    c.clip()
    st = SETS[set_id(p["set"])]
    floor_y = st["floor_y"]
    from .autoframe import camera_at
    place = _placement(camera_at(p.get("camera"), t), w, h, floor_y)       # a camera with a "track" follows the action
    if place is None:
        stage_m = c.get_matrix()                    # stage units -> device pixels (a lit set places its lights with it)
        set_view(c, p["set"])                       # 1:1, exactly as anim.py drew it
    else:
        sc_, tx, ty = place
        pat = cairo.SurfacePattern(_scaled_bg(p["set"], sc_))
        pat.set_extend(cairo.EXTEND_PAD)            # the set's edge pixels fill any uncovered part of the panel
        pat.set_matrix(cairo.Matrix(x0=-tx, y0=-ty))
        c.set_source(pat)
        c.paint()
        c.translate(tx, ty)
        c.scale(sc_, sc_)
        stage_m = c.get_matrix()
        zoom(c, floor_y)
    lighting = st.get("lighting")
    if lighting:                                    # a lit set: the foreground is drawn into a group and lit (lighting.py)
        c.push_group()
        _draw_foreground(c, p, t)
        fg = c.pop_group()
        from .lighting import light_foreground
        light_foreground(c, fg, lighting, stage_m, _actor_focus(c, p, t, rect), rect)
    else:
        _draw_foreground(c, p, t)
    if p.get("bubbles"):
        from .overlays import draw_bubbles
        draw_bubbles(c, p, t, rect)
    lab = label_at(p, t)
    if lab and lab.get("text"):
        c.identity_matrix()
        c.translate(x, y)
        draw_label(c, lab["text"], w, h, lab.get("position", "top"))
    c.restore()


def _actor_focus(c, p: dict, t: float, rect: tuple) -> tuple:
    """The device point a lit set takes its rim directions from: the actors' mean head (the panel centre without actors)."""
    from .overlays import head_point
    pts = []
    for a in p.get("actors", []):
        hx, hy, _r, _top = head_point(pose(a["rig"], t, a.get("blinks", [])), a["spec"], t)
        pts.append(c.user_to_device(hx, hy))
    if not pts:
        return rect[0] + rect[2] / 2, rect[1] + rect[3] / 2
    return sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)


def _draw_foreground(c, p: dict, t: float) -> None:
    """Furniture (back layer), resting objects, actors with what they hold, furniture (front layer); scene units."""
    from .props import get_prop
    furniture = p.get("furniture", [])
    for fu in furniture:
        back = get_prop(fu["prop"]).draw_back
        if back:
            back(c, fu["x"])
    objs = p.get("objects", [])
    held_by: dict = {}
    resting = []
    for i, o in enumerate(objs):
        who = _holder(o, t)
        v = o["rig"](t)
        val = (v['bx'], v['by'], v['br'], v['bf'], v.get('bs', 0.0))
        if who is not None:
            held_by[who] = (o["prop"], val)
            continue
        fh = _first_hold(o)
        key = (0, o.get("z", 0.0), i) if fh is None or t < fh else (1, fh, i)
        resting.append((key, o, val))
    for _, o, val in sorted(resting, key=lambda r: r[0]):
        get_prop(o["prop"]).draw(c, *val)
    for a in p.get("actors", []):
        draw_char(c, pose(a["rig"], t, a.get("blinks", [])), a["spec"], t, held_by.get(a["id"]))
    for fu in furniture:
        front = get_prop(fu["prop"]).draw_front
        if front:
            front(c, fu["x"])


def frame(scene: dict, t: float) -> cairo.ImageSurface:
    W, H = scene.get("size", (1080, 1920))
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(s)
    c.set_antialias(cairo.ANTIALIAS_BEST)
    ec = scene.get("end_card")
    te = min(t, ec["start"]) if ec else t
    panels = scene["panels"]
    layout = scene.get("layout") or {}
    rects = panel_rects(layout, len(panels), W, H)
    for p, r in zip(panels, rects):
        draw_panel(c, p, te, r)
    dv = layout.get("divider", 10)
    barred = {b["after"] + 1 for b in layout.get("bars") or []}      # panels that start under a caption bar get no divider
    if dv and len(panels) > 1 and layout.get("type", "stack") != "single":
        c.set_source_rgb(0, 0, 0)
        for i, (x, y, w, h) in enumerate(rects[1:], start=1):
            if i in barred:
                continue
            if layout.get("type") == "side":
                c.rectangle(x - dv / 2, 0, dv, H)
            else:
                c.rectangle(0, y - dv / 2, W, dv)
        c.fill()
    for (bx, by, bw, bh, text) in bar_rects(layout, len(panels), W, H):
        c.rectangle(bx, by, bw, bh)
        c.set_source_rgb(*rgb(BAR_FILL))
        c.fill()
        c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        c.set_font_size(50)
        e = c.text_extents(text)
        c.move_to(bx + (bw - e.width) / 2 - e.x_bearing, by + bh / 2 - e.height / 2 - e.y_bearing)
        c.set_source_rgb(1, 1, 1)
        c.show_text(text)
    if ec and t > ec["start"]:
        a = ss((t - ec["start"]) / ec.get("fade", 0.4))
        c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        lines = ec.get("lines", [])
        total = sum(ln["size"] + 34 for ln in lines) - 34 if lines else 0
        if ec.get("band"):
            _end_card_band(c, W, H, panels, rects, lines, total, a, te)
            return s
        # classic end card (Video 1, pixel-identical): the frame dims, the lines sit around the middle
        c.set_source_rgba(0, 0, 0, ec.get("dim", 0.62) * a)
        c.rectangle(0, 0, W, H)
        c.fill()
        # first baseline: ec["y"] if given (Video 1 uses H/2 - 130), else the block of lines is centred
        y = ec["y"] if ec.get("y") is not None else H / 2 - total / 2 + (lines[0]["size"] if lines else 0) * 0.8
        for ln in lines:
            c.set_font_size(ln["size"])
            e = c.text_extents(ln["text"])
            c.move_to((W - e.width) / 2 - e.x_bearing, y)
            c.set_source_rgba(*rgb(ln.get("colour", "#FFFFFF")), a)
            c.show_text(ln["text"])
            y += ln["size"] + 34
    return s


END_BAND = "#0B0F14"      # the end card's solid dark band
BAND_PAD = 46
LABEL_CLEAR = 26


def _end_card_band(c, W, H, panels, rects, lines, total, a, t_freeze=0.0):
    """A solid dark band across the frame with high-contrast text, placed where it never covers a panel label: the free
    vertical position nearest the middle."""
    bh = total + 2 * BAND_PAD
    keep = []                                       # y ranges (frame coordinates) the band must not cover: the panel labels
    for p, (rx, ry, rw, rh) in zip(panels, rects):
        lab = label_at(p, t_freeze)                 # the label showing when the panels freeze
        if lab and lab.get("text"):
            _x, y0, _w, ph_, _e = label_box(c, lab["text"], rw, rh, lab.get("position", "top"))
            keep.append((ry + y0 - LABEL_CLEAR, ry + y0 + ph_ + LABEL_CLEAR))
    def free(y):
        return all(y + bh <= k0 or y >= k1 for k0, k1 in keep)
    mid = (H - bh) / 2
    y0 = mid
    for d in range(0, int(H), 8):
        for cand in (mid - d, mid + d):
            if 0 <= cand <= H - bh and free(cand):
                y0 = cand
                break
        else:
            continue
        break
    c.set_source_rgba(*rgb(END_BAND), 0.96 * a)
    c.rectangle(0, y0, W, bh)
    c.fill()
    y = y0 + BAND_PAD + (lines[0]["size"] if lines else 0) * 0.8
    for ln in lines:
        c.set_font_size(ln["size"])
        e = c.text_extents(ln["text"])
        c.move_to((W - e.width) / 2 - e.x_bearing, y)
        c.set_source_rgba(*rgb(ln.get("colour", "#FFFFFF")), a)
        c.show_text(ln["text"])
        y += ln["size"] + 34


def thumbnail(scene: dict, t: float, hook: str) -> cairo.ImageSurface:
    """The thumbnail: the frame at t with the hook line in a big white box across the upper third (1080x1920)."""
    s = frame(scene, t)
    if not hook:
        return s
    return draw_hook(s, hook)


def draw_hook(s: cairo.ImageSurface, hook: str) -> cairo.ImageSurface:
    """The thumbnail's hook line in a big white box across the upper third, drawn onto any surface (a code-engine frame
    or a frame taken from a video). Returns the same surface."""
    W, H = s.get_width(), s.get_height()
    c = cairo.Context(s)
    c.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    words, lines, size = hook.upper().split(), [], 118
    while True:
        c.set_font_size(size)
        lines, cur = [], ""
        for w in words:
            test = (cur + " " + w).strip()
            if c.text_extents(test).width > W - 160 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = test
        lines.append(cur)
        if len(lines) <= 3 or size <= 60:
            break
        size -= 10
    lh = size * 1.18
    box_h = lh * len(lines) + 70
    y0 = H * 0.30 - box_h / 2
    c.new_sub_path()
    r, x0, bw = 28, 50, W - 100
    c.arc(x0 + bw - r, y0 + r, r, -math.pi / 2, 0)
    c.arc(x0 + bw - r, y0 + box_h - r, r, 0, math.pi / 2)
    c.arc(x0 + r, y0 + box_h - r, r, math.pi / 2, math.pi)
    c.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    c.close_path()
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(8)
    c.stroke()
    y = y0 + 35 + size * 0.9
    for ln in lines:
        e = c.text_extents(ln)
        c.move_to((W - e.width) / 2 - e.x_bearing, y)
        c.show_text(ln)
        y += lh
    return s
