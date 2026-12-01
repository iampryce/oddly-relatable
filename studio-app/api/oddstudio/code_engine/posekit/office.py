"""The kit-drawn v3 office (second set of the kit's set library): cool daylight, a big window with a city view and blinds, a whiteboard, a wall
clock, a filing cabinet, plants and the same desk, chair and laptop geometry as the bedroom, so the seated poses snap to it exactly. Same
contract as every kit set (sets.REQUIRED_ANCHORS): draw() -> (back, front, anchors). Scene 1080x1280, two depth rows, camera follow."""
from __future__ import annotations

import math

import cairo

from . import bedroom as B
from .bedroom import FLOOR_BACK, FLOOR_FRONT, H, INK, SW, W

ANCHORS = {
    **{k: v for k, v in B.ANCHORS.items() if k not in ("bed_top", "door", "stand_near_chair", "obstacles")},
    "bed_top": [150.0, 790.0], "door": [980.0, 520.0],
    "stand_near_chair": [520.0, FLOOR_FRONT],
    "obstacles": {"cabinet": [196, 640, 296, 930], "chair_back": [688, 530, 714, 735], "visitor_chair_back": [388, 530, 414, 735],
                  "desk_front": [812, 676, 1080, 930], "laptop": [846, 540, 1060, 680]},
    # two chairs: the desk chair (typing) and a visitor's chair (sitting only)
    "seats": [{"id": "chair", "kind": "chair", "at": [740.0, 732.0], "poses": ["sit", "type"], "desk": True, "front": True},
              {"id": "visitor", "kind": "chair", "at": [440.0, 732.0], "poses": ["sit"], "desk": False, "front": False}],
}


def _wall(c):
    B._grad_v(c, 0, 0, SW, 860, "#6E8FB5", "#56789F")
    g = cairo.RadialGradient(270, 260, 20, 270, 300, 520)
    g.add_color_stop_rgba(0, 1.0, 0.97, 0.86, 0.40)
    g.add_color_stop_rgba(1, 1.0, 0.97, 0.86, 0.0)
    c.rectangle(0, 0, SW, 860)
    c.set_source(g)
    c.fill()
    c.rectangle(0, 842, SW, 30)
    B._shape(c, "#E6E9EE", 3)


def _floor(c):
    B._grad_v(c, 0, 872, SW, H - 872, "#9AA5B3", "#7D8896")
    c.set_source_rgba(0.2, 0.25, 0.32, 0.28)
    c.set_line_width(2.5)
    y, step = 872.0, 24.0
    while y < H:
        c.move_to(0, y)
        c.line_to(SW, y)
        y += step
        step *= 1.12
    x = 0.0
    while x <= SW:                                   # carpet tiles: vertical joins that fan out toward the camera
        c.move_to(x, 872)
        c.line_to(SW / 2 + (x - SW / 2) * 1.5, H)
        x += 120
    c.stroke()
    c.move_to(150, 880)                              # window light on the carpet
    c.line_to(430, 880)
    c.line_to(540, 1090)
    c.line_to(60, 1090)
    c.close_path()
    c.set_source_rgba(1.0, 0.96, 0.8, 0.28)
    c.fill()


def _window(c):
    x, y, w, h = 100, 110, 340, 330
    c.save()
    c.rectangle(x, y, w, h)
    c.clip()
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgb(0, 0.52, 0.76, 0.96)
    g.add_color_stop_rgb(1, 0.92, 0.93, 0.98)
    c.set_source(g)
    c.paint()
    for i, (bx, bh, bw, col) in enumerate(((10, 150, 46, (0.46, 0.52, 0.64)), (62, 210, 52, (0.38, 0.44, 0.58)), (120, 120, 40, (0.5, 0.56, 0.68)),
                                           (166, 240, 58, (0.36, 0.42, 0.56)), (230, 140, 44, (0.48, 0.54, 0.66)), (280, 190, 50, (0.4, 0.46, 0.6)))):
        c.set_source_rgb(*col)
        c.rectangle(x + bx, y + h - bh, bw, bh)
        c.fill()
        c.set_source_rgba(1, 0.95, 0.7, 0.8)
        for r in range(int(bh / 26)):
            for q in range(int(bw / 16)):
                if (r + q + i) % 3:
                    c.rectangle(x + bx + 6 + q * 15, y + h - bh + 8 + r * 24, 8, 12)
        c.fill()
    c.restore()
    c.rectangle(x, y, w, h)
    c.set_source_rgb(*INK)
    c.set_line_width(B.LW + 6)
    c.stroke_preserve()
    c.set_source_rgb(0.86, 0.88, 0.92)
    c.set_line_width(B.LW + 1)
    c.stroke()
    c.set_source_rgb(0.86, 0.88, 0.92)
    c.set_line_width(8)
    c.move_to(x + w / 3, y)
    c.line_to(x + w / 3, y + h)
    c.move_to(x + 2 * w / 3, y)
    c.line_to(x + 2 * w / 3, y + h)
    c.stroke()
    for k in range(7):                               # blinds, half drawn up
        c.rectangle(x + 6, y + 6 + k * 11, w - 12, 8)
        B._shape(c, "#F0F2F6", 2)
    c.rectangle(x - 10, y + h, w + 20, 14)
    B._shape(c, "#DDE1E8")


def _whiteboard(c):
    x, y, w, h = 500, 150, 250, 190
    c.rectangle(x, y, w, h)
    B._shape(c, "#F7F8FA", 5)
    c.set_line_width(3)
    c.set_source_rgb(0.2, 0.4, 0.8)
    c.move_to(x + 24, y + 150)
    c.line_to(x + 70, y + 110)
    c.line_to(x + 110, y + 126)
    c.line_to(x + 170, y + 60)
    c.line_to(x + 220, y + 40)
    c.stroke()
    c.set_source_rgb(0.8, 0.25, 0.2)
    for k in range(3):
        c.rectangle(x + 24 + k * 34, y + 22, 26, 18)
    c.stroke()
    c.set_source_rgb(0.15, 0.5, 0.3)
    for k in range(4):
        c.move_to(x + 130, y + 90 + k * 0)
        c.move_to(x + 24, y + 62 + k * 0)
    c.move_to(x + 24, y + 70)
    c.line_to(x + 96, y + 70)
    c.move_to(x + 24, y + 86)
    c.line_to(x + 80, y + 86)
    c.stroke()
    c.rectangle(x + 40, y + h, w - 80, 10)
    B._shape(c, "#C9CED6", 3)


def _clock(c):
    cx, cy, r = 830, 190, 42
    c.arc(cx, cy, r, 0, 2 * math.pi)
    B._shape(c, "#FFFFFF", 5)
    c.set_source_rgb(*INK)
    c.set_line_width(4)
    c.move_to(cx, cy)
    c.line_to(cx + 22 * math.cos(-1.1), cy + 22 * math.sin(-1.1))
    c.move_to(cx, cy)
    c.line_to(cx + 30 * math.cos(0.4), cy + 30 * math.sin(0.4))
    c.stroke()


def _cabinet(c):
    x, y, w = 200, 660, 92
    c.rectangle(x, y, w, FLOOR_BACK - y)
    B._shape(c, "#A9B2BE")
    for k in range(3):
        c.rectangle(x + 8, y + 12 + k * 82, w - 16, 70)
        B._shape(c, "#B9C1CC", 3)
        c.rectangle(x + w / 2 - 14, y + 36 + k * 82, 28, 6)
        B._shape(c, "#5A6472", 2)
    c.rectangle(x + 12, y - 36, 22, 36)               # a stack of binders and a plant on top
    B._shape(c, "#3D6FA8", 3)
    c.rectangle(x + 38, y - 30, 22, 30)
    B._shape(c, "#C2503A", 3)
    for a in (-2.3, -1.9, -1.4):
        B._leaf(c, x + 74, y, a, 42)


def _plants(c):
    for px, s in ((50, 1.0), (1000, 0.8)):
        c.move_to(px - 26 * s, FLOOR_BACK)
        c.line_to(px + 26 * s, FLOOR_BACK)
        c.line_to(px + 20 * s, FLOOR_BACK - 54 * s)
        c.line_to(px - 20 * s, FLOOR_BACK - 54 * s)
        c.close_path()
        B._shape(c, "#B5623A", 3)
        for a in (-2.6, -2.2, -1.9, -1.57, -1.2, -0.9, -0.5):
            B._leaf(c, px, FLOOR_BACK - 54 * s, a, 120 * s)


def _contact_shadows(c):
    for cx, w in ((246, 70), (50, 46), (400, 30), (500, 30), (698, 30), (800, 30), (946, 150), (1000, 40)):
        g = cairo.RadialGradient(cx, FLOOR_BACK + 4, 2, cx, FLOOR_BACK + 4, w)
        g.add_color_stop_rgba(0, 0.1, 0.12, 0.2, 0.42)
        g.add_color_stop_rgba(1, 0.1, 0.12, 0.2, 0.0)
        c.save()
        c.translate(0, FLOOR_BACK + 4)
        c.scale(1, 0.16)
        c.translate(0, -(FLOOR_BACK + 4))
        c.arc(cx, FLOOR_BACK + 4, w, 0, 2 * math.pi)
        c.set_source(g)
        c.fill()
        c.restore()


def _rim_light(c):
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_source_rgba(1.0, 0.97, 0.85, 0.7)
    c.set_line_width(3)
    for x0, x1, y in ((810, 1076, B.DESK_TOP_Y + 3), (204, 288, 664), (500, 744, 152)):
        c.move_to(x0, y)
        c.line_to(x1, y)
    c.stroke()


def _props(c):
    c.rectangle(340, FLOOR_BACK - 46, 40, 46)          # a waste bin
    B._shape(c, "#6B7683", 3)
    for i, col in enumerate(("#3D6FA8", "#E2B24A")):   # stacked boxes
        c.rectangle(560 + i * 8, FLOOR_BACK - 38 - i * 32, 70 - i * 10, 32)
        B._shape(c, col, 3)


def draw():
    """(back, front, anchors) of the office, same contract as bedroom.draw()."""
    s, c = B._ctx()
    _wall(c)
    _window(c)
    _whiteboard(c)
    _clock(c)
    B._corkboard(c)
    _floor(c)
    _contact_shadows(c)
    _cabinet(c)
    _plants(c)
    B._chair(c)
    B._chair(c, (440.0, 732.0))                         # the visitor's chair
    B._desk_and_laptop(c)
    _props(c)
    _rim_light(c)
    back = B._png(s)
    s2, c2 = B._ctx()
    B._desk_front(c2)
    return back, B._png(s2), ANCHORS


if __name__ == "__main__":
    print(draw()[2])
