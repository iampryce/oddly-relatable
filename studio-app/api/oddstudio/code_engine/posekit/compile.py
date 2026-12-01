"""Slice 3: an Explainer story (the JSON ChatGPT wrote: characters, panels, beats with steps of action + emotion) -> a KIT story (beats with
pose, face, facing, look and the set), checked against the character's APPROVED pose sheet. Nothing is guessed: an action the sheet cannot
draw, an emotion the face does not know, a second actor, a walk in the middle of the story ... is a FLAG that says what to change, and a
story with flags is not rendered (same rule as the code engine).

  compile_story(story, manifest) -> {"kit_story", "flags", "set", "seconds", "notes"}

Defaults come from rules.py (a walker faces his travel, a seated figure faces the desk, the LAST beat looks at the camera)."""
from __future__ import annotations

from . import rules, sets

# the code engine's actions -> the pose that acts them (the kit draws a pose, not a skeleton: a few actions share a pose)
ACTION_POSE = {
    "idle": "stand", "stand_up": "stand", "nod": "stand", "laugh": "stand", "frown": "stand", "inspect": "think", "think": "think",
    "wave": "wave", "point": "point", "nudge": "point", "shrug": "shrug", "sigh": "sigh", "slump": "sigh", "cry": "sigh",
    "celebrate": "celebrate", "proud_pose": "celebrate", "jump": "jump",
    "sit": "sit", "type_laptop": "type", "read": "type",
    "carry": "carry", "pick_up": "hold", "place": "hold", "drink": "hold", "eat": "hold", "use_phone": "hold",
    "walk_to": "walk", "run": "walk",
}
SEATED = {"sit", "type"}
# the emotion registry (code engine) -> the face's 8 expressions
EMOTION_FACE = {"calm": "calm", "happy": "happy", "satisfied": "happy", "sad": "sad", "angry": "angry", "frustrated": "angry", "surprised": "surprised",
                "tired": "tired", "unsure": "unsure", "proud": "proud"}
NO_POSE = {"sleep": "lie", "wake_up": "sit_edge"}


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


def compile_story(story: dict, manifest: dict, fps: int = 24) -> dict:
    if is_kit_story(story):
        return compile_kit_story(story, manifest, fps)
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


def compile_kit_story(story: dict, manifest: dict, fps: int = 24) -> dict:
    """A story in the kit's own schema (what ChatGPT writes from the pose-sheet prompt, prompt.py): beats with character, pose, emotion,
    facing/look, on-screen text and seconds. A pose or emotion that does not exist is mapped to the nearest real one with a plain note;
    when nothing is close it is a flag (and `fix_prompt` in the validate step asks ChatGPT to correct it)."""
    from . import prompt as P
    flags, notes = [], []
    have = set(((manifest or {}).get("poses")) or {})
    allowed = [n for n, _ in P.pose_list(have)]
    faces = P.emotion_list()
    beats_in = story.get("beats") or []
    if not beats_in:
        _flag(flags, "beats", "the story has no beats")
    names = []
    for b in beats_in:
        if b.get("character") and b["character"] not in names:
            names.append(b["character"])
    if len(names) > 1:
        _flag(flags, "beats", f"the pose-sheet renderer draws ONE character per video; the beats name {len(names)} ({', '.join(names)}). Keep one")
    kit_beats, seated = [], False
    for bi, b in enumerate(beats_in):
        where = f"beats[{bi}]"
        pose_w, emo_w = b.get("pose"), b.get("emotion", "calm")
        pose, how = P.nearest(pose_w, allowed, {k: v for k, v in ACTION_POSE.items() if v in allowed or v == "walk"})
        if pose is None:
            _flag(flags, where, f"pose {pose_w!r} does not exist: use one of {', '.join(allowed)}")
            continue
        if how != "exact":
            notes.append(f"beat {bi + 1}: pose {pose_w!r} was changed to {pose!r}")
        emo, ehow = P.nearest(emo_w, faces, EMOTION_FACE)
        if emo is None:
            _flag(flags, where, f"emotion {emo_w!r} does not exist: use one of {', '.join(faces)}")
            emo = "calm"
        elif ehow != "exact":
            notes.append(f"beat {bi + 1}: emotion {emo_w!r} was changed to {emo!r}")
        dur = max(0.8, min(6.0, float(b.get("seconds") or 2.0)))
        kb = {"face": emo, "dur": round(dur, 3)}
        if b.get("text"):
            kb["text"] = str(b["text"])[:60]
        for k in ("facing", "look"):
            if b.get(k):
                kb[k] = b[k]
        if pose == "walk":
            if kit_beats:
                _flag(flags, where, "a walk is only supported as the very first beat (the character enters); use another pose here")
                continue
            kb["do"] = "walk"
        elif pose in SEATED:
            kb.update({"do": "sit", "pose": pose})
            seated = True
        else:
            kb.update({"do": "jump" if pose == "jump" else "stand", "pose": pose})
            seated = False
        if pose == "type" and not any(x.get("pose") in SEATED for x in kit_beats):
            kit_beats.append({"do": "sit", "pose": "sit", "dur": 0.5, "face": emo})
            kb["dur"] = round(max(0.5, kb["dur"] - 0.5), 3)
            notes.append(f"beat {bi + 1}: a short sit-down was added before typing")
        kit_beats.append(kb)
    seconds = round(sum(b["dur"] for b in kit_beats), 3)
    if kit_beats:
        kit_beats[-1]["dur"] = "rest"
    words = " ".join([story.get("idea", ""), story.get("title", ""), str(story.get("set", ""))] + [str(b.get("text", "")) for b in beats_in])
    pick = sets.pick(words, story.get("set"))
    kit_story = {"title": story.get("title", ""), "character": "approved-sheet", "set": pick["set"], "fps": fps, "seconds": seconds,
                 "walk": {"keys": ["walk_contact_a", "walk_pass", "walk_contact_b", "walk_pass"], "start_x": 60}, "beats": kit_beats, "blinks": _blinks(seconds)}
    return {"kit_story": kit_story, "flags": flags, "set": pick["set"], "set_why": pick["why"], "seconds": seconds, "notes": notes}
