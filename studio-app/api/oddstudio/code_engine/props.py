"""Props: concrete blocks (from anim.py, unchanged)."""
import math

from .draw import rgb, rot

BW, BH = 80, 46


def grips(bx, by, br, bf=1.0):
    """The two hand points on a block (left first)."""
    hw = BW / 2 * abs(bf) + 7
    a = rot(-hw, 6, br)
    b = rot(hw, 6, br)
    p1, p2 = (bx + a[0], by + a[1]), (bx + b[0], by + b[1])
    return (p1, p2) if p1[0] <= p2[0] else (p2, p1)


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
