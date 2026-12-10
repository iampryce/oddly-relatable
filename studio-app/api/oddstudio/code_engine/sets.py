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



def _window(c, x, y, w, h, sky, frame='#FFFFFF', lw=6):
    rrect(c, x, y, w, h, 10)
    fillstroke(c, sky, lw)
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(lw - 1)
    c.move_to(x + w / 2, y)
    c.line_to(x + w / 2, y + h)
    c.move_to(x, y + h / 2)
    c.line_to(x + w, y + h / 2)
    c.stroke()


def _floor_boards(c, col_a, col_b, line_col=(0, 0, 0, 0.12)):
    c.rectangle(0, FS, W, PH - FS)
    c.set_source(lin(c, 0, FS, 0, PH, [(0, col_a), (1, col_b)]))
    c.fill()
    c.set_source_rgba(*line_col)
    c.set_line_width(2)
    for k in range(1, 9):
        x = k * W / 8
        c.move_to(x, FS)
        c.line_to(x + (x - W / 2) * 0.35, PH)
    c.stroke()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()


def bg_bedroom(c):
    """A bedroom in the morning: pale blue wall, window with curtains and a sunrise, picture frames, wood floor."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, 0, FS, [(0, '#CFE0F5'), (1, '#E4ECF8')]))
    c.fill()
    c.rectangle(0, FS - 70, W, 70)                                 # skirting board
    c.set_source_rgb(*rgb('#FFFFFF'))
    c.fill()
    wx, wy, ww, wh = 640, 150, 330, 380
    _window(c, wx, wy, ww, wh, lin(c, 0, wy, 0, wy + wh, [(0, '#8EC5F2'), (0.6, '#FBD9A6'), (1, '#F9B27C')]))
    c.arc(wx + 80, wy + wh - 72, 42, 0, 2 * math.pi)                # the rising sun
    c.save()
    c.rectangle(wx + 6, wy + 6, ww - 12, wh - 12)
    c.clip()
    c.arc(wx + 80, wy + wh - 72, 42, 0, 2 * math.pi)
    c.set_source_rgb(*rgb('#FFE08A'))
    c.fill()
    c.restore()
    for sx, sgn in ((wx - 26, 1), (wx + ww + 26, -1)):             # curtains
        c.move_to(sx - sgn * 10, wy - 24)
        c.line_to(sx + sgn * 62, wy - 24)
        c.curve_to(sx + sgn * 40, wy + 120, sx + sgn * 78, wy + 260, sx + sgn * 56, wy + wh + 30)
        c.line_to(sx - sgn * 10, wy + wh + 30)
        c.close_path()
        fillstroke(c, '#E58F9B', 4)
    c.rectangle(wx - 50, wy - 34, ww + 100, 14)
    fillstroke(c, '#8C5A36', 4)
    for fx, fy, fw, fh, col in ((140, 190, 120, 150, '#F3B6A8'), (290, 240, 90, 110, '#A9D6B8')):   # pictures
        rrect(c, fx, fy, fw, fh, 6)
        fillstroke(c, '#FFFDF5', 5)
        c.rectangle(fx + 14, fy + 14, fw - 28, fh - 28)
        c.set_source_rgb(*rgb(col))
        c.fill()
    _floor_boards(c, '#D9B58A', '#C99E6E')
    c.save()                                                       # rug
    c.translate(540, FS + 50)
    c.scale(380, 36)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    fillstroke(c, '#C9A6D9', 4)


def bg_office(c):
    """A bright office: grey-blue wall, big window over a city, wall clock, whiteboard, plant, carpet floor."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, 0, FS, [(0, '#DDE5EC'), (1, '#C9D4DE')]))
    c.fill()
    wx, wy, ww, wh = 70, 130, 520, 440
    _window(c, wx, wy, ww, wh, lin(c, 0, wy, 0, wy + wh, [(0, '#9CCBF2'), (1, '#E4F2FC')]))
    c.save()
    c.rectangle(wx + 4, wy + 4, ww - 8, wh - 8)
    c.clip()
    random.seed(11)
    x = wx
    while x < wx + ww:                                              # skyline
        bw, bh = random.randint(50, 90), random.randint(100, 260)
        c.rectangle(x, wy + wh - bh, bw, bh)
        c.set_source_rgb(*rgb(random.choice(['#8FA5BA', '#7C93AA', '#A3B5C6'])))
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3)
        c.stroke()
        x += bw + 6
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(wx + ww / 2, wy)
    c.line_to(wx + ww / 2, wy + wh)
    c.move_to(wx, wy + wh / 2)
    c.line_to(wx + ww, wy + wh / 2)
    c.stroke()
    c.arc(760, 190, 62, 0, 2 * math.pi)                             # wall clock
    fillstroke(c, '#FFFFFF', 6)
    for k in range(12):
        a = k * math.pi / 6
        c.move_to(760 + math.sin(a) * 50, 190 - math.cos(a) * 50)
        c.line_to(760 + math.sin(a) * 56, 190 - math.cos(a) * 56)
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(3)
    c.stroke()
    c.move_to(760, 190)
    c.line_to(760 + 26, 190 - 22)
    c.move_to(760, 190)
    c.line_to(760 - 4, 190 - 42)
    c.set_line_width(5)
    c.stroke()
    rrect(c, 840, 280, 190, 130, 6)                                 # whiteboard
    fillstroke(c, '#FFFFFF', 6)
    for k, ww2 in enumerate((130, 100, 150)):
        c.move_to(858, 312 + k * 28)
        c.line_to(858 + ww2, 312 + k * 28)
    c.set_source_rgb(*rgb('#3D7DD8'))
    c.set_line_width(5)
    c.stroke()
    c.rectangle(0, FS - 40, W, 40)                                  # skirting
    c.set_source_rgb(*rgb('#EEF2F6'))
    c.fill()
    _floor_boards(c, '#8C97A5', '#7A8594', (0, 0, 0, 0.10))
    rrect(c, 980, FS - 70, 56, 70, 8)                               # plant pot and leaves
    fillstroke(c, '#C0654A', 4)
    for ang in (-0.7, -0.25, 0.25, 0.7):
        c.save()
        c.translate(1008, FS - 70)
        c.rotate(ang)
        c.scale(14, 64)
        c.arc(0, -0.85, 1, 0, 2 * math.pi)
        c.restore()
        fillstroke(c, '#4FA36A', 3.5)


def bg_kitchen(c):
    """A kitchen: tiled wall, upper cabinets, window, counter with a stove, fridge on the left, checkered floor."""
    c.rectangle(0, 0, W, FS)
    c.set_source_rgb(*rgb('#FFF3D6'))
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.10)                                # wall tiles
    c.set_line_width(2)
    for k in range(0, 14):
        c.move_to(k * 80, 300)
        c.line_to(k * 80, FS)
    for k in range(0, 8):
        c.move_to(0, 300 + k * 70)
        c.line_to(W, 300 + k * 70)
    c.stroke()
    for cx in (330, 560, 790):                                      # upper cabinets
        rrect(c, cx, 60, 210, 190, 8)
        fillstroke(c, '#E8A25C', 5)
        c.move_to(cx + 105, 60)
        c.line_to(cx + 105, 250)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3)
        c.stroke()
        for kx in (cx + 90, cx + 120):
            c.arc(kx, 160, 6, 0, 2 * math.pi)
            fillstroke(c, '#6E6E6E', 2)
    rrect(c, 20, 40, 270, FS - 40, 14)                              # fridge
    fillstroke(c, lin(c, 20, 0, 290, 0, [(0, '#EDEFF2'), (1, '#CDD2D8')]), 6)
    c.move_to(20, 330)
    c.line_to(290, 330)
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.stroke()
    for fy in (180, 420):
        rrect(c, 252, fy, 14, 100, 6)
        fillstroke(c, '#8A9099', 3)
    rrect(c, 330, 560, 700, FS - 560, 6)                            # counter
    fillstroke(c, '#C9854E', 5)
    rrect(c, 322, 540, 716, 34, 8)
    fillstroke(c, '#EDE6D8', 5)
    for k in range(3):                                              # drawers
        rrect(c, 360 + k * 220, 600, 190, 200, 6)
        fillstroke(c, '#D79B63', 4)
        c.rectangle(430 + k * 220, 660, 50, 8)
        fillstroke(c, '#6E6E6E', 2)
    rrect(c, 720, 470, 160, 70, 8)                                  # hob and pot
    fillstroke(c, '#3E4349', 4)
    rrect(c, 745, 440, 110, 42, 8)
    fillstroke(c, '#B7BEC6', 4)
    c.set_source_rgb(*rgb('#F4F0E8'))
    c.rectangle(0, FS, W, PH - FS)
    c.fill()
    c.set_source_rgb(*rgb('#B9C4CE'))
    for j in range(2):
        for k in range(0, 11):
            if (k + j) % 2 == 0:
                c.rectangle(k * 108 - 54, FS + j * 60, 54, 60)
    c.fill()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.move_to(0, FS)
    c.line_to(W, FS)
    c.stroke()


def bg_street(c):
    """A sunny street: sky, buildings with shop windows, a lamp post and a tree, pavement."""
    c.rectangle(0, 0, W, FS)
    c.set_source(lin(c, 0, 0, 0, FS, [(0, '#8FD0F7'), (1, '#E6F5FF')]))
    c.fill()
    for cx, cy, sc in ((200, 120, 1.0), (620, 70, 0.8), (920, 160, 1.2)):      # clouds
        for dx, dy, r in ((0, 0, 34), (36, -10, 40), (76, 0, 32), (36, 12, 36)):
            c.arc(cx + dx * sc, cy + dy * sc, r * sc, 0, 2 * math.pi)
        c.set_source_rgba(1, 1, 1, 0.92)
        c.fill()
    random.seed(21)
    x = -20
    cols = ['#E8A598', '#F2D492', '#9CC4A8', '#A9B8E0', '#E0B6D3']
    while x < W:                                                    # buildings
        bw, bh = random.randint(170, 240), random.randint(360, 560)
        c.rectangle(x, FS - bh, bw, bh)
        fillstroke(c, random.choice(cols), 5)
        for wyy in range(FS - bh + 40, FS - 200, 100):
            for wxx in range(int(x) + 26, int(x + bw) - 60, 70):
                c.rectangle(wxx, wyy, 42, 58)
                fillstroke(c, '#CFE7F8', 3)
        c.rectangle(x + 24, FS - 150, bw - 48, 110)                 # shop front
        fillstroke(c, '#FFFDF5', 4)
        c.rectangle(x + 14, FS - 168, bw - 28, 22)                  # awning
        fillstroke(c, random.choice(['#D9534F', '#3FA7A0', '#E3B341']), 4)
        x += bw + 8
    c.rectangle(0, FS - 24, W, 24)                                  # kerb
    c.set_source_rgb(*rgb('#C3C7CC'))
    c.fill()
    c.rectangle(0, FS, W, PH - FS)
    c.set_source(lin(c, 0, FS, 0, PH, [(0, '#D8DADD'), (1, '#BFC3C8')]))
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.14)
    c.set_line_width(3)
    for k in range(0, 12):
        c.move_to(k * 100, FS)
        c.line_to(k * 100 + (k * 100 - W / 2) * 0.2, PH)
    c.stroke()
    c.rectangle(930, 250, 12, FS - 250)                             # lamp post
    fillstroke(c, '#3A4048', 3)
    c.arc(936, 240, 26, math.pi, 2 * math.pi)
    c.close_path()
    fillstroke(c, '#FFE8A3', 4)
    c.rectangle(130, FS - 260, 20, 260)                             # tree
    fillstroke(c, '#8C5A36', 4)
    for dx, dy, r in ((140, FS - 320, 70), (90, FS - 290, 52), (190, FS - 290, 54)):
        c.arc(dx, dy, r, 0, 2 * math.pi)
        fillstroke(c, '#5DB36F', 4)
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
    "construction_sunset": {"type": "code", "draw": bg_sunset, "aliases": ["sunset-site", "B"], "floor_y": FS, "furniture": ['chair', 'counter'],
                            "label": "Outdoor building site at golden hour (Video 1 final)", "tags": ["outdoor", "building"]},
    "cosy_workshop": {"type": "code", "draw": bg_workshop, "aliases": ["workshop", "A"], "floor_y": FS, "furniture": ['chair', 'desk', 'counter'],
                      "label": "Cosy modern workshop at dusk", "tags": ["indoor", "workshop"]},
    "modern_studio": {"type": "code", "draw": bg_studio, "aliases": ["studio", "C"], "floor_y": FS, "furniture": ['chair', 'desk'],
                      "label": "Modern studio backdrop", "tags": ["indoor", "studio"]},
    "plain": {"type": "code", "draw": bg_plain, "aliases": ["P"], "floor_y": FS, "furniture": ['chair', 'desk', 'bed', 'counter'],
              "label": "Plain beige wall and floor", "tags": ["indoor"]},
    "bedroom": {"type": "code", "draw": bg_bedroom, "aliases": [], "floor_y": FS, "furniture": ['bed', 'chair', 'desk'],
                "label": "Bedroom in the morning (window, curtains, wood floor)", "tags": ["indoor", "home", "bedroom"]},
    "office": {"type": "code", "draw": bg_office, "aliases": [], "floor_y": FS, "furniture": ['chair', 'desk', 'counter'],
               "label": "Bright office (city window, wall clock, whiteboard)", "tags": ["indoor", "office"]},
    "kitchen": {"type": "code", "draw": bg_kitchen, "aliases": [], "floor_y": FS, "furniture": ['chair', 'counter'],
                "label": "Kitchen (tiled wall, cabinets, fridge, counter)", "tags": ["indoor", "home", "kitchen"]},
    "street": {"type": "code", "draw": bg_street, "aliases": [], "floor_y": FS, "furniture": ['counter'],
               "label": "Sunny street (shops, lamp post, tree, pavement)", "tags": ["outdoor", "street"]},
}


# Lit night sets (lighting.py): a base set plus a lighting spec (registry data, no story-specific code). Own palette.
LIT_NIGHT = {
    "office_night": {
        "base": "office", "label": "Office at night (lamp cone, city window, rim light, floor reflection)",
        "lighting": {"mood": "night", "grade": ["#2B3566", "#3B4677"], "window": [70, 130, 520, 440],
                     "sky": [74, 134, 512, 432], "view": "city", "lamps": [{"x": 820, "y": 300}]}},
    "bedroom_night": {
        "base": "bedroom", "label": "Bedroom at night (lamp cone, moon window, rim light, floor reflection)",
        "lighting": {"mood": "night", "grade": ["#2A2F5E", "#3A3F70"], "window": [640, 150, 330, 380],
                     "sky": [678, 156, 254, 368], "view": "moon", "lamps": [{"x": 440, "y": 290}]}},
}


def lit_variant(sid: str, base: str, lighting: dict, label: str = "") -> dict:
    """Register a lit version of a code set: same furniture and floor, the base drawing graded and lit (lighting.night_draw),
    and the panel's foreground lit by scene.draw_panel. Raises ValueError on a bad spec."""
    from .lighting import check, night_draw
    b = SETS[set_id(base)]
    if b["type"] != "code":
        raise ValueError(f"{base!r} is not a code set")
    bad = check(lighting)
    if bad:
        raise ValueError(f"lighting for {sid!r}: " + "; ".join(bad))
    SETS[sid] = {"type": "code", "draw": night_draw(b["draw"], lighting), "aliases": [], "floor_y": b["floor_y"],
                 "furniture": list(b["furniture"]) if b.get("furniture") is not None else None,
                 "label": label or f"{b['label']} (lit night)", "tags": list(b.get("tags", [])) + ["night", "lit"],
                 "lighting": lighting, "base": set_id(base)}
    return SETS[sid]


def _aliases() -> dict:
    return {a: k for k, v in SETS.items() for a in v.get("aliases", [])}


def allowed_furniture(sid: str):
    """The furniture props a set can hold (a list of prop ids), or None for no restriction (uploaded images may hold any).
    A bed does not belong on a street and a desk not on a construction site: the compiler flags items the set refuses."""
    return SETS[set_id(sid)].get("furniture")


def register_image_set(sid: str, path: str, label: str = "", floor_y: float = FS, tags=None, furniture=None) -> dict:
    """Add (or replace) an uploaded-image set. floor_y: the floor line's y on the 1080x960 stage (default 840)."""
    if sid in SETS and SETS[sid]["type"] == "code":
        raise ValueError(f"{sid!r} is a built-in set")
    if not 200 <= float(floor_y) <= STAGE_H:
        raise ValueError("floor_y must be 200-960 (stage units)")
    SETS[sid] = {"type": "image", "draw": _image_drawer(path), "aliases": [], "floor_y": float(floor_y),
                 "label": label or sid, "tags": list(tags or []), "file": path,
                 "furniture": list(furniture) if furniture is not None else None}
    return SETS[sid]


def load_image_sets(folder) -> int:
    """Register every <id>.json in folder ({"label", "file" (PNG, relative to folder), "floor_y", "tags", "furniture" (prop ids it may hold; omit = any)})."""
    import json
    from pathlib import Path
    n = 0
    for f in sorted(Path(folder).glob("*.json")):
        d = json.loads(f.read_text())
        png = Path(folder) / d["file"]
        if png.is_file():
            register_image_set(f.stem, str(png), d.get("label", ""), d.get("floor_y", FS), d.get("tags"),
                               d.get("furniture"))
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
             "floor_y": v["floor_y"], "furniture": v.get("furniture"), "lit": bool(v.get("lighting"))} for k, v in SETS.items()]


def preview_png(name: str, out, width: int = 540) -> str:
    """A preview image of the set (the empty stage, scaled to width)."""
    sc = width / STAGE_W
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, width, int(round(STAGE_H * sc)))
    c = cairo.Context(s)
    c.scale(sc, sc)
    SETS[set_id(name)]["draw"](c)
    s.write_to_png(str(out))
    return str(out)


for _sid, _d in LIT_NIGHT.items():
    lit_variant(_sid, _d["base"], _d["lighting"], _d["label"])
