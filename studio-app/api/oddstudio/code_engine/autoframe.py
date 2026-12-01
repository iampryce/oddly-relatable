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
    """Scene units from the head's centre up to the top of the hair or headwear."""
    hg = (spec.get("headgear") or {}).get("type")
    if hg in HEAD_TOP["headgear"]:
        return HEAD_TOP["headgear"][hg]
    return HEAD_TOP["hair"].get((spec.get("hair") or {}).get("type"), HEAD_TOP_PLAIN)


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


def crop_report(panel: dict, w: float, h: float, seconds: float) -> list:
    """Every (t, actor id, overshoot px) where an actor's box leaves the panel under the panel's own camera."""
    from .scene import _placement
    floor_y = SETS[set_id(panel["set"])]["floor_y"]
    place = _placement(panel.get("camera"), w, h, floor_y)
    s, tx, ty = place if place is not None else (1.0, 0.0, 0.0)
    bad = []
    for t, aid, (x0, y0, x1, y1) in panel_boxes(panel["actors"], seconds, floor_y):
        over = max(-(x0 * s + tx), x1 * s + tx - w, -(y0 * s + ty), y1 * s + ty - h)
        if over > 0.5:
            bad.append((round(t, 2), aid, round(over, 1)))
    return bad
