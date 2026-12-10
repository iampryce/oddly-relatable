"""Story JSON -> render scene (M2). Plain code, no AI call: ChatGPT already writes the story in our vocabulary (action
names, emotions, set ids, the character spec), so this only checks and lays it out.

Story JSON, schema_version 1 (STORY_SCHEMA_VERSION; later versions add fields, never change these):
{
  "schema_version": 1, "idea": "...", "title": "...", "style": "code_vector",
  "layout": "stack" | "side" | "single",            # default: stack (single when there is one panel)
  "set": "construction_sunset",                      # default set for every panel
  "music_mood": "inspirational",
  "characters": {"sam": {<character spec v1>}, ...}, # or {"saved": <saved character id>} (filled in before compiling)
  "panels": [{"id": "top", "label": "SAVER" | null, "set": "...", "cast": ["sam"],
              "camera": {"zoom": 1.0, "x": 500, "fit": "cover|width"},
              "scene": {"piles": [{"id": "heap", "prop": "block", "count": 9, "at": "left|center|right|<x>"}],
                        "slots": [{"id": "wall", "prop": "block", "cols": 3, "rows": 3, "at": "right"}],
                        "items": [{"id": "desk1", "prop": "desk", "at": "right"},            # furniture: chair, desk, bed
                                  {"id": "chair1", "prop": "chair", "at": "desk1"},          # a chair beside a desk
                                  {"id": "laptop1", "prop": "laptop", "on": "desk1", "at": "right"}]}}],
  "beats": [{"beat": 1, "seconds": 6,
             "steps": {"top": [{"who": "sam", "action": "pick_up", "emotion": "calm", "target": "heap",
                                "seconds": 1.3, "detail": "free text for people, ignored by the renderer"}]}}],
  "end_card": {"lines": ["Consistency beats", "perfection.", "Just start."], "seconds": 2} | null,
  "thumbnail": {"hook": "..."}, "caption": {"text": "...", "hashtags": ["#..."]}
}
Also accepted (the compact two-panel form): "top_label"/"bottom_label", "characters": {"top": spec, "bottom": spec},
beats with "top"/"bottom" = {action, emotion, detail} (action may be a list or "a, b, c"); it is normalised to the
form above. A step's action may be a list too (each gets the step's emotion).

Nothing is guessed: an unknown action, emotion, set, prop, style or character feature becomes a FLAG ("new action
needed", ...) and the story does not render until it is fixed. Unknown top-level fields are kept and ignored."""
from __future__ import annotations

import copy
import math
import random
import re

from . import actions as A
from .autoframe import auto_camera, auto_track, crop_report
from .overlays import SAY_MAX_CHARS, SAY_MAX_WORDS
from .characters import SKIN_TONES, check as check_character
from .props import PROPS, get_prop
from .rig import BODY0, FACE0, auto_blinks
from .draw import FLOOR
from .sets import SETS, allowed_furniture, set_id
from . import heads as heads_mod
from . import style_lock
from .styles import check_style, lock_for
from .timeline import Rig

STORY_SCHEMA_VERSION = 1
FPS = 24
MAX_SECONDS = 120
PILE_AT = {"left": 290.0, "center": 500.0, "centre": 500.0, "right": 784.0}
SLOT_AT = {"left": 216.0, "center": 500.0, "centre": 500.0, "right": 784.0}
HOLDING_ACTIONS = {"pick_up", "carry", "place"}
FURN_AT = {"left": 230.0, "center": 500.0, "centre": 500.0, "right": 770.0}   # where furniture and loose items go
AT_MIN, AT_MAX = A.STAGE_MIN, A.STAGE_MAX    # a numeric "at" must be where a character can stand (nothing cropped)
# size limits (a pasted story is untrusted input: keep compile and render time bounded)
LABEL_MAX_CHARS = 32       # a beat label (a time or place pill: "DAY 2", "MON, MAR 3 6:02 PM")
MAX_STACKED = 2            # panels stacked in a 9:16 video by default (more only with "allow_more_panels": true in the layout)
LIMITS = {"panels": 4, "characters": 8, "beats": 40, "steps_per_beat": 30, "pile": 30, "slots": 30, "items": 12}


def _flag(flags, where, kind, message, value=None):
    flags.append({"where": where, "kind": kind, "message": f"{where}: {message}", "value": value})


def _split_actions(a):
    if isinstance(a, list):
        return [str(x).strip() for x in a if str(x).strip()]
    if isinstance(a, str):
        return [x.strip() for x in a.replace(";", ",").replace("+", ",").split(",") if x.strip()]
    return []


def normalise(story: dict) -> dict:
    """The compact two-panel form -> schema v1 (a v1 story is returned as a deep copy with defaults filled in)."""
    s = copy.deepcopy(story or {})
    s.setdefault("schema_version", STORY_SCHEMA_VERSION)
    s.setdefault("style", "code_vector")
    if "panels" not in s:
        chars = s.get("characters") or {}
        pids = [p for p in ("top", "bottom") if p in chars or any(p in (b or {}) for b in s.get("beats", []))] or ["main"]
        s["panels"] = [{"id": p, "label": s.get(f"{p}_label"), "cast": [p] if p in chars else []} for p in pids]
        for b in s.get("beats", []):
            steps = {}
            for p in pids:
                e = b.get(p)
                if e is None:
                    continue
                items = e if isinstance(e, list) else [e]
                steps[p] = [dict(it, who=it.get("who", p)) if isinstance(it, dict) else {"action": it, "who": p}
                            for it in items]
            b["steps"] = steps
    if isinstance(s.get("layout"), str):
        s["layout"] = {"type": s["layout"]}
    s.setdefault("layout", {"type": "single" if len(s["panels"]) == 1 else "stack"})
    # expand multi-action steps
    for b in s.get("beats", []):
        for p, items in (b.get("steps") or {}).items():
            if isinstance(items, dict):
                items = [items]
            out = []
            for it in items:
                if not isinstance(it, dict):
                    it = {"action": it}
                names = _split_actions(it.get("action"))
                if len(names) <= 1:
                    out.append(dict(it, action=names[0] if names else it.get("action")))
                else:
                    for n in names:
                        out.append({k: v for k, v in it.items() if k not in ("action", "seconds")} | {"action": n})
            b["steps"][p] = out
    ec = s.get("end_card")
    if isinstance(ec, str):
        s["end_card"] = {"lines": [ln for ln in ec.replace(". ", ".\n").split("\n") if ln.strip()], "seconds": 2}
    elif isinstance(ec, list):
        s["end_card"] = {"lines": ec, "seconds": 2}
    return s


def _pile_layout(prop, n, at, seed, base=FLOOR):
    """A heap: rows of 5, 3, 2, 1 ... from the base (the floor, or a desk top) up, slightly jumbled. Returned top first
    (the next to pick)."""
    rnd = random.Random(seed)
    cx = PILE_AT.get(at, at) if isinstance(at, str) else float(at)
    rows, left = [], n
    for cap in (5, 3, 2, 2, 1, 1, 1):
        if left <= 0:
            break
        k = min(cap, left)
        rows.append(k)
        left -= k
    while left > 0:
        rows.append(1)
        left -= 1
    pos = []
    for r, k in enumerate(rows):
        y = prop.rest_y - (FLOOR - base) - r * (prop.h - 2) - (3 if r else 0)
        for i in range(k):
            x = cx + (i - (k - 1) / 2) * (prop.w + 6) + rnd.uniform(-8, 8)
            pos.append((x, y, rnd.uniform(-0.35, 0.35) if r else rnd.uniform(-0.08, 0.08)))
    pos.reverse()   # top first
    return pos


def _slot_layout(prop, cols, rows, at, base=FLOOR):
    cx = SLOT_AT.get(at, at) if isinstance(at, str) else float(at)
    out = []
    for r in range(rows):
        for c in range(cols):
            out.append({"x": cx + (c - (cols - 1) / 2) * (prop.w + 2), "y": prop.rest_y - (FLOOR - base) - r * prop.h, "r": 0.0, "obj": None})
    return out


def _infer_scene(panel, beats, cast_specs):
    """When a panel's story carries/places objects but names no scene: one pile of the cast's signature object (or
    blocks) on the left, sized for the pick-ups, and one slot grid on the right for the places."""
    picks = places = 0
    for b in beats:
        for st in (b.get("steps") or {}).get(panel["id"], []):
            picks += st.get("action") == "pick_up"
            places += st.get("action") == "place"
    scene = {"piles": [], "slots": []}
    if not picks:
        return scene
    prop = next((sp["signature_prop"] for sp in cast_specs if sp and sp.get("signature_prop")
                 and PROPS[sp["signature_prop"]].kind == "object"), "block")
    scene["piles"].append({"id": "pile", "prop": prop, "count": max(picks + 2, 3), "at": "left"})
    if places:
        cols = min(3, places)
        scene["slots"].append({"id": "slots", "prop": prop, "cols": cols, "rows": math.ceil(places / cols), "at": "right"})
    return scene


def _check_overlaps(st, scene_def: dict, where: str, flags: list):
    """Furniture must not stand on other furniture, and piles / slot groups on the floor must not stand on furniture (a chair
    beside its desk is the one intended overlap). Footprints are the props' widths around their x."""
    def span(f):
        half = get_prop(f.prop).w / 2
        return f.x - half, f.x + half
    furn = list(st.furniture.values())
    for i, a in enumerate(furn):
        for b in furn[i + 1:]:
            if a.beside == b.id or b.beside == a.id:
                continue
            (a0, a1), (b0, b1) = span(a), span(b)
            if a0 < b1 and b0 < a1:
                _flag(flags, where + ".items", "layout", f"the {a.prop} {a.id!r} and the {b.prop} {b.id!r} overlap: move one "
                      f"with 'at' (a desk is about a third of the panel wide, a bed about half)", a.id)
    for kind, key in (("piles", "pile"), ("slots", "slots")):
        for g in scene_def.get(kind, []) or []:
            if g.get("on") or g.get("prop", "block") not in PROPS:
                continue
            p = get_prop(g.get("prop", "block"))
            at = g.get("at", "left" if kind == "piles" else "right")
            try:
                cx = (PILE_AT if kind == "piles" else SLOT_AT).get(at, at) if isinstance(at, str) else float(at)
                cx = float(cx)
            except (TypeError, ValueError):
                continue
            n = min(5, int(g.get("count", 5) or 1)) if kind == "piles" else int(g.get("cols", 3) or 1)
            half = n * (p.w + (6 if kind == "piles" else 2)) / 2
            for f in furn:
                f0, f1 = span(f)
                if cx - half < f1 and f0 < cx + half:
                    _flag(flags, where + f".{kind}", "layout", f"the {kind[:-1] if kind == 'slots' else 'pile'} "
                          f"{g.get('id', key)!r} overlaps the {f.prop} {f.id!r}: move one with 'at' (or put it 'on' the desk)",
                          g.get("id"))


# ---------- layout rules (generic: they read the registries and the built timelines, never a story) ----------
MAX_RESPACE = 12                           # other start positions tried when actors overlap or are cropped
MIN_START_GAP = 230.0                      # where actors start: at least this far apart
START_SPOTS = [200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0]
BODY_HALF = 75.0                           # a standing or sitting actor's half width (head radius 74)
LIE_HALF = 150.0                           # a lying actor is long
SAMPLE_DT = 0.1


def _check_set_furniture(p: dict, items: list, where: str, flags: list):
    """A set lists the furniture it can hold (sets.py "furniture"): no bed on a street, no desk on a construction site."""
    if not p.get("_set"):
        return
    allowed = allowed_furniture(p["_set"])
    if allowed is None:
        return
    for it in items:
        if isinstance(it, dict) and _is_kind(it.get("prop"), "furniture") and it["prop"] not in allowed:
            _flag(flags, where, "furniture_not_allowed", f"the {it['prop']} {it.get('id')!r} does not belong in the "
                  f"{p['_set']} set (it holds: {', '.join(allowed) or 'no furniture'}); choose another set or other furniture",
                  it.get("prop"))


FLOOR_GAP = 16.0                           # air between things standing on the floor


def _group_spans(scene_def: dict) -> list:
    """The floor footprints of a panel's piles and slot groups (x0, x1), as _check_overlaps measures them."""
    out = []
    for kind, dflt in (("piles", "left"), ("slots", "right")):
        for g in scene_def.get(kind, []) or []:
            if g.get("on") or g.get("prop", "block") not in PROPS:
                continue
            try:
                p = get_prop(g.get("prop", "block"))
                at = g.get("at", dflt)
                cx = float((PILE_AT if kind == "piles" else SLOT_AT).get(at, at) if isinstance(at, str) else at)
                n = min(5, int(g.get("count", 5) or 1)) if kind == "piles" else int(g.get("cols", 3) or 1)
            except (TypeError, ValueError):
                continue
            half = n * (p.w + (6 if kind == "piles" else 2)) / 2
            out.append((cx - half, cx + half))
    return out


def _clear_floor_x(x: float, w: float, taken: list) -> float:
    """Floor props get their own spacing: x moved to the nearest spot where a prop of width w clears every taken span (other
    floor props, furniture, piles and slot groups) by FLOOR_GAP, within the visible stage; x itself when nothing is in the way."""
    def free(c):
        return all(c + w / 2 + FLOOR_GAP <= a or c - w / 2 - FLOOR_GAP >= b for a, b in taken)
    if free(x):
        return x
    for d in range(10, 700, 10):
        for c in (x - d, x + d):
            if AT_MIN <= c <= AT_MAX and free(c):
                return float(c)
    return x


def _object_spans(st) -> list:
    """Spans (x0, x1, id) of the objects lying on the floor at the start (not on a desk), for start positions to avoid."""
    out = []
    members = {oid for ids in st.piles.values() for oid in ids}      # a heap is worked from beside it, not avoided as a whole
    for o in st.objects.values():
        if o.id in members:
            continue
        v = o.rig(0.0)
        pr = get_prop(o.prop)
        if v["by"] + pr.h / 2 >= FLOOR - 6:
            out.append((v["bx"] - pr.w / 2, v["bx"] + pr.w / 2, o.id))
    return out


def _start_xs(st, prefs: list, n: int) -> list:
    """Starting x for n actors: their preferred spots when those are clear of desks and beds and at least MIN_START_GAP
    apart, else the free stage spots furthest from the furniture and from each other."""
    spans = [(x0 - BODY_HALF - 10, x1 + BODY_HALF + 10) for _f, x0, x1 in A.blocking_spans(st)]   # clear of the whole body
    spans += [(x0 - 55, x1 + 55) for x0, x1, _o in _object_spans(st)]       # and not on any prop lying on the floor
    def free(x, chosen, gap):
        return (A.STAGE_MIN <= x <= A.STAGE_MAX and not any(a < x < b for a, b in spans)
                and all(abs(x - o) >= gap for o in chosen))
    def room(x, chosen):
        return min([abs(x - o) for o in chosen] + [abs(x - f.x) - get_prop(f.prop).w / 2 for f in st.furniture.values()] + [1e9])
    out = []
    for k in range(n):
        x = prefs[k] if k < len(prefs) else None
        if x is None or not free(x, out, MIN_START_GAP):
            cands = [c for c in START_SPOTS if free(c, out, MIN_START_GAP)] or [c for c in START_SPOTS if free(c, out, 0)] \
                or START_SPOTS
            x = max(cands, key=lambda c: room(c, out))
        out.append(float(x))
    return out


def _start_candidates(natural: list, blocked: list | None = None) -> list:
    """Other start positions for the actors (all combinations of the stage spots at least MIN_START_GAP apart), nearest to
    the natural ones first, at most MAX_RESPACE of them."""
    import itertools
    n = len(natural)
    combos = [c for c in itertools.permutations(START_SPOTS, n)
              if all(abs(c[i] - c[j]) >= MIN_START_GAP for i in range(n) for j in range(i + 1, n))
              and not any(a < x < b for x in c for a, b in (blocked or []))]
    # most room between the actors first (a leader walking past a follower is the usual overlap), then nearest the natural ones
    combos.sort(key=lambda c: (-min([abs(c[i] - c[j]) for i in range(n) for j in range(i + 1, n)] or [0]),
                               sum(abs(c[i] - natural[i]) for i in range(n))))
    return [list(c) for c in combos if list(c) != list(natural)][:MAX_RESPACE]


def _half(P: dict) -> float:
    return BODY_HALF + (LIE_HALF - BODY_HALF) * min(1.0, P.get("lie", 0.0))


def _posture_at(log: list, t: float) -> str:
    """The posture of an actor at t from the per-step log: 'stand' | 'sit' | 'lie', or 'moving' while it changes."""
    cur = "stand"
    for t0, t1, pre, post in log:
        if t < t0:
            break
        if t < t1:
            return pre if pre == post else "moving"
        cur = post
    return cur


def overlap_report(actors: list, seconds: float, dt: float = SAMPLE_DT) -> list:
    """[(t, a, b, gap, need)] where two actors of a panel are closer than their bodies allow, at any sampled moment."""
    out = []
    if len(actors) < 2:
        return out
    n = int(math.ceil(seconds / dt))
    for i in range(n + 1):
        t = min(seconds, i * dt)
        P = [(a["id"], a["rig"].T["x"](t), a["rig"].T["lie"](t)) for a in actors]
        for ai in range(len(P)):
            for bi in range(ai + 1, len(P)):
                need = _half({"lie": P[ai][2]}) + _half({"lie": P[bi][2]})
                gap = abs(P[ai][1] - P[bi][1])
                if gap < need - 1:
                    out.append((round(t, 2), P[ai][0], P[bi][0], round(gap), round(need)))
    return out


def floor_report(out: dict, seconds: float, dt: float = SAMPLE_DT) -> list:
    """[(t, actor, furniture id)] where a STANDING actor is inside a desk or bed's footprint (so would look planted on it).
    Sitting and lying actors are on their furniture on purpose; a standing actor's feet are always on the floor."""
    spans = []
    for f in out["furniture"]:
        a = get_prop(f["prop"]).anchors
        if "lie" in a or ("surface" in a and not a.get("standing")):
            half = get_prop(f["prop"]).w / 2
            spans.append((f["id"], f["x"] - half, f["x"] + half))
    bad = []
    props_on_floor = []                            # (object, half width): things lying on the floor when not in someone's hands
    for o in out["objects"]:
        if o.get("pile"):
            continue                               # a heap is worked from beside it (stand-off from the pile's own edge)
        pr = get_prop(o["prop"])
        props_on_floor.append((o, pr.w / 2, pr.h / 2))
    if not spans and not props_on_floor:
        return bad
    n = int(math.ceil(seconds / dt))
    for a in out["actors"]:
        for i in range(n + 1):
            t = min(seconds, i * dt)
            if _posture_at(a["log"], t) != "stand":
                continue
            x = a["rig"].T["x"](t)
            hit = next((fid for fid, x0, x1 in spans if x0 + 4 < x < x1 - 4), None)
            if hit is None:                        # a prop on the floor: feet must never be on it
                for o, hw_, hh_ in props_on_floor:
                    if any(h[1] <= t <= h[2] for h in o["holds"]):
                        continue
                    v = o["rig"](t)
                    if v["by"] + hh_ >= FLOOR - 6 and abs(x - v["bx"]) < hw_ + 14:
                        hit = o["id"]
                        break
            if hit is not None:
                bad.append((round(t, 2), a["id"], hit))
    return bad


def _check_panel_layout(out: dict, pi: int, seconds: float, layout: dict, n_panels: int, flags: list, frame: bool = True):
    """Overlapping actors, standing on furniture, and framing (auto-frame the panel; flag an explicit camera that crops)."""
    from .scene import panel_rects
    where = f"panels[{pi}]"
    ov = overlap_report(out["actors"], seconds)
    if ov:
        t, a, b, gap, need = ov[0]
        _flag(flags, where, "overlap", f"{a} and {b} overlap at {t:g} s (their centres are {gap} apart, they need {need}): send "
              f"them to different spots (other targets, or other beats) so each has their own space", f"{a},{b}")
    fl = floor_report(out, seconds)
    if fl:
        t, a, fid = fl[0]
        _flag(flags, where, "floor", f"{a} stands on or in the {fid} at {t:g} s: feet must be on the floor (stand beside it, never on a prop or "
              f"furniture; sit or sleep on furniture only with those actions)", fid)
    if not out["actors"] or not frame:
        return
    rect = panel_rects({"type": layout["type"], "bars": layout.get("_bars")}, n_panels, 1080, 1920)[pi]
    w, h = rect[2], rect[3]
    floor_y = SETS[out["set"]]["floor_y"]
    if out.get("camera") is None:
        extras = []                                     # the furniture and the objects that get picked up: framed too
        for f in out["furniture"]:
            pr = get_prop(f["prop"])
            extras.append((f["x"] - pr.w / 2, FLOOR - pr.h, f["x"] + pr.w / 2, FLOOR))
        for o in out["objects"]:
            if o["holds"]:
                pr = get_prop(o["prop"])
                for t_ in (0.0, seconds):
                    v = o["rig"](t_)
                    extras.append((v["bx"] - pr.w / 2, v["by"] - pr.h / 2, v["bx"] + pr.w / 2, v["by"] + pr.h / 2))
        # a camera that follows the action: one actor fills about 55 % of a single panel's height (70 % of a stacked panel's),
        # several are all kept in view as large as possible; the static fit is the fallback
        frac = 0.55 if layout["type"] == "single" else 0.70
        cam, ok = auto_track(out["actors"], seconds, w, h, floor_y, extras=extras, height_frac=frac)
        if not ok:
            cam, ok = auto_camera(out["actors"], seconds, w, h, floor_y, extras=extras)
        if ok:
            out["camera"] = cam
        else:
            _flag(flags, where, "crop", "the actors cannot all be framed inside the panel (someone goes too close to the edge "
                  "of the stage, or they move too far apart): keep them nearer the middle and closer together", None)
    else:
        bad = crop_report(out, w, h, seconds)
        if bad:
            t, a, over = bad[0]
            _flag(flags, where + ".camera", "crop", f"the camera crops {a} at {t:g} s ({over:g} px outside the panel): remove "
                  f"the camera (the panel is framed automatically) or zoom out", a)


def _check_at_numbers(scene_def: dict, where: str, flags: list):
    """A numeric `at` outside the visible stage would put things (or the actor walking up to them) off screen."""
    groups = [("items", g) for g in scene_def.get("items", []) or []] + [
        ("piles", g) for g in scene_def.get("piles", []) or []] + [("slots", g) for g in scene_def.get("slots", []) or []]
    for kind, g in groups:
        at = g.get("at") if isinstance(g, dict) else None
        if at is None or isinstance(at, str):
            continue
        try:
            ok = AT_MIN <= float(at) <= AT_MAX
        except (TypeError, ValueError):
            continue
        if not ok:
            _flag(flags, f"{where}.{kind}", "layout", f"'at': {at} is outside the visible stage ({AT_MIN:.0f} to {AT_MAX:.0f}); "
                  f"use left, center, right or a number in that range", g.get("id"))


def _is_kind(prop_id, kind) -> bool:
    return prop_id in PROPS and PROPS[prop_id].kind == kind


def _place_furniture(items: list, where: str, flags: list) -> dict:
    """Chairs, desks and beds from a panel's items -> {id: FurnitureState}. `at` is left | center | right, an x, or (for a
    chair) the id of a desk, which puts the chair where one sits at it."""
    out: dict = {}
    pending = [it for it in items if _is_kind(it.get("prop"), "furniture")]
    for _ in range(len(pending) + 1):
        for it in list(pending):
            at = it.get("at", "center")
            if isinstance(at, str) and at not in FURN_AT:
                ref = out.get(at)
                if ref is None:
                    continue                                   # its desk may come later in the list
                dx = get_prop(ref.prop).anchors.get("chair_dx")
                if dx is None or "seat" not in get_prop(it["prop"]).anchors:
                    _flag(flags, f"{where}.items", "unknown_item", f"{it['prop']} {it.get('id')!r}: 'at': {at!r} only works "
                          f"for a chair beside a desk", at)
                    pending.remove(it)
                    continue
                x = ref.x + dx
            elif isinstance(at, str):
                x = FURN_AT[at]
            else:
                try:
                    x = float(at)
                except (TypeError, ValueError):
                    _flag(flags, f"{where}.items", "unknown_item", f"{it.get('prop')} {it.get('id')!r}: 'at' {at!r} is not "
                          f"left, center, right, a number or a desk id", at)
                    pending.remove(it)
                    continue
            fid = str(it.get("id") or it["prop"])
            if fid in out:
                _flag(flags, f"{where}.items", "unknown_item", f"two items are called {fid!r}", fid)
            out[fid] = A.FurnitureState(fid, it["prop"], x, beside=at if isinstance(at, str) and at not in FURN_AT else None)
            pending.remove(it)
    for it in pending:
        _flag(flags, f"{where}.items", "unknown_item", f"{it.get('prop')} {it.get('id')!r}: no furniture called "
              f"{it.get('at')!r} to put it beside", it.get("at"))
    return out


def _surface(defn: dict, furniture: dict, where: str, flags: list):
    """For a pile, slot group or item that sits `on` a piece of furniture: (the furniture, the surface y), else None."""
    on = defn.get("on")
    if not on:
        return None
    f = furniture.get(on)
    if f is None or "surface" not in get_prop(f.prop).anchors:
        _flag(flags, where, "unknown_item", f"'on': {on!r} is not a desk (or other furniture with a top) in this panel's items", on)
        return None
    return f, get_prop(f.prop).anchors["surface"]["y"]


def _surface_x(defn: dict, f, default: str) -> float:
    at = defn.get("at", default)
    if isinstance(at, str):
        return get_prop(f.prop).surface_x(at, f.x)
    return float(at)


def _free_xs(furniture: dict, n: int) -> list:
    """Starting x for n actors: the free spots on the stage furthest from any furniture."""
    spots = [200.0, 300.0, 400.0, 600.0, 700.0, 800.0]          # inside the safe area of the frame
    def clearance(x):
        return min([abs(x - f.x) - get_prop(f.prop).w / 2 for f in furniture.values()] or [1e9])
    out = []
    for x in sorted(spots, key=lambda x: -clearance(x)):         # the emptiest spots first, but not on top of each other
        if all(abs(x - o) >= 180 for o in out):
            out.append(x)
    while len(out) < n:
        out.append(out[len(out) % max(1, len(out))] if out else 500.0)
    return out[:n]


def compile_story(story: dict, set_override: str | None = None, fps: int = FPS, frame: bool = True) -> dict:
    """-> {"story": normalised, "scene": scene dict (or None), "flags": [...], "plan": [...steps with times]}.
    frame=False skips the (costlier) auto-framing and crop check; every other rule still runs (used by tools that compile
    thousands of candidates, like the random-story test)."""
    flags: list[dict] = []
    s = normalise(story)
    if s.get("schema_version") != STORY_SCHEMA_VERSION:
        _flag(flags, "schema_version", "schema", f"schema_version {s.get('schema_version')!r} not supported "
              f"(this renderer reads {STORY_SCHEMA_VERSION})")
    for f in check_style(s.get("style")):
        _flag(flags, "style", "unsupported_style", f["message"], s.get("style"))
    layout = s.get("layout") or {}
    if layout.get("type") not in ("stack", "side", "single"):
        _flag(flags, "layout", "schema", f"layout {layout.get('type')!r} not supported (stack, side, single)")
    if layout.get("type") == "single" and len(s["panels"]) != 1:
        _flag(flags, "layout", "schema", "a single layout has exactly one panel")
    if layout.get("type") == "side":
        _flag(flags, "layout", "schema", "side by side is not available in a 9:16 video (each panel would be 540 px wide and the "
              "actors tiny): use \"stack\" (2 panels) or \"single\"")
    if layout.get("type") == "stack" and len(s["panels"]) > MAX_STACKED and not layout.get("allow_more_panels"):
        _flag(flags, "layout", "schema", f"at most {MAX_STACKED} stacked panels in a 9:16 video (each would be under "
              f"{1920 // (MAX_STACKED + 1)} px tall and the actors too small); use {MAX_STACKED} panels, or set "
              f"layout.allow_more_panels to true")
    bars = layout.get("bars")
    if bars is not None:                                   # caption bars between stacked panels: {"after": <panel id>, "text"}
        pids0 = [p.get("id") for p in s.get("panels") or []]
        resolved = []
        if layout.get("type") != "stack" or not isinstance(bars, list):
            _flag(flags, "layout.bars", "schema", "caption bars go between stacked panels: use \"type\": \"stack\" and a list of "
                  "{\"after\": <panel id>, \"text\"}", bars)
        else:
            for b in bars:
                after = b.get("after") if isinstance(b, dict) else None
                text = b.get("text") if isinstance(b, dict) else None
                if after not in pids0[:-1]:
                    _flag(flags, "layout.bars", "schema", f"a bar goes after a panel that has another panel below it "
                          f"({', '.join(map(str, pids0[:-1])) or 'none'}), not {after!r}", after)
                elif not isinstance(text, str) or not text.strip() or len(text) > LABEL_MAX_CHARS:
                    _flag(flags, "layout.bars", "schema", f"a caption bar's text is 1 to {LABEL_MAX_CHARS} characters "
                          f"(e.g. \"6 MONTHS LATER\")", text)
                elif any(r["after"] == pids0.index(after) for r in resolved):
                    _flag(flags, "layout.bars", "schema", f"two bars after panel {after!r}", after)
                else:
                    resolved.append({"after": pids0.index(after), "text": text.strip()})
        layout["_bars"] = resolved
    # size limits (checked first; an oversized story is not compiled further)
    n_before = len(flags)
    if len(s.get("panels") or []) > LIMITS["panels"]:
        _flag(flags, "panels", "schema", f"at most {LIMITS['panels']} panels")
    if len(s.get("characters") or {}) > LIMITS["characters"]:
        _flag(flags, "characters", "schema", f"at most {LIMITS['characters']} characters")
    if len(s.get("beats") or []) > LIMITS["beats"]:
        _flag(flags, "beats", "schema", f"at most {LIMITS['beats']} beats")
    for bi, b in enumerate(s.get("beats") or []):
        if sum(len(v or []) for v in (b.get("steps") or {}).values()) > LIMITS["steps_per_beat"]:
            _flag(flags, f"beats[{bi}]", "schema", f"at most {LIMITS['steps_per_beat']} steps in one beat")
    for pi, p in enumerate(s.get("panels") or []):
        sd = p.get("scene") or {}
        for pile in sd.get("piles", []) or []:
            if not 1 <= int(pile.get("count", 5) or 0) <= LIMITS["pile"]:
                _flag(flags, f"panels[{pi}].scene.piles", "schema", f"a pile holds 1-{LIMITS['pile']} things")
        if len(sd.get("items", []) or []) > LIMITS["items"]:
            _flag(flags, f"panels[{pi}].scene.items", "schema", f"at most {LIMITS['items']} items per panel")
        for grp in sd.get("slots", []) or []:
            if not 1 <= int(grp.get("cols", 3) or 0) * int(grp.get("rows", 1) or 0) <= LIMITS["slots"]:
                _flag(flags, f"panels[{pi}].scene.slots", "schema", f"a slot group has 1-{LIMITS['slots']} slots")
    if len(flags) > n_before:
        return {"story": s, "scene": None, "flags": flags, "plan": []}
    # characters
    specs = {}
    tones = list(SKIN_TONES.values())
    for ci, (cid, spec) in enumerate((s.get("characters") or {}).items()):
        if isinstance(spec, dict) and "saved" in spec:
            _flag(flags, f"characters.{cid}", "character", "saved character not filled in (the dashboard does this)")
            continue
        lock_id = lock_for(s.get("style")) if s.get("style_lock", "default") == "default" else s.get("style_lock")
        lock = style_lock.load(lock_id) if lock_id else None            # "style_lock": null in a story opts out (Video 1)
        if lock and isinstance(spec, dict):
            spec = style_lock.apply_defaults(spec, lock)         # a bare character gets the locked white head and body
        elif isinstance(spec, dict) and not spec.get("skin_tone"):
            # no skin tone given: a human one (never the white house head), spread over the palette by the character's order
            spec = dict(spec, skin_tone=tones[(ci * 3 + 1) % len(tones)])
        full, cflags = check_character(spec, f"characters.{cid}", strict_skin=lock is None)
        for f in cflags:
            _flag(flags, f["field"], "character", f["message"].split(": ", 1)[-1], f["value"])
        if lock and full:
            for f in style_lock.check(full, lock, f"characters.{cid}"):      # the style's own look is fixed
                _flag(flags, f["field"], "style_lock", f["message"].split(": ", 1)[-1], f["value"])
            if full.get("heads"):                                          # cut-out heads: the manifest's images on the body
                try:
                    full = heads_mod.attach(full, lock)
                except KeyError as e:
                    _flag(flags, f"characters.{cid}.heads", "character", str(e).strip("'\""), full.get("heads"))
        specs[cid] = full
    # panels
    if not s.get("panels"):
        _flag(flags, "panels", "schema", "the story has no panels")
    pids = [p.get("id") for p in s.get("panels", [])]
    if len(set(pids)) != len(pids):
        _flag(flags, "panels", "schema", "panel ids must be unique")
    default_set = set_override or s.get("set") or "plain"
    for i, p in enumerate(s.get("panels", [])):
        lab = p.get("label")
        if isinstance(lab, str) and (re.fullmatch(r"[Pp]\d*", lab.strip()) or lab.strip().lower() == str(p.get("id", "")).lower()):
            p["label"] = None          # a panel id ("P1", "top") is a debug name, never shown on screen
        sid = set_override or p.get("set") or default_set
        try:
            p["_set"] = set_id(sid)
        except KeyError:
            _flag(flags, f"panels[{i}].set", "unknown_set", f"set {sid!r} not in the set library ({', '.join(SETS)})", sid)
        for cid in p.get("cast", []):
            if cid not in (s.get("characters") or {}):
                _flag(flags, f"panels[{i}].cast", "character", f"character {cid!r} is not defined in characters", cid)
    # beats
    beats = s.get("beats") or []
    if not beats:
        _flag(flags, "beats", "schema", "the story has no beats")
    total = 0.0
    for bi, b in enumerate(beats):
        try:
            secs = float(b.get("seconds"))
            if secs <= 0:
                raise ValueError
        except (TypeError, ValueError):
            _flag(flags, f"beats[{bi}].seconds", "timing", "seconds must be a positive number")
            secs = 0.0
        b["_seconds"] = secs
        total += secs
        bl = b.get("label")
        if bl is not None:
            for lpid, txt in (bl.items() if isinstance(bl, dict) else [(None, bl)]):
                if lpid is not None and lpid not in pids:
                    _flag(flags, f"beats[{bi}].label", "schema", f"no panel {lpid!r}", lpid)
                elif not isinstance(txt, str) or not txt.strip() or len(txt) > LABEL_MAX_CHARS:
                    _flag(flags, f"beats[{bi}].label", "schema", f"a beat label is a short time or place line (1 to {LABEL_MAX_CHARS} "
                          f"characters), e.g. \"DAY 2\" or \"MON, MAR 3 6:02 PM\"", txt)
        for pid, steps in (b.get("steps") or {}).items():
            if pid not in pids:
                _flag(flags, f"beats[{bi}].steps.{pid}", "schema", f"no panel {pid!r}")
                continue
            for si, st in enumerate(steps):
                w = f"beats[{bi}].{pid}[{si}]"
                if st.get("action") not in A.ACTIONS:
                    _flag(flags, w, "new_action_needed", f"new action needed: {st.get('action')!r} (library: "
                          f"{', '.join(A.ACTIONS)})", st.get("action"))
                if st.get("emotion", "calm") not in A.EMOTIONS:
                    _flag(flags, w, "unknown_emotion", f"emotion {st.get('emotion')!r} not supported "
                          f"({', '.join(A.EMOTIONS)})", st.get("emotion"))
                if "say" in st:
                    say = st.get("say")
                    if not isinstance(say, str) or not say.strip() or len(say.split()) > SAY_MAX_WORDS or len(say) > SAY_MAX_CHARS:
                        _flag(flags, w, "schema", f"\"say\" is a short line for a speech bubble: 1 to {SAY_MAX_WORDS} words, at most "
                              f"{SAY_MAX_CHARS} characters (put longer thoughts in the caption)", say)
                panel = next(p for p in s["panels"] if p.get("id") == pid)
                who = st.get("who") or (panel.get("cast") or [None])[0]
                if who not in panel.get("cast", []):
                    _flag(flags, w, "character", f"{who!r} is not in panel {pid!r}'s cast", who)
                st["who"] = who
    ec = s.get("end_card")
    ec_secs = float(ec.get("seconds", 2)) if ec else 0.0
    if total + ec_secs > MAX_SECONDS:
        _flag(flags, "beats", "timing", f"total {total + ec_secs:g} s is over {MAX_SECONDS} s")
    if flags:
        return {"story": s, "scene": None, "flags": flags, "plan": []}

    # ---------- build ----------
    plan = []
    panels_out = []
    def build_panel(pi, p, starts, flags, plan):
        pid = p["id"]
        _check_set_furniture(p, (p.get("scene") or {}).get("items") or [], f"panels[{pi}].scene.items", flags)
        cast_specs = [specs[c] for c in p.get("cast", [])]
        scene_def = p.get("scene") or _infer_scene(p, beats, cast_specs)
        st = A.PanelState()
        bubbles: list = []                         # speech bubbles: a step's "say" for as long as the step runs
        pile_members: set = set()                  # ids of the objects that start in a pile (people stand BESIDE a pile)
        z = 0
        where = f"panels[{pi}].scene"
        items = [it for it in (scene_def.get("items") or []) if isinstance(it, dict)]
        for it in items:
            if it.get("prop") not in PROPS:
                _flag(flags, f"{where}.items", "unknown_prop", f"item prop {it.get('prop')!r} is not in the prop registry "
                      f"({', '.join(PROPS)})", it.get("prop"))
            elif get_prop(it["prop"]).kind == "hand_tool":
                _flag(flags, f"{where}.items", "unknown_prop", f"{it['prop']!r} is a hand tool (a measure action brings it out)",
                      it["prop"])
        if not flags:
            st.furniture = _place_furniture(items, where, flags)
            for k, it in enumerate(i for i in items if _is_kind(i.get("prop"), "object")):
                prop = get_prop(it["prop"])
                oid = str(it.get("id") or it["prop"])
                if oid in st.objects:
                    _flag(flags, f"{where}.items", "unknown_item", f"two items are called {oid!r}", oid)
                    continue
                sf = _surface(it, st.furniture, f"{where}.items", flags)
                if sf:
                    x, y = _surface_x(it, sf[0], "center"), sf[1] - prop.h / 2
                else:
                    at = it.get("at", "center")
                    try:
                        x = FURN_AT[at] if isinstance(at, str) and at in FURN_AT else float(at)
                    except (TypeError, ValueError):
                        _flag(flags, f"{where}.items", "unknown_item", f"{oid!r}: 'at' {at!r} is not left, center, right or a number", at)
                        continue
                    y = prop.rest_y
                    taken = ([(f_.x - get_prop(f_.prop).w / 2, f_.x + get_prop(f_.prop).w / 2) for f_ in st.furniture.values()]
                             + _group_spans(scene_def)
                             + [(o_.rig(0)["bx"] - get_prop(o_.prop).w / 2, o_.rig(0)["bx"] + get_prop(o_.prop).w / 2)
                                for o_ in st.objects.values() if o_.on is None])
                    x = _clear_floor_x(x, prop.w, taken)
                st.objects[oid] = A.ObjectState(oid, it["prop"], Rig(bx=x, by=y, br=0.0, bf=1.0, bs=prop.s0), z=1 + k,
                                                on=sf[0].id if sf else None)
        for pile in scene_def.get("piles", []):
            prop = pile.get("prop", "block")
            if prop not in PROPS or get_prop(prop).kind != "object":
                _flag(flags, f"panels[{pi}].scene.piles", "unknown_prop", f"prop {prop!r} is not an object prop", prop)
                continue
            sf = _surface(pile, st.furniture, f"{where}.piles", flags)
            base = sf[1] if sf else FLOOR
            at = _surface_x(pile, sf[0], "left") if sf else pile.get("at", "left")
            pos = _pile_layout(get_prop(prop), int(pile.get("count", 5)), at, seed=sum(map(ord, str(pid))), base=base)
            ids = []
            for k, (x, y, r) in enumerate(pos):
                oid = f"{pile.get('id', 'pile')}{k}"
                st.objects[oid] = A.ObjectState(oid, prop, Rig(bx=x, by=y, br=r, bf=1.0, bs=get_prop(prop).s0),
                                                z=-(z + k), home=pile.get("id"), on=sf[0].id if sf else None)
                ids.append(oid)
                pile_members.add(oid)
            z += len(pos)
            st.piles[pile.get("id", "pile")] = ids
        for grp in scene_def.get("slots", []):
            prop = grp.get("prop", "block")
            if prop not in PROPS or get_prop(prop).kind != "object":
                _flag(flags, f"panels[{pi}].scene.slots", "unknown_prop", f"prop {prop!r} is not an object prop", prop)
                continue
            sf = _surface(grp, st.furniture, f"{where}.slots", flags)
            st.slots[grp.get("id", "slots")] = _slot_layout(
                get_prop(prop), int(grp.get("cols", 3)), int(grp.get("rows", 1)),
                _surface_x(grp, sf[0], "right") if sf else grp.get("at", "right"), sf[1] if sf else FLOOR)
        _check_at_numbers(scene_def, where, flags)
        if st.furniture or st.objects:
            _check_overlaps(st, scene_def, where, flags)
        # actors
        actors = {}
        pile_x = [st.obj(ids[0]).at(0)[0] for ids in st.piles.values() if ids]
        start0 = (max(pile_x) + 140) if pile_x else 380.0
        n_cast = len(p.get("cast", []))
        prefs = _free_xs(st.furniture, n_cast) if st.furniture else [start0 + MIN_START_GAP * k for k in range(n_cast)]
        free = starts if starts is not None else _start_xs(st, prefs, n_cast)
        for k, cid in enumerate(p.get("cast", [])):
            spec = specs[cid]
            face = {**A.face_for("calm"), **{kk: v for kk, v in spec.get("face", {}).items() if kk in FACE0}}
            face = {**FACE0, **face}
            dflt = free[k]
            x0 = float(p.get("start_x", {}).get(cid, dflt)) if isinstance(p.get("start_x"), dict) else dflt
            rig = Rig(x=x0, tool=0.0, bub=0.0, **BODY0, **face)
            actors[cid] = A.ActorState(cid, rig, x0, spec)
        st.actors = actors
        # beats
        t = 0.0
        for bi, b in enumerate(beats):
            steps = (b.get("steps") or {}).get(pid, [])
            by_actor: dict[str, list] = {}
            for si, stp in enumerate(steps):
                by_actor.setdefault(stp["who"], []).append((si, stp))
            for cid, items in by_actor.items():
                durs = [float(it.get("seconds") or A.ACTIONS[it["action"]].default_s) for _, it in items]
                need = sum(durs)
                avail = b["_seconds"]
                k = min(avail / need, 1.25) if need > 0 else 1.0
                for (si, it), d in zip(items, durs):
                    if d * k < A.ACTIONS[it["action"]].min_s - 1e-9:
                        _flag(flags, f"beats[{bi}].{pid}[{si}]", "timing",
                              f"{it['action']} needs at least {A.ACTIONS[it['action']].min_s:g} s; the beat's "
                              f"{avail:g} s is too short for its {len(items)} step(s)")
                if flags:
                    continue
                cur = t
                actor = actors[cid]
                for (si, it), d in zip(items, durs):
                    dd = d * k
                    params = {kk: v for kk, v in it.items() if kk not in ("who", "action", "emotion", "detail", "seconds", "say")}
                    if it.get("say"):
                        bubbles.append({"who": cid, "text": it["say"].strip(), "t0": round(cur, 3), "t1": round(cur + dd, 3)})
                    pre = actor.posture
                    try:
                        A.ACTIONS[it["action"]].fn(st, actor, cur, dd, it.get("emotion", "calm"), params)
                    except A.ActionError as e:
                        _flag(flags, f"beats[{bi}].{pid}[{si}]", "action_error", str(e), it["action"])
                    actor.log.append((cur, cur + dd, pre, actor.posture))
                    plan.append({"panel": pid, "beat": b.get("beat", bi + 1), "who": cid, "action": it["action"],
                                 "emotion": it.get("emotion", "calm"), "start": round(cur, 2), "end": round(cur + dd, 2),
                                 "detail": it.get("detail", "")})
                    cur += dd
            t += b["_seconds"]
        objs = [{"id": o.id, "prop": o.prop, "rig": o.rig, "z": o.z, "holds": [tuple(h) for h in o.holds],
                 "pile": o.id in pile_members}
                for o in st.objects.values()]
        label = p.get("label")
        timed, t_ = [], 0.0                                   # beat labels ("DAY 2"): the pill changes at the beat's start
        for b in beats:
            bl = b.get("label")
            txt = bl if isinstance(bl, str) else (bl.get(pid) if isinstance(bl, dict) else None)
            if txt:
                timed.append({"text": txt.strip(), "t0": round(t_, 3), "position": p.get("label_position", "top")})
            t_ += b["_seconds"]
        if timed and timed[0]["t0"] > 0:
            timed.insert(0, {"text": label, "t0": 0.0, "position": p.get("label_position", "top")})
        return {"id": pid, "set": p["_set"], "camera": p.get("camera"),
                           "label": {"text": label, "position": p.get("label_position", "top")} if label else None,
                           "actors": [{"id": cid, "spec": a.spec, "rig": a.rig, "log": a.log,
                                       "blinks": auto_blinks(total + ec_secs, seed=(pi * 31 + k * 7 + 3))}
                                      for k, (cid, a) in enumerate(actors.items())],
                           "objects": objs,
                           "furniture": [{"id": f.id, "prop": f.prop, "x": f.x} for f in st.furniture.values()],
                           **({"bubbles": bubbles} if bubbles else {}), **({"labels": timed} if timed else {})}

    for pi, p in enumerate(s["panels"]):
        # natural start positions first; when actors overlap (or one ends up on a desk or bed, or is cropped) at any moment,
        # auto-space: try other start spots, closest to the natural ones first, and keep the first that is clean
        best, tried = None, 0
        starts_list = [None]
        n_cast = len(p.get("cast", []))
        for attempt in range(1 + MAX_RESPACE):
            fl, pl = [], []
            if attempt and (not starts_list[1:] or attempt >= len(starts_list)):
                break
            starts = starts_list[attempt]
            out = build_panel(pi, p, starts, fl, pl)
            if not fl:
                _check_panel_layout(out, pi, total, layout, len(s["panels"]), fl, frame)
            if best is None or len(fl) < len(best[1]):
                best = (out, fl, pl)
            if not fl or {f["kind"] for f in fl} - {"overlap", "floor", "crop", "layout"} or n_cast == 0:
                break
            if attempt == 0:
                nat = [a_["rig"].T["x"](0) for a_ in out["actors"]]
                blocked = ([(f_["x"] - get_prop(f_["prop"]).w / 2 - BODY_HALF - 10, f_["x"] + get_prop(f_["prop"]).w / 2 + BODY_HALF + 10)
                            for f_ in out["furniture"] if "lie" in get_prop(f_["prop"]).anchors
                            or ("surface" in get_prop(f_["prop"]).anchors and not get_prop(f_["prop"]).anchors.get("standing"))]
                           + [(o_["rig"](0)["bx"] - get_prop(o_["prop"]).w / 2 - 55, o_["rig"](0)["bx"] + get_prop(o_["prop"]).w / 2 + 55)
                              for o_ in out["objects"] if not o_.get("pile")
                              and o_["rig"](0)["by"] + get_prop(o_["prop"]).h / 2 >= FLOOR - 6])
                starts_list = [None] + _start_candidates(nat, blocked)
        out, fl, pl = best
        flags.extend(fl)
        plan.extend(pl)
        panels_out.append(out)
    if flags:
        return {"story": s, "scene": None, "flags": flags, "plan": plan}
    end_card = None
    if ec:
        lines = [str(x) for x in ec.get("lines", []) if str(x).strip()]
        end_card = {"start": total, "fade": 0.4, "dim": 0.62, "band": ec.get("style") != "classic",
                    "lines": [{"text": ln, "size": 104 if i == len(lines) - 1 and len(lines) > 1 else 78,
                               "colour": "#FFD24A" if i == len(lines) - 1 and len(lines) > 1 else "#FFFFFF"}
                              for i, ln in enumerate(lines)]}
    scene = {"id": _slug(s.get("title") or "story"), "fps": fps, "seconds": total + ec_secs, "size": [1080, 1920],
             "layout": {"type": layout["type"], "divider": 10, **({"bars": layout["_bars"]} if layout.get("_bars") else {})},
             "panels": panels_out, "end_card": end_card,
             "beat_starts": _beat_starts(beats)}
    return {"story": s, "scene": scene, "flags": [], "plan": plan}


def _beat_starts(beats):
    out, t = [], 0.0
    for b in beats:
        out.append(round(t, 3))
        t += b["_seconds"]
    return out


def _slug(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:50] or "story"
