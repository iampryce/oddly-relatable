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
                        "slots": [{"id": "wall", "prop": "block", "cols": 3, "rows": 3, "at": "right"}]}}],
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
from .sets import SETS, set_id
from .styles import check_style
from .timeline import Rig

STORY_SCHEMA_VERSION = 1
FPS = 24
MAX_SECONDS = 120
PILE_AT = {"left": 290.0, "center": 500.0, "centre": 500.0, "right": 784.0}
SLOT_AT = {"left": 216.0, "center": 500.0, "centre": 500.0, "right": 784.0}
HOLDING_ACTIONS = {"pick_up", "carry", "place"}
# size limits (a pasted story is untrusted input: keep compile and render time bounded)
LIMITS = {"panels": 4, "characters": 8, "beats": 40, "steps_per_beat": 30, "pile": 30, "slots": 30}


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


def _pile_layout(prop, n, at, seed):
    """A heap: rows of 5, 3, 2, 1 ... from the floor up, slightly jumbled. Returned top first (the next to pick)."""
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
        y = prop.rest_y - r * (prop.h - 2) - (3 if r else 0)
        for i in range(k):
            x = cx + (i - (k - 1) / 2) * (prop.w + 6) + rnd.uniform(-8, 8)
            pos.append((x, y, rnd.uniform(-0.35, 0.35) if r else rnd.uniform(-0.08, 0.08)))
    pos.reverse()   # top first
    return pos


def _slot_layout(prop, cols, rows, at):
    cx = SLOT_AT.get(at, at) if isinstance(at, str) else float(at)
    out = []
    for r in range(rows):
        for c in range(cols):
            out.append({"x": cx + (c - (cols - 1) / 2) * (prop.w + 2), "y": prop.rest_y - r * prop.h, "r": 0.0, "obj": None})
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
        for pile in scene_def.get("piles", []):
            prop = pile.get("prop", "block")
            if prop not in PROPS or get_prop(prop).kind != "object":
                _flag(flags, f"panels[{pi}].scene.piles", "unknown_prop", f"prop {prop!r} is not an object prop", prop)
                continue
            pos = _pile_layout(get_prop(prop), int(pile.get("count", 5)), pile.get("at", "left"), seed=sum(map(ord, str(pid))))
            ids = []
            for k, (x, y, r) in enumerate(pos):
                oid = f"{pile.get('id', 'pile')}{k}"
                st.objects[oid] = A.ObjectState(oid, prop, Rig(bx=x, by=y, br=r, bf=1.0), z=-(z + k), home=pile.get("id"))
                ids.append(oid)
            z += len(pos)
            st.piles[pile.get("id", "pile")] = ids
        for grp in scene_def.get("slots", []):
            prop = grp.get("prop", "block")
            if prop not in PROPS or get_prop(prop).kind != "object":
                _flag(flags, f"panels[{pi}].scene.slots", "unknown_prop", f"prop {prop!r} is not an object prop", prop)
                continue
            st.slots[grp.get("id", "slots")] = _slot_layout(get_prop(prop), int(grp.get("cols", 3)),
                                                            int(grp.get("rows", 1)), grp.get("at", "right"))
        # actors
        actors = {}
        pile_x = [st.obj(ids[0]).at(0)[0] for ids in st.piles.values() if ids]
        start0 = (max(pile_x) + 140) if pile_x else 380.0
        for k, cid in enumerate(p.get("cast", [])):
            spec = specs[cid]
            face = {**A.face_for("calm"), **{kk: v for kk, v in spec.get("face", {}).items() if kk in FACE0}}
            face = {**FACE0, **face}
            x0 = float(p.get("start_x", {}).get(cid, start0 + 150 * k)) if isinstance(p.get("start_x"), dict) else start0 + 150 * k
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
                           "objects": objs})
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
