"""Rig basics shared by every character (from anim.py v6, unchanged maths): limb lengths, two-bone IK, blinks and the
per-frame pose (walk cycle from the x speed). The default channels every character rig has are FACE0 + BODY0 (+ x,
tool, bub); characters.py draws a pose, actions.py writes keyframes on these channels."""
import math

from .timeline import clamp

R = 74  # head radius
ARM = 86
LEG = 64

FACE0 = dict(eye=1.0, brow=0.0, brow_y=0.0, mc=0.4, mo=0.0, px=-0.7, py=0.6, happy=0.0)
BODY0 = dict(crouch=0.0, lean=0.0, sh=0.0, htilt=0.0, hdy=0.0, shake=0.0,
             hw=0.0, hlx=0.0, hly=0.0, hrx=0.0, hry=0.0)
# Extra channels (all default 0 = no effect, so older scenes draw exactly as before; draw_char reads them with .get):
#   lift  whole figure moved up (negative) / down by this many scene units (jump, lying on a bed)
#   run   0..1 bigger stride, higher feet, bent swinging arms
#   lie   0..1 the whole figure rotates onto its back (about the hips)
#   ex_a, ex_b, exmix  expression head images of a cut-out character: draw head ex_a fading into head ex_b as exmix goes 0 -> 1
#   zzz   0..1 sleeping Zs by the head;  tear  0..1 tears running down the cheeks
BODY_EXTRA = dict(lift=0.0, run=0.0, lie=0.0, zzz=0.0, tear=0.0, ex_a=0.0, ex_b=0.0, exmix=1.0, hpl=0.0, hpr=0.0)
HAND_POSES = ("open", "point", "fist", "grip", "wave", "typing")   # channels hpl / hpr index this list (line-body characters)
BODY0 = {**BODY0, **BODY_EXTRA}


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


def blink(t, times):
    for b in times:
        d = abs(t - b)
        if d < 0.09:
            return 0.05 + d / 0.09 * 0.95
    return 1.0


def auto_blinks(seconds: float, seed: int) -> list[float]:
    """Natural blink times for a character (every 2.8-4.6 s, deterministic per seed)."""
    import random
    rnd = random.Random(seed)
    t, out = rnd.uniform(1.2, 2.6), []
    while t < seconds:
        out.append(round(t, 2))
        t += rnd.uniform(2.8, 4.6)
    return out


def pose(R_, t, blinks):
    P = R_(t)
    xa, xb = R_.T['x'](t - 0.04), R_.T['x'](t + 0.04)
    P['walk'] = clamp(abs(xb - xa) / 0.08 / 220, 0, 1)
    P['wph'] = P['x'] * 0.07
    P['eye'] *= blink(t, blinks)
    return P
