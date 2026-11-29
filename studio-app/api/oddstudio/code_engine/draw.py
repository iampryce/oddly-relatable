"""Frame geometry and drawing primitives shared by the engine (from anim.py, unchanged)."""
import math

import cairo

W, H, PH = 1080, 1920, 960      # output frame, panel height (two stacked panels)
FLOOR = 800                     # floor line in scene units
FS = 840                        # floor y on screen
SC = 1.2                        # scene zoom


def rot(x, y, a):
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def quad(c, p0, q, p2):
    c1 = (p0[0] + 2 / 3 * (q[0] - p0[0]), p0[1] + 2 / 3 * (q[1] - p0[1]))
    c2 = (p2[0] + 2 / 3 * (q[0] - p2[0]), p2[1] + 2 / 3 * (q[1] - p2[1]))
    c.curve_to(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])


def rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def line(c, pts, w=7):
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(w)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(*pts[0])
    for p in pts[1:]:
        c.line_to(*p)
    c.stroke()


def blob(c, x, y, rx, ry, fill, stroke=(0, 0, 0), lw=3):
    c.save()
    c.translate(x, y)
    c.scale(rx, ry)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*fill)
    c.fill_preserve()
    c.set_source_rgb(*stroke)
    c.set_line_width(lw)
    c.stroke()


def fs(c, fill, lw=3.5):
    c.set_source_rgb(*rgb(fill))
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(lw)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()
