"""The prop registry (M1). A prop is data (id, size, kind) plus draw functions; new props are added here as one
register(...) call, never as story code.

kind "object": a thing in the scene that can rest in a pile or a slot and be carried. draw(c, x, y, r, f) draws it
  centred at (x, y), rotated r, with f = horizontal flip (1 front, -1 turned over; |f| squashes while turning).
  grips(x, y, r, f) gives the two hand points (left first).
kind "hand_tool": held between the hands (e.g. a tape measure); a character's `tool` channel holds its code.
  draw_held(c, P, lh, rh) draws it from the two hand points and the pose (e.g. the spirit level's bubble P['bub']).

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
    kind: str                       # "object" | "hand_tool"
    w: float = 0.0
    h: float = 0.0
    draw: Callable | None = None    # objects
    grips: Callable | None = None   # objects
    draw_held: Callable | None = None  # hand tools
    code: int = 0                   # hand tools: the value of the `tool` channel
    tags: list = field(default_factory=list)

    @property
    def rest_y(self) -> float:
        """Centre y of the object resting on the floor."""
        return FLOOR - self.h / 2

    def as_json(self) -> dict:
        return {"id": self.id, "label": self.label, "kind": self.kind, "w": self.w, "h": self.h,
                "tags": self.tags, **({"code": self.code} if self.kind == "hand_tool" else {})}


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
    def g(bx, by, br, bf=1.0):
        hw = w / 2 * abs(bf) + 7
        a = rot(-hw, 6, br)
        b = rot(hw, 6, br)
        p1, p2 = (bx + a[0], by + a[1]), (bx + b[0], by + b[1])
        return (p1, p2) if p1[0] <= p2[0] else (p2, p1)
    return g


grips = side_grips(BW)   # the block's grips (kept under the old name)


def draw_block(c, x, y, r, f=1.0):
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


def draw_box(c, x, y, r, f=1.0):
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


register(Prop("block", "Concrete block", "object", BW, BH, draw=draw_block, grips=grips, tags=["building"]))
register(Prop("box", "Cardboard box", "object", BOX_W, BOX_H, draw=draw_box, grips=side_grips(BOX_W),
              tags=["moving", "office"]))
register(Prop("tape_measure", "Tape measure", "hand_tool", draw_held=draw_tape_measure, code=1, tags=["measure"]))
register(Prop("spirit_level", "Spirit level", "hand_tool", draw_held=draw_spirit_level, code=2, tags=["measure"]))
