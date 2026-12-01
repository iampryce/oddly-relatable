"""The prop registry (M1). A prop is data (id, size, kind) plus draw functions; new props are added here as one
register(...) call, never as story code.

kind "object": a thing in the scene that can rest in a pile or a slot and be carried. draw(c, x, y, r, f) draws it
  centred at (x, y), rotated r, with f = horizontal flip (1 front, -1 turned over; |f| squashes while turning).
  grips(x, y, r, f) gives the two hand points (left first).
kind "hand_tool": held between the hands (e.g. a tape measure); a character's `tool` channel holds its code.
  draw_held(c, P, lh, rh) draws it from the two hand points and the pose (e.g. the spirit level's bubble P['bub']).

kind "furniture": fixed in the scene (never carried): a chair, desk or bed. draw_back(c, x) is drawn before the actors
  and draw_front(c, x) after them (a desk's front hides a seated actor's legs; a bed's blanket covers a sleeper).
  `anchors` say where things go: "seat" (dx, y of the seat top), "surface" (y of the top, slot dx per left/center/right,
  half width), "lie" (dx, y of the mattress top), "chair_dx" (where a chair stands beside a desk).

An object's drawing also takes `s`, a 0..1 state the actions animate (a phone's screen on, a mug's fill, a book open, an
alarm ringing, a sandwich's bites); `s0` is its start value.

Capability tags in `tags` say what an object can be used for, so actions never name a prop: "phone" (use_phone),
"typeable" (type_laptop), "readable" (read), "edible" (eat; s = how much is eaten), "drinkable" (drink; s = how full).
Any new prop with the tag works with the action, in any story, with no other change.

The block, tape measure and spirit level drawings are anim.py v6's, unchanged."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import cairo

from .draw import FLOOR, fs, rgb, rot

BW, BH = 80, 46


@dataclass
class Prop:
    id: str
    label: str
    kind: str                       # "object" | "hand_tool" | "furniture"
    w: float = 0.0
    h: float = 0.0
    draw: Callable | None = None    # objects
    grips: Callable | None = None   # objects
    draw_held: Callable | None = None  # hand tools
    code: int = 0                   # hand tools: the value of the `tool` channel
    tags: list = field(default_factory=list)
    s0: float = 0.0                 # objects: the start value of the state channel `bs`
    draw_back: Callable | None = None    # furniture
    draw_front: Callable | None = None   # furniture
    anchors: dict = field(default_factory=dict)  # furniture

    @property
    def rest_y(self) -> float:
        """Centre y of the object resting on the floor."""
        return FLOOR - self.h / 2

    def as_json(self) -> dict:
        return {"id": self.id, "label": self.label, "kind": self.kind, "w": self.w, "h": self.h,
                "tags": self.tags, **({"code": self.code} if self.kind == "hand_tool" else {})}

    def surface_x(self, where: str, cx: float) -> float:
        """Furniture with a surface: the x of "left" | "center" | "right" on it, for a piece centred at cx."""
        slots = self.anchors["surface"]["slots"]
        return cx + slots.get(where, slots["center"])


PROPS: dict[str, Prop] = {}


def register(p: Prop) -> Prop:
    if p.id in PROPS:
        raise ValueError(f"prop {p.id!r} already registered")
    if p.kind == "hand_tool" and any(q.code == p.code for q in PROPS.values() if q.kind == "hand_tool"):
        raise ValueError(f"hand tool code {p.code} already used")
    PROPS[p.id] = p
    return p


def get_prop(pid: str) -> Prop:
    if pid not in PROPS:
        raise KeyError(f"unknown prop {pid!r}; known: {', '.join(PROPS)}")
    return PROPS[pid]


def hand_tool_by_code(code: int) -> Prop:
    for p in PROPS.values():
        if p.kind == "hand_tool" and p.code == code:
            return p
    raise KeyError(f"no hand tool with code {code}")


def side_grips(w: float):
    """Grips on both ends of a w-wide object, slightly below the centre (the block's hold)."""
    def g(bx, by, br, bf=1.0, bs=0.0):
        hw = w / 2 * abs(bf) + 7
        a = rot(-hw, 6, br)
        b = rot(hw, 6, br)
        p1, p2 = (bx + a[0], by + a[1]), (bx + b[0], by + b[1])
        return (p1, p2) if p1[0] <= p2[0] else (p2, p1)
    return g


grips = side_grips(BW)   # the block's grips (kept under the old name)


def draw_block(c, x, y, r, f=1.0, s=0.0):
    c.save()
    c.translate(x, y)
    c.rotate(r)
    c.scale(max(abs(f), 0.06), 1)
    w, h, rr = BW, BH, 5
    c.new_sub_path()
    c.arc(-w / 2 + rr, -h / 2 + rr, rr, math.pi, 1.5 * math.pi)
    c.arc(w / 2 - rr, -h / 2 + rr, rr, 1.5 * math.pi, 2 * math.pi)
    c.arc(w / 2 - rr, h / 2 - rr, rr, 0, 0.5 * math.pi)
    c.arc(-w / 2 + rr, h / 2 - rr, rr, 0.5 * math.pi, math.pi)
    c.close_path()
    c.set_source_rgb(*rgb('#a2a6ab') if f >= 0 else rgb('#8f9398'))
    c.fill_preserve()
    c.restore()
    c.save()
    c.set_source_rgb(*rgb('#3c3f43'))
    c.set_line_width(3.5)
    c.stroke()
    c.restore()
    c.save()
    c.translate(x, y)
    c.rotate(r)
    c.scale(max(abs(f), 0.06), 1)
    for hx in (-18, 18):
        c.rectangle(hx - 11, -7, 22, 14)
    c.set_source_rgb(*rgb('#7b7f84'))
    c.fill_preserve()
    c.restore()
    c.set_source_rgb(*rgb('#3c3f43'))
    c.set_line_width(2.5)
    c.stroke()


BOX_W, BOX_H = 72, 58


def draw_box(c, x, y, r, f=1.0, s=0.0):
    """A cardboard box with a tape strip (front) or flaps (turned over)."""
    c.save()
    c.translate(x, y)
    c.rotate(r)
    c.scale(max(abs(f), 0.06), 1)
    c.rectangle(-BOX_W / 2, -BOX_H / 2, BOX_W, BOX_H)
    fs(c, '#C8955B' if f >= 0 else '#B5844D', 3.5)
    if f >= 0:
        c.rectangle(-7, -BOX_H / 2, 14, BOX_H)
        c.set_source_rgba(*rgb('#E9D3A6'), 0.95)
        c.fill()
        c.rectangle(-BOX_W / 2 + 8, -BOX_H / 2 + 10, 18, 8)
        c.set_source_rgba(0, 0, 0, 0.35)
        c.fill()
    else:
        c.move_to(-BOX_W / 2, -BOX_H / 2 + 14)
        c.line_to(BOX_W / 2, -BOX_H / 2 + 14)
        c.move_to(0, -BOX_H / 2)
        c.line_to(0, -BOX_H / 2 + 14)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(2.5)
        c.stroke()
    c.restore()


def draw_tape_measure(c, P, lh, rh):
    """Tape measure stretched between the hands (anim.py v6)."""
    c.set_line_cap(cairo.LINE_CAP_BUTT)
    c.move_to(*lh)
    c.line_to(*rh)
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(11)
    c.stroke()
    c.move_to(*lh)
    c.line_to(*rh)
    c.set_source_rgb(*rgb('#F6D33C'))
    c.set_line_width(7)
    c.stroke()
    dx, dy = rh[0] - lh[0], rh[1] - lh[1]
    n = max(1, int(math.hypot(dx, dy) / 9))
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(1.6)
    for k in range(1, n):
        px_, py_ = lh[0] + dx * k / n, lh[1] + dy * k / n
        c.move_to(px_, py_ - 3.5)
        c.line_to(px_, py_ + (1 if k % 5 else 3.5))
        c.stroke()
    c.new_sub_path()
    c.arc(rh[0] + 14, rh[1] - 2, 17, 0, 2 * math.pi)
    fs(c, '#F2B705', 3.5)
    c.arc(rh[0] + 14, rh[1] - 2, 6, 0, 2 * math.pi)
    fs(c, '#555555', 2)


def draw_spirit_level(c, P, lh, rh):
    """Spirit level resting across the hands, bubble at P['bub'] (-1..1) (anim.py v6)."""
    mx, my = (lh[0] + rh[0]) / 2, (lh[1] + rh[1]) / 2
    ang = math.atan2(rh[1] - lh[1], rh[0] - lh[0])
    L = math.hypot(rh[0] - lh[0], rh[1] - lh[1]) + 34
    c.save()
    c.translate(mx, my + 6)
    c.rotate(ang)
    c.rectangle(-L / 2, -9, L, 18)
    fs(c, '#3FA34D', 3.5)
    c.rectangle(-17, -6, 34, 12)
    fs(c, '#E8F7C8', 2.5)
    c.arc(P.get('bub', 0) * 10, 0, 4.5, 0, 2 * math.pi)
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(1.5)
    c.stroke()
    c.move_to(-5, -6); c.line_to(-5, 6); c.move_to(5, -6); c.line_to(5, 6)
    c.stroke()
    c.restore()


# ---------- everyday props (objects) ----------
def _xf(c, x, y, r, f):
    c.save()
    c.translate(x, y)
    c.rotate(r)
    c.scale(max(abs(f), 0.06), 1)


def _rr(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def _mix(a: str, b: str, t: float):
    ca, cb = rgb(a), rgb(b)
    t = max(0.0, min(1.0, t))
    return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3))


def _fillrgb(c, col, lw=3.0):
    c.set_source_rgb(*col)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(lw)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()


PHONE_W, PHONE_H = 28, 48


def draw_phone(c, x, y, r, f=1.0, s=0.0):
    """A phone; s = screen on (0 dark .. 1 lit, with app tiles). Turned over (f < 0): the back with a camera."""
    _xf(c, x, y, r, f)
    _rr(c, -PHONE_W / 2, -PHONE_H / 2, PHONE_W, PHONE_H, 6)
    fs(c, '#2B2F36', 3)
    if f >= 0:
        _rr(c, -11, -19, 22, 36, 3)
        _fillrgb(c, _mix('#15181D', '#9AD0FF', s), 1.5)
        if s > 0.5:
            for i in range(2):
                for j in range(3):
                    _rr(c, -8 + i * 9.5, -15 + j * 11, 7, 7, 2)
                    c.set_source_rgba(1, 1, 1, 0.85)
                    c.fill()
    else:
        c.arc(6, -15, 4, 0, 2 * math.pi)
        fs(c, '#555B66', 2)
    c.restore()


LAP_W, LAP_H = 100, 68


def draw_laptop(c, x, y, r, f=1.0, s=0.0):
    """An open laptop facing the viewer; s = screen on (lit, with lines of text)."""
    _xf(c, x, y, r, f)
    if f >= 0:
        _rr(c, -LAP_W / 2 + 4, -LAP_H / 2, LAP_W - 8, LAP_H - 12, 5)
        fs(c, '#2E3138', 3.5)
        _rr(c, -LAP_W / 2 + 10, -LAP_H / 2 + 5, LAP_W - 20, LAP_H - 24, 2)
        _fillrgb(c, _mix('#1E232A', '#D5EBFF', s), 1.5)
        if s > 0.5:
            for k, ww in enumerate((46, 60, 38, 52)):
                c.rectangle(-LAP_W / 2 + 16, -LAP_H / 2 + 11 + k * 8, ww, 4)
                c.set_source_rgba(0.25, 0.4, 0.6, 0.8)
                c.fill()
    else:
        _rr(c, -LAP_W / 2 + 4, -LAP_H / 2, LAP_W - 8, LAP_H - 12, 5)
        fs(c, '#B9BEC6', 3.5)
        c.arc(0, -LAP_H / 2 + 28, 6, 0, 2 * math.pi)
        fs(c, '#E9ECEF', 2)
    _rr(c, -LAP_W / 2, LAP_H / 2 - 12, LAP_W, 12, 4)
    fs(c, '#A3A9B1', 3.5)
    c.restore()


BOOK_W, BOOK_H = 46, 60


def draw_book(c, x, y, r, f=1.0, s=0.0):
    """A book; s = open (0 closed cover .. 1 open pages with lines of text). Turned over: the plain back cover."""
    _xf(c, x, y, r, f)
    W = BOOK_W * (1 + 0.9 * s)
    if s < 0.3:
        c.rectangle(-BOOK_W / 2, -BOOK_H / 2, BOOK_W, BOOK_H)
        fs(c, '#C0392B' if f >= 0 else '#962D22', 3.5)
        if f >= 0:
            c.rectangle(-BOOK_W / 2, -BOOK_H / 2, 8, BOOK_H)
            c.set_source_rgba(0, 0, 0, 0.22)
            c.fill()
            for k in range(2):
                c.rectangle(-8, -14 + k * 11, 24 - k * 8, 5)
                c.set_source_rgba(1, 1, 1, 0.85)
                c.fill()
    else:
        c.rectangle(-W / 2 - 3, -BOOK_H / 2 - 3, W + 6, BOOK_H + 6)
        fs(c, '#962D22', 3.5)
        for sx in (-1, 1):
            c.rectangle(0 if sx > 0 else -W / 2, -BOOK_H / 2, W / 2, BOOK_H)
            fs(c, '#FFFDF5', 2.5)
            for k in range(6):
                c.rectangle((3 if sx > 0 else -W / 2 + 5), -BOOK_H / 2 + 8 + k * 8.5, W / 2 - 9 - (k % 3) * 5, 3)
                c.set_source_rgba(0.3, 0.3, 0.35, 0.7)
                c.fill()
        c.move_to(0, -BOOK_H / 2)
        c.line_to(0, BOOK_H / 2)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(2.5)
        c.stroke()
    c.restore()


def _book_grips(bx, by, br, bf=1.0, bs=0.0):
    hw = BOOK_W * (1 + 0.9 * bs) / 2 * abs(bf) + 7
    a, b = rot(-hw, 6, br), rot(hw, 6, br)
    p1, p2 = (bx + a[0], by + a[1]), (bx + b[0], by + b[1])
    return (p1, p2) if p1[0] <= p2[0] else (p2, p1)


MUG_W, MUG_H = 36, 40


def draw_mug(c, x, y, r, f=1.0, s=1.0):
    """A mug; s = how full (steam while it is more than half full)."""
    _xf(c, x, y, r, f)
    c.new_sub_path()
    c.arc(MUG_W / 2 - 6, 2, 11, -math.pi / 2, math.pi / 2)     # handle
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(8)
    c.stroke()
    c.new_sub_path()
    c.arc(MUG_W / 2 - 6, 2, 11, -math.pi / 2, math.pi / 2)
    c.set_source_rgb(*rgb('#F4F1EA'))
    c.set_line_width(3)
    c.stroke()
    _rr(c, -MUG_W / 2 + 3, -MUG_H / 2, MUG_W - 6 - 3, MUG_H, 6)
    fs(c, '#F4F1EA', 3.5)
    c.rectangle(-MUG_W / 2 + 5, -4, MUG_W - 14, 9)
    c.set_source_rgb(*rgb('#3FA7A0'))
    c.fill()
    c.save()
    c.translate(-3, -MUG_H / 2)
    c.scale(MUG_W / 2 - 6, 5.5)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    fs(c, '#5B3A29' if s > 0.1 else '#D9D4C8', 2.5)
    if s > 0.55:
        c.set_source_rgba(1, 1, 1, 0.85)
        c.set_line_width(3)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for k, sx in enumerate((-9, 3)):
            c.move_to(sx, -MUG_H / 2 - 6)
            c.curve_to(sx - 6, -MUG_H / 2 - 14, sx + 6, -MUG_H / 2 - 20, sx, -MUG_H / 2 - 28)
            c.stroke()
    c.restore()


COIN_W, COIN_H = 44, 44


def draw_coin_stack(c, x, y, r, f=1.0, s=0.0):
    """A stack of five gold coins."""
    _xf(c, x, y, r, f)
    cy0 = COIN_H / 2 - 13
    for i in range(5):
        cy = cy0 - i * 6
        c.rectangle(-20, cy, 40, 6)
        c.set_source_rgb(*rgb('#D99A04'))
        c.fill()
        c.save()
        c.translate(0, cy + 6)
        c.scale(20, 7)
        c.arc(0, 0, 1, 0, math.pi)
        c.restore()
        fs(c, '#D99A04', 2.5)
        c.save()
        c.translate(0, cy)
        c.scale(20, 7)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        fs(c, '#F6C32A', 2.5)
    c.save()
    c.translate(0, cy0 - 24)
    c.scale(10, 3.5)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgba(0.85, 0.6, 0.02, 0.7)
    c.set_line_width(1.5)
    c.stroke()
    c.restore()


CLOCK_W, CLOCK_H = 54, 58


def draw_alarm_clock(c, x, y, r, f=1.0, s=0.0):
    """An alarm clock; s > 0.5 = ringing (bells up, ring marks either side)."""
    _xf(c, x, y, r, f)
    up = 3 * max(0.0, min(1.0, s))
    for sx in (-1, 1):                                           # legs
        c.move_to(sx * 12, 22)
        c.line_to(sx * 18, 29)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(5)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.stroke()
    for sx in (-1, 1):                                           # bells
        c.save()
        c.translate(sx * 15, -21 - up)
        c.rotate(sx * 0.5)
        c.arc(0, 0, 9, math.pi, 2 * math.pi)
        c.close_path()
        c.restore()
        fs(c, '#E3B341', 3)
    c.move_to(0, -26 - up)
    c.line_to(0, -31 - up)
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
    c.arc(0, 4, 22, 0, 2 * math.pi)
    fs(c, '#D9534F', 3.5)
    c.arc(0, 4, 16.5, 0, 2 * math.pi)
    fs(c, '#FFFDF5', 2.5)
    for k in range(12):
        a = k * math.pi / 6
        c.move_to(math.sin(a) * 13, 4 - math.cos(a) * 13)
        c.line_to(math.sin(a) * 15, 4 - math.cos(a) * 15)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(1.5)
        c.stroke()
    for ang, ln, wd in ((-0.9, 8, 3), (0.5, 12, 2.2)):             # hands
        c.move_to(0, 4)
        c.line_to(math.sin(ang) * ln, 4 - math.cos(ang) * ln)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(wd)
        c.stroke()
    if s > 0.5:
        c.set_line_width(3)
        for sx in (-1, 1):
            for k, rad in enumerate((30, 38)):
                c.new_sub_path()
                c.arc(0, 4, rad, (-0.55 if sx > 0 else math.pi - 0.55), (0.55 if sx > 0 else math.pi + 0.55))
                c.set_source_rgba(0, 0, 0, 0.8 - 0.3 * k)
                c.stroke()
    c.restore()


SAND_W, SAND_H = 60, 44


def _bites(s):
    """The bite scoops (x, y, radius) taken so far at eaten-state s: three round bites from the right end, each a little
    further in and a little higher or lower than the last (so the front is scalloped), each growing as s passes its third."""
    hw = SAND_W / 2
    out = []
    for k, dy in enumerate((-9.0, 9.0, -3.0)):
        u = min(1.0, max(0.0, (s - k * 0.34) / 0.3))
        if u > 0:
            out.append((hw + 10 - 19 * k, dy, 22 * (0.4 + 0.6 * u)))
    return out


def draw_sandwich(c, x, y, r, f=1.0, s=0.0):
    """A sandwich (bread, lettuce, cheese, tomato); s = how much is eaten (0 whole .. 1 gone). The bites are round scoops out of
    the right end (the first at the top corner, the second below it, the third most of the rest), each with a dark edge."""
    _xf(c, x, y, r, f)
    if s >= 0.995:
        c.restore()
        return
    bites = _bites(s) if s > 0.01 else []
    if bites:                                                   # everything below is clipped to "not inside a bite"
        c.save()
        for bx, by, br in bites:                                # one clip per bite: clips intersect, so overlaps stay cut out
            c.new_path()
            c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            c.rectangle(-200, -200, 400, 400)
            c.new_sub_path()
            c.arc(bx, by, br, 0, 2 * math.pi)
            c.clip()
        c.set_fill_rule(cairo.FILL_RULE_WINDING)
    _rr(c, -30, 6, 60, 14, 6)                                   # bottom slice
    fs(c, '#E3B76A', 3.5)
    c.move_to(-31, 2)                                           # wavy lettuce
    seg = 62 / 6
    for k in range(6):
        c.curve_to(-31 + k * seg + seg * 0.25, -4, -31 + k * seg + seg * 0.75, 8, -31 + (k + 1) * seg, 2)
    c.line_to(31, 9)
    c.line_to(-31, 9)
    c.close_path()
    fs(c, '#6BBF59', 3)
    c.rectangle(-27, -7, 54, 9)                                 # cheese
    fs(c, '#F4C542', 3)
    for sx in (-15, 2, 19):                                     # tomato
        c.arc(sx, -7, 5.5, 0, 2 * math.pi)
        fs(c, '#D9453A', 2.5)
    _rr(c, -30, -22, 60, 17, 8)                                 # top slice
    fs(c, '#E8BF72', 3.5)
    for sx, sy in ((-14, -15), (-2, -17), (12, -14), (21, -17)):
        c.arc(sx, sy, 1.8, 0, 2 * math.pi)
        c.set_source_rgba(0.55, 0.38, 0.15, 0.9)
        c.fill()
    if bites:                                                   # the dark edge of each bite
        c.restore()                                             # (ends the "not inside a bite" clip)
        for k, (bx, by, br) in enumerate(bites):
            c.save()                                            # only on the sandwich, and not inside the other bites
            c.new_path()
            c.rectangle(-30.5, -23, 61, 43)
            c.clip()
            for j, (ox, oy, orad) in enumerate(bites):
                if j != k:
                    c.new_path()
                    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
                    c.rectangle(-200, -200, 400, 400)
                    c.new_sub_path()
                    c.arc(ox, oy, orad, 0, 2 * math.pi)
                    c.clip()
            c.new_path()
            c.arc(bx, by, br, 0, 2 * math.pi)
            c.set_source_rgb(0, 0, 0)
            c.set_line_width(3.2)
            c.stroke()
            c.restore()
    c.restore()


# ---------- furniture (fixed in the scene) ----------
WOOD, WOOD_D = '#C99A68', '#A67C52'


def draw_chair(c, x):
    """A wooden chair seen from the front; the seat top is 72 units above the floor (a seated actor rests on it)."""
    top = FLOOR - 72
    for sx in (-48, 41):                                       # backrest posts
        c.rectangle(x + sx, top - 130, 9, 130)
        fs(c, WOOD_D, 3.5)
    _rr(c, x - 52, top - 138, 104, 24, 7)
    fs(c, WOOD, 3.5)
    _rr(c, x - 44, top - 84, 88, 12, 4)
    fs(c, WOOD, 3)
    for sx in (-44, 34):                                       # legs
        c.rectangle(x + sx, top, 10, 72)
        fs(c, WOOD_D, 3.5)
    _rr(c, x - 54, top - 2, 108, 18, 6)
    fs(c, '#D9AE7D', 3.5)


DESK_W, DESK_TOP = 330, 112


def draw_desk_front(c, x):
    """A desk seen from the front, drawn AFTER the actors: it hides a seated actor's lower body (they sit behind it)."""
    top = FLOOR - DESK_TOP
    c.rectangle(x - 139, top + 16, 194, 78)                    # back panel (the legs vanish behind it)
    fs(c, '#8F6A47', 3)
    c.rectangle(x - 155, top + 14, 16, DESK_TOP - 14)           # left panel
    fs(c, WOOD_D, 3.5)
    _rr(c, x + 55, top + 14, 100, DESK_TOP - 14, 3)             # drawers
    fs(c, WOOD_D, 3.5)
    for k in range(2):
        _rr(c, x + 63, top + 22 + k * 40, 84, 34, 3)
        fs(c, '#B98B5C', 2.5)
        c.rectangle(x + 97, top + 35 + k * 40, 16, 6)
        fs(c, '#6E6E6E', 2)
    _rr(c, x - DESK_W / 2, top, DESK_W, 18, 5)                  # top
    fs(c, WOOD, 4)


COUNTER_W, COUNTER_TOP = 300, 168


def draw_counter_front(c, x):
    """A standing-height counter (a kitchen counter or workbench) drawn AFTER the actors: its front hides the legs of
    whoever stands behind it, and its top is a surface things can sit on."""
    top = FLOOR - COUNTER_TOP
    _rr(c, x - COUNTER_W / 2 + 6, top + 14, COUNTER_W - 12, COUNTER_TOP - 14, 3)           # cabinet front
    fs(c, '#B98B5C', 3.5)
    for k in range(2):
        _rr(c, x - COUNTER_W / 2 + 18 + k * 138, top + 28, 126, COUNTER_TOP - 52, 3)       # two doors
        fs(c, '#C99A69', 2.5)
        c.rectangle(x - COUNTER_W / 2 + 18 + k * 138 + (104 if k == 0 else 12), top + 44, 10, 28)
        fs(c, '#6E6E6E', 2)
    _rr(c, x - COUNTER_W / 2, top, COUNTER_W, 16, 5)                                        # top
    fs(c, '#F1E7D6', 4)


BED_HALF = 240


def draw_bed_back(c, x):
    """A bed seen from the side: headboard on the left, mattress top 72 units above the floor, pillow."""
    top = FLOOR - 72
    _rr(c, x - BED_HALF - 12, FLOOR - 160, 18, 160, 6)          # headboard
    fs(c, '#8C5A36', 3.5)
    _rr(c, x + BED_HALF - 6, FLOOR - 104, 18, 104, 6)           # footboard
    fs(c, '#8C5A36', 3.5)
    c.rectangle(x - BED_HALF, FLOOR - 44, 2 * BED_HALF, 26)      # frame
    fs(c, '#A06B42', 3.5)
    _rr(c, x - BED_HALF + 4, top, 2 * BED_HALF - 8, 30, 10)      # mattress
    fs(c, '#F2F4F7', 3.5)
    c.save()
    c.translate(x - BED_HALF + 78, top - 12)
    c.scale(54, 17)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    fs(c, '#DCE8F6', 3.5)


def draw_bed_front(c, x):
    """The blanket, drawn after the actors: it covers a sleeper from the chest down."""
    top = FLOOR - 72
    _rr(c, x - 30, top - 32, BED_HALF + 18 + 30, 62, 14)
    fs(c, '#6C8EBF', 4)
    for k in range(3):
        c.move_to(x - 10 + k * 70, top - 28)
        c.line_to(x - 4 + k * 70, top + 22)
    c.set_source_rgba(0, 0, 0, 0.18)
    c.set_line_width(3)
    c.stroke()
    c.move_to(x - 26, top - 14)
    c.line_to(x + BED_HALF + 14, top - 14)
    c.set_source_rgba(1, 1, 1, 0.5)
    c.set_line_width(5)
    c.stroke()


BOTTLE_W, BOTTLE_H = 26, 70


def draw_water_bottle(c, x, y, r, f=1.0, s=1.0):
    """A water bottle; s = how full (the water level)."""
    _xf(c, x, y, r, f)
    _rr(c, -13, -17, 26, 52, 8)                                 # body
    fs(c, '#DDF1FB', 3.5)
    if s > 0.03:
        lvl = 46 * min(1.0, s)
        _rr(c, -11, 31 - lvl, 22, lvl, 5)
        c.set_source_rgb(*rgb('#6EC1F0'))
        c.fill()
    c.move_to(-9, -17)                                          # shoulder and neck
    c.line_to(-5, -26)
    c.line_to(5, -26)
    c.line_to(9, -17)
    c.close_path()
    fs(c, '#DDF1FB', 3)
    _rr(c, -6, -35, 12, 9, 3)                                   # cap
    fs(c, '#2D7DD2', 3)
    c.rectangle(-13, 2, 26, 14)                                 # label
    c.set_source_rgba(1, 1, 1, 0.85)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(2)
    c.stroke()
    c.restore()


register(Prop("block", "Concrete block", "object", BW, BH, draw=draw_block, grips=grips, tags=["building"]))
register(Prop("box", "Cardboard box", "object", BOX_W, BOX_H, draw=draw_box, grips=side_grips(BOX_W),
              tags=["moving", "office"]))
register(Prop("tape_measure", "Tape measure", "hand_tool", draw_held=draw_tape_measure, code=1, tags=["measure"]))
register(Prop("spirit_level", "Spirit level", "hand_tool", draw_held=draw_spirit_level, code=2, tags=["measure"]))
register(Prop("phone", "Phone", "object", PHONE_W, PHONE_H, draw=draw_phone, grips=side_grips(PHONE_W),
              tags=["everyday", "screen", "phone"]))
register(Prop("laptop", "Laptop", "object", LAP_W, LAP_H, draw=draw_laptop, grips=side_grips(LAP_W),
              tags=["everyday", "screen", "office", "typeable"]))
register(Prop("book", "Book", "object", BOOK_W, BOOK_H, draw=draw_book, grips=_book_grips,
              tags=["everyday", "study", "readable"]))
register(Prop("mug", "Mug", "object", MUG_W, MUG_H, draw=draw_mug, grips=side_grips(MUG_W), s0=1.0,
              tags=["everyday", "kitchen", "drinkable"]))
register(Prop("coin_stack", "Stack of coins", "object", COIN_W, COIN_H, draw=draw_coin_stack, grips=side_grips(COIN_W),
              tags=["money"]))
register(Prop("alarm_clock", "Alarm clock", "object", CLOCK_W, CLOCK_H, draw=draw_alarm_clock,
              grips=side_grips(CLOCK_W), tags=["everyday", "bedroom"]))
register(Prop("sandwich", "Sandwich", "object", SAND_W, SAND_H, draw=draw_sandwich, grips=side_grips(SAND_W),
              tags=["everyday", "kitchen", "food", "edible"]))
register(Prop("chair", "Chair", "furniture", 108, 210, draw_back=draw_chair,
              anchors={"seat": {"dx": 0.0, "y": FLOOR - 72}}, tags=["furniture"]))
register(Prop("desk", "Desk", "furniture", DESK_W, DESK_TOP, draw_front=draw_desk_front,
              anchors={"surface": {"y": FLOOR - DESK_TOP, "half": DESK_W / 2,
                                   "slots": {"left": -125.0, "center": 10.0, "right": 100.0}}, "chair_dx": -70.0},
              tags=["furniture", "office"]))
register(Prop("bed", "Bed", "furniture", 2 * BED_HALF, 160, draw_back=draw_bed_back, draw_front=draw_bed_front,
              anchors={"seat": {"dx": -90.0, "y": FLOOR - 72}, "lie": {"dx": 45.0, "y": FLOOR - 72}},
              tags=["furniture", "bedroom"]))
register(Prop("water_bottle", "Water bottle", "object", BOTTLE_W, BOTTLE_H, draw=draw_water_bottle,
              grips=side_grips(BOTTLE_W), s0=1.0, tags=["everyday", "kitchen", "drinkable"]))
register(Prop("counter", "Counter or workbench", "furniture", COUNTER_W, COUNTER_TOP, draw_front=draw_counter_front,
              anchors={"surface": {"y": FLOOR - COUNTER_TOP, "half": COUNTER_W / 2,
                                   "slots": {"left": -95.0, "center": 0.0, "right": 95.0}}, "standing": True},
              tags=["furniture", "kitchen", "workshop"]))
