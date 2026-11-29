"""Layout (from anim.py, unchanged drawing): one panel (set, heap, placed and held blocks, character, label) and the
two-stacked-panel frame with the divider and the end card."""
import math

import cairo

from .draw import H, PH, W, rgb
from .props import draw_block
from .rig import draw_char, pose
from .sets import set_view
from .timeline import ss


def draw_label(c, text):
    c.select_font_face('Poppins', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(46)
    ext = c.text_extents(text)
    pw, ph_ = ext.width + 60, 74
    x0, y0 = (W - pw) / 2, 36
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
    c.move_to((W - ext.width) / 2 - ext.x_bearing, y0 + ph_ / 2 - ext.height / 2 - ext.y_bearing)
    c.show_text(text)


def panel(c, t, p, heap, set_name, oy=0):
    """One panel at time t. p: {"rig", "blocks", "kind", "blinks", "label"}; heap: the untouched blocks."""
    rig, blocks, kind, blinks, label = p["rig"], p["blocks"], p["kind"], p["blinks"], p["label"]
    set_view(c, set_name)
    held = None
    lifted = []
    for B, ts, te in blocks:
        v = B(t)
        if ts <= t <= te:
            held = (v['bx'], v['by'], v['br'], v['bf'])
        lifted.append((B, ts, te, v))
    # heap blocks not yet touched, bottom first
    for i in range(len(heap) - 1, -1, -1):
        owner = next((b for b in lifted if b[0].T['bx'].k[0][1] == heap[i][0]
                      and b[0].T['by'].k[0][1] == heap[i][1]), None)
        if owner is None or t < owner[1]:
            draw_block(c, *heap[i])
    held_now = {id(B) for B, ts, te, v in lifted if ts <= t <= te}
    done = set()
    for B, ts, te, v in lifted:
        if t > te and id(B) not in held_now and id(B) not in done:
            done.add(id(B))
            draw_block(c, v['bx'], v['by'], v['br'], v['bf'])
    draw_char(c, pose(rig, t, blinks), kind, t, held)
    c.identity_matrix()
    c.translate(0, oy)
    draw_label(c, label)


def frame(story: dict, t: float, set_name: str):
    """The full 1080x1920 frame at time t: two stacked panels, divider, and the end card after story['end']."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(s)
    c.set_antialias(cairo.ANTIALIAS_BEST)
    end = story["end"]
    te = min(t, end)
    top, bottom = story["panels"]
    c.save()
    c.rectangle(0, 0, W, PH)
    c.clip()
    panel(c, te, top, story["heap"], set_name)
    c.restore()
    c.save()
    c.translate(0, PH)
    c.rectangle(0, 0, W, PH)
    c.clip()
    panel(c, te, bottom, story["heap"], set_name, PH)
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.rectangle(0, PH - 5, W, 10)
    c.fill()
    if t > end:
        a = ss((t - end) / 0.4)
        c.set_source_rgba(0, 0, 0, 0.62 * a)
        c.rectangle(0, 0, W, H)
        c.fill()
        c.select_font_face('Poppins', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        y = H / 2 - 130
        for txt, sz, col in story["end_card"]:
            c.set_font_size(sz)
            e = c.text_extents(txt)
            c.move_to((W - e.width) / 2 - e.x_bearing, y)
            c.set_source_rgba(*rgb(col), a)
            c.show_text(txt)
            y += sz + 34
    return s
