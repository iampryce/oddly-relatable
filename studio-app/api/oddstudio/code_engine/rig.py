"""Characters (from anim.py v6, unchanged): IK limbs, faces, glasses, hard hats, clothing styles (STYLE), hand tools
(P['tool']: 1 tape measure between the hands, 2 spirit level with its bubble at P['bub']), blinks and the walk pose.
kind: 'perf' (glasses, white hard hat, blue shirt) or 'cons' (yellow hard hat, orange shirt, tool belt, tan gloves).
Phase 2 (M1) turns these into a character spec with presets."""
import math

import cairo

from .draw import FLOOR, blob, fs, line, quad, rgb  # noqa: F401  (blob kept for character extensions)
from .props import draw_block, grips
from .timeline import clamp

R = 74  # head radius
ARM = 86
LEG = 64


def ik(s, tgt, l1, l2, side, down=0.3):
    sx, sy = s
    tx, ty = tgt
    dx, dy = tx - sx, ty - sy
    d = math.hypot(dx, dy)
    mx_ = l1 + l2 - 0.5
    if d > mx_:
        tx, ty = sx + dx / d * mx_, sy + dy / d * mx_
        dx, dy, d = tx - sx, ty - sy, mx_
    d = max(d, 1e-3)
    a = (l1 * l1 - l2 * l2 + d * d) / (2 * d)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    mx, my = sx + dx * a / d, sy + dy * a / d
    e1 = (mx - dy * h / d, my + dx * h / d)
    e2 = (mx + dy * h / d, my - dx * h / d)
    sc = lambda e: side * (e[0] - mx) + down * (e[1] - my)
    return (e1 if sc(e1) >= sc(e2) else e2), (tx, ty)


def draw_face(c, P, kind):
    eye, brow, mc, mo = P['eye'], P['brow'], P['mc'], P['mo']
    # head
    c.arc(0, 0, R, 0, 2 * math.pi)
    g = cairo.RadialGradient(-24, -30, 8, 0, 0, R * 1.08)
    g.add_color_stop_rgb(0, 1, 1, 1)
    g.add_color_stop_rgb(0.58, 1, 1, 1)
    g.add_color_stop_rgb(1, 0.80, 0.80, 0.81)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.stroke()
    # blush
    for sx in (-1, 1):
        c.save()
        c.translate(sx * 46, 24)
        c.scale(15, 8)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(0.96, 0.58, 0.60, 0.75)
        c.fill()
    # eyes
    for sx in (-1, 1):
        ex, ey = sx * 26, 6
        if eye < 0.14:
            c.set_source_rgb(0, 0, 0)
            c.set_line_width(4.5)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(ex - 15, ey + 4)
            if P['happy'] > 0.5:
                quad(c, (ex - 15, ey + 4), (ex, ey - 14), (ex + 15, ey + 4))
            else:
                quad(c, (ex - 15, ey + 2), (ex, ey + 9), (ex + 15, ey + 2))
            c.stroke()
            continue
        c.save()
        c.translate(ex, ey)
        c.scale(1, eye)
        c.arc(0, 0, 20, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.save()
        c.clip_preserve()
        c.new_path()
        px, py = ex + P['px'] * 7, ey + P['py'] * 7 + 2
        c.arc(px, py, 11.5, 0, 2 * math.pi)
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.fill()
        c.arc(px + 3.5, py - 4, 3.6, 0, 2 * math.pi)
        c.set_source_rgb(1, 1, 1)
        c.fill()
        c.restore()
        c.save()
        c.translate(ex, ey)
        c.scale(1, eye)
        c.arc(0, 0, 20, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3.5)
        c.stroke()
        if eye < 0.85:  # upper lid line when squinting
            c.set_line_width(4)
            c.move_to(ex - 21, ey - 20 * eye + 1)
            c.line_to(ex + 21, ey - 20 * eye + 1)
            c.stroke()
    # brows
    base = -26 + P['brow_y']
    for sx in (-1, 1):
        outer = (sx * 42, base + brow * 4)
        inner = (sx * 12, base - brow * 9)
        line(c, [outer, inner], 6)
    # mouth
    w = 16 if mo < 0.05 else 13 + mo * 4
    my = 42
    if mo < 0.05:
        c.move_to(-w, my)
        quad(c, (-w, my), (0, my + mc * 14), (w, my))
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(4.5)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.stroke()
    else:
        top = my + mc * 6
        c.move_to(-w, my)
        quad(c, (-w, my), (0, top), (w, my))
        quad(c, (w, my), (0, top + mo * 34), (-w, my))
        c.close_path()
        c.set_source_rgb(*rgb('#4a2323'))
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3.5)
        c.stroke()
    if kind == 'perf':
        draw_glasses(c)
        draw_hardhat(c, '#F4F4F2', '#D6D6D2')
    else:
        draw_hardhat(c)


def draw_neat_hair(c):
    # pencil tucked behind right ear (behind the hair line)
    c.save()
    c.translate(R - 4, -26)
    c.rotate(-0.9)
    c.rectangle(-6, -34, 12, 50)
    fs(c, '#F4C542', 3)
    c.move_to(-6, 16)
    c.line_to(0, 30)
    c.line_to(6, 16)
    c.close_path()
    fs(c, '#F2D3A8', 3)
    c.rectangle(-6, -42, 12, 9)
    fs(c, '#E8899A', 3)
    c.restore()
    # neat side-parted hair
    c.move_to(-R - 1, -4)
    c.curve_to(-R - 10, -R - 8, R * 0.25, -R - 30, R + 3, -20)
    c.line_to(R - 2, -6)
    c.curve_to(R - 8, -24, R - 18, -32, R - 26, -34)
    c.curve_to(R * 0.1, -44, -R * 0.5, -30, -R + 14, -30)
    c.line_to(-R + 8, -4)
    c.close_path()
    fs(c, '#4A3426', 4)
    c.set_source_rgba(1, 1, 1, 0.35)
    c.set_line_width(3)
    c.move_to(-R * 0.42, -R - 2)
    c.curve_to(-R * 0.30, -R + 20, -R * 0.20, -56, -R * 0.18, -44)
    c.stroke()


def draw_glasses(c):
    c.set_line_width(4)
    for sx in (-1, 1):
        c.arc(sx * 26, 6, 26, 0, 2 * math.pi)
        c.set_source_rgba(0.75, 0.88, 1.0, 0.18)
        c.fill_preserve()
        c.set_source_rgb(*rgb('#1d1d1d'))
        c.stroke()
    c.move_to(-4, 2)
    c.curve_to(-2, -4, 2, -4, 4, 2)
    c.stroke()
    for sx in (-1, 1):
        c.move_to(sx * 52, 2)
        c.line_to(sx * (R - 1), -6)
        c.stroke()


def draw_hardhat(c, col='#F5C518', ridge='#E0AC00'):
    for sx in (-1, 1):  # hair tufts under the hat
        for k in range(2):
            bx, by = sx * (R - 8), -38 + k * 11
            c.move_to(bx, by)
            c.line_to(bx + sx * (17 - k * 4), by + 2)
            c.line_to(bx + sx * 2, by + 9)
            c.close_path()
            fs(c, '#2e2a29', 2.5)
    c.move_to(-R - 4, -40)
    c.curve_to(-R + 2, -R - 46, R - 2, -R - 46, R + 4, -40)
    c.close_path()
    fs(c, col, 4.5)
    c.rectangle(-9, -R - 30, 18, R - 14)
    fs(c, ridge, 3)
    c.set_source_rgba(1, 1, 1, 0.45)
    c.set_line_width(5)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(-14, -50, 40, math.pi * 1.15, math.pi * 1.45)
    c.stroke()
    c.new_sub_path()
    x0, y0, w, h, r = -R - 18, -50, 2 * R + 36, 13, 6
    c.arc(x0 + w - r, y0 + r, r, -math.pi / 2, 0)
    c.arc(x0 + w - r, y0 + h - r, r, 0, math.pi / 2)
    c.arc(x0 + r, y0 + h - r, r, math.pi / 2, math.pi)
    c.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    c.close_path()
    fs(c, col, 4)


STYLE = {
    'perf': dict(torso=25, shirt='#6FA8DC', hand='#9AA3AD', shoe='#4A3B30', shoe_rx=19),
    'cons': dict(torso=33, shirt='#F08A3C', hand='#D9A066', shoe='#6B4226', shoe_rx=21),
}


def draw_char(c, P, kind, t, block=None):
    ST = STYLE[kind]
    x, cr, lean = P['x'], P['crouch'], P['lean']
    sh = P['sh'] + math.sin(t * 1.9) * 1.2
    hipy = FLOOR - 132 + cr * 60
    wk, ph = P['walk'], P['wph']
    lf = (x - 20 - cr * 14 + math.sin(ph) * 18 * wk, FLOOR - 8 - max(0, math.cos(ph)) * 10 * wk)
    rf = (x + 20 + cr * 14 - math.sin(ph) * 18 * wk, FLOOR - 8 - max(0, -math.cos(ph)) * 10 * wk)
    # shadow
    c.save()
    c.translate(x, FLOOR + 6)
    c.scale(78, 13)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgba(0, 0, 0, 0.14)
    c.fill()
    # legs
    for side, hip, ft in ((-1, (x - 7, hipy), lf), (1, (x + 7, hipy), rf)):
        knee, f2 = ik(hip, ft, LEG, LEG, side, down=0.0)
        line(c, [hip, knee, f2], 7)
        c.save()
        c.translate(f2[0] + side * 7, f2[1] + 2)
        c.scale(ST['shoe_rx'], 9.5)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        fs(c, ST['shoe'], 3)
    neck = (x + math.sin(lean) * 105, hipy - math.cos(lean) * 105 + sh)
    ls, rs = (neck[0] - 14, neck[1] + 8), (neck[0] + 14, neck[1] + 8)
    # hands
    swing = math.sin(P['wph']) * 14 * wk
    lrest = (ls[0] - 30 + swing, ls[1] + 148)
    rrest = (rs[0] + 30 - swing, rs[1] + 148)
    if block is not None:
        lh, rh = grips(*block)
    else:
        hw = P['hw']
        lh = (lrest[0] + (P['hlx'] - lrest[0]) * hw, lrest[1] + (P['hly'] - lrest[1]) * hw)
        rh = (rrest[0] + (P['hrx'] - rrest[0]) * hw, rrest[1] + (P['hry'] - rrest[1]) * hw)
    le, lh = ik(ls, lh, ARM, ARM, -1)
    re, rh = ik(rs, rh, ARM, ARM, 1)
    line(c, [ls, le, lh], 7)
    line(c, [rs, re, rh], 7)
    # torso (shirt)
    mid = ((x + neck[0]) / 2, (hipy + neck[1]) / 2)
    ln = math.hypot(neck[0] - x, neck[1] - hipy)
    tw, hl = ST['torso'], ln / 2 + 8
    c.save()
    c.translate(*mid)
    c.rotate(lean)
    c.save()
    c.scale(tw, hl)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*rgb(ST['shirt']))
    c.fill_preserve()
    c.save()
    c.clip()
    g = cairo.LinearGradient(-tw, 0, tw, 0)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(0.55, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.16)
    c.set_source(g)
    c.paint()
    if False:  # v6: collar and tie switched off (the white-hat builder wears a plain shirt)
        for sx in (-1, 1):  # collar
            c.move_to(0, -hl + 10)
            c.line_to(sx * 15, -hl + 2)
            c.line_to(sx * 10, -hl + 20)
            c.close_path()
            fs(c, '#FFFFFF', 2.5)
        c.move_to(-5, -hl + 12)
        c.line_to(5, -hl + 12)
        c.line_to(4, -hl + 22)
        c.line_to(-4, -hl + 22)
        c.close_path()
        fs(c, '#2B3A67', 2.5)
        c.move_to(-4, -hl + 22)
        c.line_to(4, -hl + 22)
        c.line_to(8, -hl + 66)
        c.line_to(0, -hl + 76)
        c.line_to(-8, -hl + 66)
        c.close_path()
        fs(c, '#2B3A67', 2.5)
    else:
        c.move_to(-12, -hl + 4)
        c.line_to(0, -hl + 18)
        c.line_to(12, -hl + 4)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3)
        c.stroke()
        c.rectangle(-tw, hl - 34, 2 * tw, 13)
        fs(c, '#7A4E2D', 2.5)
        c.rectangle(-6, hl - 34, 12, 13)
        fs(c, '#C9C9C9', 2.5)
        c.rectangle(12, hl - 22, 15, 17)
        fs(c, '#8B5A33', 2.5)
    c.restore()
    c.save()
    c.scale(tw, hl)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
    c.restore()
    # head
    ha = lean + P['htilt']
    hx = neck[0] + math.sin(ha) * 80 + P['shake'] * 3.5 * math.sin(t * 48)
    hy = neck[1] - math.cos(ha) * 80 + P['hdy']
    c.save()
    c.translate(hx, hy)
    c.rotate(ha * 0.6)
    draw_face(c, P, kind)
    c.restore()
    if block is not None:
        draw_block(c, *block)
    tool = int(round(P.get('tool', 0)))
    if tool == 1:  # tape measure stretched between the hands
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
    elif tool == 2:  # spirit level resting across the hands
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
    for hp in (lh, rh):
        c.save()
        c.translate(*hp)
        c.scale(13.5, 12.5)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        fs(c, ST['hand'], 3)


def blink(t, times):
    for b in times:
        d = abs(t - b)
        if d < 0.09:
            return 0.05 + d / 0.09 * 0.95
    return 1.0


def pose(R_, t, blinks):
    P = R_(t)
    xa, xb = R_.T['x'](t - 0.04), R_.T['x'](t + 0.04)
    P['walk'] = clamp(abs(xb - xa) / 0.08 / 220, 0, 1)
    P['wph'] = P['x'] * 0.07
    P['eye'] *= blink(t, blinks)
    return P
