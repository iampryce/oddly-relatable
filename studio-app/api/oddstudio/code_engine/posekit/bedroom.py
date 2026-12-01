"""The kit-drawn v3 bedroom (owner 2026-12-01): clean bold outlines, flat colours with soft shading, warm window light, decor (window with a
view, curtains, shelves, plants, a cork board, a bed, a nightstand with a lamp, a desk, a chair, a laptop, a rug). The kit owns the set:
draw() returns a BACK layer (behind the character), a FRONT layer (in front of the character: the desk's front panel, so it covers the
legs) and the ANCHORS the poses snap to. No pasted image, no AI painting; a painted window view could replace VIEW as an optional
furniture-free layer later.

Scene 720x1280. Two depth rows: furniture stands on the BACK floor line (y 930), characters walk and stand on the FRONT floor line (y 1010).
The anchors are DATA (ANCHORS below, also written to sets/bedroom.json): the chair seat point, the keyboard area, the desk surface, the bed top,
the door, the floor lines."""
from __future__ import annotations

import io
import json
import math

import cairo
from PIL import Image

W, H = 720, 1280            # the SCREEN (what the camera sees)
SW = 1080                    # the SET is 1.5x the frame width; the camera follows the character across it (render.py)
INK = (0.16, 0.10, 0.08)
LW = 4.0

FLOOR_BACK, FLOOR_FRONT = 930.0, 1010.0
SEAT = (740.0, 732.0)                 # the chair seat: the sitting pose's hip point lands here
KEYBOARD = (880.0, 648.0)             # where the typing pose's hands land
DESK_TOP_Y = 676.0                    # the desk surface (the laptop base rests on it)
ANCHORS = {
    "size": [SW, H], "screen": [W, H], "floor_back": FLOOR_BACK, "floor_front": FLOOR_FRONT,
    "chair_seat": list(SEAT), "keyboard": list(KEYBOARD), "desk_surface_y": DESK_TOP_Y, "desk_x": [800, 1080],
    "bed_top": [110.0, 790.0], "door": [320.0, 560.0],
    "walk_in_from": "left", "stand_near_chair": [520.0, FLOOR_FRONT],
    "stand_spot": [520.0, 1040.0],                         # DOWNSTAGE: in front of the furniture line, just above the rug / bottom 18 %                    # clear floor space for standing beats (nothing tall behind the torso)
    "chair_front": [690.0, FLOOR_FRONT],                   # where a walker stops before sitting
    # things a standing figure's head or torso must not cover (x0, y0, x1, y1): the lamp, the chair back, the desk front, the laptop
    "obstacles": {"lamp": [140, 650, 232, 770], "chair_back": [688, 530, 714, 735], "desk_front": [812, 676, 1080, 930], "laptop": [846, 540, 1060, 680]},
    "downstage_scale": 1.06,                               # a downstage figure is a little bigger (nearer the camera)
    "ui_safe_bottom": 0.18,                                # layout rule: nothing important in the bottom 18 % (platform UI zone)
    # the seats: a set may have several; each says which poses fit it, whether it has the desk (typing) and whether the desk's front panel is drawn
    # in front of the sitter's legs. The render stands someone up only when no free seat fits.
    "seats": [{"id": "chair", "kind": "chair", "at": [740.0, 732.0], "poses": ["sit", "type"], "desk": True, "front": True},
              {"id": "bed_edge", "kind": "bed", "at": [100.0, 790.0], "poses": ["sit_edge"], "desk": False, "front": False}],
}


def _ctx(w=SW, h=H):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    return s, cairo.Context(s)


def _rgb(c, hexs):
    c.set_source_rgb(*[int(hexs[i:i + 2], 16) / 255 for i in (1, 3, 5)])


def _rrect(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def _shape(c, fill, lw=LW, alpha=1.0):
    """Fill the current path (flat colour) and outline it with the bold ink line."""
    _rgb(c, fill)
    c.set_source_rgba(*[int(fill[i:i + 2], 16) / 255 for i in (1, 3, 5)], alpha)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(lw)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()


def _grad_v(c, x, y, w, h, top, bottom):
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgb(0, *[int(top[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    g.add_color_stop_rgb(1, *[int(bottom[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    c.rectangle(x, y, w, h)
    c.set_source(g)
    c.fill()


def _leaf(c, x, y, ang, ln, col="#4FA34A"):
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.move_to(0, 0)
    c.curve_to(ln * 0.3, -ln * 0.32, ln * 0.8, -ln * 0.2, ln, 0)
    c.curve_to(ln * 0.8, ln * 0.2, ln * 0.3, ln * 0.32, 0, 0)
    _shape(c, col, 2.5)
    c.restore()


def _wall(c):
    _grad_v(c, 0, 0, SW, 860, "#3C8087", "#2D666D")
    # warm light from the window: a soft glow on the wall
    g = cairo.RadialGradient(510, 260, 20, 510, 300, 560)
    g.add_color_stop_rgba(0, 1.0, 0.85, 0.5, 0.45)
    g.add_color_stop_rgba(1, 1.0, 0.85, 0.5, 0.0)
    c.rectangle(0, 0, SW, 860)
    c.set_source(g)
    c.fill()
    # baseboard
    c.rectangle(0, 842, SW, 30)
    _shape(c, "#EADBBE", 3)


def _floor(c):
    _grad_v(c, 0, 872, SW, H - 872, "#D58A44", "#B96F32")
    c.set_source_rgba(0.45, 0.22, 0.08, 0.35)
    c.set_line_width(2.5)
    y = 872.0
    step = 22.0
    while y < H:                                   # plank lines, wider apart toward the camera
        c.move_to(0, y)
        c.line_to(SW, y)
        y += step
        step *= 1.12
    c.stroke()
    for i, (x0, y0) in enumerate(((60, 900), (300, 930), (520, 905), (160, 975), (430, 990), (620, 960), (800, 940), (950, 995), (1040, 910))):
        c.move_to(x0, y0)
        c.line_to(x0, y0 + 26 + i * 4)
    c.stroke()
    # window light falling on the floor
    c.move_to(390, 880)
    c.line_to(650, 880)
    c.line_to(800, 1090)
    c.line_to(270, 1090)
    c.close_path()
    c.set_source_rgba(1.0, 0.86, 0.45, 0.30)
    c.fill()
    for k in range(3):
        c.move_to(430 + k * 80, 880)
        c.line_to(430 + k * 80 + 6, 1090)
        c.set_source_rgba(1, 0.95, 0.7, 0.18)
        c.set_line_width(8)
        c.stroke()


def _window(c):
    c.save()
    c.translate(180, 0)
    x, y, w, h = 215, 110, 250, 330
    # the view: sky, sun, a far city, a tree
    c.save()
    c.rectangle(x, y, w, h)
    c.clip()
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgb(0, 0.55, 0.78, 0.95)
    g.add_color_stop_rgb(1, 1.0, 0.86, 0.62)
    c.set_source(g)
    c.paint()
    c.arc(x + 190, y + 200, 60, 0, 2 * math.pi)
    c.set_source_rgba(1, 0.93, 0.62, 0.85)
    c.fill()
    c.set_source_rgb(0.62, 0.55, 0.62)
    for i, (bx, bh, bw) in enumerate(((10, 70, 28), (44, 100, 30), (80, 60, 26), (112, 90, 34), (152, 55, 28), (184, 80, 30))):
        c.rectangle(x + bx, y + h - bh - 30, bw, bh + 30)
    c.fill()
    c.arc(x + 40, y + 110, 52, 0, 2 * math.pi)
    c.set_source_rgb(0.42, 0.68, 0.32)
    c.fill()
    c.rectangle(x + 36, y + 150, 8, 140)
    c.set_source_rgb(0.40, 0.26, 0.16)
    c.fill()
    c.restore()
    # frame and mullions
    c.rectangle(x, y, w, h)
    c.set_source_rgb(*INK)
    c.set_line_width(LW + 6)
    c.stroke_preserve()
    c.set_source_rgb(0.62, 0.40, 0.22)
    c.set_line_width(LW + 1)
    c.stroke()
    c.set_source_rgb(0.62, 0.40, 0.22)
    c.set_line_width(8)
    c.move_to(x + w / 2, y)
    c.line_to(x + w / 2, y + h)
    c.move_to(x, y + h * 0.5)
    c.line_to(x + w, y + h * 0.5)
    c.stroke()
    # sill with two plants
    c.rectangle(x - 12, y + h, w + 24, 16)
    _shape(c, "#8A5A30")
    for px in (x + 40, x + 130):
        c.move_to(px - 16, y + h)
        c.line_to(px + 16, y + h)
        c.line_to(px + 12, y + h - 28)
        c.line_to(px - 12, y + h - 28)
        c.close_path()
        _shape(c, "#C8683C", 3)
        for a in (-2.2, -1.9, -1.5, -1.1, -0.8):
            _leaf(c, px, y + h - 28, a, 46)
    # curtains
    for side in (-1, 1):
        cx0 = x - 8 if side < 0 else x + w + 8
        c.move_to(cx0, y - 14)
        c.line_to(cx0 + side * 62, y - 14)
        c.curve_to(cx0 + side * 70, y + 130, cx0 + side * 38, y + 250, cx0 + side * 54, y + h + 10)
        c.line_to(cx0 - side * 10, y + h + 10)
        c.curve_to(cx0 - side * 4, y + 230, cx0 + side * 10, y + 120, cx0, y - 14)
        c.close_path()
        _shape(c, "#EFCB9A", 3.5)
        c.set_source_rgba(0.6, 0.4, 0.2, 0.25)
        c.set_line_width(3)
        for t in (0.25, 0.5, 0.75):
            c.move_to(cx0 + side * 62 * t, y)
            c.curve_to(cx0 + side * 62 * t + side * 6, y + 140, cx0 + side * 62 * t, y + 230, cx0 + side * 54 * t, y + h)
        c.stroke()
        # tie-back
        c.rectangle(cx0 - 6 if side > 0 else cx0 - 54, y + 210, 60, 18)
        _shape(c, "#E2B26A", 3)
    c.move_to(x - 40, y - 24)
    c.line_to(x + w + 40, y - 24)
    c.set_source_rgb(*INK)
    c.set_line_width(7)
    c.stroke()
    c.restore()


def _shelves(c):
    # left shelf with books and a hanging plant
    c.rectangle(0, 205, 190, 16)
    _shape(c, "#8A5A30")
    x = 8
    for bw, bh, col in ((20, 62, "#C2503A"), (16, 70, "#3D6FA8"), (22, 58, "#E2B24A"), (18, 66, "#6BA35A"), (20, 52, "#8A4F9A"), (24, 60, "#D87A3A")):
        c.rectangle(x, 205 - bh, bw, bh)
        _shape(c, col, 3)
        x += bw + 2
    c.rectangle(0, 120, 12, 85)                       # a bracket
    for i, a in enumerate((1.9, 2.3, 2.7, 1.5, 1.2)):
        _leaf(c, 120, 221, a, 70 + i * 10, "#58B04E")
    c.set_source_rgb(0.3, 0.6, 0.3)
    c.set_line_width(3)
    for dx, ln in ((126, 120), (150, 80), (100, 150)):
        c.move_to(dx, 221)
        c.curve_to(dx + 6, 221 + ln * 0.4, dx - 6, 221 + ln * 0.7, dx + 2, 221 + ln)
        c.stroke()
        _leaf(c, dx + 2, 221 + ln, 1.4, 26, "#58B04E")
    c.save()
    c.translate(360, 0)
    # right shelf over the desk
    c.rectangle(500, 150, 220, 14)
    _shape(c, "#8A5A30")
    x = 520
    for bw, bh, col in ((18, 58, "#3D6FA8"), (22, 66, "#C2503A"), (16, 50, "#E2B24A"), (20, 62, "#6BA35A")):
        c.rectangle(x, 150 - bh, bw, bh)
        _shape(c, col, 3)
        x += bw + 2
    c.move_to(640, 150)
    c.line_to(676, 150)
    c.line_to(672, 120)
    c.line_to(644, 120)
    c.close_path()
    _shape(c, "#C8683C", 3)
    for a in (-2.4, -1.9, -1.4, -0.9):
        _leaf(c, 658, 120, a, 40)
    c.restore()


def _corkboard(c):
    c.save()
    c.translate(360, 0)
    c.rectangle(520, 200, 170, 120)
    _shape(c, "#B7824A", 5)
    c.rectangle(528, 208, 154, 104)
    c.set_source_rgb(0.80, 0.58, 0.34)
    c.fill()
    for (nx, ny, col) in ((540, 220, "#F6E27A"), (600, 226, "#F7F2D8"), (640, 250, "#F2B8C6"), (552, 262, "#BFE0F0"), (606, 272, "#F6E27A")):
        c.rectangle(nx, ny, 34, 34)
        _shape(c, col, 2.5)
        c.arc(nx + 17, ny + 5, 3.5, 0, 2 * math.pi)
        c.set_source_rgb(0.8, 0.15, 0.15)
        c.fill()
    c.restore()


def _bed(c):
    base = FLOOR_BACK
    # frame legs and rails, headboard on the left edge
    c.rectangle(-30, 640, 52, 290)
    _shape(c, "#8A5A30")
    c.rectangle(-30, 840, 170, 56)
    _shape(c, "#9C6A3A")
    for lx in (-14, 112):
        c.rectangle(lx, 896, 20, base - 896)
        _shape(c, "#7C4E28", 3)
    # mattress, blanket, pillow
    _rrect(c, 8, 790, 132, 56, 14)
    _shape(c, "#F4EBD8")
    _rrect(c, 64, 782, 78, 64, 16)
    _shape(c, "#2F8C8F")
    c.set_source_rgba(1, 1, 1, 0.22)
    c.set_line_width(5)
    for k in range(3):
        c.move_to(80 + k * 24, 790)
        c.curve_to(84 + k * 24, 812, 76 + k * 24, 828, 82 + k * 24, 842)
    c.stroke()
    _rrect(c, 14, 752, 84, 42, 18)
    _shape(c, "#FBF4E2")
    _rrect(c, 22, 744, 60, 20, 10)
    _shape(c, "#3A9DA0", 3)


def _nightstand(c):
    x, y, w = 150, 760, 76
    c.rectangle(x, y, w, FLOOR_BACK - y)
    _shape(c, "#B97A42")
    for k in range(2):
        c.rectangle(x + 8, y + 12 + k * 66, w - 16, 54)
        _shape(c, "#C98A4E", 3)
        c.rectangle(x + w / 2 - 12, y + 34 + k * 66, 24, 6)
        _shape(c, "#5A3A20", 2)
    # lamp and alarm clock
    c.rectangle(x + 34, y - 52, 8, 52)
    _shape(c, "#C99A3A", 3)
    c.move_to(x + 14, y - 52)
    c.line_to(x + 66, y - 52)
    c.line_to(x + 56, y - 96)
    c.line_to(x + 24, y - 96)
    c.close_path()
    _shape(c, "#FFE9A6")
    g = cairo.RadialGradient(x + 40, y - 74, 4, x + 40, y - 74, 90)
    g.add_color_stop_rgba(0, 1, 0.9, 0.5, 0.45)
    g.add_color_stop_rgba(1, 1, 0.9, 0.5, 0.0)
    c.arc(x + 40, y - 74, 90, 0, 2 * math.pi)
    c.set_source(g)
    c.fill()
    c.arc(x + 12, y - 12, 12, 0, 2 * math.pi)
    _shape(c, "#F5F0E6", 3)


def _door(c):
    x, y, w, h = 270, 470, 100, 372
    c.rectangle(x, y, w, h)
    _shape(c, "#A86C3A")
    c.rectangle(x + 10, y + 14, w - 20, 150)
    _shape(c, "#B87C46", 3)
    c.rectangle(x + 10, y + 190, w - 20, 160)
    _shape(c, "#B87C46", 3)
    c.arc(x + 14, y + 190, 6, 0, 2 * math.pi)
    _shape(c, "#E8C25A", 2.5)


def _chair(c, seat=None):
    sx, sy = seat or SEAT
    # backrest (behind the torso), seat (under the thighs), legs
    _rrect(c, sx - 48, sy - 200, 18, 202, 6)
    _shape(c, "#B97A42")
    c.rectangle(sx - 36, sy - 4, 134, 20)
    _shape(c, "#C98A4E")
    for lx, ln in ((sx - 36, FLOOR_BACK - sy), (sx + 78, FLOOR_BACK - sy)):
        c.rectangle(lx, sy + 16, 12, FLOOR_BACK - sy - 16)
        _shape(c, "#3A3430", 3)
    c.rectangle(sx - 36, sy + 90, 134, 8)
    _shape(c, "#3A3430", 2.5)


def _desk_and_laptop(c):
    dx = ANCHORS["desk_x"][0]
    c.rectangle(dx, DESK_TOP_Y, SW - dx + 20, 24)                      # the desk surface
    _shape(c, "#C98A4E")
    # laptop: lid (behind the hands) and base (the hands rest on it)
    kx, ky = KEYBOARD
    c.move_to(kx + 110, DESK_TOP_Y - 14)
    c.line_to(kx + 150, DESK_TOP_Y - 14)
    c.line_to(kx + 178, DESK_TOP_Y - 118)
    c.line_to(kx + 136, DESK_TOP_Y - 118)
    c.close_path()
    _shape(c, "#C9CCD2")
    c.move_to(kx + 117, DESK_TOP_Y - 20)
    c.line_to(kx + 141, DESK_TOP_Y - 20)
    c.line_to(kx + 164, DESK_TOP_Y - 110)
    c.line_to(kx + 142, DESK_TOP_Y - 110)
    c.close_path()
    c.set_source_rgb(0.30, 0.48, 0.62)
    c.fill()
    _rrect(c, kx - 34, DESK_TOP_Y - 16, 188, 16, 5)
    _shape(c, "#D6D9DE")
    c.set_source_rgb(0.5, 0.52, 0.56)
    c.set_line_width(3)
    for i in range(7):
        c.move_to(kx - 20 + i * 22, DESK_TOP_Y - 9)
        c.line_to(kx - 8 + i * 22, DESK_TOP_Y - 9)
    c.stroke()
    # a mug and pencils
    c.rectangle(SW - 60, DESK_TOP_Y - 42, 30, 42)
    _shape(c, "#F2F0EA", 3)
    for i, col in enumerate(("#D9503A", "#3D6FA8", "#E2B24A")):
        c.move_to(SW - 48 + i * 6, DESK_TOP_Y - 42)
        c.line_to(SW - 52 + i * 10, DESK_TOP_Y - 78)
        c.set_source_rgb(*[int(col[j:j + 2], 16) / 255 for j in (1, 3, 5)])
        c.set_line_width(5)
        c.stroke()


def _desk_front(c):
    """The desk's front panel: in FRONT of the seated legs (drawn on the front layer)."""
    dx = ANCHORS["desk_x"][0] + 12
    c.rectangle(dx, DESK_TOP_Y + 24, SW - dx + 20, FLOOR_BACK - DESK_TOP_Y - 24)
    _shape(c, "#B97A42")
    for k in range(2):
        c.rectangle(dx + 18, DESK_TOP_Y + 44 + k * 96, SW - dx - 30, 80)
        _shape(c, "#C98A4E", 3)
        c.rectangle(dx + (SW - dx) / 2 - 24, DESK_TOP_Y + 78 + k * 96, 48, 7)
        _shape(c, "#5A3A20", 2)


def _rug(c):
    x, y, w, h = 270, 1070, 540, 150
    c.set_source_rgb(*INK)
    c.set_line_width(3)
    for i in range(0, w + 1, 12):                              # fringe on the two short sides
        for fx in (x - 14, x + w):
            c.move_to(fx + (14 if fx < x else 0), y + 8 + i * (h - 16) / w)
            c.line_to(fx + (0 if fx < x else 14), y + 8 + i * (h - 16) / w)
    c.stroke()
    c.rectangle(x, y, w, h)
    _shape(c, "#D9A06A", 4)
    c.rectangle(x + 14, y + 14, w - 28, h - 28)
    c.set_source_rgb(0.62, 0.30, 0.22)
    c.set_line_width(7)
    c.stroke()
    for i in range(7):                                         # woven stripes and diamonds
        c.rectangle(x + 40 + i * 70, y + 38, 36, h - 76)
        c.set_source_rgba(0.45, 0.2, 0.14, 0.18 if i % 2 else 0.30)
        c.fill()
    for i in range(6):
        cx = x + 76 + i * 70
        c.move_to(cx, y + h / 2 - 16)
        c.line_to(cx + 16, y + h / 2)
        c.line_to(cx, y + h / 2 + 16)
        c.line_to(cx - 16, y + h / 2)
        c.close_path()
        c.set_source_rgba(0.98, 0.9, 0.7, 0.8)
        c.fill()


def _contact_shadows(c):
    """Soft contact shadows where furniture meets the floor (the kit's cheap depth)."""
    for cx, w in ((50, 110), (188, 56), (698, 30), (800, 30), (946, 150), (1036, 70)):
        g = cairo.RadialGradient(cx, FLOOR_BACK + 4, 2, cx, FLOOR_BACK + 4, w)
        g.add_color_stop_rgba(0, 0.18, 0.08, 0.02, 0.45)
        g.add_color_stop_rgba(1, 0.18, 0.08, 0.02, 0.0)
        c.save()
        c.translate(0, FLOOR_BACK + 4)
        c.scale(1, 0.16)
        c.translate(0, -(FLOOR_BACK + 4))
        c.arc(cx, FLOOR_BACK + 4, w, 0, 2 * math.pi)
        c.set_source(g)
        c.fill()
        c.restore()


def _rim_light(c):
    """A thin warm light on the top edges that face the window (desk, mattress, nightstand, shelf)."""
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_source_rgba(1.0, 0.92, 0.62, 0.75)
    c.set_line_width(3)
    for x0, x1, y in ((810, 1076, DESK_TOP_Y + 3), (16, 132, 792), (160, 222, 762), (6, 186, 207), (864, 1076, 152)):
        c.move_to(x0, y)
        c.line_to(x1, y)
    c.stroke()


def _floor_props(c):
    # slippers by the bed, a book stack and a water bottle by the chair
    for sx, sy in ((100, 952), (130, 956)):
        c.save()
        c.translate(sx, sy)
        c.scale(1, 0.5)
        c.arc(0, 0, 17, 0, 2 * math.pi)
        c.restore()
        _shape(c, "#D9644A", 3)
    for i, (bw, col) in enumerate(((60, "#3D6FA8"), (52, "#E2B24A"), (56, "#C2503A"))):
        c.rectangle(610, 918 - i * 14, bw, 14)
        _shape(c, col, 3)
    c.rectangle(588, 896, 16, 30)
    _shape(c, "#8FD0E6", 3)
    c.rectangle(591, 888, 10, 10)
    _shape(c, "#3A3430", 2)


def _vignette(c):
    g = cairo.RadialGradient(W / 2, H * 0.45, H * 0.35, W / 2, H * 0.5, H * 0.85)
    g.add_color_stop_rgba(0, 0, 0, 0, 0.0)
    g.add_color_stop_rgba(1, 0.12, 0.05, 0.02, 0.38)
    c.rectangle(0, 0, W, H)
    c.set_source(g)
    c.fill()


def _png(surface) -> Image.Image:
    buf = io.BytesIO()
    surface.write_to_png(buf)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")


def draw():
    """(back, front, anchors): the two layers as PIL RGBA images and the anchors dict."""
    s, c = _ctx()
    _wall(c)
    _door(c)
    _shelves(c)
    _corkboard(c)
    _window(c)
    _floor(c)
    _contact_shadows(c)
    _bed(c)
    _nightstand(c)
    _chair(c)
    _desk_and_laptop(c)
    _floor_props(c)
    _rim_light(c)
    _rug(c)
    back = _png(s)
    s2, c2 = _ctx()
    _desk_front(c2)
    front = _png(s2)
    return back, front, ANCHORS


def vignette_layer() -> Image.Image:
    s, c = _ctx(W, H)
    _vignette(c)
    return _png(s)


if __name__ == "__main__":
    b, f, a = draw()
    print(json.dumps(a))
