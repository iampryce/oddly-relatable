"""Auto-framing and the crop check (plain code, no AI). Every panel is framed so its actors FILL it with a margin and are
never cropped: the camera is fitted to the box the actors really occupy over the whole video (every pose: standing, sitting,
lying, jumping, arms out, leaning), not to a guess.

Units: an actor's pose is in SCENE units (floor at FLOOR = 800, a standing figure about 430 tall); the stage a camera looks at
is 1080 x 960 STAGE units, with stage = scene * SC (1.2) about the floor line (sets.zoom). A camera is
{"zoom", "x", "y", "fit"} as scene._placement reads it.

actor_box(P, spec)          the box one actor occupies in a pose P (a Rig sampled at t), scene units
panel_boxes(actors, secs)   that box at every sample time, for every actor, in stage units
auto_camera(...)            the camera that frames them (largest zoom that still shows every box with the margin)
crop_report(panel, w, h)    every (time, actor) whose box leaves the panel's rectangle under the panel's camera
Used by the compiler (to frame panels and to flag an explicit camera that crops) and by the random-story test."""
from __future__ import annotations

import math

from .draw import FLOOR, FS, SC
from .sets import SETS, STAGE_H, STAGE_W, set_id

SAMPLE_DT = 0.2
MARGIN = 0.10                 # free space around the actors, as a fraction of the box
ZOOM_MAX = 1.9                # beyond this the backgrounds get soft and the actors huge
SIDE_ZOOM_MIN = 1.6           # a half-width (side by side) panel is only allowed when it can be framed this tight
# How far hair and headwear reach above the head's centre (scene units), MEASURED from the drawing (head circle: 74). Headwear
# covers the hair; without headwear the hair shape decides. Anything not listed is a plain head (77).
HEAD_TOP = {"headgear": {"hard_hat": 106, "cap": 94, "beanie": 115}, "hair": {"bun": 114, "curly": 100, "messy": 102}}
HEAD_TOP_PLAIN = 77
HEAD_MARGIN = 18              # head bob (hdy), shoulder shrug (sh) and the tilt of the head
HEAD_HALF_WIDTH = 100         # half width of the head, a hat brim or hair shape and the body around the actor's x


def head_top(spec: dict) -> float:
    """Scene units from the head's centre up to the top of the hair or headwear (the line body draws its head 6 % larger)."""
    hg = (spec.get("headgear") or {}).get("type")
    v = HEAD_TOP["headgear"][hg] if hg in HEAD_TOP["headgear"] else HEAD_TOP["hair"].get((spec.get("hair") or {}).get("type"), HEAD_TOP_PLAIN)
    return v * 1.06 if spec.get("body_style") == "line" else v


def actor_box(P: dict, spec: dict) -> tuple:
    """(x0, y0, x1, y1) in scene units for an actor in pose P (a rig sample)."""
    hs = float(spec["body"]["height"])
    x, cr, lift, lie, lean = P["x"], P["crouch"], P.get("lift", 0.0), P.get("lie", 0.0), P.get("lean", 0.0)
    head_c = FLOOR - 237 * hs - 80 + cr * 60 * hs + lift + min(0.0, P.get("hdy", 0.0)) + min(0.0, P.get("sh", 0.0))
    top_stand = head_c - head_top(spec) - HEAD_MARGIN                       # the hair or headwear, not just the head circle
    top_lie = FLOOR - 255 + lift
    top = (1 - lie) * top_stand + lie * top_lie
    hw = HEAD_HALF_WIDTH + (8.0 if head_top(spec) > HEAD_TOP_PLAIN else 0.0) + 100.0 * abs(math.sin(lean))
    if P.get("hw", 0.0) > 0.3:      # a hand reaching out (point, wave, hands up): include it
        hw = max(hw, abs(P["hlx"] - x) + 22, abs(P["hrx"] - x) + 22)
    x0, x1 = x - hw, x + hw
    if lie > 0.02:                  # lying: head to one side, legs to the other (the figure turns about the hips)
        x0 = min(x0, x - (95 + 190 * lie))
        x1 = max(x1, x + (95 + 90 * lie))
    return x0, top, x1, FLOOR + 12 + 14   # + shoes and the shadow


def to_stage(box: tuple, floor_y: float) -> tuple:
    x0, y0, x1, y1 = box
    f = lambda x: 540 + (x - 500) * SC
    g = lambda y: floor_y + (y - FLOOR) * SC
    return f(x0), g(y0), f(x1), g(y1)


_CHANNELS = ("x", "crouch", "lift", "lie", "lean", "hw", "hlx", "hrx", "hdy", "sh")


def panel_boxes(actors: list, seconds: float, floor_y: float, dt: float = SAMPLE_DT) -> list:
    """[(t, actor id, stage box)] for every actor at every sample time (only the channels that decide the box are read)."""
    out, n = [], max(1, int(math.ceil(seconds / dt)))
    for i in range(n + 1):
        t = min(seconds, i * dt)
        for a in actors:
            T = a["rig"].T
            out.append((t, a["id"], to_stage(actor_box({k: T[k](t) for k in _CHANNELS}, a["spec"]), floor_y)))
    return out


def _view(w: float, h: float, fit: str, zoom: float) -> tuple:
    """(scale, visible stage width, visible stage height) of a w x h panel at this zoom and fit."""
    s = (w / STAGE_W if fit == "width" else max(w / STAGE_W, h / STAGE_H)) * zoom
    return s, w / s, h / s


def default_fit(w: float, h: float) -> str:
    return "width" if h / w > STAGE_H / STAGE_W + 1e-6 else "cover"


def _fits(boxes: list, cam: dict, w: float, h: float, floor_y: float, slack: float = 0.0) -> bool:
    from .scene import _placement
    place = _placement(cam, w, h, floor_y)
    if place is None:
        s, tx, ty = 1.0, 0.0, 0.0
    else:
        s, tx, ty = place
    for _t, _a, (x0, y0, x1, y1) in boxes:
        if x0 * s + tx < -slack or x1 * s + tx > w + slack or y0 * s + ty < -slack or y1 * s + ty > h + slack:
            return False
    return True


def auto_camera(actors: list, seconds: float, w: float, h: float, floor_y: float, zoom_min: float = 1.0,
                zoom_max: float = ZOOM_MAX, extras: list | None = None) -> tuple:
    """-> (camera dict, framed): the tightest zoom (<= zoom_max) that shows every actor box with the margin; framed is False
    when even zoom_min cannot show them all (then the compiler flags it). extras are scene-unit boxes (x0, y0, x1, y1) of the
    furniture and objects the actors use: framed too when that is possible (so a desk is not cut in half), but never at the cost
    of cropping an actor."""
    if not actors:
        return {"zoom": 1.0}, True
    boxes = panel_boxes(actors, seconds, floor_y)
    soft = [("", "", to_stage(e, floor_y)) for e in extras or []]
    first = None
    for group in ((boxes + soft, boxes) if soft else (boxes,)):
        cam, ok = _fit(boxes, group, w, h, floor_y, zoom_min, zoom_max)
        first = first or (cam, ok)
        if ok:
            return cam, True
    return first


def _fit(hard: list, framed: list, w: float, h: float, floor_y: float, zoom_min: float, zoom_max: float) -> tuple:
    bx0 = min(b[2][0] for b in framed)
    bx1 = max(b[2][2] for b in framed)
    by0 = min(b[2][1] for b in framed)
    by1 = max(b[2][3] for b in framed)
    fit = default_fit(w, h)
    bw, bh = (bx1 - bx0) * (1 + 2 * MARGIN), (by1 - by0) * (1 + 2 * MARGIN)
    _, vw1, vh1 = _view(w, h, fit, 1.0)
    z = min(zoom_max, vw1 / bw, vh1 / bh)
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    while True:
        z = max(z, zoom_min)
        cam = {"zoom": round(z, 3), "x": round(cx, 1), "fit": fit}
        if fit == "cover":
            cam["y"] = round(cy, 1)
        if _fits(hard, cam, w, h, floor_y):
            return cam, True
        if z <= zoom_min + 1e-9:
            return cam, False
        z *= 0.96


def camera_at(cam, t: float):
    """The static camera dict at time t: a camera with a "track" (keyframes [{"t", "zoom", "x", "y"?}], linear between) is
    evaluated, any other camera is returned as it is."""
    if not cam or "track" not in cam:
        return cam
    tr = cam["track"]
    if t <= tr[0]["t"]:
        k = tr[0]
    elif t >= tr[-1]["t"]:
        k = tr[-1]
    else:
        lo, hi = 0, len(tr) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if tr[mid]["t"] <= t:
                lo = mid
            else:
                hi = mid
        a, b = tr[lo], tr[hi]
        u = (t - a["t"]) / max(b["t"] - a["t"], 1e-9)
        k = {key: a[key] + (b[key] - a[key]) * u for key in ("zoom", "x", "y") if key in a and key in b}
    out = {"fit": cam.get("fit"), **{key: k[key] for key in ("zoom", "x", "y") if key in k}}
    return out


def _placement_for(cam, w, h, floor_y, t):
    from .scene import _placement
    return _placement(camera_at(cam, t), w, h, floor_y)


def crop_report(panel: dict, w: float, h: float, seconds: float) -> list:
    """Every (t, actor id, overshoot px) where an actor's box leaves the panel under the panel's own camera (a moving camera is
    evaluated at each sample time)."""
    floor_y = SETS[set_id(panel["set"])]["floor_y"]
    bad = []
    for t, aid, (x0, y0, x1, y1) in panel_boxes(panel["actors"], seconds, floor_y):
        place = _placement_for(panel.get("camera"), w, h, floor_y, t)
        s, tx, ty = place if place is not None else (1.0, 0.0, 0.0)
        over = max(-(x0 * s + tx), x1 * s + tx - w, -(y0 * s + ty), y1 * s + ty - h)
        if over > 0.5:
            bad.append((round(t, 2), aid, round(over, 1)))
    return bad


TRACK_DT = 0.2
ZOOM_TRACK_MAX = 2.4


def auto_track(actors: list, seconds: float, w: float, h: float, floor_y: float, extras: list | None = None,
               height_frac: float = 0.55, zoom_max: float = ZOOM_TRACK_MAX) -> tuple:
    """A camera that FOLLOWS the action: -> (camera dict with a "track", framed). One actor is framed so the figure fills about
    height_frac of the panel's height; several actors are all kept fully in view, as large as possible. The zoom and the centre are
    smoothed (no jerks) but never let an actor leave the frame, and the furniture near an actor is framed with them when it fits.
    extras: scene-unit boxes (x0, y0, x1, y1) of furniture / objects, used while an actor is near them."""
    if not actors:
        return {"zoom": 1.0}, True
    fit = default_fit(w, h)
    s1, vw1, vh1 = _view(w, h, fit, 1.0)
    n = max(1, int(math.ceil(seconds / TRACK_DT)))
    ts = [min(seconds, i * TRACK_DT) for i in range(n + 1)]
    per_t, ref_h = [], 0.0
    ex_st = [to_stage(e, floor_y) for e in (extras or [])]
    for t in ts:
        boxes = [to_stage(actor_box({k: a["rig"].T[k](t) for k in _CHANNELS}, a["spec"]), floor_y) for a in actors]
        ux0, uy0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        ux1, uy1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        ref_h = max(ref_h, max(b[3] - b[1] for b in boxes))
        near = [e for e in ex_st if e[2] > ux0 - 120 and e[0] < ux1 + 120]            # furniture within reach of an actor
        fx0, fy0 = min([ux0] + [e[0] for e in near]), min([uy0] + [e[1] for e in near])
        fx1, fy1 = max([ux1] + [e[2] for e in near]), max([uy1] + [e[3] for e in near])
        per_t.append((ux0, uy0, ux1, uy1, fx0, fy0, fx1, fy1))
    single = len(actors) == 1
    z_h = height_frac * h / (s1 * ref_h) if single else height_frac * 1.5 * h / (s1 * ref_h)

    def zoom_for(box):
        bw, bh = (box[2] - box[0]) * (1 + 2 * MARGIN), (box[3] - box[1]) * (1 + 2 * MARGIN)
        return max(1.0, min(zoom_max, z_h, vw1 / bw, vh1 / bh))
    # the zoom each moment can take: frame the furniture near the actor too when that keeps the character at least 85 % of its
    # target size, otherwise the actor alone
    z_raw, cx_raw, cy_raw = [], [], []
    for u in per_t:
        za, zw = zoom_for(u[:4]), zoom_for(u[4:])
        if zw >= 0.85 * min(z_h, za):
            z_raw.append(min(zw, za))
            cx_raw.append((u[4] + u[6]) / 2)
            cy_raw.append((u[5] + u[7]) / 2)
        else:
            z_raw.append(za)
            cx_raw.append((u[0] + u[2]) / 2)
            cy_raw.append((u[1] + u[3]) / 2)

    def window(vals, r, fn):
        return [fn(vals[max(0, i - r): i + r + 1]) for i in range(len(vals))]
    r_min, r_avg = int(0.6 / TRACK_DT), int(0.4 / TRACK_DT)
    zs = window(window(z_raw, r_min, min), r_avg, lambda v: sum(v) / len(v))        # never above what a neighbour allows
    zs = [max(1.0, z) for z in zs]
    cx = window(cx_raw, int(0.5 / TRACK_DT), lambda v: sum(v) / len(v))
    cy = window(cy_raw, int(0.5 / TRACK_DT), lambda v: sum(v) / len(v))
    track = []
    for i, t in enumerate(ts):
        u = per_t[i]
        vwz, vhz = vw1 / zs[i], vh1 / zs[i]
        mx = 0.03 * vwz
        lo, hi = u[2] + mx - vwz / 2, u[0] - mx + vwz / 2                           # centres that keep the actors inside
        x = min(max(cx[i], min(lo, hi)), max(lo, hi)) if lo <= hi else (u[0] + u[2]) / 2
        k = {"t": round(t, 3), "zoom": round(zs[i], 4), "x": round(x, 1)}
        if fit == "cover":
            ylo, yhi = u[3] + 0.03 * vhz - vhz / 2, u[1] - 0.03 * vhz + vhz / 2
            k["y"] = round(min(max(cy[i], min(ylo, yhi)), max(ylo, yhi)) if ylo <= yhi else (u[1] + u[3]) / 2, 1)
        track.append(k)
    cam = {"fit": fit, "zoom": round(min(zs), 3), "x": track[0]["x"], "track": track}
    if fit == "cover":
        cam["y"] = track[0]["y"]
    framed = _track_fits(actors, cam, seconds, w, h, floor_y)
    return cam, framed


def _track_fits(actors, cam, seconds, w, h, floor_y) -> bool:
    for t, _a, (x0, y0, x1, y1) in panel_boxes(actors, seconds, floor_y):
        place = _placement_for(cam, w, h, floor_y, t)
        s, tx, ty = place if place is not None else (1.0, 0.0, 0.0)
        if x0 * s + tx < -0.5 or x1 * s + tx > w + 0.5 or y0 * s + ty < -0.5 or y1 * s + ty > h + 0.5:
            return False
    return True
