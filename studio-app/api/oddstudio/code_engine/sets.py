"""The set library (M1). A set draws the background of one panel's STAGE (1080x960 design units); set_view() then moves
to scene units with the floor line at the set's floor_y. Two set types:
  "code"   drawn in code (from bgs.py and anim.py's plain set, unchanged drawing)
  "image"  an uploaded picture (e.g. a ChatGPT background, PNG), scaled to cover the stage; floor_y says where its
           floor line is so characters stand on it.
IDs: construction_sunset (Video 1 final; was 'sunset-site' / B), cosy_workshop ('workshop' / A), modern_studio
('studio' / C), plain (P). Image sets are registered at run time from <work>/code-engine/sets/<id>.json."""
import math
import random

import cairo

from .draw import FLOOR, FS, PH, SC, W, rgb


STAGE_W, STAGE_H = W, PH   # the design size every set draws at (one Video 1 panel)


def zoom(c, floor_y=FS):
    c.translate(540, floor_y)
    c.scale(SC, SC)
    c.translate(-500, -FLOOR)


def lin(c, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for o, col in stops:
        g.add_color_stop_rgba(o, *(rgb(col) if isinstance(col, str) else col[:3]),
                              1 if isinstance(col, str) else col[3])
    return g


def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def fillstroke(c, fill, lw=4):
    c.set_source_rgb(*rgb(fill)) if isinstance(fill, str) else c.set_source(fill)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(lw)
    c.stroke()


def bg_workshop(c):
    """Cosy modern workshop: window with city at dusk, shelf, plants, pendant lamp, wood floor."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, 0, FS, [(0, '#F3E3C8'), (1, '#E6CFAE')]))
    c.fill()
    # window
    wx, wy, ww, wh = 600, 170, 380, 400
    rrect(c, wx, wy, ww, wh, 14)
    fillstroke(c, lin(c, 0, wy, 0, wy + wh, [(0, '#7FB7E6'), (0.65, '#F7C59F'), (1, '#F4A688')]), 6)
    random.seed(3)
    c.save()
    rrect(c, wx, wy, ww, wh, 14)
    c.clip()
    x = wx
    while x < wx + ww:
        bw = random.randint(34, 60)
        bh = random.randint(70, 200)
        c.rectangle(x, wy + wh - bh, bw - 4, bh)
        c.set_source_rgba(*rgb('#6C6A8F'), 0.85)
        c.fill()
        for yy in range(int(wy + wh - bh + 12), int(wy + wh - 8), 22):
            for xx in range(x + 7, x + bw - 12, 14):
                if random.random() < 0.45:
                    c.rectangle(xx, yy, 6, 9)
                    c.set_source_rgba(*rgb('#FFE39A'), 0.95)
                    c.fill()
        x += bw
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(6)
    c.move_to(wx + ww / 2, wy)
    c.line_to(wx + ww / 2, wy + wh)
    c.move_to(wx, wy + wh / 2)
    c.line_to(wx + ww, wy + wh / 2)
    c.stroke()
    rrect(c, wx - 16, wy + wh, ww + 32, 18, 6)
    fillstroke(c, '#C98E5A', 4)
    # shelf with pots
    rrect(c, 70, 300, 300, 16, 5)
    fillstroke(c, '#C98E5A', 4)
    for px_, col, leaf in ((110, '#E07A5F', 1), (200, '#3D405B', 0), (290, '#81B29A', 1)):
        rrect(c, px_ - 26, 250, 52, 50, 8)
        fillstroke(c, col, 4)
        if leaf:
            for a in (-0.7, -0.2, 0.3, 0.8):
                c.save()
                c.translate(px_, 250)
                c.rotate(a)
                c.scale(11, 34)
                c.arc(0, -1, 1, 0, 2 * math.pi)
                c.restore()
                fillstroke(c, '#5B9E6E', 3)
        else:
            for k, h in enumerate((44, 30, 52)):
                rrect(c, px_ - 20 + k * 14, 250 - h, 10, h, 3)
                fillstroke(c, ['#F2CC8F', '#E07A5F', '#81B29A'][k], 3)
    # pendant lamp + light cone
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.move_to(420, 0)
    c.line_to(420, 120)
    c.stroke()
    c.move_to(380, 160)
    c.line_to(460, 160)
    c.line_to(440, 120)
    c.line_to(400, 120)
    c.close_path()
    fillstroke(c, '#F2CC8F', 4)
    c.move_to(385, 162)
    c.line_to(455, 162)
    c.line_to(640, FS)
    c.line_to(200, FS)
    c.close_path()
    c.set_source(lin(c, 0, 160, 0, FS, [(0, (1, 0.93, 0.7, 0.45)), (1, (1, 0.93, 0.7, 0.0))]))
    c.fill()
    # wood floor
    c.rectangle(0, FS, W, PH - FS)
    c.set_source(lin(c, 0, FS, 0, PH, [(0, '#B9845A'), (1, '#9C6B45')]))
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.18)
    c.set_line_width(2)
    for y in range(FS + 30, PH, 34):
        c.move_to(0, y)
        c.line_to(W, y)
    c.stroke()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()


def bg_sunset(c):
    """Outdoor building site at golden hour: layered hills, sun glow, crane silhouette."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, 0, FS, [(0, '#5B4B8A'), (0.45, '#E9788A'), (0.8, '#FFB86B'), (1, '#FFD59A')]))
    c.fill()
    g = cairo.RadialGradient(760, 560, 10, 760, 560, 330)
    g.add_color_stop_rgba(0, 1, 0.95, 0.75, 0.9)
    g.add_color_stop_rgba(1, 1, 0.85, 0.6, 0)
    c.set_source(g)
    c.paint()
    c.arc(760, 560, 92, 0, 2 * math.pi)
    c.set_source_rgb(*rgb('#FFF1C9'))
    c.fill()
    for base, amp, col, seed in ((640, 70, '#C76B8A', 1), (700, 55, '#9C5A86', 2), (770, 40, '#6E4A7E', 3)):
        random.seed(seed)
        c.move_to(0, FS)
        x = 0
        while x <= W + 60:
            c.line_to(x, base - random.random() * amp)
            x += 60
        c.line_to(W, FS)
        c.close_path()
        c.set_source_rgb(*rgb(col))
        c.fill()
    # crane
    c.set_source_rgb(*rgb('#3B2F55'))
    c.set_line_width(9)
    c.move_to(180, 770)
    c.line_to(180, 260)
    c.line_to(520, 260)
    c.move_to(120, 260)
    c.line_to(180, 260)
    c.move_to(180, 230)
    c.line_to(180, 260)
    c.stroke()
    c.set_line_width(3)
    for y in range(290, 770, 40):
        c.move_to(170, y)
        c.line_to(190, y + 40)
    c.stroke()
    # ground
    c.rectangle(0, FS, W, PH - FS)
    c.set_source(lin(c, 0, FS, 0, PH, [(0, '#D8A26B'), (1, '#B9824F')]))
    c.fill()
    random.seed(9)
    c.set_source_rgba(0, 0, 0, 0.15)
    for _ in range(40):
        c.arc(random.uniform(0, W), random.uniform(FS + 15, PH), random.uniform(2, 5), 0, 2 * math.pi)
        c.fill()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()


def bg_studio(c):
    """Modern studio: bold gradient backdrop, soft geometric shapes, spotlight, glossy floor."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, W, FS, [(0, '#1E3A5F'), (1, '#2A9D8F')]))
    c.fill()
    for (x, y, r, a) in ((160, 220, 150, 0.10), (900, 160, 210, 0.08), (760, 520, 90, 0.12), (300, 560, 60, 0.10)):
        c.arc(x, y, r, 0, 2 * math.pi)
        c.set_source_rgba(1, 1, 1, a)
        c.fill()
    c.set_source_rgba(*rgb('#F4D35E'), 0.9)
    c.set_line_width(10)
    c.arc(930, 610, 70, math.pi, 1.75 * math.pi)
    c.stroke()
    c.move_to(80, 420)
    c.line_to(140, 380)
    c.line_to(160, 450)
    c.close_path()
    c.set_source_rgba(*rgb('#EE6C4D'), 0.9)
    c.fill()
    g = cairo.RadialGradient(540, FS - 60, 20, 540, FS - 60, 520)
    g.add_color_stop_rgba(0, 1, 1, 0.9, 0.35)
    g.add_color_stop_rgba(1, 1, 1, 0.9, 0)
    c.set_source(g)
    c.paint()
    c.rectangle(0, FS, W, PH - FS)
    c.set_source(lin(c, 0, FS, 0, PH, [(0, '#E8EEF2'), (1, '#C7D3DC')]))
    c.fill()
    c.save()
    c.translate(540, FS + 40)
    c.scale(420, 46)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgba(1, 1, 0.92, 0.7)
    c.fill()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()



def bg_plain(c):
    """The plain beige set of the first anim.py (no zoom here; set_view adds it)."""
    c.set_source_rgb(*rgb('#EADFCC'))
    c.rectangle(0, 0, W, FS)
    c.fill()
    c.set_source_rgb(*rgb('#D9CAAF'))
    c.rectangle(0, FS, W, PH - FS)
    c.fill()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()


def _image_drawer(path: str):
    """Cover-fit a PNG onto the stage (cached per path)."""
    cache = {}

    def draw(c):
        if "img" not in cache:
            cache["img"] = cairo.ImageSurface.create_from_png(path)
        img = cache["img"]
        iw, ih = img.get_width(), img.get_height()
        sc = max(STAGE_W / iw, STAGE_H / ih)
        c.save()
        c.rectangle(0, 0, STAGE_W, STAGE_H)
        c.clip()
        c.translate((STAGE_W - iw * sc) / 2, (STAGE_H - ih * sc) / 2)
        c.scale(sc, sc)
        c.set_source_surface(img, 0, 0)
        c.paint()
        c.restore()
    return draw


SETS = {
    "construction_sunset": {"type": "code", "draw": bg_sunset, "aliases": ["sunset-site", "B"], "floor_y": FS,
                            "label": "Outdoor building site at golden hour (Video 1 final)", "tags": ["outdoor", "building"]},
    "cosy_workshop": {"type": "code", "draw": bg_workshop, "aliases": ["workshop", "A"], "floor_y": FS,
                      "label": "Cosy modern workshop at dusk", "tags": ["indoor", "workshop"]},
    "modern_studio": {"type": "code", "draw": bg_studio, "aliases": ["studio", "C"], "floor_y": FS,
                      "label": "Modern studio backdrop", "tags": ["indoor", "studio"]},
    "plain": {"type": "code", "draw": bg_plain, "aliases": ["P"], "floor_y": FS,
              "label": "Plain beige wall and floor", "tags": ["indoor"]},
}


def _aliases() -> dict:
    return {a: k for k, v in SETS.items() for a in v.get("aliases", [])}


def register_image_set(sid: str, path: str, label: str = "", floor_y: float = FS, tags=None) -> dict:
    """Add (or replace) an uploaded-image set. floor_y: the floor line's y on the 1080x960 stage (default 840)."""
    if sid in SETS and SETS[sid]["type"] == "code":
        raise ValueError(f"{sid!r} is a built-in set")
    if not 200 <= float(floor_y) <= STAGE_H:
        raise ValueError("floor_y must be 200-960 (stage units)")
    SETS[sid] = {"type": "image", "draw": _image_drawer(path), "aliases": [], "floor_y": float(floor_y),
                 "label": label or sid, "tags": list(tags or []), "file": path}
    return SETS[sid]


def load_image_sets(folder) -> int:
    """Register every <id>.json in folder ({"label", "file" (PNG, relative to folder), "floor_y", "tags"})."""
    import json
    from pathlib import Path
    n = 0
    for f in sorted(Path(folder).glob("*.json")):
        d = json.loads(f.read_text())
        png = Path(folder) / d["file"]
        if png.is_file():
            register_image_set(f.stem, str(png), d.get("label", ""), d.get("floor_y", FS), d.get("tags"))
            n += 1
    return n


def set_id(name: str) -> str:
    """'B', 'sunset-site' or 'construction_sunset' -> 'construction_sunset'."""
    sid = _aliases().get(name, name)
    if sid not in SETS:
        raise KeyError(f"unknown set {name!r}; known: {', '.join(SETS)}")
    return sid


def set_view(c, name: str) -> None:
    """Draw the set's background on the stage, then switch to scene units (what render_set.py's ds() did)."""
    st = SETS[set_id(name)]
    st["draw"](c)
    zoom(c, st["floor_y"])


def list_sets() -> list[dict]:
    return [{"id": k, "type": v["type"], "label": v["label"], "aliases": v.get("aliases", []), "tags": v.get("tags", []),
             "floor_y": v["floor_y"]} for k, v in SETS.items()]


def preview_png(name: str, out, width: int = 540) -> str:
    """A preview image of the set (the empty stage, scaled to width)."""
    sc = width / STAGE_W
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, width, int(round(STAGE_H * sc)))
    c = cairo.Context(s)
    c.scale(sc, sc)
    SETS[set_id(name)]["draw"](c)
    s.write_to_png(str(out))
    return str(out)
