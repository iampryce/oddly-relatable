"""Pose-kit layout rules, generic (no story-specific code). A story's beats may say "facing" (left | right | front) and "look" (camera |
an angle name); when they are missing the rules pick sensible defaults:
  * facing: a walker faces where he is going; someone sitting or typing at the desk faces the desk's side (toward the keyboard anchor);
    a front pose faces the camera; a side-view pose with nothing else to go on faces right.
  * head: follows the body (a side view body = a side head, a seated body = a 3/4 head toward the desk, a front body = a front head);
    "look": "camera" turns the head to the front; the LAST beat looks at the camera (the punchline) unless it says otherwise.
  * stand spot: a standing figure's head and torso must not cover tall furniture (the set's obstacles); move to the nearest free spot.
  * walk: one stride per step (no skate); the hold per key is at least 4 frames and as long as needed to keep the speed under the cap;
    a path that is too long for its beat starts closer, never faster."""
from __future__ import annotations

import math

ANGLE_ORDER = ["side_left", "3q_left", "front", "3q_right", "side_right"]
SIDE_POSES = {"walk_contact_a", "walk_pass", "walk_contact_b", "stand_side"}
SEATED = {"sit", "type", "sit_edge"}
WALK_SPEED_CAP = 450.0            # scene px per second at 720 wide
WALK_HOLD_MIN = 4                 # frames per key at 24 fps
UI_SAFE_BOTTOM = 0.18             # nothing important in the bottom 18 % of the frame


def default_facing(pose: str, native: str, travel: float | None, anchors: dict) -> str:
    if native == "front":
        return "front"
    if travel:
        return "right" if travel > 0 else "left"
    if pose in SEATED:
        return "right" if anchors["keyboard"][0] >= anchors["chair_seat"][0] else "left"
    return "right"


def default_head(pose: str, facing: str, look) -> str:
    if look == "camera":
        return "front"
    if look in ("front", "3q_left", "3q_right", "side_left", "side_right"):
        return look
    if facing == "front":
        return "front"
    if pose in SIDE_POSES:
        return f"side_{facing}"
    return f"3q_{facing}"


def ramp(prev: str, new: str, max_between: int = 2) -> list:
    """The in-between angles for a head turn (never a hard snap over more than one step): 3/4 between front and side."""
    i0, i1 = ANGLE_ORDER.index(prev), ANGLE_ORDER.index(new)
    if abs(i1 - i0) < 2:
        return []
    mids = []
    for f in (1 / 3, 2 / 3)[:max_between]:
        a = ANGLE_ORDER[round(i0 + (i1 - i0) * f)]
        if a not in (prev, new) and (not mids or mids[-1] != a):
            mids.append(a)
    return mids


def walk_plan(stride_px: float, beat_seconds, distance_px: float, fps: int = 24, min_start_gap: float = 0.0) -> dict:
    """Hold, speed and distance of a walk: exactly one stride per step so the feet do not skate."""
    hold = max(WALK_HOLD_MIN, math.ceil(stride_px * fps / 2 / WALK_SPEED_CAP))
    step_s = 2 * hold / fps
    speed = stride_px / step_s
    dist = distance_px
    if beat_seconds:
        dist = min(distance_px, speed * beat_seconds)          # too long for the beat: start closer, never faster
    return {"hold": hold, "step_s": step_s, "speed": speed, "distance": dist, "seconds": dist / speed, "steps_per_s": 1 / step_s}


def free_spot(boxes_fn, obstacles: dict, preferred: float, lo: float = 40.0, hi: float = 680.0, step: float = 5.0, extent_fn=None, frame=(8.0, 712.0),
              arms_fn=None) -> tuple:
    """The nearest x to `preferred` where the figure's head and torso boxes (boxes_fn(x) -> [(x0,y0,x1,y1), ...]) touch no obstacle.
    Returns (x, overlap_area, moved)."""
    def overlap(x):
        tot = 0.0
        if extent_fn:                                           # the WHOLE pose (arms up, arms out) must stay inside the frame
            l, r = extent_fn(x)
            tot += 1e6 * (max(0.0, frame[0] - l) + max(0.0, r - frame[1]))
        for b in boxes_fn(x):
            for o in obstacles.values():
                w = min(b[2], o[2]) - max(b[0], o[0])
                h = min(b[3], o[3]) - max(b[1], o[1])
                if w > 0 and h > 0:
                    tot += w * h
        for b in (arms_fn(x) if arms_fn else []):             # the whole pose, arms included, must not cross another actor's BODY (furniture is fine)
            for k, o in obstacles.items():
                if not k.startswith("body_"):
                    continue
                w = min(b[2], o[2]) - max(b[0], o[0])
                h = min(b[3], o[3]) - max(b[1], o[1])
                if w > 0 and h > 0:
                    tot += w * h
        return tot
    cands = sorted({round(preferred)} | {round(lo + i * step) for i in range(int((hi - lo) / step) + 1)}, key=lambda x: abs(x - preferred))
    best = None
    for x in cands:
        a = overlap(x)
        if a == 0:
            return float(x), 0.0, abs(x - preferred) > 1
        if best is None or a < best[1]:
            best = (float(x), a)
    return best[0], best[1], abs(best[0] - preferred) > 1


def head_extras(man: dict) -> list:
    """What the KIT draws on this character's head (a bun, glasses), from its manifest. Manifests made by one earlier build listed the custom
    x_* poses here instead, so a bun identity with no 'bun' in the list is repaired rather than silently losing the bun."""
    ex = [e for e in (man.get("extras") if "extras" in man else (["bun"] if man.get("identity", "bun") == "bun" else [])) or [] if e in ("bun", "glasses")]
    if man.get("identity", "bun") == "bun" and "bun" not in ex:
        ex.insert(0, "bun")
    return ex
