"""The kit's set library (slice 2): every set is a module with draw() -> (back, front, anchors) following ONE contract, so the renderer, the
planner and the dashboard treat them all the same. The anchors are DATA (chair seat, keyboard, desk surface, stand spot, floor lines,
obstacles the standing figure must clear, the UI-safe bottom); sets are 1.5x the frame width for the camera follow. A story names a set by
id, or the planner picks the nearest from the story's words (pick)."""
from __future__ import annotations

import re

from . import bedroom, office

REQUIRED_ANCHORS = ("size", "screen", "floor_back", "floor_front", "chair_seat", "chair_front", "keyboard", "desk_surface_y", "desk_x",
                    "stand_spot", "obstacles", "downstage_scale", "ui_safe_bottom", "seats")

SETS = {
    "bedroom": {"label": "Bedroom in the morning", "module": bedroom,
                "tags": "bedroom bed morning wake sleep alarm sunrise home house room window curtains lamp study homework late night routine habit snooze"},
    "office": {"label": "Bright office", "module": office,
               "tags": "office work job boss meeting desk laptop whiteboard career salary money business colleague deadline productivity email company"},
}
DEFAULT = "bedroom"


def ids() -> list:
    return list(SETS)


def get(set_id: str) -> dict:
    if set_id not in SETS:
        raise KeyError(f"unknown set {set_id!r}; known: {', '.join(SETS)}")
    return SETS[set_id]


def draw(set_id: str):
    """(back, front, anchors) of a set (the layers are drawn on each call: cache them in the caller)."""
    return get(set_id)["module"].draw()


def validate(anchors: dict) -> list:
    """Problems with a set's anchors (empty = the set follows the contract)."""
    bad = [f"missing anchor {k}" for k in REQUIRED_ANCHORS if k not in anchors]
    if bad:
        return bad
    w, h = anchors["size"]
    sw, sh = anchors["screen"]
    if w < 1.4 * sw:
        bad.append("a set must be wide enough for the camera follow (at least 1.4x the screen)")
    for k in ("chair_seat", "chair_front", "keyboard", "stand_spot"):
        x, y = anchors[k]
        if not (0 <= x <= w and 0 <= y <= h):
            bad.append(f"{k} is outside the set")
    if anchors["stand_spot"][1] > h * (1 - anchors["ui_safe_bottom"]):
        bad.append("the stand spot is inside the UI-safe bottom zone")
    if not anchors["stand_spot"][1] > anchors["floor_back"]:
        bad.append("the stand spot must be downstage of the furniture line")
    if not anchors["seats"]:
        bad.append("a set needs at least one seat")
    for st in anchors["seats"]:
        if not (0 <= st["at"][0] <= w and 0 <= st["at"][1] <= h) or not st.get("poses") or "id" not in st:
            bad.append(f"seat {st.get('id')} is incomplete or outside the set")
    for name, (x0, y0, x1, y1) in anchors["obstacles"].items():
        if not (x0 < x1 and y0 < y1):
            bad.append(f"obstacle {name} is empty")
    return bad


def describe(set_id: str, anchors: dict | None = None) -> dict:
    s = get(set_id)
    a = anchors or s["module"].ANCHORS
    return {"id": set_id, "label": s["label"], "tags": s["tags"].split(), "width": a["size"][0], "screen": a["screen"],
            "anchors": {k: a[k] for k in ("chair_seat", "keyboard", "desk_surface_y", "stand_spot", "chair_front", "floor_back", "floor_front")},
            "obstacles": a["obstacles"]}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if len(w) > 2}


def pick(text: str = "", wanted: str | None = None) -> dict:
    """The set for a story: its own `set` id when it is a kit set; else the nearest by the words of the idea/title/beats (tag overlap, the
    label counts too); no match falls back to the default. Returns {"set", "score", "why"}."""
    if wanted in SETS:
        return {"set": wanted, "score": None, "why": "the story names this set"}
    words = _words(text) | _words(wanted or "")
    best, best_score = DEFAULT, 0
    for sid, s in SETS.items():
        tags = _words(s["tags"]) | _words(s["label"])
        sc = len(words & tags)
        if sc > best_score:
            best, best_score = sid, sc
    return {"set": best, "score": best_score, "why": f"{best_score} matching word(s)" if best_score else f"no match: the default set ({DEFAULT})"}


def seats(set_id: str) -> list:
    """The seats of a set (data: id, kind, point, the poses that fit, desk, front panel)."""
    return list(get(set_id)["module"].ANCHORS["seats"])
