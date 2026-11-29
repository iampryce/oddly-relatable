"""Video 1 code-animation test: PERFECTIONIST vs CONSISTENCY, no AI video model.
Everything is drawn with vector shapes (pycairo) and encoded with ffmpeg.
Usage: python3 anim.py preview out.png   |   python3 anim.py video out.mp4
"""
import cairo, math, subprocess, sys

W, H, PH = 1080, 1920, 960
FLOOR = 800
FPS, DUR, END = 24, 32.0, 30.0
BW, BH = 80, 46
R = 74  # head radius
ARM = 86
LEG = 64


def ss(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def clamp(v, a, b):
    return max(a, min(b, v))


class Track:
    def __init__(self, v):
        self.k = [(0.0, v)]

    def __call__(self, t):
        k = self.k
        if t <= k[0][0]:
            return k[0][1]
        for i in range(1, len(k)):
            if t <= k[i][0]:
                t0, v0 = k[i - 1]
                t1, v1 = k[i]
                if t1 <= t0:
                    return v1
                return v0 + (v1 - v0) * ss((t - t0) / (t1 - t0))
        return k[-1][1]

    def add(self, t, v):
        self.k.append((t, v))
        self.k.sort(key=lambda p: p[0])


class Rig:
    def __init__(self, **d):
        self.T = {k: Track(v) for k, v in d.items()}

    def move(self, t0, t1, **vals):
        for p, v in vals.items():
            tr = self.T[p]
            tr.add(t0, tr(t0))
            tr.add(t1, v)

    def set(self, t, **vals):
        for p, v in vals.items():
            tr = self.T[p]
            tr.add(t - 0.001, tr(t - 0.001))
            tr.add(t, v)

    def __call__(self, t):
        return {k: tr(t) for k, tr in self.T.items()}


def rot(x, y, a):
    c, s = math.cos(a), math.sin(a)
    return x * c - y * s, x * s + y * c


def grips(bx, by, br, bf=1.0):
    hw = BW / 2 * abs(bf) + 7
    a = rot(-hw, 6, br)
    b = rot(hw, 6, br)
    p1, p2 = (bx + a[0], by + a[1]), (bx + b[0], by + b[1])
    return (p1, p2) if p1[0] <= p2[0] else (p2, p1)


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


# ---------- drawing helpers ----------
def quad(c, p0, q, p2):
    c1 = (p0[0] + 2 / 3 * (q[0] - p0[0]), p0[1] + 2 / 3 * (q[1] - p0[1]))
    c2 = (p2[0] + 2 / 3 * (q[0] - p2[0]), p2[1] + 2 / 3 * (q[1] - p2[1]))
    c.curve_to(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])


def rgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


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


FS = 840  # floor y on screen
SC = 1.2  # scene zoom


def draw_set(c):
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
    c.translate(540, FS)
    c.scale(SC, SC)
    c.translate(-500, -FLOOR)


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
    # headgear
    if kind == 'cap':
        for sx in (-1, 1):  # grey tufts
            for k in range(3):
                bx = sx * (R - 6)
                by = -30 + k * 9
                c.move_to(bx, by)
                c.line_to(bx + sx * (16 - k * 3), by - 4 + k * 2)
                c.line_to(bx + sx * 4, by + 6)
                c.close_path()
                c.set_source_rgb(*rgb('#9b9b9b'))
                c.fill_preserve()
                c.set_source_rgb(0, 0, 0)
                c.set_line_width(2.5)
                c.stroke()
        c.move_to(-R - 4, -34)
        c.curve_to(-R + 2, -R - 34, R * 0.6, -R - 38, R + 6, -40)
        c.line_to(R + 36, -32)
        c.curve_to(R + 20, -22, -R + 24, -24, -R - 4, -34)
        c.close_path()
        c.set_source_rgb(*rgb('#8a5a3a'))
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(4.5)
        c.stroke()
        c.set_source_rgb(*rgb('#5e3b24'))
        c.set_line_width(2.5)
        for (hx, hy) in [(-40, -70), (-12, -82), (18, -80), (44, -66), (-26, -52), (6, -58), (34, -50)]:
            c.move_to(hx - 6, hy - 5)
            c.line_to(hx, hy)
            c.line_to(hx - 6, hy + 5)
            c.stroke()
    else:  # dark messy hair
        pts = []
        n = 11
        for i in range(n + 1):
            a = math.radians(192 + i * (156 / n))
            rr = R + (17 if i % 2 else 2)
            pts.append((math.cos(a) * rr, math.sin(a) * rr - 4))
        fr = [(R - 6, -30), (40, -40), (22, -30), (4, -42), (-16, -30), (-34, -42), (-R + 6, -30)]
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        for p in fr:
            c.line_to(*p)
        c.close_path()
        c.set_source_rgb(*rgb('#2e2a29'))
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3.5)
        c.set_line_join(cairo.LINE_JOIN_ROUND)
        c.stroke()


def draw_char(c, P, kind, t, block=None):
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
        c.scale(18, 9)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(0, 0, 0)
        c.fill()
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
    # torso
    mid = ((x + neck[0]) / 2, (hipy + neck[1]) / 2)
    ln = math.hypot(neck[0] - x, neck[1] - hipy)
    c.save()
    c.translate(*mid)
    c.rotate(lean)
    c.scale(27, ln / 2 + 8)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    g = cairo.LinearGradient(mid[0] - 27, 0, mid[0] + 27, 0)
    g.add_color_stop_rgb(0, 1, 1, 1)
    g.add_color_stop_rgb(0.6, 1, 1, 1)
    g.add_color_stop_rgb(1, 0.84, 0.84, 0.85)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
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
    for hp in (lh, rh):
        c.save()
        c.translate(*hp)
        c.scale(13, 12)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(0, 0, 0)
        c.fill()


# ---------- scene ----------
HEAP = [
    (270, 676, 0.30), (352, 680, -0.32), (232, 728, -0.12), (318, 727, 0.16),
    (126, 759, -0.58), (448, 760, 0.52), (362, 777, 0.06), (277, 776, -0.05), (192, 777, 0.03),
]
WALL = [
    (702, 777, 0.0), (784, 777, 0.01), (866, 777, -0.01),
    (702, 731, 0.0), (784, 731, 0.0), (866, 731, 0.01),
    (708, 682, 0.17), (784, 685, 0.0), (866, 685, -0.01),
]
BLINK_P = [2.6, 5.4, 8.2, 11.9, 17.0, 21.0, 25.4]
BLINK_C = [2.2, 6.1, 9.8, 13.5, 17.6, 23.1]

FACE0 = dict(eye=1.0, brow=0.0, brow_y=0.0, mc=0.4, mo=0.0, px=-0.7, py=0.6, happy=0.0)
BODY0 = dict(crouch=0.0, lean=0.0, sh=0.0, htilt=0.0, hdy=0.0, shake=0.0,
             hw=0.0, hlx=0.0, hly=0.0, hrx=0.0, hry=0.0)


def build_perf():
    P = Rig(x=420.0, **BODY0, **FACE0)
    hx, hy, hr = HEAP[0]
    B = Rig(bx=hx, by=hy, br=hr, bf=1.0)
    gl, gr = grips(hx, hy, hr)
    P.set(0.5, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    P.move(0.5, 1.2, crouch=0.5, lean=-0.38, hw=1, px=-1, py=1, mc=0.3)
    B.move(1.2, 2.0, bx=568, by=500, br=0.0)
    P.move(1.2, 2.0, crouch=0, lean=0.04, px=1, py=0.2, mc=0.2)
    P.move(2.0, 2.6, htilt=0.1)
    P.move(3.0, 4.2, eye=0.68, brow=-0.7, mc=-0.55)
    B.move(3.2, 4.0, br=0.12)
    B.move(4.0, 5.0, br=-0.05)
    # beat 2: turns it over, unsure
    B.move(6.2, 7.2, bf=-1.0, br=0.15, bx=556, by=492)
    P.move(6.4, 7.6, brow=0.85, eye=0.55, mc=-0.15, htilt=-0.12, lean=0.08)
    B.move(8.6, 9.4, br=-0.2)
    B.move(9.8, 10.8, bf=1.0, br=0.05)
    P.move(9.8, 10.8, htilt=0.08, px=0.8, py=0.4)
    P.move(10.8, 11.6, eye=0.6, brow=0.6)
    # beat 3: sigh
    B.move(12.0, 12.9, bx=470, by=605, br=0.0)
    P.move(12.0, 12.9, px=0.4, py=0.9, htilt=0.0, lean=0.02)
    P.move(12.9, 13.7, sh=-9, hdy=-6, eye=0.95, brow=0.4, mc=-0.1)
    P.move(13.7, 15.0, sh=16, hdy=12, eye=0.28, mo=0.55, mc=-0.5, brow=0.9, crouch=0.1, lean=0.06)
    B.move(13.7, 15.0, by=620)
    P.move(15.0, 16.0, mo=0.0, eye=0.5)
    # beat 4: stares, frowns harder
    B.move(18.0, 18.8, bx=560, by=515, br=0.02)
    P.move(18.0, 18.8, sh=2, hdy=0, crouch=0, lean=0.04, eye=0.8, brow=-1.0, mc=-0.9, px=1, py=0.3)
    P.move(19.2, 19.8, shake=1, eye=0.62)
    P.move(22.6, 23.2, shake=0)
    # beat 5: slumps, deflated
    B.move(24.2, 25.6, bx=455, by=655, br=0.08)
    P.move(24.2, 26.6, sh=22, lean=0.12, crouch=0.24, hdy=20, htilt=0.12, eye=0.45, brow=0.85,
           mc=-0.8, px=0.2, py=1)
    P.move(27.2, 27.9, mo=0.3, eye=0.3)
    P.move(27.9, 29.0, mo=0.0, eye=0.42)
    return P, [(B, 1.2, 1e9)]


def build_cons():
    face = dict(FACE0, mc=0.6, brow=0.25, px=-0.5, py=0.4)
    C = Rig(x=560.0, **BODY0, **face)
    blocks = []
    starts = [0.3 + 2.75 * i for i in range(7)]
    T1 = starts[6] + 2.4
    starts += [T1 + 1.8, T1 + 1.8 + 2.75]
    crw = {777: 0.6, 731: 0.38, 685: 0.18, 682: 0.18}
    for i, s in enumerate(starts):
        hx, hy, hr = HEAP[i]
        wx, wy, wr = WALL[i]
        sh_ = max(255, hx + 125)
        sw = wx - 125
        crh = clamp((hy - 640) / 150, 0, 1) * 0.55 + 0.1
        B = Rig(bx=hx, by=hy, br=hr, bf=1.0)
        C.move(s, s + 0.7, x=sh_, px=-1, py=0.6, hw=0, crouch=0, lean=0)
        gl, gr = grips(hx, hy, hr)
        C.set(s + 0.7, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
        C.move(s + 0.7, s + 1.0, crouch=crh, lean=-0.35, hw=1, py=1, px=-0.8)
        B.move(s + 1.0, s + 1.3, bx=sh_ + 50, by=612, br=0.0)
        C.move(s + 1.0, s + 1.3, crouch=0.04, lean=0, px=1, py=0.4)
        C.move(s + 1.3, s + 1.95, x=sw)
        B.move(s + 1.3, s + 1.95, bx=sw + 50)
        C.move(s + 1.95, s + 2.3, crouch=crw[wy], lean=0.3, py=1, px=0.8)
        B.move(s + 1.95, s + 2.3, bx=wx, by=wy, br=wr)
        gl, gr = grips(wx, wy, wr)
        C.set(s + 2.3, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
        C.move(s + 2.3, s + 2.7, crouch=0, lean=0, hw=0, px=0.3, py=0.3)
        C.move(s + 2.35, s + 2.5, hdy=7)
        C.move(s + 2.5, s + 2.7, hdy=0)
        blocks.append((B, s + 1.0, s + 2.3))
        if i == 6:  # crooked block -> shrug
            x6 = sw
            C.move(T1, T1 + 0.35, px=1, py=0.6, brow=0.75, mc=0.0)
            C.set(T1 + 0.35, hlx=x6 - 118, hly=548, hrx=x6 + 118, hry=548)
            C.move(T1 + 0.35, T1 + 0.8, hw=1, sh=-14, htilt=0.16, brow=0.9, mc=0.75, eye=0.0, happy=1)
            C.move(T1 + 1.25, T1 + 1.7, hw=0, sh=0, htilt=0, eye=1.0, mc=0.6, brow=0.25)
    # proud ending
    xe = WALL[8][0] - 125 - 85
    t0 = starts[8] + 2.85
    C.move(t0, t0 + 0.9, x=xe, px=1, py=0.3)
    C.set(t0 + 0.9, hlx=xe - 46, hly=670, hrx=xe + 46, hry=670)
    C.move(t0 + 0.9, t0 + 1.4, hw=1, sh=-6, lean=-0.03, mc=1.0, mo=0.45, eye=0.0, brow=0.5, htilt=-0.06)
    C.move(t0 + 1.8, t0 + 2.2, hdy=-5)
    C.move(t0 + 2.2, t0 + 2.6, hdy=0)
    return C, blocks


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


def panel(c, t, rig, blocks, kind, blinks, label, oy=0):
    draw_set(c)
    held = None
    lifted = []
    for B, ts, te in blocks:
        v = B(t)
        if ts <= t <= te:
            held = (v['bx'], v['by'], v['br'], v['bf'])
        lifted.append((B, ts, te, v))
    held_ids = {id(B) for B, ts, te in blocks}
    # heap blocks not yet touched, bottom first
    for i in range(len(HEAP) - 1, -1, -1):
        owner = next((b for b in lifted if b[0].T['bx'].k[0][1] == HEAP[i][0]
                      and b[0].T['by'].k[0][1] == HEAP[i][1]), None)
        if owner is None or t < owner[1]:
            draw_block(c, *HEAP[i])
    for B, ts, te, v in lifted:
        if t > te:
            draw_block(c, v['bx'], v['by'], v['br'], v['bf'])
    draw_char(c, pose(rig, t, blinks), kind, t, held)
    c.identity_matrix()
    c.translate(0, oy)
    draw_label(c, label)


PERF, PERF_B = build_perf()
CONS, CONS_B = build_cons()


def frame(t):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(s)
    c.set_antialias(cairo.ANTIALIAS_BEST)
    te = min(t, END)
    c.save()
    c.rectangle(0, 0, W, PH)
    c.clip()
    panel(c, te, PERF, PERF_B, 'cap', BLINK_P, 'PERFECTIONIST')
    c.restore()
    c.save()
    c.translate(0, PH)
    c.rectangle(0, 0, W, PH)
    c.clip()
    panel(c, te, CONS, CONS_B, 'hair', BLINK_C, 'CONSISTENCY', PH)
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.rectangle(0, PH - 5, W, 10)
    c.fill()
    if t > END:
        a = ss((t - END) / 0.4)
        c.set_source_rgba(0, 0, 0, 0.62 * a)
        c.rectangle(0, 0, W, H)
        c.fill()
        c.select_font_face('Poppins', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        lines = [('Consistency beats', 78, (1, 1, 1)), ('perfection.', 78, (1, 1, 1)),
                 ('Just start.', 104, rgb('#FFD24A'))]
        y = H / 2 - 130
        for txt, sz, col in lines:
            c.set_font_size(sz)
            e = c.text_extents(txt)
            c.move_to((W - e.width) / 2 - e.x_bearing, y)
            c.set_source_rgba(*col, a)
            c.show_text(txt)
            y += sz + 34
    return s


if __name__ == '__main__':
    mode, out = sys.argv[1], sys.argv[2]
    if mode == 'still':
        frame(float(sys.argv[3])).write_to_png(out)
    elif mode == 'video':
        p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra',
                              '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-c:v', 'libx264',
                              '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                              '-movflags', '+faststart', out], stdin=subprocess.PIPE)
        n = int(DUR * FPS)
        for i in range(n):
            p.stdin.write(bytes(frame(i / FPS).get_data()))
        p.stdin.close()
        p.wait()
