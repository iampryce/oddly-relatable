"""Everyday actions: sit, stand_up, sleep, wake_up, use_phone, type_laptop, read, eat, drink, run, jump, point, wave, laugh,
cry, celebrate, think, talk. Registry entries like the rest of actions.py: keyframes on the actor's rig and on the objects they
touch, no story-specific code. The compiler and the ChatGPT prompt read them from ACTIONS, so they show up everywhere
automatically.

Postures: an actor stands, sits (on a chair, or the edge of a bed) or lies (in a bed). Each action lists where it can start;
a step in the wrong posture is flagged ("the actor is sitting but this action needs them standing (stand_up first)").
Sitting is the standing figure with the crouch channel raised until the hips rest on the seat; lying is the whole figure
turned about the hips (channel `lie`) onto the mattress.

Using an object (use_phone, read, eat, drink) picks it up first when the hands are empty (from a desk within arm's reach when
sitting, by walking to it when standing), so a story needs only the one step. type_laptop needs the laptop within reach.
"""
from __future__ import annotations

from .actions import (hand_pose, set_expression, STAGE_MAX, STAGE_MIN, STAND_OFF, ActionError, clear_x, FurnitureState, _face, _resolve_x, _walk, action, a_pick_up, carry_pose,
                      check_on_stage, hand_rest, hands_to, head_k, head_y, hip_y, hs_of, release_hands, shift_held, shoulder_y)
from .draw import FLOOR
from .props import PROPS, get_prop
from .timeline import clamp

REACH = 190.0          # how far a seated actor can reach for an object on a desk


# ---------- helpers ----------
def _furniture_for(ctx, actor, key: str, params: dict, name: str) -> FurnitureState:
    """The chair/bed/desk the step means: params["target"] (an id) or the nearest piece that has the anchor `key`."""
    cands = [f for f in ctx.furniture.values() if key in get_prop(f.prop).anchors]
    tgt = params.get("target")
    if tgt in ctx.furniture:
        f = ctx.furniture[tgt]
        if key not in get_prop(f.prop).anchors:
            raise ActionError(f"{name}: {tgt!r} is a {f.prop}, which you cannot {name}")
        return f
    if tgt not in (None, "chair", "bed", "seat"):
        raise ActionError(f"{name}: unknown target {tgt!r} (use the id of a chair or bed in the panel's items)")
    if not cands:
        what = {"seat": "a chair or bed", "lie": "a bed"}[key]
        raise ActionError(f"{name}: there is no {what} in this panel (add one to the scene items)")
    return min(cands, key=lambda f: abs(f.x - actor.x))


def _seat_crouch(actor, seat_y: float) -> float:
    """The crouch that puts the hips on a seat whose top is at seat_y (hs-scaled so tall and short actors both sit)."""
    hs = hs_of(actor)
    return clamp((132 * hs - (FLOOR - seat_y) - 8) / (60 * hs), 0.2, 1.4)


def _suitable(cap: str) -> str:
    """The props an action with this capability works with, for messages ("mug, water_bottle")."""
    return ", ".join(p.id for p in PROPS.values() if cap in p.tags) or cap


def _find_object(ctx, actor, cap: str, params: dict, name: str):
    """The object the step means: params["target"] (an id) or the nearest free object whose prop has the capability."""
    tgt = params.get("target")
    if tgt in ctx.objects:
        o = ctx.obj(tgt)
        if cap not in get_prop(o.prop).tags:
            raise ActionError(f"{name}: {tgt!r} is a {o.prop}, which {name} does not work with (it needs: {_suitable(cap)})")
        return o
    if tgt is not None:
        raise ActionError(f"{name}: unknown target {tgt!r} (the id of one of: {_suitable(cap)})")
    free = [o for o in ctx.objects.values() if cap in get_prop(o.prop).tags and not any(h[2] > 1e8 for h in o.holds)]
    if not free:
        raise ActionError(f"{name}: there is no {_suitable(cap)} in this panel (add one to the scene items)")
    return min(free, key=lambda o: abs(o.at(0)[0] - actor.x))


def _grab(ctx, actor, t0, dur, emotion, cap: str, params: dict, name: str):
    """Make sure the actor holds an object with capability `cap`. -> (the object, seconds the pick-up took). Standing: walk
    to it and pick it up (anim.py's pick_up); sitting: reach for it on the desk (it must be within arm's length)."""
    if actor.held:
        o = ctx.obj(actor.held)
        if cap not in get_prop(o.prop).tags:
            raise ActionError(f"{name}: the hands are full (holding the {o.prop}); put it down first")
        return o, 0.0
    o = _find_object(ctx, actor, cap, params, name)
    used = min(1.4, dur * 0.4)
    ox, oy, orr, of = o.at(t0)
    if actor.posture == "stand":
        a_pick_up(ctx, actor, t0, used, emotion, {"target": o.id})
        return o, used
    if abs(ox - actor.x) > REACH:
        raise ActionError(f"{name}: the {o.prop} is out of reach from the seat (stand_up and walk closer, or put it nearer)")
    side = 1.0 if ox >= actor.x else -1.0
    for ids in ctx.piles.values():
        if o.id in ids:
            ids.remove(o.id)
    for grp in ctx.slots.values():
        for sl in grp:
            if sl["obj"] == o.id:
                sl["obj"] = None
    gl, gr = get_prop(o.prop).grips(ox, oy, orr, of, o.rig(t0).get("bs", 0.0))
    tg = t0 + 0.55 * used
    hands_to(actor, t0, tg, gl, gr)
    actor.rig.move(t0, tg, lean=0.2 * side, px=0.8 * side, py=0.8)
    actor.carry_side = -side
    cx, cy = carry_pose(actor)
    o.rig.move(tg, t0 + used, bx=cx, by=cy, br=0.0)
    actor.rig.move(tg, t0 + used, lean=0.0, px=0.0, py=0.4)
    o.holds.append([actor.id, tg, 1e9])
    o.home = None
    o.on = None
    actor.held = o.id
    return o, used


def _return_to_hands(ctx, actor, o, t0, t1):
    """The object goes back to the resting carry pose in the hands."""
    cx, cy = carry_pose(actor)
    o.rig.move(t0, t1, bx=cx, by=cy, br=0.0, bf=1.0)


def _put_back(ctx, actor, o, origin, t0, t1):
    """Set the object back where it was (param put_back) and free the hands."""
    ox, oy, orr = origin
    o.rig.move(t0, t1, bx=ox, by=oy, br=orr, bf=1.0)
    o.holds[-1][2] = t1
    actor.held = None
    _keep_posture_crouch(actor, t0, t1)          # the carrying crouch ends with the carrying
    release_hands(actor, t1, t1 + 0.3)


def _keep_posture_crouch(actor, t0, t1):
    actor.rig.move(t0, t1, crouch=actor.base_crouch)


# ---------- posture ----------
@action("sit", 1.2, 0.6, "Sit down on a chair (or the edge of a bed): walk to it, lower onto the seat, hands on the lap.",
        {"target": "chair or bed id (default: the nearest)"}, needs="a chair or bed in the panel's items")
def a_sit(ctx, actor, t0, dur, emotion, params):
    f = _furniture_for(ctx, actor, "seat", params, "sit")
    seat = get_prop(f.prop).anchors["seat"]
    sx, sy = f.x + seat["dx"], seat["y"]
    c = _seat_crouch(actor, sy)
    hs = hs_of(actor)
    walk_s = 0.5 * dur if abs(sx - actor.x) > 1 else 0.0
    if walk_s:
        _walk(actor, t0, t0 + walk_s, sx, ctx, inside_ok=True)
    ts = t0 + walk_s
    actor.rig.move(ts, t0 + dur, crouch=c, lean=0.0, px=0.0, py=0.3)
    shift_held(ctx, actor, ts, t0 + dur, 60 * hs * c)
    actor.posture, actor.seat, actor.base_crouch, actor.x = "sit", f.id, c, sx
    if not actor.held:
        release_hands(actor, ts, t0 + dur)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("stand_up", 1.0, 0.5, "Stand up from the seat (and step clear of a desk or bed: feet are always on the floor).",
        postures=("sit",), needs="sitting")
def a_stand_up(ctx, actor, t0, dur, emotion, params):
    c0, hs = actor.base_crouch, hs_of(actor)
    out_x = clear_x(ctx, actor.x)                          # a seat behind a desk or on a bed: step out beside it
    rise = dur if out_x == actor.x else 0.6 * dur
    actor.rig.move(t0, t0 + 0.45 * rise, lean=0.16, py=0.8)
    actor.rig.move(t0 + 0.45 * rise, t0 + rise, crouch=0.0, lean=0.0, py=0.4)
    shift_held(ctx, actor, t0 + 0.45 * rise, t0 + rise, -60 * hs * c0)
    actor.posture, actor.seat, actor.base_crouch = "stand", None, 0.0
    if not actor.held:
        release_hands(actor, t0 + 0.45 * rise, t0 + rise)
    if out_x != actor.x:
        _walk(actor, t0 + rise, t0 + dur, out_x, ctx)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("sleep", 3.0, 1.5, "Go to bed and fall asleep: sit on the bed, lie back, eyes closed, Zs rise. Needs empty hands.",
        {"target": "bed id (default: the nearest)"}, postures=("stand", "sit"),
        needs="empty hands; a bed in the panel's items; standing or sitting on that bed")
def a_sleep(ctx, actor, t0, dur, emotion, params):
    if actor.held:
        raise ActionError("sleep: the hands are full (put the object down first)")
    f = _furniture_for(ctx, actor, "lie", params, "sleep")
    if actor.posture == "sit" and actor.seat != f.id:
        raise ActionError("sleep: the actor is sitting somewhere else (stand_up first, or sit on the bed)")
    bed = get_prop(f.prop).anchors
    sx, sy = f.x + bed["seat"]["dx"], bed["seat"]["y"]
    lx, ly = f.x + bed["lie"]["dx"], bed["lie"]["y"]
    hs = hs_of(actor)
    c = _seat_crouch(actor, sy)
    t = t0
    if actor.posture == "stand":
        walk_s, sit_s, lie_s = 0.25 * dur, 0.2 * dur, 0.4 * dur
        if abs(sx - actor.x) > 1:
            _walk(actor, t, t + walk_s, sx, ctx, inside_ok=True)
        t += walk_s
        actor.rig.move(t, t + sit_s, crouch=c, lean=0.0, px=0.0, py=0.3)
        t += sit_s
    else:
        lie_s = 0.6 * dur
    actor.rig.move(t, t + lie_s, hw=0.0)         # lying: the arms rest alongside the body
    # lie back: the whole figure turns onto its back, hips settle on the mattress, the head turns toward the viewer
    lift = (ly - 32) - (FLOOR - 132 * hs)
    actor.rig.move(t, t + lie_s, lie=1.0, x=lx, crouch=0.0, lift=lift, eye=0.05, brow=0.0, mc=0.5, mo=0.0, px=0.0, py=0.3,
                   hdy=0.0)
    t += lie_s
    actor.rig.move(t, t0 + dur, zzz=1.0)
    actor.posture, actor.seat, actor.base_crouch, actor.x = "lie", f.id, 0.0, lx


@action("wake_up", 3.0, 1.5, "Wake up in bed: the alarm clock (if there is one) rings and shakes, eyes open, a big yawn and "
        "stretch, sit up on the edge of the bed.", {"target": "alarm clock id (default: the first alarm clock, or none)"},
        postures=("lie",), needs="lying in bed (after sleep)")
def a_wake_up(ctx, actor, t0, dur, emotion, params):
    f = ctx.furniture[actor.seat]
    bed = get_prop(f.prop).anchors
    sx, sy = f.x + bed["seat"]["dx"], bed["seat"]["y"]
    c = _seat_crouch(actor, sy)
    hs = hs_of(actor)
    alarm = None
    tgt = params.get("target")
    if tgt in ctx.objects and ctx.obj(tgt).prop == "alarm_clock":
        alarm = ctx.obj(tgt)
    elif tgt is not None and tgt != "alarm":
        raise ActionError(f"wake_up: {tgt!r} is not an alarm clock in the panel's items")
    else:
        alarm = next((o for o in ctx.objects.values() if o.prop == "alarm_clock"), None)
    if alarm is not None:                       # it rings (shakes) for the first 45 %, then is switched off
        a_end = t0 + 0.45 * dur
        alarm.rig.set(t0, bs=1.0)
        n = max(4, int((a_end - t0) * 10))
        step = (a_end - t0) / n
        for i in range(n):
            alarm.rig.move(t0 + i * step, t0 + (i + 1) * step, br=(0.13 if i % 2 == 0 else -0.13))
        alarm.rig.set(a_end, bs=0.0, br=0.0)
    actor.rig.move(t0, t0 + 0.15 * dur, zzz=0.0)
    actor.rig.move(t0 + 0.2 * dur, t0 + 0.5 * dur, eye=0.5, brow=0.6, mc=-0.3)       # eyes open, groggy
    # sit up: the turn undoes, hips onto the edge of the bed
    t1, t2 = t0 + 0.4 * dur, t0 + 0.75 * dur
    actor.rig.move(t1, t2, lie=0.0, lift=0.0, x=sx, crouch=c, px=0.0, py=0.3)
    actor.posture, actor.seat, actor.base_crouch, actor.x = "sit", f.id, c, sx
    # stretch and yawn: both arms up, mouth wide
    up = shoulder_y(actor) - 125
    tu = t0 + 0.65 * dur
    hands_to(actor, tu, tu + 0.1 * dur, (sx - 66, up), (sx + 66, up))
    actor.rig.move(tu, tu + 0.1 * dur, mo=0.85, mc=-0.4, eye=0.2, sh=-10)
    actor.rig.move(tu + 0.2 * dur, t0 + 0.9 * dur, mo=0.0, eye=0.6, sh=0.0)
    release_hands(actor, t0 + 0.88 * dur, t0 + dur)
    _face(actor, t0 + 0.9 * dur, t0 + dur, emotion)


# ---------- using things ----------
@action("use_phone", 3.5, 1.0, "Look at a phone and scroll with the thumbs (picks the phone up first if the hands are empty).",
        {"target": "object id (default: the nearest suitable one)", "put_back": "bool: set it back where it was"},
        postures=("stand", "sit"), needs="a suitable object in the panel's items (picked up automatically) or in the hands",
        uses="phone")
def a_use_phone(ctx, actor, t0, dur, emotion, params):
    o, used = _grab(ctx, actor, t0, dur, emotion, "phone", params, "use_phone")
    origin = o.at(t0)[:3]
    ta, tb = t0 + used, t0 + dur
    rem = tb - ta
    sy = shoulder_y(actor)
    x = actor.x
    t_up = ta + 0.25 * rem
    o.rig.move(ta, t_up, bx=x, by=sy + 52, br=0.0, bs=1.0)
    _face(actor, ta, t_up, emotion)
    # eyes and head go down to the screen: lids half closed, pupils at the bottom, the head dips and tilts toward it
    actor.rig.move(ta, t_up, py=1.0, px=0.0, lean=0.0, eye=0.62, hdy=15, htilt=0.1)
    n = max(2, int(rem * 2.2))                  # the thumbs scroll: the phone dips a little each time
    step = (tb - 0.2 * rem - t_up) / n
    for i in range(n):
        o.rig.move(t_up + i * step, t_up + (i + 0.5) * step, by=sy + 52 + 4)
        o.rig.move(t_up + (i + 0.5) * step, t_up + (i + 1) * step, by=sy + 52 - 1)
    if params.get("put_back"):
        _put_back(ctx, actor, o, origin, tb - 0.2 * rem, tb)
        o.rig.move(tb - 0.2 * rem, tb, bs=0.0)
    else:
        _return_to_hands(ctx, actor, o, tb - 0.2 * rem, tb)
    actor.rig.move(tb - 0.2 * rem, tb, py=0.4, eye=1.0, hdy=0.0, htilt=0.0)
    _face(actor, tb - 0.2 * rem, tb, emotion)


@action("type_laptop", 3.5, 1.2, "Type on a laptop that stands ON a surface (a desk or counter): sit at the desk, or stand "
        "beside the desk / behind the counter. Eyes on the screen (it lights up), the hands tap the keys. A laptop on the floor "
        "is flagged.", {"target": "object id (default: the nearest suitable one)"},
        postures=("stand", "sit"), needs="empty hands; a laptop on a desk or counter (sit at the desk, or stand beside it)",
        uses="typeable")
def a_type_laptop(ctx, actor, t0, dur, emotion, params):
    if actor.held:
        raise ActionError("type_laptop: the hands are full (put the object down first)")
    o = _find_object(ctx, actor, "typeable", params, "type_laptop")
    f = ctx.furniture.get(o.on) if o.on else None
    if f is None or "surface" not in get_prop(f.prop).anchors:
        raise ActionError(f"type_laptop: the {o.prop} is not on a surface; put it 'on' a desk or counter (nobody types on a "
                          f"laptop on the floor)")
    lx, ly = o.at(t0)[0], o.at(t0)[1]
    t_walk = 0.0
    if actor.posture == "stand":                  # beside the desk (clear of it), or behind a counter, within arm's reach
        if get_prop(f.prop).anchors.get("standing"):
            side0 = 1.0 if lx >= f.x else -1.0
            sx = max(STAGE_MIN, min(STAGE_MAX, lx - side0 * 95))
        else:
            sx = clear_x(ctx, lx, near=lx)
            if sx == lx:
                raise ActionError("type_laptop: no room to stand beside the desk (sit at it instead)")
        if abs(sx - lx) > 150:
            raise ActionError(f"type_laptop: standing, the {o.prop} is out of reach from beside the {f.prop}: put it at the "
                              f"desk's left or right end, or sit at the desk")
        if abs(sx - actor.x) > 1:
            t_walk = min(1.0, 0.3 * dur)
            _walk(actor, t0, t0 + t_walk, sx, ctx, inside_ok=True)
    elif abs(lx - actor.x) > REACH:
        raise ActionError(f"type_laptop: the {o.prop} is out of reach (sit at its desk)")
    side = 1.0 if lx >= actor.x else -1.0
    pr = get_prop(o.prop)
    key_y = ly + pr.h / 2 - 8                   # the keyboard is the bottom strip of the object
    half = pr.w * 0.28
    t1 = t0 + t_walk
    k1 = t1 + 0.2 * (dur - t_walk)
    o.rig.move(t1, k1, bs=1.0)
    actor.rig.move(t1, k1, px=0.9 * side, py=0.5, lean=0.05 * side)
    hands_to(actor, t1, k1, (lx - half, key_y), (lx + half, key_y))
    hand_pose(actor, t1, left="typing", right="typing")
    n = max(3, int(dur * 5))                    # alternate tapping
    step = ((dur - t_walk) * 0.7) / n
    for i in range(n):
        a = k1 + i * step
        actor.rig.move(a, a + step / 2, hly=key_y - (6 if i % 2 == 0 else 0), hry=key_y - (0 if i % 2 == 0 else 6))
        actor.rig.move(a + step / 2, a + step, hly=key_y, hry=key_y)
    _face(actor, t1, k1, emotion)
    te = t0 + 0.92 * dur
    actor.rig.move(te, t0 + dur, px=0.0, lean=0.0)
    release_hands(actor, te, t0 + dur)
    hand_pose(actor, t0 + dur, left="open", right="open")


@action("read", 4.0, 1.5, "Read a book: hold it open in front of the chest, eyes down, turn a page (picks the book up first "
        "if the hands are empty).", {"target": "object id (default: the nearest suitable one)",
                                     "put_back": "bool: set it back where it was"},
        postures=("stand", "sit"), needs="a suitable object in the panel's items (picked up automatically) or in the hands",
        uses="readable")
def a_read(ctx, actor, t0, dur, emotion, params):
    o, used = _grab(ctx, actor, t0, dur, emotion, "readable", params, "read")
    origin = o.at(t0)[:3]
    ta, tb = t0 + used, t0 + dur
    rem = tb - ta
    sy = shoulder_y(actor)
    x = actor.x
    t_open = ta + 0.2 * rem
    o.rig.move(ta, t_open, bx=x, by=sy + 44, br=0.0, bs=1.0)
    actor.rig.move(ta, t_open, py=1.0, px=0.0, lean=0.0, htilt=0.05)
    _face(actor, ta, t_open, emotion)
    tp = ta + 0.55 * rem                        # a page turn: the book squashes and opens again
    o.rig.move(tp, tp + 0.12 * rem, bf=0.12)
    o.rig.move(tp + 0.12 * rem, tp + 0.24 * rem, bf=1.0)
    actor.rig.move(ta + 0.3 * rem, ta + 0.5 * rem, px=-0.6)
    actor.rig.move(ta + 0.5 * rem, ta + 0.7 * rem, px=0.6)
    actor.rig.move(ta + 0.7 * rem, ta + 0.85 * rem, px=0.0)
    t_close = tb - 0.18 * rem
    o.rig.move(t_close, tb, bs=0.0)
    if params.get("put_back"):
        _put_back(ctx, actor, o, origin, t_close, tb)
    else:
        _return_to_hands(ctx, actor, o, t_close, tb)
    actor.rig.move(t_close, tb, py=0.4, htilt=0.0)


@action("eat", 3.0, 1.5, "Eat food in up to 3 bites (bites: 1-3; it is gone after the third); chewing between bites "
        "(picks the food up first if the hands are empty).", {"target": "object id (default: the nearest suitable one)",
                                                          "bites": "1-3 (default 3)"},
        postures=("stand", "sit"), needs="a suitable object in the panel's items (picked up automatically) or in the hands",
        uses="edible")
def a_eat(ctx, actor, t0, dur, emotion, params):
    o, used = _grab(ctx, actor, t0, dur, emotion, "edible", params, "eat")
    bites = int(clamp(int(params.get("bites", 3) or 3), 1, 3))
    ta, tb = t0 + used, t0 + dur
    rem = tb - ta
    hy = head_y(actor)
    x = actor.x
    s0 = float(o.rig(ta).get("bs", 0.0))
    per = rem / bites
    for i in range(bites):
        a = ta + i * per
        o.rig.move(a, a + 0.3 * per, bx=x, by=hy + 52 * head_k(actor), br=0.0)
        actor.rig.move(a, a + 0.3 * per, py=0.3, px=0.0)
        s = min(1.0, s0 + (i + 1) * 0.34 + (0.02 if i == 2 else 0.0))
        o.rig.move(a + 0.3 * per, a + 0.42 * per, bs=s)
        for k in range(3):                       # chew
            c0 = a + 0.42 * per + k * 0.18 * per
            actor.rig.move(c0, c0 + 0.09 * per, mo=0.5, mc=0.2, happy=0.0)
            actor.rig.move(c0 + 0.09 * per, c0 + 0.18 * per, mo=0.0, mc=0.8)
        actor.rig.move(a + 0.4 * per, a + 0.95 * per, eye=0.85, brow=0.3, mc=0.8)
    end_s = min(1.0, s0 + bites * 0.34 + (0.02 if bites == 3 else 0.0))
    if end_s >= 0.99:                            # all eaten: the hands are free again
        o.holds[-1][2] = tb
        actor.held = None
        _keep_posture_crouch(actor, tb - 0.15 * per, tb)
        release_hands(actor, tb - 0.15 * per, tb)
    else:
        _return_to_hands(ctx, actor, o, tb - 0.2 * per, tb)
    _face(actor, tb - 0.15 * per, tb, emotion)


@action("drink", 2.5, 1.2, "Drink from a cup or bottle: raise it to the mouth, tilt it, sip, lower it (picks it up first if the "
        "hands are empty).", {"target": "object id (default: the nearest suitable one)", "sips": "1-3 (default 1)",
                              "put_back": "bool: set it back where it was"},
        postures=("stand", "sit"), needs="a suitable object in the panel's items (picked up automatically) or in the hands",
        uses="drinkable")
def a_drink(ctx, actor, t0, dur, emotion, params):
    o, used = _grab(ctx, actor, t0, dur, emotion, "drinkable", params, "drink")
    origin = o.at(t0)[:3]
    sips = int(clamp(int(params.get("sips", 1) or 1), 1, 3))
    ta, tb = t0 + used, t0 + dur
    rem = tb - ta
    hy = head_y(actor)
    x = actor.x
    fill0 = float(o.rig(ta).get("bs", 1.0))
    per = (rem * 0.8) / sips
    for i in range(sips):
        a = ta + i * per
        o.rig.move(a, a + 0.35 * per, bx=x + 8, by=hy + 56 * head_k(actor), br=0.0)
        o.rig.move(a + 0.35 * per, a + 0.6 * per, br=0.5, bs=max(0.12, fill0 - (i + 1) * 0.6 / sips))
        actor.rig.move(a + 0.35 * per, a + 0.6 * per, eye=0.05, mc=0.7, happy=1.0, hdy=-4)
        o.rig.move(a + 0.6 * per, a + 0.8 * per, br=0.0)
        actor.rig.move(a + 0.7 * per, a + 0.95 * per, eye=0.9, happy=0.0, hdy=0.0)
    t_end = ta + sips * per
    if params.get("put_back"):
        _put_back(ctx, actor, o, origin, t_end, tb)
    else:
        _return_to_hands(ctx, actor, o, t_end, tb)
    _face(actor, t_end, tb, emotion)


# ---------- moving ----------
@action("run", 1.5, 0.5, "Run to a target (left, center, right, an object, pile, slot group or furniture id): longer strides, "
        "arms swinging, leaning forward.", {"target": "where to run (default: the far side)"})
def a_run(ctx, actor, t0, dur, emotion, params):
    tgt = params.get("target")
    if tgt is None:
        x = 800.0 if actor.x < 500 else 200.0
    else:
        x = _resolve_x(ctx, tgt)
        if tgt in ctx.objects or tgt in ctx.piles or tgt in ctx.slots or tgt in ctx.furniture:
            x = x - STAND_OFF if x > actor.x else x + STAND_OFF
    x = clear_x(ctx, x)                          # never on a desk or bed
    check_on_stage(x, "run")
    side = 1.0 if x >= actor.x else -1.0
    ramp = min(0.25, dur * 0.25)
    # like _walk (the x moves, a held object comes along) but leaning forward with the run channel on
    actor.rig.move(t0, t0 + min(0.25, dur), px=side * 0.9, py=0.4, crouch=0.0, hw=0.0, lean=0.26 * side, run=1.0)
    actor.rig.move(t0, t0 + dur, x=x)
    if actor.held:
        ctx.obj(actor.held).rig.move(t0, t0 + dur, bx=x + 50 * actor.carry_side)
    actor.x = x
    actor.rig.move(t0 + dur - ramp, t0 + dur, run=0.0, lean=0.0)
    _face(actor, t0, t0 + min(0.5, dur), emotion)


@action("jump", 1.0, 0.6, "Jump up (times: 1-3, default 1): crouch, spring, hang, land. With arms: true the arms go up.",
        {"times": "1-3", "arms": "bool: arms up"})
def a_jump(ctx, actor, t0, dur, emotion, params):
    n = int(clamp(int(params.get("times", 1) or 1), 1, 3))
    arms = bool(params.get("arms", emotion in ("happy", "proud", "satisfied")))
    hs, x = hs_of(actor), actor.x
    per = dur / n
    height = -105.0 * hs
    for i in range(n):
        a = t0 + i * per
        actor.rig.move(a, a + 0.25 * per, crouch=0.55)
        actor.rig.move(a + 0.25 * per, a + 0.5 * per, crouch=0.0, lift=height)
        actor.rig.move(a + 0.5 * per, a + 0.78 * per, lift=0.0)
        if actor.held:
            o = ctx.obj(actor.held)
            by0 = o.rig(a)["by"]
            o.rig.move(a + 0.25 * per, a + 0.5 * per, by=by0 + height)
            o.rig.move(a + 0.5 * per, a + 0.78 * per, by=by0)
    if arms and not actor.held:
        sy = shoulder_y(actor)
        hands_to(actor, t0 + 0.2 * per, t0 + 0.5 * per, (x - 70, sy - 80), (x + 70, sy - 80))
        release_hands(actor, t0 + (n - 0.2) * per, t0 + dur)
    _face(actor, t0, t0 + min(0.4, dur), emotion)


# ---------- gestures and feelings ----------
def _one_arm(actor, side: str, t0, t1, tip: tuple):
    """Move one hand to tip; the other stays at its rest point."""
    other = hand_rest(actor, "l" if side == "r" else "r")
    left, right = (other, tip) if side == "r" else (tip, other)
    hands_to(actor, t0, t1, left, right)


def _no_hands_check(actor, name):
    if actor.held:
        raise ActionError(f"{name}: the hands are full (put the object down first)")


@action("point", 2.0, 0.8, "Point with one arm at a target (left, center, right, an object, pile, slot group or furniture id) "
        "and look that way.", {"target": "what to point at"}, postures=("stand", "sit"), needs="empty hands")
def a_point(ctx, actor, t0, dur, emotion, params):
    _no_hands_check(actor, "point")
    x = _resolve_x(ctx, params.get("target", "right"))
    side = 1.0 if x >= actor.x else -1.0
    sy = shoulder_y(actor)
    tip = (actor.x + side * 168, sy - 22)
    t1, t2 = t0 + 0.3 * dur, t0 + 0.75 * dur
    _one_arm(actor, "r" if side > 0 else "l", t0, t1, tip)
    hand_pose(actor, t0, **({"right": "point"} if side > 0 else {"left": "point"}))
    actor.rig.move(t0, t1, px=0.9 * side, py=0.2, lean=0.04 * side)
    _face(actor, t0, t0 + min(0.5, dur), emotion)
    actor.rig.move(t2, t0 + dur, px=0.0, lean=0.0)
    release_hands(actor, t2, t0 + dur)
    hand_pose(actor, t0 + dur, left="open", right="open")


@action("wave", 2.0, 0.8, "Wave hello: one hand up beside the head, swinging side to side, a smile.", postures=("stand", "sit"),
        needs="empty hands")
def a_wave(ctx, actor, t0, dur, emotion, params):
    _no_hands_check(actor, "wave")
    x, sy = actor.x, shoulder_y(actor)
    t1, t2 = t0 + 0.25 * dur, t0 + 0.8 * dur
    _one_arm(actor, "r", t0, t1, (x + 124, sy - 138))      # clear of the head (radius 74), within arm's length
    hand_pose(actor, t0, right="wave")
    actor.rig.move(t0, t1, px=0.0, py=0.2, htilt=0.08)
    n = max(3, int((t2 - t1) * 3.2))
    step = (t2 - t1) / n
    for i in range(n):
        actor.rig.move(t1 + i * step, t1 + (i + 1) * step, hrx=x + (146 if i % 2 == 0 else 98))
    _face(actor, t0, t1, "happy" if emotion == "calm" else emotion)
    actor.rig.move(t2, t0 + dur, htilt=0.0)
    release_hands(actor, t2, t0 + dur)
    hand_pose(actor, t0 + dur, right="open")


@action("laugh", 2.5, 1.0, "Laugh out loud: eyes squeezed shut, mouth wide open, shoulders bouncing.",
        postures=("stand", "sit"))
def a_laugh(ctx, actor, t0, dur, emotion, params):
    k1 = t0 + min(0.4, dur * 0.2)
    actor.rig.move(t0, k1, eye=0.0, happy=1.0, mc=1.0, mo=0.85, brow=0.6, hdy=-8, lean=-0.03)
    set_expression(actor, t0, k1, "happy")
    n = max(4, int(dur * 5))
    step = (t0 + dur - 0.35 - k1) / n
    for i in range(n):
        a = k1 + i * step
        actor.rig.move(a, a + step / 2, sh=-8, mo=0.95)
        actor.rig.move(a + step / 2, a + step, sh=4, mo=0.7)
    actor.rig.move(t0 + dur - 0.35, t0 + dur, eye=0.9, happy=0.0, mo=0.0, mc=0.9, sh=0.0, hdy=0.0, lean=0.0)


@action("cry", 3.0, 1.2, "Cry: tears run down, a trembling frown, shoulders shaking; a hand wipes the eyes if the hands are free.",
        postures=("stand", "sit"))
def a_cry(ctx, actor, t0, dur, emotion, params):
    k1 = t0 + min(0.7, dur * 0.25)
    actor.rig.move(t0, k1, tear=1.0, eye=0.55, brow=0.95, mc=-1.0, mo=0.35, hdy=10)
    set_expression(actor, t0, k1, "sad")
    n = max(4, int(dur * 4))
    step = (t0 + dur - 0.5 - k1) / n
    for i in range(n):
        a = k1 + i * step
        actor.rig.move(a, a + step / 2, sh=5)
        actor.rig.move(a + step / 2, a + step, sh=-2)
    if not actor.held:
        hy, x, k = head_y(actor), actor.x, head_k(actor)
        t_a, t_b = t0 + 0.2 * dur, t0 + 0.6 * dur
        # the cheek: low on the face (well under the eye) and at its outer edge; the hand dabs down the cheek, never up at the eye
        _one_arm(actor, "r", t_a, t_a + 0.15 * dur, (x + 52 * k, hy + 50 * k))
        n2 = max(2, int((t_b - t_a) * 2.5))
        s2 = (t_b - t_a - 0.15 * dur) / n2
        for i in range(n2):
            a = t_a + 0.15 * dur + i * s2
            actor.rig.move(a, a + s2, hry=hy + (50 if i % 2 else 62) * k, hrx=x + (50 if i % 2 else 56) * k)
        release_hands(actor, t_b, t_b + 0.2 * dur)
    actor.rig.move(t0 + dur - 0.5, t0 + dur, tear=0.0, sh=0.0, hdy=0.0, mo=0.0, eye=0.45, mc=-0.5)
    set_expression(actor, t0 + dur - 0.5, t0 + dur, "tired")


@action("celebrate", 2.5, 1.0, "Celebrate: both arms up in a V, little hops, a big open smile.", postures=("stand",),
        needs="empty hands")
def a_celebrate(ctx, actor, t0, dur, emotion, params):
    _no_hands_check(actor, "celebrate")
    x, sy = actor.x, shoulder_y(actor)
    k1 = t0 + 0.2 * dur
    hands_to(actor, t0, k1, (x - 122, sy - 135), (x + 122, sy - 135))
    hand_pose(actor, t0, left="fist", right="fist")
    actor.rig.move(t0, k1, mo=0.65, mc=1.0, happy=1.0, eye=0.0, brow=0.6, px=0.0, py=0.2)
    hops = 2 if dur >= 1.8 else 1
    per = (dur * 0.65) / hops
    for i in range(hops):
        a = k1 + i * per
        actor.rig.move(a, a + 0.4 * per, lift=-34)
        actor.rig.move(a + 0.4 * per, a + per, lift=0.0)
    t_end = t0 + 0.85 * dur
    actor.rig.move(t_end, t0 + dur, mo=0.0, happy=0.0, eye=0.9, lift=0.0)
    release_hands(actor, t_end, t0 + dur)
    hand_pose(actor, t0 + dur, left="open", right="open")


@action("think", 2.5, 1.0, "Think: one hand on the chin, the other arm across the body, eyes looking up and to the side.",
        postures=("stand", "sit"), needs="empty hands")
def a_think(ctx, actor, t0, dur, emotion, params):
    _no_hands_check(actor, "think")
    x, hy, hip = actor.x, head_y(actor), hip_y(actor)
    t1, t2 = t0 + 0.3 * dur, t0 + 0.85 * dur
    k = head_k(actor)
    hands_to(actor, t0, t1, (x + 34, hip - 52), (x + 30 * k, hy + 90 * k))      # right hand under the chin, not over the mouth
    hand_pose(actor, t0, right="fist")                                    # a closed hand props the chin (line body)
    actor.rig.move(t0, t1, htilt=0.12, px=0.8, py=-0.8, brow=0.9, mc=0.0, eye=0.9)
    actor.rig.move(t1, t0 + 0.6 * dur, px=-0.7, py=-0.6)
    actor.rig.move(t0 + 0.6 * dur, t2, px=0.7, py=-0.8)
    actor.rig.move(t2, t0 + dur, htilt=0.0, px=0.0, py=0.4)
    release_hands(actor, t2, t0 + dur)
    hand_pose(actor, t0 + dur, right="open")
    _face(actor, t2, t0 + dur, emotion)


TALK_FLAPS_PER_S = 4.0     # mouth open-close cycles per second while talking
TALK_MOUTH = 0.42          # how far the mouth opens on a flap (channel mo; under 0.05 the mouth is drawn closed)


@action("talk", 2.0, 0.6, "Talk (silent: an Explainer has no voice): the mouth opens and closes about 4 times a second, small head "
        "nods, and one open hand gestures when the hands are free. 'to': who or what to look at while talking (an actor id, left, "
        "center, right, an object or furniture id; default: the viewer).", {"to": "who or what to look at (default: the viewer)"},
        postures=("stand", "sit"))
def a_talk(ctx, actor, t0, dur, emotion, params):
    k1 = t0 + min(0.25, 0.2 * dur)                         # the face settles first, then the mouth starts moving
    _face(actor, t0, k1, emotion)
    to = params.get("to")
    look = 0.0
    if to not in (None, "", "camera", "viewer"):
        tx = _resolve_x(ctx, to)
        if abs(tx - actor.x) > 1:
            look = 0.85 if tx > actor.x else -0.85
    actor.rig.move(t0, k1, px=look, py=0.2)
    end = t0 + dur
    n = max(2, int(round((end - k1) * TALK_FLAPS_PER_S)))
    step = (end - k1) / n
    for i in range(n):                                     # open, closed, open ...: every third flap a little smaller
        a = k1 + i * step
        actor.rig.move(a, a + 0.45 * step, mo=TALK_MOUTH if i % 3 != 2 else TALK_MOUTH * 0.6)
        actor.rig.move(a + 0.45 * step, a + step, mo=0.0)
    nods = max(1, int((end - k1) / 0.8))
    for i in range(nods):                                  # a small nod about every 0.8 s
        a = k1 + i * (end - k1) / nods
        actor.rig.move(a, a + 0.2, hdy=5)
        actor.rig.move(a + 0.2, a + 0.45, hdy=0)
    if not actor.held:                                     # one open hand in front of the chest, beating with the words
        side = "l" if look < 0 else "r"
        sgn = -1.0 if side == "l" else 1.0
        sy = shoulder_y(actor)
        tip = (actor.x + sgn * 84, sy + 64)
        _one_arm(actor, side, t0, k1 + 0.1, tip)
        hand_pose(actor, t0, **{"left" if side == "l" else "right": "open"})
        beats = max(1, int((end - 0.3 - k1) / 0.5))
        for i in range(beats):
            a = k1 + 0.1 + i * 0.5
            key = {"hlx" if side == "l" else "hrx": tip[0] + sgn * (10 if i % 2 == 0 else 0),
                   "hly" if side == "l" else "hry": tip[1] + (-14 if i % 2 == 0 else 0)}
            actor.rig.move(a, min(a + 0.5, end - 0.3), **key)
        release_hands(actor, end - 0.3, end)
    actor.rig.move(end - 0.15, end, px=0.0, py=0.4)

