"""The action library (M2): reusable, parametric keyframe generators. An action writes keyframes on one actor's rig (and
on the objects it touches) for a time window, and updates the panel's scene state. New actions are added with
@action(...) and need no compiler change; the compiler only looks names up here.

Every action is called as fn(ctx, actor, t0, dur, emotion, params) where
  ctx    PanelState: the panel's objects (rigs, hold windows), piles and slot groups, last placed object
  actor  ActorState: the rig, where the actor stands, what they hold
  params the story's parameters for this step: target (a pile / slot group / object id / "left|center|right" / an x),
         crooked (place), times (nod, measure), ... (see each action's doc)
The face follows the emotion (EMOTIONS) unless the action sets its own face.

Every actor has a posture ("stand", "sit" on a chair or bed edge, "lie" in a bed). Each action lists the postures it works
in (default: standing only); a step in the wrong posture is FLAGGED with what to do first (sit, stand_up, wake_up), never
guessed. The everyday actions (sit, sleep, use_phone, read, eat, run, jump, wave ...) are in actions_everyday.py.

Movements reuse anim.py v6's poses (crouch to reach, carry at shoulder height, the sigh, the shrug, the proud pose,
the tape measure and spirit level hand positions), scaled to the step's duration."""
from __future__ import annotations

import math
import functools
from dataclasses import dataclass, field
from typing import Callable

from .draw import FLOOR
from .props import get_prop
from .timeline import Rig, clamp

# ---------- emotions -> face channels ----------
EMOTIONS = {
    "happy": dict(eye=1.0, brow=0.3, mc=0.85, mo=0.0, happy=0.0),
    "calm": dict(eye=1.0, brow=0.0, mc=0.4, mo=0.0, happy=0.0),
    "unsure": dict(eye=0.55, brow=0.85, mc=-0.15, mo=0.0, happy=0.0),
    "frustrated": dict(eye=0.8, brow=-1.0, mc=-0.9, mo=0.0, happy=0.0),
    "tired": dict(eye=0.45, brow=0.6, mc=-0.3, mo=0.0, happy=0.0),
    "proud": dict(eye=0.9, brow=0.45, mc=1.0, mo=0.0, happy=0.0),
    "satisfied": dict(eye=0.9, brow=0.25, mc=0.7, mo=0.0, happy=0.0),
}
FACE_KEYS = ("eye", "brow", "mc", "mo", "happy")


def face_for(emotion: str) -> dict:
    return dict(EMOTIONS.get(emotion, EMOTIONS["calm"]))


CARRY_Y = 612.0          # centre height of a carried object (anim.py's block carry)
STAND_OFF = 125.0        # how far from an object an actor stands to work on it
ANCHORS = {"left": 260.0, "center": 500.0, "centre": 500.0, "right": 760.0}


# ---------- scene state ----------
@dataclass
class ObjectState:
    id: str
    prop: str
    rig: Rig
    z: float = 0.0
    holds: list = field(default_factory=list)      # [actor_id, t0, t1]
    home: str | None = None                        # the pile or slot group it is in
    on: str | None = None                          # the furniture id whose top it rests on (None: the floor, or moved)

    def at(self, t):
        v = self.rig(t)
        return v['bx'], v['by'], v['br'], v.get('bf', 1.0)


@dataclass
class ActorState:
    id: str
    rig: Rig
    x: float
    spec: dict
    held: str | None = None                        # object id in the hands
    carry_side: float = 1.0
    t: float = 0.0                                 # where this actor's timeline has reached
    posture: str = "stand"                         # "stand" | "sit" | "lie"
    seat: str | None = None                        # the furniture id they sit or lie on
    base_crouch: float = 0.0                       # the crouch of their resting posture (sitting = about 0.9)
    log: list = field(default_factory=list)        # [(t0, t1, posture before, posture after)] per step (compiler checks)


@dataclass
class FurnitureState:
    id: str
    prop: str
    x: float
    beside: str | None = None      # a chair placed beside this desk (the one allowed overlap)


@dataclass
class PanelState:
    objects: dict = field(default_factory=dict)    # id -> ObjectState
    piles: dict = field(default_factory=dict)      # pile id -> [object ids, top first]
    slots: dict = field(default_factory=dict)      # slot group id -> [{"x", "y", "r", "obj"}]
    last_placed: str | None = None
    furniture: dict = field(default_factory=dict)  # id -> FurnitureState (chairs, desks, beds: fixed)
    actors: dict = field(default_factory=dict)     # id -> ActorState (the panel's cast; talk looks at another actor)

    def obj(self, oid) -> ObjectState:
        return self.objects[oid]


class ActionError(ValueError):
    """A step that cannot run (the compiler turns it into a flag)."""


@dataclass
class Action:
    name: str
    fn: Callable
    default_s: float
    min_s: float
    doc: str
    params: dict
    needs: str = ""
    uses: str = ""      # the capability tag of the objects it works with (props.py), e.g. "drinkable"


# What must be true before each action (told to ChatGPT; the compiler flags a step that breaks it).
NEEDS = {"pick_up": "empty hands", "carry": "holding an object", "place": "holding an object",
         "nudge": "empty hands and an object already placed", "inspect": "an object held or already placed",
         "measure_tape": "empty hands and an object already placed", "spirit_level": "empty hands and an object already placed",
         "shrug": "empty hands", "proud_pose": "empty hands"}


ACTIONS: dict[str, Action] = {}

ALL_POSTURES = ("stand", "sit", "lie")
_POSTURE_WORD = {"stand": "standing", "sit": "sitting", "lie": "lying in bed"}
_POSTURE_NEEDS = {("stand",): "standing", ("sit",): "sitting", ("lie",): "lying in bed", ("stand", "sit"): ""}


def _needs_text(name: str, postures: tuple) -> str:
    parts = [NEEDS.get(name, "")]
    parts.append(_POSTURE_NEEDS.get(tuple(p for p in ALL_POSTURES if p in postures), ""))
    return "; ".join(x for x in parts if x)


def _posture_error(name: str, now: str, postures: tuple) -> str:
    """The flag text for a step in the wrong posture: what the actor is, what the action needs, what to do first."""
    if "stand" in postures:
        fix = "stand_up first" if now == "sit" else "wake_up, then stand_up"
    elif "sit" in postures:
        fix = "sit down first" if now == "stand" else "wake_up first"
    else:
        fix = "sleep first"
    return (f"{name}: the actor is {_POSTURE_WORD[now]} but this action needs them "
            f"{' or '.join(_POSTURE_WORD[p] for p in postures)} ({fix})")


def action(name: str, default_s: float, min_s: float, doc: str, params: dict | None = None,
           postures: tuple = ("stand",), needs: str | None = None, uses: str = ""):
    """Register an action. postures: where the actor may be when it starts ("stand", "sit", "lie"); the registered
    function checks it and raises ActionError (a flag) otherwise. The undecorated function is returned for direct calls."""
    def deco(fn):
        @functools.wraps(fn)
        def checked(ctx, actor, t0, dur, emotion, params_):
            if actor.posture not in postures:
                raise ActionError(_posture_error(name, actor.posture, postures))
            return fn(ctx, actor, t0, dur, emotion, params_)
        ACTIONS[name] = Action(name, checked, default_s, min_s, doc, params or {},
                               needs if needs is not None else _needs_text(name, postures), uses)
        return fn
    return deco


def list_actions() -> list[dict]:
    return [{"name": a.name, "seconds": a.default_s, "min_seconds": a.min_s, "doc": a.doc, "params": a.params,
             "needs": a.needs, "uses": a.uses} for a in ACTIONS.values()]


# ---------- helpers ----------
def _ex_to(actor, t0, t1, idx: float):
    """Cut-out heads: change to head number idx with a HARD CUT at t0 (owner 2026-12-01: no visible double face). The cut is one
    keyframe, so at 24 fps no frame ever shows two faces."""
    if abs(actor.rig.T["ex_b"](t0) - idx) < 1e-9 and actor.rig.T["exmix"](t0) >= 1.0:
        return
    actor.rig.set(t0, ex_a=float(idx), ex_b=float(idx), exmix=1.0)


def _face(actor, t0, t1, emotion, **extra):
    vals = {**face_for(emotion), **extra}
    actor.rig.move(t0, t1, **{k: v for k, v in vals.items() if k in actor.rig.T})
    h = actor.spec.get("heads")
    if isinstance(h, dict) and "emotion_index" in h and emotion in h["emotion_index"]:
        _ex_to(actor, t0, t1, h["emotion_index"][emotion])       # a cut-out head swaps expression (a smooth blend)


def hand_pose(actor, t, left=None, right=None):
    """Switch a hand's pose at time t (rig.HAND_POSES: open, point, fist, grip, wave, typing); line-body characters draw it."""
    from .rig import HAND_POSES
    vals = {}
    if left is not None:
        vals["hpl"] = float(HAND_POSES.index(left))
    if right is not None:
        vals["hpr"] = float(HAND_POSES.index(right))
    if vals:
        actor.rig.set(t, **vals)


def set_expression(actor, t0, t1, name: str):
    """Cut-out characters: blend to the head image called `name` (calm, happy, sad ...) when the character has one; no-op else."""
    h = actor.spec.get("heads")
    if isinstance(h, dict) and name in h.get("expr_index", {}):
        _ex_to(actor, t0, t1, h["expr_index"][name])


def _resolve_x(ctx: PanelState, target, default=None) -> float:
    if isinstance(target, (int, float)):
        return float(target)
    if isinstance(target, str):
        if target in ANCHORS:
            return ANCHORS[target]
        if target in ctx.objects:
            return ctx.obj(target).at(1e9)[0]
        if target in ctx.furniture:
            return ctx.furniture[target].x
        if target in ctx.actors:
            return ctx.actors[target].x
        if target in ctx.piles and ctx.piles[target]:
            return ctx.obj(ctx.piles[target][0]).at(0)[0]
        if target in ctx.slots:
            free = [s for s in ctx.slots[target] if s["obj"] is None]
            return (free or ctx.slots[target])[0]["x"]
    if default is not None:
        return default
    raise ActionError(f"unknown target {target!r}")


STAGE_MIN, STAGE_MAX = 120.0, 880.0    # where a character's centre may be so the body is not cropped (the frame shows 50-950)


def check_on_stage(x: float, what: str = "walk"):
    if not STAGE_MIN <= x <= STAGE_MAX:
        raise ActionError(f"the {what} would go off the stage (x = {x:.0f}; the stage is {STAGE_MIN:.0f} to {STAGE_MAX:.0f}): "
                          f"move the thing it goes to nearer the middle")


# Furniture an actor must never stand ON or IN: a desk (a standing figure would look planted on it) and a bed. A counter is
# fine to stand behind (anchor "standing"), a chair is sat on.
def blocking_spans(ctx) -> list:
    out = []
    for f in ctx.furniture.values():
        a = get_prop(f.prop).anchors
        if "lie" in a or ("surface" in a and not a.get("standing")):
            half = get_prop(f.prop).w / 2
            out.append((f, f.x - half, f.x + half))
    return out


STEP_OUT = 52.0         # how far past the end of a desk or bed a standing actor stops (their body half-width + a margin)


def clear_x(ctx, x: float, near: float | None = None) -> float:
    """x moved to the floor beside any desk or bed it falls inside (feet on the floor, never on the furniture): the exit
    nearest `near` (default x) that is on the stage, else x unchanged (the compiler then flags it)."""
    near = x if near is None else near
    for _ in range(3):                                     # an exit may fall inside the next piece
        for f, x0, x1 in blocking_spans(ctx):
            if x0 + 4 < x < x1 - 4:
                exits = [e for e in (x0 - STEP_OUT, x1 + STEP_OUT) if STAGE_MIN <= e <= STAGE_MAX]
                if not exits:
                    return x
                x = min(exits, key=lambda e: abs(e - near))
                break
        else:
            return x
    return x


def _walk(actor, t0, t1, x, ctx=None, look=None, inside_ok=False):
    """Walk to x (the held object comes along). Standing actors never end up on a desk or bed (clear_x), except when the
    action is to sit or lie there (inside_ok)."""
    if ctx is not None and not inside_ok:
        x = clear_x(ctx, x)
    if abs(x - actor.x) < 1:
        return
    check_on_stage(x)
    side = 1.0 if x > actor.x else -1.0
    look = side if look is None else look
    actor.rig.move(t0, min(t0 + 0.25, t1), px=look * 0.9, py=0.4, crouch=0.0, lean=0.0, hw=0.0)
    actor.rig.move(t0, t1, x=x)
    if actor.held and ctx is not None:
        o = ctx.obj(actor.held)
        o.rig.move(t0, t1, bx=x + 50 * actor.carry_side)
    actor.x = x


def _stand_for(actor, ox) -> tuple[float, float]:
    """Where to stand to work on an object at ox, and the reach side (-1 object on the left)."""
    side = -1.0 if ox < actor.x else 1.0
    return ox - side * STAND_OFF, side


def _crouch_for(y) -> float:
    """How low to crouch to reach an object centred at y (anim.py: 0.6 at the floor row, less higher up)."""
    return clamp(0.6 - (777 - y) * 0.0046, 0.05, 0.75)


def _target_object(ctx: PanelState, actor: ActorState, params) -> ObjectState:
    tgt = params.get("target")
    if tgt in ctx.objects:
        return ctx.obj(tgt)
    if actor.held and tgt in (None, "held"):
        return ctx.obj(actor.held)
    if tgt in (None, "last", "last_placed") and ctx.last_placed:
        return ctx.obj(ctx.last_placed)
    raise ActionError(f"needs an object to work on (target {tgt!r}); nothing placed or held yet")


# ---------- actions ----------
@action("idle", 2.0, 0.3, "Stand (or sit) and breathe; the face shows the emotion.", postures=ALL_POSTURES)
def a_idle(ctx, actor, t0, dur, emotion, params):
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("walk_to", 1.0, 0.4, "Walk to a target (pile, slot group, object, left/center/right or an x).",
        {"target": "where to go"})
def a_walk_to(ctx, actor, t0, dur, emotion, params):
    x = _resolve_x(ctx, params.get("target", "center"))
    if params.get("target") in ctx.objects or params.get("target") in ctx.piles or params.get("target") in ctx.slots:
        x, _ = _stand_for(actor, x)
    _walk(actor, t0, t0 + dur, x, ctx)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("pick_up", 1.3, 0.7, "Go to a pile (or an object), crouch, grip it and lift it to carrying height. The pile "
        "shrinks by one.", {"target": "pile id or object id (default: the panel's first pile)"})
def a_pick_up(ctx, actor, t0, dur, emotion, params):
    if actor.held:
        raise ActionError("pick_up: already holding something (place it first)")
    tgt = params.get("target")
    if tgt is None or tgt == "pile":
        tgt = next((p for p, ids in ctx.piles.items() if ids), None)
        if tgt is None:
            raise ActionError("pick_up: no pile with anything left in this panel")
    if tgt in ctx.piles:
        if not ctx.piles[tgt]:
            raise ActionError(f"pick_up: pile {tgt!r} is empty")
        oid = ctx.piles[tgt].pop(0)
    elif tgt in ctx.objects:
        oid = tgt
        for ids in ctx.piles.values():
            if oid in ids:
                ids.remove(oid)
        for grp in ctx.slots.values():
            for s in grp:
                if s["obj"] == oid:
                    s["obj"] = None
    else:
        raise ActionError(f"pick_up: unknown target {tgt!r}")
    o = ctx.obj(oid)
    ox, oy, orr, of = o.at(t0)
    prop = get_prop(o.prop)
    stand, side = _stand_for(actor, ox)
    cx_ = clear_x(ctx, stand, near=ox)
    if cx_ != stand:                                       # the thing is on a desk: stand beside it, within arm's reach
        if abs(cx_ - ox) > 150:
            raise ActionError(f"pick_up: the {o.prop} is on the desk, out of reach from beside it (sit at the desk first, or "
                              f"put it at the desk's left or right end)")
        stand = cx_
        side = 1.0 if ox >= stand else -1.0
    k = dur / 1.3
    tw, tg, tl = t0 + 0.7 * k, t0 + 1.0 * k, t0 + 1.3 * k
    _walk(actor, t0, tw, stand, ctx, look=side)
    gl, gr = prop.grips(ox, oy, orr, of)
    actor.rig.set(tw, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    actor.rig.move(tw, tg, crouch=_crouch_for(oy), lean=0.35 * side if side > 0 else -0.35, hw=1, py=1, px=0.8 * side)
    actor.carry_side = -side
    cx = stand + 50 * actor.carry_side
    o.rig.move(tg, tl, bx=cx, by=CARRY_Y, br=0.0)
    actor.rig.move(tg, tl, crouch=0.04, lean=0, px=actor.carry_side, py=0.4)
    _face(actor, t0, tg, emotion)
    o.holds.append([actor.id, tg, 1e9])
    o.home = None
    o.on = None
    actor.held = oid


@action("carry", 0.8, 0.4, "Walk with the held object to a target (default: the first slot group).",
        {"target": "slot group, object, left/center/right or an x"})
def a_carry(ctx, actor, t0, dur, emotion, params):
    if not actor.held:
        raise ActionError("carry: not holding anything (pick_up first)")
    tgt = params.get("target") or next(iter(ctx.slots), "right")
    x = _resolve_x(ctx, tgt)
    if tgt in ctx.slots or tgt in ctx.objects:
        x = x - STAND_OFF if x > actor.x else x + STAND_OFF
    _walk(actor, t0, t0 + dur, x, ctx)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


def _free_slot(ctx, group):
    if group is None:
        group = next((g for g, ss in ctx.slots.items() if any(s["obj"] is None for s in ss)), None)
        if group is None:
            raise ActionError("place: no free slot in this panel")
    if group not in ctx.slots:
        raise ActionError(f"place: unknown slot group {group!r}")
    free = [s for s in ctx.slots[group] if s["obj"] is None]
    if not free:
        raise ActionError(f"place: slot group {group!r} is full")
    return group, free[0]


@action("place", 1.1, 0.5, "Carry the held object to the next free slot (or a position) and set it down. "
        "crooked: true sets it slightly askew.", {"target": "slot group id or left/center/right/x", "crooked": "bool"})
def a_place(ctx, actor, t0, dur, emotion, params):
    if not actor.held:
        raise ActionError("place: not holding anything (pick_up first)")
    o = ctx.obj(actor.held)
    prop = get_prop(o.prop)
    tgt = params.get("target")
    if tgt in (None, "slots") or tgt in ctx.slots:
        group, slot = _free_slot(ctx, None if tgt in (None, "slots") else tgt)
        sx, sy, sr = slot["x"], slot["y"], slot["r"]
        slot["obj"] = o.id
        o.home = group
    else:
        sx, sy, sr = _resolve_x(ctx, tgt), prop.rest_y, 0.0
    if params.get("crooked"):
        sr = 0.17
    k = dur / 1.1
    stand = sx - STAND_OFF if sx > actor.x else sx + STAND_OFF
    tw, tl, tr = t0 + 0.65 * k, t0 + 1.0 * k, t0 + 1.1 * k
    if abs(stand - actor.x) > 1:
        _walk(actor, t0, tw, stand, ctx)
    else:
        tw = t0
    side = 1.0 if sx > actor.x else -1.0
    actor.rig.move(tw, tl, crouch=_crouch_for(sy), lean=0.3 * side, py=1, px=0.8 * side)
    o.rig.move(tw, tl, bx=sx, by=sy, br=sr)
    gl, gr = prop.grips(sx, sy, sr, 1.0)
    actor.rig.set(tl, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    actor.rig.move(tl, max(tr, tl + 0.3), crouch=0, lean=0, hw=0, px=0.3 * side, py=0.3)
    o.holds[-1][2] = tl
    _face(actor, t0, tl, emotion)
    actor.held = None
    ctx.last_placed = o.id


@action("nudge", 1.2, 0.6, "Crouch and nudge an object back and forth into place (default: the last placed one).",
        {"target": "object id (default: last placed)"})
def a_nudge(ctx, actor, t0, dur, emotion, params):
    o = _target_object(ctx, actor, params)
    if actor.held:
        raise ActionError("nudge: hands are full (place the object first)")
    ox, oy, orr, of = o.at(t0)
    prop = get_prop(o.prop)
    stand, side = _stand_for(actor, ox)
    k = dur / 1.2
    _walk(actor, t0, t0 + 0.3 * k, stand, ctx, look=side)
    gl, gr = prop.grips(ox, oy, orr, of)
    actor.rig.set(t0 + 0.3 * k, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
    actor.rig.move(t0 + 0.3 * k, t0 + 0.5 * k, crouch=_crouch_for(oy), lean=0.3 * side, hw=1, py=1, px=0.8 * side)
    o.rig.move(t0 + 0.5 * k, t0 + 0.7 * k, bx=ox + 5, br=orr + 0.04)
    o.rig.move(t0 + 0.7 * k, t0 + 0.9 * k, bx=ox - 2, br=orr - 0.03)
    o.rig.move(t0 + 0.9 * k, t0 + 1.0 * k, bx=ox, br=0.0)
    actor.rig.move(t0 + 1.0 * k, t0 + 1.2 * k, crouch=0, lean=0, hw=0)
    _face(actor, t0, t0 + 0.6 * k, emotion)


@action("inspect", 2.0, 1.0, "Lift an object to the face, turn it over, look closely, turn it back (and put it back "
        "where it was if it was not in the hands).", {"target": "object id (default: held, else last placed)"})
def a_inspect(ctx, actor, t0, dur, emotion, params):
    o = _target_object(ctx, actor, params)
    k = dur / 2.0
    holding = actor.held == o.id
    ox, oy, orr, of = o.at(t0)
    if not holding:
        stand, side = _stand_for(actor, ox)
        _walk(actor, t0, t0 + 0.3 * k, stand, ctx, look=side)
        gl, gr = get_prop(o.prop).grips(ox, oy, orr, of)
        actor.rig.set(t0 + 0.3 * k, hlx=gl[0], hly=gl[1], hrx=gr[0], hry=gr[1])
        actor.rig.move(t0 + 0.3 * k, t0 + 0.5 * k, crouch=_crouch_for(oy), lean=0.3 * side, hw=1, py=1)
        o.holds.append([actor.id, t0 + 0.5 * k, 1e9])
    face_x = actor.x + 115 * (actor.carry_side if holding else (1 if ox > actor.x else -1))
    o.rig.move(t0 + 0.5 * k, t0 + 0.9 * k, bx=face_x, by=505, br=0.0)
    actor.rig.move(t0 + 0.5 * k, t0 + 0.9 * k, crouch=0, lean=0.04, px=1 if face_x > actor.x else -1, py=0.2)
    o.rig.move(t0 + 0.9 * k, t0 + 1.3 * k, bf=-1.0, br=0.12)
    actor.rig.move(t0 + 0.9 * k, t0 + 1.3 * k, htilt=0.1, **{k_: v for k_, v in face_for(emotion).items() if k_ in ("eye", "brow", "mc")})
    o.rig.move(t0 + 1.3 * k, t0 + 1.6 * k, bf=1.0, br=0.0)
    if holding:
        o.rig.move(t0 + 1.6 * k, t0 + 2.0 * k, bx=actor.x + 50 * actor.carry_side, by=CARRY_Y)
        actor.rig.move(t0 + 1.6 * k, t0 + 2.0 * k, htilt=0, crouch=0.04)
    else:
        o.rig.move(t0 + 1.6 * k, t0 + 1.9 * k, bx=ox, by=oy, br=orr)
        actor.rig.move(t0 + 1.6 * k, t0 + 1.9 * k, crouch=_crouch_for(oy), htilt=0)
        o.holds[-1][2] = t0 + 1.9 * k
        actor.rig.move(t0 + 1.9 * k, t0 + 2.0 * k, crouch=0, lean=0, hw=0)


def tool_pose(prop, x) -> dict:
    """Hands holding a hand tool in front of an actor standing at x (for the cast preview)."""
    if prop.id == "spirit_level":
        return dict(tool=float(prop.code), bub=0.0, hw=1.0, hlx=x - 60, hly=560.0, hrx=x + 60, hry=560.0)
    return dict(tool=float(prop.code), bub=0.0, hw=1.0, hlx=x - 50, hly=560.0, hrx=x + 50, hry=560.0)


def _tool_on_object(ctx, actor, t0, dur, emotion, params, tool, hands, jitter):
    o = _target_object(ctx, actor, params)
    if actor.held == o.id:
        raise ActionError(f"{tool}: put the object down first")
    if actor.held:
        raise ActionError(f"{tool}: hands are full")
    if "tool" not in actor.rig.T:
        raise ActionError(f"{tool}: this actor's rig has no tool channel")
    ox, oy, orr, of = o.at(t0)
    stand = ox - 87 if ox >= actor.x else ox + 87
    side = 1.0 if ox >= actor.x else -1.0
    t_walk = t0 + min(0.5, dur * 0.2)
    _walk(actor, t0, t_walk, stand, ctx, look=side)
    (lx, ly), (rx, ry) = hands(ox, oy)
    code = float(get_prop(tool).code)
    actor.rig.set(t_walk, tool=code, hlx=lx, hly=ly, hrx=rx, hry=ry)
    actor.rig.move(t_walk, t_walk + 0.5, crouch=_crouch_for(oy), lean=0.25 * side, hw=1, py=1, px=0.6 * side)
    end = t0 + dur
    jitter(actor, t_walk + 0.5, end - 0.45, rx)
    actor.rig.set(end - 0.45, tool=0.0)
    actor.rig.move(end - 0.45, end, crouch=0, lean=0, hw=0)
    _face(actor, t_walk, t_walk + 0.6, emotion)


@action("measure_tape", 2.5, 1.2, "Measure an object with a tape measure (default: the last placed one); the hand "
        "keeps re-checking while the emotion is unsure or frustrated.", {"target": "object id", "times": "re-checks"})
def a_measure_tape(ctx, actor, t0, dur, emotion, params):
    def hands(ox, oy):
        return (ox - 42, oy - 27), (ox + 42, oy - 27)

    def jitter(actor, a, b, rx):
        n = int(params.get("times", 3 if emotion in ("unsure", "frustrated", "tired") else 1))
        if b - a < 0.3 or n <= 0:
            return
        step = (b - a) / (n + 1)
        for i in range(n):
            actor.rig.move(a + i * step, a + (i + 0.5) * step, hrx=rx + (7 if i % 2 == 0 else -4))
            actor.rig.move(a + (i + 0.5) * step, a + (i + 1) * step, hrx=rx)
    _tool_on_object(ctx, actor, t0, dur, emotion, params, "tape_measure", hands, jitter)


@action("spirit_level", 2.5, 1.2, "Check an object with a spirit level (default: the last placed one); the bubble "
        "settles when calm or satisfied and won't settle when unsure, frustrated or tired.", {"target": "object id"})
def a_spirit_level(ctx, actor, t0, dur, emotion, params):
    def hands(ox, oy):
        return (ox - 60, oy - 38), (ox + 60, oy - 38)

    def jitter(actor, a, b, rx):
        if b - a < 0.3:
            return
        if emotion in ("unsure", "frustrated", "tired"):
            pts = [1.0, -0.8, 0.6, -0.35]
        else:
            pts = [0.7, -0.3, 0.0]
        step = (b - a) / len(pts)
        actor.rig.set(a, bub=-0.8)
        for i, v in enumerate(pts):
            actor.rig.move(a + i * step, a + (i + 1) * step, bub=v)
    _tool_on_object(ctx, actor, t0, dur, emotion, params, "spirit_level", hands, jitter)


@action("frown", 1.5, 0.5, "Frown hard (a small head shake when frustrated).", postures=ALL_POSTURES)
def a_frown(ctx, actor, t0, dur, emotion, params):
    actor.rig.move(t0, t0 + min(0.8, dur * 0.5), eye=0.8, brow=-1.0, mc=-0.9, mo=0.0)
    if emotion == "frustrated" and dur > 1.0:
        actor.rig.move(t0 + dur * 0.5, t0 + dur * 0.7, shake=1)
        actor.rig.move(t0 + dur * 0.85, t0 + dur, shake=0)


@action("sigh", 2.5, 1.2, "A big sigh: breathe in, shoulders drop with an open mouth, settle.", postures=ALL_POSTURES)
def a_sigh(ctx, actor, t0, dur, emotion, params):
    k = dur / 2.8
    actor.rig.move(t0, t0 + 0.7 * k, sh=-9, hdy=-6, eye=0.95, brow=0.4, mc=-0.1)
    actor.rig.move(t0 + 0.7 * k, t0 + 2.0 * k, sh=16, hdy=12, eye=0.28, mo=0.55, mc=-0.5, brow=0.9)
    actor.rig.move(t0 + 2.0 * k, t0 + 2.8 * k, mo=0.0, eye=0.5, sh=0, hdy=0)


@action("slump", 2.0, 1.0, "Slump: shoulders and head drop, tired face (stays slumped).", postures=("stand", "sit"))
def a_slump(ctx, actor, t0, dur, emotion, params):
    k = dur / 3.5
    actor.rig.move(t0, t0 + 1.6 * k, sh=22, lean=0.12, crouch=actor.base_crouch + 0.24, hdy=20, htilt=0.12, eye=0.45, brow=0.85,
                   mc=-0.8, px=0.6, py=1)
    actor.rig.move(t0 + 1.9 * k, t0 + 2.5 * k, mo=0.3, eye=0.3)
    actor.rig.move(t0 + 2.5 * k, t0 + 3.5 * k, mo=0.0, eye=0.42)


@action("shrug", 1.5, 0.8, "Shrug with open hands and a happy squint, then relax.", postures=("stand", "sit"))
def a_shrug(ctx, actor, t0, dur, emotion, params):
    if actor.held:
        raise ActionError("shrug: hands are full")
    x = actor.x
    k = dur / 1.7
    actor.rig.move(t0, t0 + 0.35 * k, px=1, py=0.6, brow=0.75, mc=0.0)
    actor.rig.set(t0 + 0.35 * k, hlx=x - 118, hly=548, hrx=x + 118, hry=548)
    actor.rig.move(t0 + 0.35 * k, t0 + 0.8 * k, hw=1, sh=-14, htilt=0.16, brow=0.9, mc=0.75, eye=0.0, happy=1)
    actor.rig.move(t0 + 1.25 * k, t0 + 1.7 * k, sh=0, htilt=0, happy=0,
                   **{k_: v for k_, v in face_for(emotion).items() if k_ in ("eye", "mc", "brow")})
    release_hands(actor, t0 + 1.25 * k, t0 + 1.7 * k)


@action("nod", 1.0, 0.4, "Nod (times: 1-3).", {"times": "how many nods"}, postures=ALL_POSTURES)
def a_nod(ctx, actor, t0, dur, emotion, params):
    n = max(1, min(3, int(params.get("times", 2))))
    step = dur / n
    for i in range(n):
        actor.rig.move(t0 + i * step, t0 + (i + 0.4) * step, hdy=7)
        actor.rig.move(t0 + (i + 0.4) * step, t0 + (i + 0.9) * step, hdy=0)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("proud_pose", 2.0, 1.0, "Step back, hands on hips, big smile with closed eyes (stays proud).",
        {"target": "what to step back from (default: last placed)"})
def a_proud_pose(ctx, actor, t0, dur, emotion, params):
    if actor.held:
        raise ActionError("proud_pose: hands are full")
    k = dur / 2.6
    x = actor.x
    try:
        o = _target_object(ctx, actor, params)
        ox = o.at(t0)[0]
        x = ox - 210 if ox >= actor.x else ox + 210
    except ActionError:
        pass
    _walk(actor, t0, t0 + 0.9 * k, x, ctx, look=1)
    # on the hips, out at the sides (never at the groin); the classic body keeps v6's numbers so Video 1 stays pixel-identical
    dx, hy = (70, 652) if actor.spec.get("body_style") == "line" else (46, 670)
    actor.rig.set(t0 + 0.9 * k, hlx=x - dx, hly=hy, hrx=x + dx, hry=hy)
    actor.rig.move(t0 + 0.9 * k, t0 + 1.4 * k, hw=1, sh=-6, lean=-0.03, mc=1.0, mo=0.45, eye=0.0, brow=0.5,
                   htilt=-0.06, happy=1)
    actor.rig.move(t0 + 1.8 * k, t0 + 2.2 * k, hdy=-5)
    actor.rig.move(t0 + 2.2 * k, t0 + 2.6 * k, hdy=0)


# ---------- shared helpers for posture, hands and held objects (used by actions_everyday.py) ----------
def hs_of(actor) -> float:
    return float(actor.spec["body"]["height"])


def hip_y(actor, crouch: float | None = None) -> float:
    hs = hs_of(actor)
    return FLOOR - 132 * hs + (actor.base_crouch if crouch is None else crouch) * 60 * hs


def body_geom(actor) -> dict:
    """The measurements of the body this actor is drawn with (characters.BODY_GEOMETRY)."""
    from .characters import geometry
    return geometry(actor.spec)


def head_k(actor) -> float:
    """How much bigger than the classic head this actor's head is drawn: offsets from the head centre (chin, mouth, cheek) scale by it."""
    return body_geom(actor)["head_scale"]


def shoulder_y(actor, crouch: float | None = None) -> float:
    return hip_y(actor, crouch) - 105 * hs_of(actor) + body_geom(actor)["shoulder_dy"]


def head_y(actor, crouch: float | None = None) -> float:
    return hip_y(actor, crouch) - 105 * hs_of(actor) - 80


def hand_rest(actor, side: str) -> tuple:
    """Where a hand hangs (standing) or lies (sitting: on the lap)."""
    x, hs = actor.x, hs_of(actor)
    if actor.posture == "sit":      # hands on the knees (wide and a little below the hips: the arms stay nearly straight)
        return (x - 58, hip_y(actor) + 6) if side == "l" else (x + 58, hip_y(actor) + 6)
    g = body_geom(actor)
    y = hip_y(actor) + g["rest_hs"] * hs + g["rest_c"]
    return (x - g["rest_dx"], y) if side == "l" else (x + g["rest_dx"], y)


def hands_to(actor, t0, t1, left: tuple, right: tuple):
    """Both hands to explicit points over t0..t1 (the hand that is not busy is given its rest point)."""
    if actor.rig.T["hw"](t0) < 0.02:       # hands at rest: the targets are invisible, so they may jump to the new points
        actor.rig.set(t0, hlx=left[0], hly=left[1], hrx=right[0], hry=right[1])
    else:
        actor.rig.move(t0, t1, hlx=left[0], hly=left[1], hrx=right[0], hry=right[1])
    actor.rig.move(t0, t1, hw=1.0)


def release_hands(actor, t0, t1):
    """Hands back to rest: hanging when standing, on the lap when sitting."""
    if actor.posture == "sit":
        hands_to(actor, t0, t1, hand_rest(actor, "l"), hand_rest(actor, "r"))
    else:
        actor.rig.move(t0, t1, hw=0.0)


def shift_held(ctx, actor, t0, t1, dy: float):
    """An object in the hands follows the body up or down (sitting down / standing up)."""
    if actor.held:
        o = ctx.obj(actor.held)
        o.rig.move(t0, t1, by=o.rig(t0)["by"] + dy)


def carry_pose(actor) -> tuple:
    """Where a carried object rests in the hands (anim.py's carry; lower when seated)."""
    return actor.x + 50 * actor.carry_side, CARRY_Y + 60 * hs_of(actor) * actor.base_crouch


from . import actions_everyday  # noqa: E402,F401  (registers sit, stand_up, sleep, ... on import)
