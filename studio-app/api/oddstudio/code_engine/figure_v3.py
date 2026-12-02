"""The v3 house stickman, drawn entirely in code (style lock `stickman`, owner 2026-12-02; master: style_locks/stickman-master.png).

  white round head with soft grey shading, big round eyes with grey lid shading, black pupils with a highlight, simple brows, a small
  mouth, no blush; a slim white torso with a black outline; white outlined MITTEN hands; thin black line arms and legs; black feet;
  a soft ground shadow. A character is told apart by 1 simple detail (hair, cap, glasses ...) drawn by characters.py's existing helpers.

The 8 expressions (calm, happy, sad, angry, surprised, tired, unsure, proud) are built from eye openness, lids, pupils, brows and mouth
(EXPRESSIONS below: DATA, one row each). Expressions change with a hard cut (rig channels ex_a/ex_b), and the eyes blink (channel
`blink`, from rig.blink). No image is needed: WaveSpeed heads stay an optional extra (heads.py) for a one-off detail.
"""
from __future__ import annotations

import math

import cairo

from .draw import quad
from .rig import R

LINE = (0.07, 0.07, 0.07)
LID_GREY = (0.82, 0.82, 0.85)
MOUTH_IN = (0.29, 0.14, 0.14)

# One row per expression. open: eye height (1 = round); lid: how much of the eye the upper lid covers (0..1); tilt: lid slope in px
# (+ = the inner end lower: angry, - = the inner end higher: sad); pupil: radius; look: (dx, dy) of the pupils; brow: (inner y, outer y,
# arch) in px from the brow line (negative = higher); brow2: a different (inner y, outer y, arch) for the right brow (unsure);
# mouth: (kind, curve, open, shift) with kind smile | open | o | flat | wavy.
EXPRESSIONS = {
    "calm":      dict(open=1.0,  lid=0.00, tilt=0,  pupil=9.5,  look=(0, 1),   brow=(-2, 0, -3),   mouth=("smile", 0.35, 0.0, 0)),
    "happy":     dict(open=1.0,  lid=0.00, tilt=0,  pupil=10.5, look=(0, 0),   brow=(-9, -5, -6),  mouth=("open", 1.0, 0.55, 0)),
    "sad":       dict(open=0.95, lid=0.30, tilt=-9, pupil=9.5,  look=(0, 5),   brow=(-8, 7, -1),   mouth=("smile", -0.9, 0.0, 0)),
    "angry":     dict(open=0.95, lid=0.34, tilt=11, pupil=8.5,  look=(0, 1),   brow=(8, -6, 0),    mouth=("flat", -0.35, 0.0, 0)),
    "surprised": dict(open=1.18, lid=0.00, tilt=0,  pupil=6.5,  look=(0, 0),   brow=(-17, -17, -6), mouth=("o", 0.0, 1.0, 0)),
    "tired":     dict(open=0.9,  lid=0.52, tilt=0,  pupil=8.5,  look=(0, 3),   brow=(2, 5, -1),    mouth=("flat", -0.15, 0.0, 0)),
    "unsure":    dict(open=1.0,  lid=0.10, tilt=0,  pupil=9.0,  look=(6, -2),  brow=(-7, -4, -4),  brow2=(2, 3, -1), mouth=("wavy", 0.0, 0.0, 5)),
    "proud":     dict(open=1.0,  lid=0.30, tilt=0,  pupil=9.5,  look=(0, -2),  brow=(-8, -5, -5),  mouth=("smile", 1.0, 0.0, 0)),
}
ORDER = list(EXPRESSIONS)

EYE_DX, EYE_Y, EYE_R = 29.0, -4.0, 24.0
BROW_Y = -34.0
MOUTH_Y = 33.0


def _eye(c, sx, e, gaze, blink, ex=None, xs=1.0):
    ex, ey = (sx * EYE_DX if ex is None else ex), EYE_Y
    c.save()
    c.translate(ex, ey)
    c.scale(xs, 1.0)                                   # foreshortening when the head is turned
    c.translate(-ex, -ey)
    op = max(0.06, e["open"] * blink)
    c.save()
    c.translate(ex, ey)
    c.scale(1, op)
    c.arc(0, 0, EYE_R, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.save()
    c.clip()
    # grey shading under the upper lid (the master's soft grey on the top of the eye) and, when the lid is lowered, the lid itself
    cover = e["lid"] * 2 * EYE_R * op
    tl = e["tilt"] / 2
    yl_l = top_ = ey - EYE_R * op + cover + (tl if sx > 0 else -tl)        # the lid line's height at the left and right ends
    yl_r = ey - EYE_R * op + cover + (tl if sx < 0 else -tl)               # (tilt > 0: the inner end is lower)
    top = ey - EYE_R * op
    c.new_path()
    c.move_to(ex - EYE_R - 2, top - 4)
    c.line_to(ex + EYE_R + 2, top - 4)
    c.line_to(ex + EYE_R + 2, yl_r)
    c.line_to(ex - EYE_R - 2, yl_l)
    c.close_path()
    c.set_source_rgb(*LID_GREY)
    c.fill()
    # the soft shade at the top of an open eye
    c.save()
    c.translate(ex, ey - 3 * op)
    c.scale(1, op)
    c.arc(0, 0, EYE_R, math.pi * 1.1, math.pi * 1.9)
    c.restore()
    c.set_source_rgba(0.8, 0.8, 0.83, 0.9)
    c.set_line_width(7)
    c.stroke()
    # pupil and highlight
    px = ex + e["look"][0] + gaze[0] * 2.5
    py = ey + e["look"][1] * op + gaze[1] * 2.5
    pr = e["pupil"]
    c.save()
    c.translate(px, py)
    c.scale(1, min(1.0, 0.35 + op * 0.65))
    c.arc(0, 0, pr, 0, 2 * math.pi)
    c.set_source_rgb(*LINE)
    c.fill()
    c.arc(pr * 0.35, -pr * 0.38, max(2.0, pr * 0.32), 0, 2 * math.pi)
    c.set_source_rgb(1, 1, 1)
    c.fill()
    c.restore()
    c.restore()
    # outline, and the lid line when the lid is down
    c.save()
    c.translate(ex, ey)
    c.scale(1, op)
    c.arc(0, 0, EYE_R, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*LINE)
    c.set_line_width(3.4)
    c.stroke()
    if e["lid"] > 0.05 or op < 0.4:
        c.set_line_width(4)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        if op >= 0.4:
            c.move_to(ex - EYE_R + 1, yl_l)
            c.line_to(ex + EYE_R - 1, yl_r)
        else:
            c.move_to(ex - EYE_R + 1, ey)
            c.line_to(ex + EYE_R - 1, ey)
        c.stroke()
    c.restore()


def _brow(c, sx, b):
    inner_y, outer_y, arch = b
    p0 = (sx * 9, BROW_Y + inner_y)
    p1 = (sx * 45, BROW_Y + outer_y)
    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 + arch)
    c.set_source_rgb(*LINE)
    c.set_line_width(5)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(*p0)
    quad(c, p0, mid, p1)
    c.stroke()


def _mouth(c, m):
    kind, curve, op, shift = m
    y = MOUTH_Y
    c.set_source_rgb(*LINE)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    if kind == "smile":
        w = 14 + 5 * abs(curve)
        c.set_line_width(4)
        c.move_to(-w, y)
        quad(c, (-w, y), (0, y + curve * 15), (w, y))
        c.stroke()
    elif kind == "flat":
        w = 13
        c.set_line_width(4)
        c.move_to(-w, y + 3)
        quad(c, (-w, y + 3), (0, y + 3 + curve * 12), (w, y + 3))
        c.stroke()
    elif kind == "wavy":
        c.set_line_width(4)
        c.move_to(-16 + shift, y + 2)
        c.curve_to(-8 + shift, y - 5, 0 + shift, y + 9, 8 + shift, y + 1)
        c.curve_to(11 + shift, y - 1, 14 + shift, y - 2, 17 + shift, y - 3)
        c.stroke()
    elif kind == "o":
        c.save()
        c.translate(0, y + 8)
        c.scale(1, 1.25)
        c.arc(0, 0, 9, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(*MOUTH_IN)
        c.fill_preserve()
        c.set_source_rgb(*LINE)
        c.set_line_width(3.5)
        c.stroke()
    else:                                                    # open smile: a dark D with a tongue
        w = 19
        c.move_to(-w, y)
        quad(c, (-w, y), (0, y + 4), (w, y))
        quad(c, (w, y), (0, y + 8 + 32 * op), (-w, y))
        c.close_path()
        c.set_source_rgb(*MOUTH_IN)
        c.fill_preserve()
        c.set_source_rgb(*LINE)
        c.set_line_width(3.8)
        c.stroke()
        c.save()
        c.move_to(-w + 3, y + 3)
        quad(c, (-w + 3, y + 3), (0, y + 4), (w - 3, y + 3))
        quad(c, (w - 3, y + 3), (0, y + 8 + 32 * op), (-w + 3, y + 3))
        c.close_path()
        c.clip()
        c.arc(0, y + 8 + 28 * op, 10, 0, 2 * math.pi)
        c.set_source_rgb(0.86, 0.45, 0.46)
        c.fill()
        c.restore()


def _bun(c, col):
    """The master's identity detail: a hair bun sitting on top of the plain white head (no hair band across the head)."""
    from . import characters as ch
    c.save()
    c.translate(-26, -R - 6)
    c.rotate(-0.35)
    c.arc(0, 0, 25, 0, 2 * math.pi)
    c.set_source_rgb(*ch.rgb(col))
    c.fill_preserve()
    c.set_source_rgb(*LINE)
    c.set_line_width(4.5)
    c.stroke()
    c.set_line_width(3)
    c.set_source_rgba(0.07, 0.07, 0.07, 0.7)
    for k in (-1, 0, 1):
        c.arc(k * 9, 0, 20, -1.1, 1.1)
        c.stroke()
    c.restore()


def eye_layout(angle: str) -> list:
    """The visible eyes for a head angle: [(sx, centre x, x-scale)] in head units (the face, the glasses and the brows all use the same layout)."""
    yaw = math.radians(ANGLES[angle])
    if yaw == 0:
        return [(-1, -EYE_DX, 1.0), (1, EYE_DX, 1.0)]
    if abs(ANGLES[angle]) > 45:
        side = 1 if yaw > 0 else -1
        return [(-side, side * 0.70 * R_FACE, 0.78)]
    a0 = math.asin(EYE_DX / R_FACE)
    out = []
    for sx in (-1, 1):
        a = sx * a0 + yaw
        if math.cos(a) > 0.12:
            out.append((sx, R_FACE * math.sin(a), max(0.3, math.cos(a))))
    return out


def draw_glasses_angle(c, angle: str):
    """Round glasses drawn by the KIT at any head angle: a lens round each visible eye, the bridge between two lenses and a temple arm to the
    head's edge (a character whose look has glasses gets them from here, so they follow every head turn)."""
    lay = eye_layout(angle)
    c.set_line_width(4.2)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for _, x, xs in lay:
        c.save()
        c.translate(x, EYE_Y)
        c.scale(xs, 1.0)
        c.arc(0, 0, EYE_R + 6, 0, 2 * math.pi)
        c.set_source_rgba(0.75, 0.88, 1.0, 0.16)
        c.fill_preserve()
        c.restore()
        c.set_source_rgb(0.1, 0.1, 0.1)
        c.save()
        c.translate(x, EYE_Y)
        c.scale(xs, 1.0)
        c.arc(0, 0, EYE_R + 6, 0, 2 * math.pi)
        c.restore()
        c.stroke()
    if len(lay) == 2:
        x0, x1 = lay[0][1] + (EYE_R + 6) * lay[0][2], lay[1][1] - (EYE_R + 6) * lay[1][2]
        c.move_to(x0, EYE_Y - 2)
        c.curve_to(x0 + (x1 - x0) / 3, EYE_Y - 8, x0 + 2 * (x1 - x0) / 3, EYE_Y - 8, x1, EYE_Y - 2)
        c.stroke()
    for _, x, xs in lay:                              # temple arms toward the head's edge (the far side in a turned head)
        edge = (x / abs(x) if x else 1) * (R_FACE - 3)
        c.move_to(x + (EYE_R + 6) * xs * (1 if x > 0 else -1), EYE_Y - 2)
        c.line_to(edge, EYE_Y - 8)
        c.stroke()


def draw_face_features(c, expression: str, blink: float = 1.0, gaze=(0.0, 0.0), angle: str = "front", glasses: bool = False, brow_lift: float = 0.0):
    """Only the eyes, brows and mouth of an expression at the head's origin (head radius rig.R), at a head angle: for the pose-sheet kit, whose poses
    carry a BLANK head. Same drawing as draw_face_v3, so the face is the one v3 face everywhere. `glasses`: the kit draws them on top."""
    _face_features(c, expression, blink, gaze, angle, brow_lift)
    if glasses:
        draw_glasses_angle(c, angle)


def _face_features(c, expression: str, blink: float = 1.0, gaze=(0.0, 0.0), angle: str = "front", brow_lift: float = 0.0):
    e = EXPRESSIONS[expression]
    if brow_lift:                                       # an eyebrow raise on top of the expression (positive = up): both brows, any angle
        e = dict(e, brow=_lift(e["brow"], brow_lift), **({"brow2": _lift(e["brow2"], brow_lift)} if "brow2" in e else {}))
    yaw = math.radians(ANGLES[angle])
    if yaw == 0:
        for sx in (-1, 1):
            _eye(c, sx, e, gaze, blink)
        _brow(c, -1, e["brow"])
        _brow(c, 1, e.get("brow2", e["brow"]))
        _mouth(c, e["mouth"])
        return
    if abs(ANGLES[angle]) > 45:                         # a side view: a readable profile (eye, brow, a mouth that notches the outline)
        side = 1 if yaw > 0 else -1
        ex = side * 0.70 * R_FACE
        _eye(c, -side, e, gaze, blink, ex=ex, xs=0.78)
        b = e["brow"]
        _brow_xy(c, b, ex + side * 13, ex - side * 15)
        mx = side * 0.95 * R_FACE
        c.save()
        c.arc(mx, MOUTH_Y + 3, 11, 0, 2 * math.pi)        # the notch: the head outline is cut where the mouth meets it
        c.set_source_rgb(1, 1, 1)
        c.fill()
        c.translate(mx - side * 7, MOUTH_Y)
        c.scale(0.78, 1.5)                                # 1.5x larger so the profile mouth reads at phone size
        c.translate(0, -MOUTH_Y)
        _mouth(c, e["mouth"])
        c.restore()
        return
    # a turned head (3/4): the features sit on a sphere (radius R_FACE) and are rotated by the yaw; width shrinks with the foreshortening
    a0 = math.asin(EYE_DX / R_FACE)
    for sx in (-1, 1):
        a = sx * a0 + yaw
        if math.cos(a) > 0.12:
            _eye(c, sx, e, gaze, blink, ex=R_FACE * math.sin(a), xs=max(0.3, math.cos(a)))
    for sx in (-1, 1):
        ai, ao = sx * math.asin(9 / R_FACE) + yaw, sx * math.asin(45 / R_FACE) + yaw
        if math.cos(ai) > 0.12:
            b = e["brow"] if (sx < 0 or "brow2" not in e) else e["brow2"]
            _brow_xy(c, b, R_FACE * math.sin(ai), R_FACE * math.sin(max(-1.3, min(1.3, ao))))
    c.save()
    c.translate(R_FACE * math.sin(yaw), 0)
    c.scale(max(0.4, math.cos(yaw)), 1.0)
    _mouth(c, e["mouth"])
    c.restore()


def _lift(b, amount):
    return (b[0] - amount, b[1] - amount, b[2])


def _brow_xy(c, b, x_in, x_out):
    inner_y, outer_y, arch = b
    p0, p1 = (x_in, BROW_Y + inner_y), (x_out, BROW_Y + outer_y)
    mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 + arch)
    c.set_source_rgb(*LINE)
    c.set_line_width(5)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(*p0)
    quad(c, p0, mid, p1)
    c.stroke()


# head angles in degrees of yaw (positive = facing right): the 5 angles of the pose-sheet kit
ANGLES = {"front": 0.0, "3q_right": 20.0, "3q_left": -20.0, "side_right": 70.0, "side_left": -70.0}
R_FACE = 74.0


def bun_spec(angle: str) -> tuple:
    """Where the hair bun sits for a head angle, in head radii from the head centre: (x, y, radius, behind_the_head). Front: on top, a little
    to the left (the master's); turned: it stays at the BACK of the head, so on the side opposite the face; in a side view it is behind
    the head."""
    yaw = ANGLES[angle]
    if yaw == 0:
        return (-0.45, -1.08, 0.37, False)
    side = 1 if yaw > 0 else -1                        # facing side
    if abs(yaw) < 45:
        return (-side * 0.62, -1.02, 0.37, False)
    return (-side * 0.98, -0.78, 0.37, True)


def draw_bun(c, angle: str, col: str):
    """The bun at the head origin (head radius 74 units), by head angle: a round knot with curved ridge lines."""
    bx, by, br, _ = bun_spec(angle)
    r = br * R
    c.save()
    c.translate(bx * R, by * R)
    c.rotate(-0.35 if bx <= 0 else 0.35)
    c.arc(0, 0, r, 0, 2 * math.pi)
    rr, gg, bb = [int(col[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c.set_source_rgb(rr, gg, bb)
    c.fill_preserve()
    c.set_source_rgb(*LINE)
    c.set_line_width(4.0)
    c.stroke()
    c.set_line_width(2.6)
    c.set_source_rgba(0.07, 0.07, 0.07, 0.7)
    for k in (-1, 0, 1):
        c.arc(k * r * 0.36, 0, r * 0.8, -1.1, 1.1)
        c.stroke()
    c.restore()


def draw_face_v3(c, P, spec, expr_index=None):
    """The v3 face at the head's origin (head radius rig.R): the head, the identity detail (hair/headgear/glasses via characters.py)
    and the expression's eyes, brows and mouth. expr_index: the expression (an index into ORDER); None = the rig's ex_b channel."""
    from . import characters as ch
    i = int(round(min(max(P.get("ex_b", 0.0) if expr_index is None else expr_index, 0), len(ORDER) - 1)))
    e = EXPRESSIONS[ORDER[i]]
    hair, hg, acc = spec["hair"], spec["headgear"]["type"], spec["accessories"]
    blink = P.get("blink", 1.0)
    if hair["type"] == "long":
        ch.draw_long_hair_back(c, hair["colour"])
    c.arc(0, 0, R, 0, 2 * math.pi)
    c.set_source(ch._head_gradient(spec["skin_tone"]))
    c.fill_preserve()
    c.set_source_rgb(*LINE)
    c.set_line_width(5)
    c.stroke()
    if "pencil" in acc:
        ch.draw_pencil(c)
    if hg == "none":
        (_bun if hair["type"] == "bun" else ch.HAIR_TOP.get(hair["type"], lambda c_, col: None))(c, hair["colour"])
    gaze = (P.get("px", 0.0) + 0.7, P.get("py", 0.0) - 0.6)       # only a change from the default gaze moves the pupils
    for sx in (-1, 1):
        _eye(c, sx, e, gaze, blink)
    _brow(c, -1, e["brow"])
    _brow(c, 1, e.get("brow2", e["brow"]))
    _mouth(c, e["mouth"])
    if "glasses" in acc:
        ch.draw_glasses(c)
    col = spec["headgear"]["colour"]
    tufts = hair["colour"] if hair["type"] != "none" else None
    if hg == "hard_hat":
        ch.draw_hardhat(c, col, ch._ridge(col), tufts)
    elif hg == "cap":
        ch.draw_cap(c, col, tufts)
    elif hg == "beanie":
        ch.draw_beanie(c, col, tufts)


# ---------------------------------------------------------------- body parts
def draw_torso(c, hip, neck, lw):
    """A slim white torso with a black outline, from the neck down to the hips (a long rounded shape, like the master's)."""
    dx, dy = neck[0] - hip[0], neck[1] - hip[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n                           # up the torso
    nx, ny = -uy, ux                                  # across it
    half_top, half_bot = 15.0, 13.0
    top = (neck[0] + ux * 2, neck[1] + uy * 2)
    pts = [(top[0] - nx * half_top, top[1] - ny * half_top), (top[0] + nx * half_top, top[1] + ny * half_top),
           (hip[0] + nx * half_bot, hip[1] + ny * half_bot), (hip[0] - nx * half_bot, hip[1] - ny * half_bot)]
    c.new_path()
    c.move_to(*pts[0])
    quad(c, pts[0], (top[0] + ux * 8, top[1] + uy * 8), pts[1])
    c.line_to(*pts[2])
    quad(c, pts[2], (hip[0] - ux * 6, hip[1] - uy * 6), pts[3])
    c.close_path()
    c.set_source_rgb(1, 1, 1)
    c.fill_preserve()
    c.set_source_rgb(*LINE)
    c.set_line_width(lw)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()


def draw_foot(c, ankle, side, length):
    """A black foot: a small solid rounded shape pointing outward (the master's black shoes)."""
    c.save()
    c.translate(ankle[0] + side * length * 0.45, ankle[1] + 2)
    c.scale(length * 0.7, 8)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*LINE)
    c.fill()


def mitten(c, wrist, fore, inward, pose, lw):
    """A white outlined mitten hand (the master's), in hand coordinates: the forearm runs along +y from the wrist and the thumb is on
    the `inward` side. Poses: open (a mitten with a thumb), point (one finger out), fist (a rounder closed mitten), grip (a big
    mitten that wraps a held object), wave (the mitten with the fingers spread up), typing (a flat mitten with finger bumps)."""
    ang = math.atan2(fore[1], fore[0]) - math.pi / 2
    c.save()
    c.translate(*wrist)
    c.rotate(ang)
    c.scale(inward, 1.0)
    S = 2.35
    c.scale(S, S)
    c.set_line_width(lw / S)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_cap(cairo.LINE_CAP_ROUND)

    def blob(w, h, thumb=True, cy=None):
        cy = h / 2 + 1 if cy is None else cy
        c.new_path()
        c.save()
        c.translate(0, cy)
        c.scale(w, h / 2)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(*LINE)
        c.stroke()
        if thumb:
            c.new_path()
            c.save()
            c.translate(w * 0.85, cy - h * 0.12)
            c.rotate(0.5)
            c.scale(w * 0.42, h * 0.26)
            c.arc(0, 0, 1, 0, 2 * math.pi)
            c.restore()
            c.set_source_rgb(1, 1, 1)
            c.fill_preserve()
            c.set_source_rgb(*LINE)
            c.stroke()

    if pose == "point":
        blob(4.6, 11.0, thumb=False)
        c.new_path()
        c.set_source_rgb(*LINE)
        c.set_line_width(lw / S * 2.2)
        c.move_to(-0.5, 10.0)
        c.line_to(-0.5, 25.0)
        c.stroke()
        c.set_source_rgb(1, 1, 1)
        c.set_line_width(lw / S * 0.9)
        c.move_to(-0.5, 10.5)
        c.line_to(-0.5, 25.0)
        c.stroke()
    elif pose == "fist":
        blob(6.0, 10.0, thumb=True)
    elif pose == "grip":
        blob(8.0, 12.0, thumb=True)
    elif pose == "wave":
        blob(5.8, 15.0, thumb=True)
    elif pose == "typing":
        blob(7.0, 7.0, thumb=False)
    else:
        blob(4.8, 12.5, thumb=True)
    c.restore()
