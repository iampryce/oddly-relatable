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

from . import actions as A
from .characters import check as check_character
from .props import PROPS, get_prop
from .rig import BODY0, FACE0, auto_blinks
from .draw import FLOOR
from .sets import SETS, set_id
from .styles import check_style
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


def compile_story(story: dict, set_override: str | None = None, fps: int = FPS) -> dict:
    """-> {"story": normalised, "scene": scene dict (or None), "flags": [...], "plan": [...steps with times]}."""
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
    if layout.get("type") == "side" and len(s["panels"]) > 2:
        _flag(flags, "layout", "schema", "a vertical video is too narrow for more than 2 side-by-side panels "
              "(use stack, or 2 panels)")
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
    for cid, spec in (s.get("characters") or {}).items():
        if isinstance(spec, dict) and "saved" in spec:
            _flag(flags, f"characters.{cid}", "character", "saved character not filled in (the dashboard does this)")
            continue
        full, cflags = check_character(spec, f"characters.{cid}")
        for f in cflags:
            _flag(flags, f["field"], "character", f["message"].split(": ", 1)[-1], f["value"])
        specs[cid] = full
    # panels
    if not s.get("panels"):
        _flag(flags, "panels", "schema", "the story has no panels")
    pids = [p.get("id") for p in s.get("panels", [])]
    if len(set(pids)) != len(pids):
        _flag(flags, "panels", "schema", "panel ids must be unique")
    default_set = set_override or s.get("set") or "plain"
    for i, p in enumerate(s.get("panels", [])):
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
    for pi, p in enumerate(s["panels"]):
        pid = p["id"]
        cast_specs = [specs[c] for c in p.get("cast", [])]
        scene_def = p.get("scene") or _infer_scene(p, beats, cast_specs)
        st = A.PanelState()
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
                st.objects[oid] = A.ObjectState(oid, it["prop"], Rig(bx=x, by=y, br=0.0, bf=1.0, bs=prop.s0), z=1 + k)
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
                                                z=-(z + k), home=pile.get("id"))
                ids.append(oid)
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
        if layout.get("type") == "side" and not p.get("camera"):
            # a side panel is half the frame wide: zoom 1.2 still shows the whole visible stage (nothing cropped); characters
            # are small there, which is why the prompt prefers stack
            p["camera"] = {"zoom": 1.2}
        # actors
        actors = {}
        pile_x = [st.obj(ids[0]).at(0)[0] for ids in st.piles.values() if ids]
        start0 = (max(pile_x) + 140) if pile_x else 380.0
        free = _free_xs(st.furniture, len(p.get("cast", []))) if st.furniture else None
        for k, cid in enumerate(p.get("cast", [])):
            spec = specs[cid]
            face = {**A.face_for("calm"), **{kk: v for kk, v in spec.get("face", {}).items() if kk in FACE0}}
            face = {**FACE0, **face}
            dflt = free[k] if free else start0 + 150 * k
            x0 = float(p.get("start_x", {}).get(cid, dflt)) if isinstance(p.get("start_x"), dict) else dflt
            rig = Rig(x=x0, tool=0.0, bub=0.0, **BODY0, **face)
            actors[cid] = A.ActorState(cid, rig, x0, spec)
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
                    params = {kk: v for kk, v in it.items() if kk not in ("who", "action", "emotion", "detail", "seconds")}
                    try:
                        A.ACTIONS[it["action"]].fn(st, actor, cur, dd, it.get("emotion", "calm"), params)
                    except A.ActionError as e:
                        _flag(flags, f"beats[{bi}].{pid}[{si}]", "action_error", str(e), it["action"])
                    plan.append({"panel": pid, "beat": b.get("beat", bi + 1), "who": cid, "action": it["action"],
                                 "emotion": it.get("emotion", "calm"), "start": round(cur, 2), "end": round(cur + dd, 2),
                                 "detail": it.get("detail", "")})
                    cur += dd
            t += b["_seconds"]
        objs = [{"id": o.id, "prop": o.prop, "rig": o.rig, "z": o.z, "holds": [tuple(h) for h in o.holds]}
                for o in st.objects.values()]
        label = p.get("label")
        panels_out.append({"id": pid, "set": p["_set"], "camera": p.get("camera"),
                           "label": {"text": label, "position": p.get("label_position", "top")} if label else None,
                           "actors": [{"id": cid, "spec": a.spec, "rig": a.rig,
                                       "blinks": auto_blinks(total + ec_secs, seed=(pi * 31 + k * 7 + 3))}
                                      for k, (cid, a) in enumerate(actors.items())],
                           "objects": objs,
                           "furniture": [{"id": f.id, "prop": f.prop, "x": f.x} for f in st.furniture.values()]})
    if flags:
        return {"story": s, "scene": None, "flags": flags, "plan": plan}
    end_card = None
    if ec:
        lines = [str(x) for x in ec.get("lines", []) if str(x).strip()]
        end_card = {"start": total, "fade": 0.4, "dim": 0.62,
                    "lines": [{"text": ln, "size": 104 if i == len(lines) - 1 and len(lines) > 1 else 78,
                               "colour": "#FFD24A" if i == len(lines) - 1 and len(lines) > 1 else "#FFFFFF"}
                              for i, ln in enumerate(lines)]}
    scene = {"id": _slug(s.get("title") or "story"), "fps": fps, "seconds": total + ec_secs, "size": [1080, 1920],
             "layout": {"type": layout["type"], "divider": 10}, "panels": panels_out, "end_card": end_card,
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
