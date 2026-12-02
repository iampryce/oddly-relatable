"""Slice 3: an Explainer story (the JSON ChatGPT wrote: characters, panels, beats with steps of action + emotion) -> a KIT story (beats with
pose, face, facing, look and the set), checked against the character's APPROVED pose sheet. Nothing is guessed: an action the sheet cannot
draw, an emotion the face does not know, a second actor, a walk in the middle of the story ... is a FLAG that says what to change, and a
story with flags is not rendered (same rule as the code engine).

  compile_story(story, manifest) -> {"kit_story", "flags", "set", "seconds", "notes"}

Defaults come from rules.py (a walker faces his travel, a seated figure faces the desk, the LAST beat looks at the camera)."""
from __future__ import annotations

from . import acting, rules, sets

# the code engine's actions -> the pose that acts them (the kit draws a pose, not a skeleton: a few actions share a pose)
ACTION_POSE = {
    "idle": "stand", "stand_up": "stand", "nod": "stand", "laugh": "stand", "frown": "stand", "inspect": "think", "think": "think",
    "wave": "wave", "point": "point", "nudge": "point", "shrug": "shrug", "sigh": "sigh", "slump": "sigh", "cry": "sigh",
    "celebrate": "celebrate", "proud_pose": "celebrate", "jump": "jump",
    "sit": "sit", "type_laptop": "type", "read": "type",
    "carry": "carry", "pick_up": "hold", "place": "hold", "drink": "hold", "eat": "hold", "use_phone": "hold",
    "walk_to": "walk", "run": "walk",
}
SEATED = {"sit", "type", "sit_edge"}
# the emotion registry (code engine) -> the face's 8 expressions
EMOTION_FACE = {"calm": "calm", "happy": "happy", "satisfied": "happy", "sad": "sad", "angry": "angry", "frustrated": "angry", "surprised": "surprised",
                "tired": "tired", "unsure": "unsure", "proud": "proud"}
NO_POSE = {"sleep": "lie", "wake_up": "sit_edge"}


from .sheet import NAMES as S_NAMES


def _flag(flags, where, message):
    flags.append({"where": where, "message": message})


def _main_actor(story: dict) -> tuple:
    cast = []
    for p in story.get("panels") or []:
        for c in p.get("cast") or []:
            if c not in cast:
                cast.append(c)
    return (cast[0] if cast else next(iter(story.get("characters") or {}), None)), cast


def is_kit_story(story: dict) -> bool:
    return story.get("schema") == "posekit-1" or any("pose" in b for b in (story.get("beats") or []))


def compile_story(story: dict, manifest, fps: int = 24, choices: dict | None = None) -> dict:
    if is_kit_story(story):
        return compile_kit_story(story, manifest, fps, choices)
    flags, notes = [], []
    poses = (manifest or {}).get("poses") or {}
    actor, cast = _main_actor(story)
    if actor is None:
        _flag(flags, "characters", "the story has no character")
    if len(cast) > 1:
        _flag(flags, "panels", f"the pose-sheet renderer draws ONE character per video; this story has {len(cast)} ({', '.join(cast)}). Keep one of them")
    if len(story.get("panels") or []) > 1:
        _flag(flags, "panels", "the pose-sheet renderer draws one scene (one panel); use \"layout\": \"single\"")
    beats_in = story.get("beats") or []
    if not beats_in:
        _flag(flags, "beats", "the story has no beats")
    kit_beats, seated, first = [], False, True
    for bi, b in enumerate(beats_in):
        steps = [s for sl in (b.get("steps") or {}).values() for s in sl if s.get("who") == actor]
        total = float(b.get("seconds") or 2.0)
        if not steps:
            steps = [{"who": actor, "action": "idle", "emotion": "calm"}]
            notes.append(f"beat {b.get('beat', bi + 1)}: nobody acts, so the character stands")
        each = total / len(steps)
        for st in steps:
            where = f"beats[{bi}]"
            act = st.get("action", "idle")
            face = EMOTION_FACE.get(st.get("emotion", "calm"))
            if face is None:
                _flag(flags, where, f"emotion {st.get('emotion')!r} is not one of the face's emotions ({', '.join(sorted(set(EMOTION_FACE)))})")
                face = "calm"
            if act in NO_POSE:
                _flag(flags, where, f"action {act!r} needs the {NO_POSE[act]!r} pose, which the sheet does not use yet: replace it")
                continue
            pose = ACTION_POSE.get(act)
            if pose is None:
                _flag(flags, where, f"action {act!r} has no pose in the pose-sheet renderer: use one of {', '.join(sorted(ACTION_POSE))}")
                continue
            if pose == "walk":
                if not first:
                    _flag(flags, where, "a walk is only supported as the first step (the character enters); use another action here")
                    continue
                kit_beats.append({"do": "walk", "face": face, "dur": round(each, 3)})
                first = False
                continue
            if pose not in poses:
                _flag(flags, where, f"the character's pose sheet has no {pose!r} pose (for {act!r}): make it, or use another action")
                continue
            if pose == "type" and not seated:                    # typing needs a seat: the kit sits him down first
                kit_beats.append({"do": "sit", "pose": "sit", "dur": 0.5, "face": face})
                each = max(0.5, each - 0.5)
                notes.append(f"beat {b.get('beat', bi + 1)}: a short sit-down was added before typing")
            if pose in SEATED:
                kit_beats.append({"do": "sit", "pose": pose, "dur": round(each, 3), "face": face})
                seated = True
            else:
                kit_beats.append({"do": "jump" if pose == "jump" else "stand", "pose": pose, "dur": round(each, 3), "face": face})
                seated = False
            for k in ("facing", "look"):
                if st.get(k):
                    kit_beats[-1][k] = st[k]
            first = False
    seconds = round(sum(b["dur"] for b in kit_beats), 3)
    if kit_beats:                                            # the last beat takes whatever time the others leave: the sum is the video
        kit_beats[-1]["dur"] = "rest"
    words = " ".join([story.get("idea", ""), story.get("title", "")] + [str(s.get("action", "")) for b in beats_in for sl in (b.get("steps") or {}).values() for s in sl])
    pick = sets.pick(words, story.get("set"))
    kit_story = {"title": story.get("title", ""), "character": "approved-sheet", "set": pick["set"], "fps": fps, "seconds": seconds,
                 "walk": {"keys": ["walk_contact_a", "walk_pass", "walk_contact_b", "walk_pass"], "start_x": 60}, "beats": kit_beats,
                 "blinks": _blinks(seconds)}
    if any(b["do"] == "walk" for b in kit_beats):
        for need in ("walk_contact_a", "walk_pass", "walk_contact_b"):
            if need not in poses:
                _flag(flags, "beats", f"the pose sheet has no {need!r} pose (needed for a walk)")
    return {"kit_story": kit_story, "flags": flags, "set": pick["set"], "set_why": pick["why"], "seconds": seconds, "notes": notes}


def _blinks(seconds: float) -> list:
    """Natural blink times (every 2.8-4.6 s, deterministic)."""
    from ..rig import auto_blinks
    return auto_blinks(seconds, 7)


def _acting_fields(kb: dict, b: dict, bi: int, text: str, flags: list, notes: list):
    """The acting fields of a beat (acting.py): each is optional; a wrong value is mapped to the nearest real one with a note, or dropped with a note
    (never a block: acting is decoration on a working story)."""
    from . import prompt as P
    n = bi + 1
    if b.get("intent"):
        kb["intent"] = " ".join(str(b["intent"]).split())[:80]
    if b.get("hold") not in (None, ""):
        try:
            h = max(0.0, min(float(b["hold"]), 0.4 * kb["dur"]))
            if h > 0:
                kb["hold"] = round(h, 2)
            if float(b["hold"]) > 0.4 * kb["dur"] + 1e-6:
                notes.append(f"beat {n}: hold shortened to {h:g} s (at most 40 % of the beat)")
        except (TypeError, ValueError):
            notes.append(f"beat {n}: hold {b['hold']!r} is not a number of seconds: ignored")
    em = str(b.get("emphasis") or "").strip()
    if em:
        norm = [acting._norm(w) for w in text.split()]
        if acting._norm(em) in norm:
            kb["emphasis"] = text.split()[norm.index(acting._norm(em))]
        else:
            notes.append(f"beat {n}: emphasis word {em!r} is not in the caption: ignored")
    for key, lib in (("sfx", acting.SFX), ("eyes", acting.EYES_NAMES), ("secondary", acting.SECONDARY), ("reaction", acting.REACTION_BITS)):
        v = b.get(key)
        if not v:
            continue
        name, how = P.nearest(str(v), list(lib), {})
        if name is None:
            notes.append(f"beat {n}: {key} {v!r} is not in the library ({', '.join(lib)}): ignored")
        else:
            kb[key] = name
            if how != "exact":
                notes.append(f"beat {n}: {key} {v!r} was changed to {name!r}")


def compile_kit_story(story: dict, manifests, fps: int = 24, choices: dict | None = None) -> dict:
    """A story in the kit's own schema (what ChatGPT writes from the pose-sheet prompt, prompt.py): 1-3 characters, beats with who, pose,
    emotion, facing/look, on-screen text and seconds.
      * `manifests`: {character name: approved manifest}, or ONE manifest (a single-character story).
      * A pose that does not exist: the nearest real pose with a plain note; a plain-words action that matches nothing is listed in
        `missing_poses` with the closest pose, and the owner picks "use the closest" (free) or "draw a new pose" (a priced step) through `choices`
        ({word: pose name}); until then it is a flag.
      * A character without an approved sheet is listed in `new_characters` (name + one-line look) and flagged until its sheet is approved."""
    from . import prompt as P
    flags, notes, missing = [], [], []
    choices = choices or {}
    if "poses" in (manifests or {}):                                    # one manifest: every beat's character is that character
        names0 = [b.get("character") for b in story.get("beats") or [] if b.get("character")]
        manifests = {(names0[0] if names0 else "main"): manifests}
        single = True
    else:
        single = False
    lower = {k.lower(): (k, m) for k, m in (manifests or {}).items()}
    listed = {c["name"]: c for c in (story.get("characters") or []) if isinstance(c, dict) and c.get("name")}
    names = []
    for b in story.get("beats") or []:
        n = b.get("character")
        if n and n not in names:
            names.append(n)
    for n in listed:
        if n not in names:
            names.append(n)
    if single and len(names) > 1:                                         # several names but only one manifest was given
        _flag(flags, "beats", f"the beats name {len(names)} characters ({', '.join(names)}) but only one pose sheet was given")
    if len(names) > 3:
        _flag(flags, "characters", f"a story has at most 3 characters; this one has {len(names)}: {', '.join(names)}")
    new_chars, have = [], {}
    for n in names:
        hit = lower.get(n.lower())
        if hit:
            have[n] = hit[1]
        elif single:
            have[n] = next(iter(lower.values()))[1]
        else:
            look = (listed.get(n) or {}).get("look", "")
            new_chars.append({"name": n, "look": look})
            _flag(flags, "characters", f"{n} has no approved pose sheet yet: create the character and approve its poses first")
    beats_in = story.get("beats") or []
    if not beats_in:
        _flag(flags, "beats", "the story has no beats")
    words = " ".join([story.get("idea", ""), story.get("title", ""), str(story.get("set", ""))] + [str(b.get("text", "")) for b in beats_in])
    pick = sets.pick(words, story.get("set"))
    seat_list = sets.seats(pick["set"])
    occupied = {}                                              # seat id -> who sits there now
    def seat_for(who, pose):
        """The seat for a sitting pose: the one he already holds, else a free seat that fits; if every fitting seat is taken, the occupant of the
        first one stands up (None when the set has no seat for this pose)."""
        fit = [x for x in seat_list if pose in x["poses"]]
        if not fit:
            return None, None
        for x in fit:
            if occupied.get(x["id"]) == who:
                return x, None
        for x in fit:
            if x["id"] not in occupied:
                return x, None
        return fit[0], occupied[fit[0]["id"]]
    kit_beats = []
    for bi, b in enumerate(beats_in):
        where = f"beats[{bi}]"
        who = b.get("character") or (names[0] if names else None)
        man = have.get(who)
        if man is None:
            continue
        poses = set(man.get("poses") or {})
        allowed = [n for n, _ in P.pose_list(poses)] + [k for k in poses if k not in S_NAMES]      # + extra (drawn-on-request) poses
        faces = P.emotion_list()
        pose_w, emo_w = b.get("pose"), b.get("emotion", "calm")
        pose, how = P.nearest(pose_w, allowed, {k: v for k, v in ACTION_POSE.items() if v in allowed or v == "walk"})
        if pose is None:
            ch = choices.get(str(pose_w))
            if ch and ch in allowed:
                pose, how = ch, "choice"
                notes.append(f"beat {bi + 1}: {pose_w!r} will use the {pose!r} pose")
            else:
                close = P.closest(pose_w, allowed)
                missing.append({"beat": bi + 1, "who": who, "word": str(pose_w), "closest": close})
                _flag(flags, where, f"choose how to draw {pose_w!r}: use the {close!r} pose (free) or make a new pose (about $0.04)")
                continue
        if how not in ("exact", "choice"):
            notes.append(f"beat {bi + 1}: pose {pose_w!r} was changed to {pose!r}")
        emo, ehow = P.nearest(emo_w, faces, EMOTION_FACE)
        if emo is None:
            _flag(flags, where, f"emotion {emo_w!r} does not exist: use one of {', '.join(faces)}")
            emo = "calm"
        elif ehow != "exact":
            notes.append(f"beat {bi + 1}: emotion {emo_w!r} was changed to {emo!r}")
        dur = max(0.8, min(6.0, float(b.get("seconds") or 2.0)))
        kb = {"who": who, "face": emo}
        text = " ".join(str(b.get("text") or "").split())[:80]
        if text:
            kb["text"] = text
        floor = acting.min_beat_seconds(text)                                  # timing rules (acting.py): a caption is read at about 3 words a second
        if bi == 0 and pose != "walk":
            floor = max(floor, 1.5)
        if bi == len(beats_in) - 1:
            floor = max(floor, 2.0)                                            # the last beat is the punchline: it needs time to land
        if dur < floor - 1e-6:
            notes.append(f"beat {bi + 1}: lengthened from {dur:g} to {min(6.0, floor):g} s ({'so the caption can be read' if floor == acting.min_beat_seconds(text) else 'timing rule'})")
            dur = min(6.0, floor)
        if bi == 0 and story.get("hook") and text:                              # the hook bubble shows for the first 2 s: the first caption starts after it
            kb["lead"] = acting.HOOK_SECONDS
            if dur < acting.HOOK_SECONDS + min(floor, acting.min_beat_seconds(text)) - 1e-6:
                notes.append(f"beat 1: lengthened to {min(6.0, acting.HOOK_SECONDS + acting.min_beat_seconds(text)):g} s so its caption can start after the hook bubble")
                dur = min(6.0, acting.HOOK_SECONDS + acting.min_beat_seconds(text))
        kb["dur"] = round(dur, 3)
        kb["src"] = bi
        _acting_fields(kb, b, bi, text, flags, notes)
        for k in ("facing", "look"):
            if b.get(k):
                kb[k] = b[k]
        if pose == "walk":
            if kit_beats:
                _flag(flags, where, "a walk is only supported as the very first beat for now (the character enters); use another pose here")
                continue
            kb["do"] = "walk"
        elif pose in SEATED:
            seat, evict = seat_for(who, pose)
            if seat is None:
                _flag(flags, where, f"the {pick['set']} set has no seat for the {pose!r} pose: use another pose or another set")
                continue
            kb.update({"do": "sit", "pose": pose, "seat": seat["id"]})
            if evict:
                kb["evicts"] = [evict]
                notes.append(f"beat {bi + 1}: {evict} stands up so {who} can sit (every seat for this pose is taken)")
            for k, v in list(occupied.items()):
                if v == who:
                    del occupied[k]
            occupied[seat["id"]] = who
        else:
            for k, v in list(occupied.items()):
                if v == who:
                    del occupied[k]
            kb.update({"do": "jump" if pose == "jump" else "stand", "pose": pose})
        if pose == "type" and not any(x.get("who") == who and x.get("do") == "sit" for x in kit_beats):
            kit_beats.append({"who": who, "do": "sit", "pose": "sit", "dur": 0.5, "face": emo, "seat": kb["seat"]})
            kb["dur"] = round(max(0.5, kb["dur"] - 0.5), 3)
            notes.append(f"beat {bi + 1}: a short sit-down was added before typing")
        kit_beats.append(kb)
    prev_pose = {}                                                          # every beat has a visible BODY action (a pose change, a step, or a body bit), not only a face change
    for kb in kit_beats:
        who, pose = kb.get("who"), kb.get("pose")
        moved = kb["do"] in ("walk", "jump") or (who in prev_pose and prev_pose[who] != pose)
        if not moved and not kb.get("secondary") and "src" in kb:
            kb["secondary"] = acting.EMOTION_BODY.get(kb["face"], "weight_shift")
            notes.append(f"beat {kb['src'] + 1}: a body action ({kb['secondary'].replace('_', ' ')}) was added: the pose does not change here")
        prev_pose[who] = pose
    seconds = round(sum(b["dur"] for b in kit_beats), 3)
    if kit_beats:
        kit_beats[-1]["dur"] = "rest"
    actors = [n for n in names if n in have][:3]
    sig = {}
    for n in actors:                                                        # two characters with the same look cannot be told apart
        m = have[n]
        key = (tuple(rules.head_extras(m)), m.get("bun_colour") if "bun" in rules.head_extras(m) else None, (m.get("look") or "").strip().lower())
        if key in sig:
            notes.append(f"{sig[key]} and {n} have the same look: give each character its own one-line look before a real video")
        sig.setdefault(key, n)
    hook = " ".join(str(story.get("hook") or "").split())
    if len(hook.split()) > 8:
        hook = " ".join(hook.split()[:8])
        notes.append("the hook was cut to its first 8 words")
    kit_story = {"title": story.get("title", ""), "hook": hook, "character": "approved-sheet", "actors": actors, "set": pick["set"], "fps": fps, "seconds": seconds,
                 "walk": {"keys": ["walk_contact_a", "walk_pass", "walk_contact_b", "walk_pass"], "start_x": 60}, "beats": kit_beats, "blinks": _blinks(seconds)}
    return {"kit_story": kit_story, "flags": flags, "set": pick["set"], "set_why": pick["why"], "seconds": seconds, "notes": notes,
            "missing_poses": missing, "new_characters": new_chars, "actors": actors}
