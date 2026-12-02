"""The acting layer of the pose-sheet kit (v1, silent explainers): everything a beat says about HOW it is acted, drawn by code on top of the poses.

Per beat (all optional, all in the story the ChatGPT prompt writes; prompt.py lists them):
  intent     a few words: what the character wants or feels ("complaining about the alarm"). Chooses the other characters' silent reaction.
  hold       seconds the final pose is held still at the end of the beat (no idle motion) so the beat lands.
  emphasis   the one word of the caption that is the point: drawn in the accent colour, and the moment the others react to.
  sfx        a sound effect from the SFX library (synthesised by ffmpeg, free), fired when the emphasis word appears (else at the beat start).
  eyes       where the character looks: camera, left, right, up, down, other (at the other character), away.
  secondary  a small second action while the beat is held: sigh, fidget, nod.
  reaction   (optional) force the listener's reaction bit instead of choosing it from the intent.
Story level: `hook`, the title bubble at the top for the first ~2 s.

The ACTING BITS are tiny deterministic motions made only of what the kit already draws (head angle, the face's gaze and brows, an expression for a
moment, a small body shift): wince, eyebrow_raise, head_tilt, glance_away, phone_shake (reactions of a listener), sigh, fidget, nod (secondary
actions). A listener's bit starts 3 to 6 frames after the speaker's emphasis moment (the frame the emphasis word pops in).

A pose is never held still for more than about 3 seconds: when a pose would be held longer (a long beat, or while another character acts), fill_still adds a small bit
(weight shift, nod, head tilt, fidget).

Timing rules (compile.py applies them and says so in a note): a caption is read at about 3 words a second, so a beat is never shorter than its
caption's reading time; a hold is at most 40 % of its beat; the first beat is at least 1.5 s and the last (the punchline) at least 2 s.
"""
from __future__ import annotations

import math
import re

WORDS_PER_SECOND = 3.0                 # reading speed that sets the caption chunks and the beat's minimum length
REACTION_DELAY = (3, 6)                # frames after the emphasis moment
HOP_FRAMES = 3                         # every pose change (floor, sit-down, stand-up): a hard cut with a small hop over this many frames (no see-through double)
HOOK_SECONDS = 2.0
POP_FRAMES = 4                         # caption chunk pop-in: a 4-frame scale bounce

# ---------------------------------------------------------------- libraries
EYES = {"camera": (0.0, 0.0), "left": (-2.3, 0.0), "right": (2.3, 0.0), "up": (0.0, -2.1), "down": (0.0, 2.3)}      # gaze units (x 2.5 px)
EYES_NAMES = list(EYES) + ["other", "away"]
SECONDARY = {"sigh": "a slow breath out: the shoulders drop, the eyes tire", "fidget": "a small shift of weight and a glance around",
             "nod": "two small nods", "weight_shift": "shifts the weight from one side to the other",
             "lean_in": "leans toward the other character (pressing a point, anger, interest)", "recoil": "jerks back (surprise, disgust)",
             "bounce": "a small excited bounce (joy, relief)"}
SFX = {"alarm": "an alarm clock beeping", "ding": "a bright notification ding", "thud": "something heavy dropping", "whoosh": "a fast movement",
       "pop": "a small pop (an idea, a reveal)", "buzz": "a phone buzzing", "sigh": "a tired breath", "tada": "a short win jingle"}
REACTION_BITS = {"wince": "flinches back from what was said", "eyebrow_raise": "eyebrows shoot up (surprise, interest)",
                 "head_tilt": "tilts the head, listening or doubting", "glance_away": "looks away (awkward, guilty)",
                 "phone_shake": "a quick buzz-shake of the whole body (phone, alarm, nerves)"}
BITS = {**REACTION_BITS, **{k: v for k, v in SECONDARY.items()}}

# what the speaker means -> how the others react (the first keyword hit wins; the default is a head tilt)
INTENT_REACTION = [
    (("complain", "frustrat", "angry", "annoy", "rant", "yell", "shout", "scold", "blame", "nag", "moan", "grumble"), "wince"),
    (("surpris", "reveal", "shock", "announce", "discover", "wow", "amaz", "brag", "boast", "gloat"), "eyebrow_raise"),
    (("ask", "question", "unsure", "confus", "wonder", "doubt", "hesitat", "suggest", "puzzl"), "head_tilt"),
    (("embarrass", "awkward", "excus", "lie", "lying", "guilt", "avoid", "deny", "hide", "sheepish", "admit"), "glance_away"),
    (("urgent", "ring", "alarm", "buzz", "phone", "notif", "call", "text", "panic", "rush"), "phone_shake"),
]


def reaction_for(intent: str | None, explicit: str | None = None) -> str:
    """The reaction bit for a speaker's intent (or the explicit one)."""
    if explicit in REACTION_BITS:
        return explicit
    t = (intent or "").lower()
    for keys, bit in INTENT_REACTION:
        if any(k in t for k in keys):
            return bit
    return "head_tilt"


def _words(text: str) -> list:
    return [w for w in str(text or "").split() if w.strip()]


def _norm(w: str) -> str:
    return re.sub(r"[^a-z0-9']", "", w.lower())


def reading_seconds(text: str) -> float:
    return len(_words(text)) / WORDS_PER_SECOND


def chunks(text: str, seconds: float, fps: int, emphasis: str | None = None) -> list:
    """The caption of a beat in chunks of 2 to 4 words (one word if the caption is one word), laid back to back from the beat's start at about 3
    words a second: [{words, start_f, end_f, emph}] (frames from the beat's start; `emph` is the index of the emphasis word in the chunk or None).
    The last chunk stays to the end of the beat."""
    ws = _words(text)
    if not ws:
        return []
    total_f = max(1, round(seconds * fps))
    n = max(1, round(len(ws) / 3.0))
    n = min(n, len(ws))
    base, extra = divmod(len(ws), n)
    sizes = [base + (1 if i < extra else 0) for i in range(n)]
    out, k, at = [], 0, 0
    en = _norm(emphasis or "")
    hit = False
    for i, sz in enumerate(sizes):
        part = ws[k:k + sz]
        k += sz
        read_f = max(round(fps * 0.5), round(len(part) / WORDS_PER_SECOND * fps))
        end = total_f if i == len(sizes) - 1 else min(total_f, at + read_f)
        emph = None
        if en and not hit:
            for wi, w in enumerate(part):
                if _norm(w) == en:
                    emph, hit = wi, True
                    break
        out.append({"words": part, "start_f": at, "end_f": end, "emph": emph})
        at = end
    return out


def emphasis_frame(text: str, seconds: float, fps: int, emphasis: str | None) -> int | None:
    """Frames from the beat's start to the chunk that pops in the emphasis word (None when there is no emphasis word in the caption)."""
    for c in chunks(text, seconds, fps, emphasis):
        if c["emph"] is not None:
            return c["start_f"]
    return None


def beat_chunks(b: dict, span_frames: int, fps: int) -> list:
    """The caption chunks of a beat over `span_frames` frames, honouring the beat's `lead` (seconds before its text starts: the first beat of a story with
    a hook waits for the hook bubble to leave, since the hook and the caption cannot both fit above the characters)."""
    lead = round(float(b.get("lead") or 0.0) * fps)
    ch = chunks(b.get("text", ""), max(1, span_frames - lead) / fps, fps, b.get("emphasis"))
    return [dict(c, start_f=c["start_f"] + lead, end_f=c["end_f"] + lead) for c in ch]


def beat_emphasis_frame(b: dict, span_frames: int, fps: int):
    """Frames from the beat's start to the chunk that pops in its emphasis word (None without one), lead included."""
    for c in beat_chunks(b, span_frames, fps):
        if c["emph"] is not None:
            return c["start_f"]
    return None


def min_beat_seconds(text: str) -> float:
    """A beat lasts at least as long as its caption takes to read (about 3 words a second, and not under 0.8 s)."""
    return max(0.8, round(reading_seconds(text) + 0.2, 2)) if _words(text) else 0.8


# ---------------------------------------------------------------- bits
def _env(i: int, n: int) -> float:
    """0 -> 1 -> 0 over n frames (smooth)."""
    if n <= 1:
        return 1.0
    return math.sin(math.pi * i / (n - 1)) ** 2


def bit_frames(name: str, fps: int) -> int:
    return {"wince": round(0.55 * fps), "eyebrow_raise": round(0.6 * fps), "head_tilt": round(0.8 * fps), "glance_away": round(0.8 * fps),
            "phone_shake": round(0.5 * fps), "sigh": round(1.0 * fps), "fidget": round(0.8 * fps), "nod": round(0.6 * fps), "weight_shift": round(1.0 * fps),
            "lean_in": round(0.8 * fps), "recoil": round(0.5 * fps), "bounce": round(0.6 * fps)}[name]


def bit_pose(name: str, i: int, n: int, toward: int, yaw_toward: str) -> dict:
    """What bit `name` changes at its frame i of n. `toward` is +1 when the other character is to the right, -1 to the left; `yaw_toward` is the
    head angle that faces them ("3q_right" / "3q_left"). Keys: dx, dy (body, set px), head (angle), gaze, brow (raise), face (expression)."""
    e = _env(i, n)
    away = "3q_left" if yaw_toward == "3q_right" else "3q_right"
    if name == "wince":
        return {"dx": -toward * 9 * e, "dy": 5 * e, "head": away if e > 0.35 else None, "face": "sad" if e > 0.3 else None, "brow": -3 * e}
    if name == "eyebrow_raise":
        return {"brow": 11 * e, "gaze": (toward * 1.6 * e, 0.0), "head": yaw_toward if e > 0.5 else None, "dy": -2 * e}
    if name == "head_tilt":
        return {"head": yaw_toward if e > 0.2 else None, "dy": -3 * e, "dx": toward * 3 * e, "brow": 4 * e, "face": "unsure" if e > 0.55 else None}
    if name == "glance_away":
        return {"gaze": (-toward * 2.3 * e, 0.8 * e), "head": away if e > 0.4 else None, "face": "unsure" if e > 0.5 else None}
    if name == "phone_shake":
        return {"dx": 3.5 * math.sin(2 * math.pi * 7 * i / max(1, n)) * (1 - i / max(1, n)), "gaze": (0.0, 1.8 * e), "brow": 3 * e}
    if name == "sigh":
        return {"dy": 7 * e, "face": "tired" if e > 0.35 else None, "gaze": (0.0, 1.6 * e)}
    if name == "fidget":
        return {"dx": 3 * math.sin(2 * math.pi * i / max(1, n)), "gaze": (toward * 2.0 * math.sin(math.pi * i / max(1, n)), 0.0)}
    if name == "nod":
        return {"dy": 4 * abs(math.sin(2 * math.pi * i / max(1, n)))}
    if name == "lean_in":
        return {"dx": toward * 14 * e, "dy": 5 * e, "head": yaw_toward if e > 0.3 else None, "brow": 3 * e}
    if name == "recoil":
        return {"dx": -toward * 16 * e, "dy": -3 * e, "brow": 8 * e, "head": away if e > 0.4 else None}
    if name == "bounce":
        return {"dy": -11 * abs(math.sin(2 * math.pi * i / max(1, n))), "brow": 4 * e}
    if name == "weight_shift":
        return {"dx": toward * 8 * math.sin(math.pi * i / max(1, n - 1)) ** 2, "dy": 2 * e, "gaze": (toward * 0.8 * e, 0.0)}
    raise KeyError(name)


def _apply(st: dict, d: dict):
    """Add one bit's frame to a state (dx/dy/brow/gaze add up; head and face replace)."""
    for k in ("dx", "dy", "brow"):
        if d.get(k):
            st[k] = st.get(k, 0.0) + d[k]
    if d.get("gaze"):
        g = st.get("gaze", (0.0, 0.0))
        st["gaze"] = (g[0] + d["gaze"][0], g[1] + d["gaze"][1])
    if d.get("head"):
        st["head"] = d["head"]
    if d.get("face"):
        st["face"] = d["face"]


def _facing_yaw(toward: int) -> str:
    return "3q_right" if toward > 0 else "3q_left"


# ---------------------------------------------------------------- beats -> frames
def beat_spans(states: list) -> dict:
    """{beat index: (first frame, last frame + 1)} from the states' `beat`."""
    spans = {}
    for i, s in enumerate(states):
        b = s.get("beat")
        if b is None:
            continue
        a, z = spans.get(b, (i, i))
        spans[b] = (min(a, i), max(z, i))
    return {b: (a, z + 1) for b, (a, z) in spans.items()}


def caption_track(states: list, beats: list, fps: int) -> list:
    """Per frame: None or {words, emph, age} for the caption chunk showing at that frame (`age` = frames since the chunk popped in)."""
    out = [None] * len(states)
    for bi, (a, z) in beat_spans(states).items():
        b = beats[min(bi, len(beats) - 1)]
        for c in beat_chunks(b, z - a, fps):
            for f in range(a + c["start_f"], min(z, a + c["end_f"])):
                out[f] = {"words": c["words"], "emph": c["emph"], "age": f - (a + c["start_f"])}
    return out


def hook_track(n: int, fps: int, text: str | None) -> list:
    """Per frame: None or the frames since the hook bubble appeared, for the first HOOK_SECONDS."""
    if not (text or "").strip():
        return [None] * n
    k = round(HOOK_SECONDS * fps)
    return [i if i < k else None for i in range(n)]


def sfx_events(states: list, beats: list, fps: int) -> list:
    """[{name, t}]: each beat's sfx, at the frame its emphasis word pops in (else at the beat's start)."""
    ev = []
    for bi, (a, z) in beat_spans(states).items():
        b = beats[min(bi, len(beats) - 1)]
        if not b.get("sfx"):
            continue
        ef = beat_emphasis_frame(b, z - a, fps)
        ev.append({"name": b["sfx"], "t": round((a + (ef or 0)) / fps, 3), "beat": bi})
    return sorted(ev, key=lambda e: e["t"])


def eye_gaze(eyes: str | None, st: dict, other_x: float | None = None) -> tuple:
    """The gaze of a beat's `eyes` direction ((0, 0) = straight ahead)."""
    if not eyes or eyes == "camera":
        return (0.0, 0.0)
    if eyes in EYES:
        return EYES[eyes]
    toward = 1 if (other_x is not None and other_x > st.get("cx", 0.0)) else -1
    if eyes == "other":
        return (2.3 * toward, 0.0)
    if eyes == "away":
        return (-2.3 * toward, 0.6)
    return (0.0, 0.0)


# ---------------------------------------------------------------- the layer
def idle_life(states: list, beats: list, fps: int, seed: int = 0):
    """Quiet life while a pose is held: a slow weight shift (x), tiny gaze drift and a rare small glance, deterministic; none during a beat's
    `hold` (the last seconds of the beat stand still so it lands) and none while a bit is acting."""
    spans = beat_spans(states)
    holdf = {}
    for bi, (a, z) in spans.items():
        b = beats[min(bi, len(beats) - 1)]
        holdf[bi] = z - round(min(float(b.get("hold") or 0.0), 0.4 * (z - a) / fps) * fps)
    for i, st in enumerate(states):
        if st.get("walk") or st.get("jump"):
            continue
        if i >= holdf.get(st.get("beat"), 10 ** 9):
            st["held"] = True
            continue
        t = i / fps
        st["dx"] = st.get("dx", 0.0) + 1.6 * math.sin(2 * math.pi * t / 5.3 + seed)
        g = st.get("gaze", (0.0, 0.0))
        st["gaze"] = (g[0] + 0.5 * math.sin(2 * math.pi * t / 3.1 + seed * 1.7), g[1] + 0.25 * math.sin(2 * math.pi * t / 4.3 + seed))


def apply_beat_acting(states: list, beats: list, fps: int, who: str | None = None, others_x=None):
    """Eyes and secondary action of the actor's own beats (`states` are ONE actor's frames). `others_x(i)` gives the x of the nearest other actor."""
    for bi, (a, z) in beat_spans(states).items():
        b = beats[min(bi, len(beats) - 1)]
        if who is not None and b.get("who") != who:
            continue
        ox = others_x(a) if others_x else None
        for i in range(a, z):
            st = states[i]
            if b.get("eyes"):
                g = eye_gaze(b["eyes"], st, ox)
                if g != (0.0, 0.0):
                    st["gaze"] = (st.get("gaze", (0.0, 0.0))[0] + g[0], st.get("gaze", (0.0, 0.0))[1] + g[1])
        sec = b.get("secondary")
        if sec in SECONDARY:
            n = bit_frames(sec, fps)
            start = max(a, z - n - round(min(float(b.get("hold") or 0.0), 0.4 * (z - a) / fps) * fps))     # the second action happens late in the beat, before its hold
            toward = 1 if (ox is not None and ox > states[start].get("cx", 0.0)) else -1
            for k in range(n):
                if start + k < z:
                    _apply(states[start + k], bit_pose(sec, k, n, toward, _facing_yaw(toward)))
                    states[start + k]["bit"] = sec


def apply_reactions(per: dict, beats: list, fps: int) -> list:
    """Silent listener reactions: while an actor's beat is acted, every OTHER actor gets the reaction bit chosen from the speaker's intent,
    starting 3 to 6 frames after the speaker's emphasis moment (the frame the emphasis word pops in; the delay varies 3..6 with the beat so
    the reactions do not look mechanical). Returns the reactions as data: [{beat, speaker, listener, bit, emphasis_frame, start_frame, delay}]."""
    actors = list(per)
    if len(actors) < 2:
        return []
    ref = per[actors[0]]
    out = []
    for bi, (a, z) in beat_spans(ref).items():
        b = beats[min(bi, len(beats) - 1)]
        speaker = b.get("who", actors[0])
        if speaker not in per or not b.get("text") or z - a < 6:
            continue
        ef = beat_emphasis_frame(b, z - a, fps)
        if ef is None:
            ef = min(round(0.4 * (z - a)), z - a - 1)
        delay = REACTION_DELAY[0] + (bi % (REACTION_DELAY[1] - REACTION_DELAY[0] + 1))
        bit = reaction_for(b.get("intent"), b.get("reaction"))
        start = a + ef + delay
        n = min(bit_frames(bit, fps), z - start)
        if n < 4:
            continue
        for who in actors:
            if who == speaker:
                continue
            sts = per[who]
            lx, sx = sts[min(start, len(sts) - 1)].get("cx", 0.0), per[speaker][min(start, len(per[speaker]) - 1)].get("cx", 0.0)
            toward = 1 if sx > lx else -1
            for k in range(n):
                _apply(sts[start + k], bit_pose(bit, k, n, toward, _facing_yaw(toward)))
                sts[start + k]["bit"] = bit
            out.append({"beat": bi, "speaker": speaker, "listener": who, "bit": bit, "intent": b.get("intent"), "emphasis_frame": a + ef,
                        "start_frame": start, "delay": delay, "frames": n})
    return out


BODY_BITS = ("weight_shift", "lean_in", "recoil", "bounce", "fidget", "sigh", "nod")      # bits that move the body (not only the face)
# the face-only fallback of a bit has a BODY POSE when the character's sheet has it (the extra acting poses; the 18 standard poses already hold think, sigh and shrug)
POSE_FOR = {"head_tilt": "think", "wince": "flinch", "recoil": "flinch", "sigh": "sigh", "lean_in": "lean_forward", "shrug": "shrug", "glance_away": None,
            "eyebrow_raise": None, "phone_shake": None, "fidget": None, "nod": None, "weight_shift": None, "bounce": None}
BIT_POSES = sorted({p for p in POSE_FOR.values() if p} | {"facepalm", "arms_crossed", "reach", "slump"})
EMOTION_BODY = {"angry": "lean_in", "frustrated": "lean_in", "surprised": "recoil", "happy": "bounce", "proud": "bounce", "sad": "sigh", "tired": "sigh",
                "unsure": "weight_shift", "calm": "weight_shift"}
MAX_STILL_SECONDS = 3.0
_STILL_BITS = {"sit": ("weight_shift", "nod", "head_tilt", "fidget"), "type": ("nod", "weight_shift", "head_tilt", "fidget"), "stand": ("weight_shift", "fidget", "head_tilt", "nod")}


def moves(states: list, i: int) -> bool:
    """Is something moving the pose at frame i: a pose change or blend, a bit, or a walk step?"""
    s = states[i]
    if s.get("bit") or s.get("from") or s.get("walk") or s.get("jump"):
        return True
    return i > 0 and (states[i - 1]["pose"] != s["pose"])


def fill_still(per: dict, fps: int, max_s: float = MAX_STILL_SECONDS) -> list:
    """No pose is held for more than about 3 seconds: whenever a character has stood still (same pose, no bit) for max_s, a small bit is added to
    it (weight shift, nod, head tilt, fidget, chosen by its pose and varied), so a long beat, or the time a character waits while another acts, is
    never a frozen pose with only the face changing. Frames inside a beat's `hold` are left still on purpose. Returns what was added."""
    added = []
    limit = round((max_s - 0.5) * fps)                     # leaves room for a hold (the last <= 0.5 s of a beat) before the 3 s is reached
    for name, sts in per.items():
        last, k = 0, 0
        i = 0
        while i < len(sts):
            if moves(sts, i):
                last = i
            elif i - last >= limit and not sts[i].get("held"):
                pose = sts[i]["pose"]
                kind = "sit" if sts[i].get("mode") == "seat" and pose != "type" else ("type" if pose == "type" else "stand")
                bit = _STILL_BITS[kind][k % 4]
                n = min(bit_frames(bit, fps), len(sts) - i)
                other = [o for o in per if o != name]
                ox = per[other[0]][min(i, len(per[other[0]]) - 1)].get("cx") if other else None
                toward = 1 if (ox is not None and ox > sts[i].get("cx", 0.0)) else -1
                for j in range(n):
                    if sts[i + j].get("held"):
                        break
                    _apply(sts[i + j], bit_pose(bit, j, n, toward, _facing_yaw(toward)))
                    sts[i + j]["bit"] = bit
                added.append({"actor": name, "frame": i, "bit": bit})
                k += 1
                last = i + n
                i += n
                continue
            i += 1
    return added


def apply_pose_bits(per: dict, kits: dict, gap: float = 30.0, union_max: float = 656.0) -> list:
    """Body poses for the bits: where a bit has a body pose (POSE_FOR) and the character's sheet has it, the frames of the bit show that pose
    (a hard cut with a small hop in and out); otherwise the bit stays face and body shift only (the fallback). Only characters standing on the floor
    change pose (a seated one has no such pose). Returns [{actor, bit, pose, start, end}]."""
    from . import rules
    out = []
    for name, sts in per.items():
        kit = kits[name]
        A = kit.anchors
        i = 0
        while i < len(sts):
            bit = sts[i].get("bit")
            pose = POSE_FOR.get(bit) if bit else None
            st0 = sts[i]
            if not pose or pose not in kit.man or st0.get("mode") != "floor" or st0.get("walk") or st0.get("jump") or pose == st0["pose"]:
                i += 1
                continue
            j = i
            while j < len(sts) and sts[j].get("bit") == bit and sts[j]["pose"] == st0["pose"] and sts[j].get("beat") == st0.get("beat"):
                j += 1
            nat = kit.man[pose].get("native_facing", "front")
            flip = kit.flip_for(pose, rules.default_facing(pose, nat, None, A))
            sc = st0.get("scale", 1.0)
            y_floor = A["stand_spot"][1]
            ok = True                                          # the body pose must keep the layout rules at every frame: inside the set, clear of the others, still one screen
            for k in range(i, j):
                trial = dict(sts[k], pose=pose, flip=flip, org=kit.origin_floor(pose, flip, sts[k]["cx"], y_floor, sc))
                bx = kit.state_boxes(trial)["full"]
                others = [kits[o].state_boxes(per[o][k])["full"] for o in per if o != name and per[o][k].get("alpha", 1.0) > 0.5]
                if bx[0] < 12 or bx[2] > kit.back.width - 12:
                    ok = False
                for ob in others:
                    if not (bx[2] + gap <= ob[0] or ob[2] + gap <= bx[0]):
                        ok = False
                    if max(bx[2], ob[2]) - min(bx[0], ob[0]) > union_max:
                        ok = False
            if not ok:
                i = j
                continue
            base = {"pose": st0["pose"], "flip": st0["flip"], "org": st0["org"], "scale": sc, "mode": "floor"}
            for k in range(i, j):
                s = sts[k]
                s["pose"], s["flip"] = pose, flip
                s["org"] = kit.origin_floor(pose, flip, s["cx"], y_floor, sc)
                if k - i < 3:
                    s["from"], s["blend"], s["hard"] = base, (k - i + 1) / 4.0, True
            if j < len(sts) and sts[j]["pose"] == base["pose"] and not sts[j].get("from"):
                for k in range(j, min(j + 3, len(sts))):
                    if sts[k]["pose"] == base["pose"]:
                        sts[k]["from"], sts[k]["blend"], sts[k]["hard"] = {"pose": pose, "flip": flip, "org": sts[j - 1]["org"], "scale": sc, "mode": "floor"}, (k - j + 1) / 4.0, True
            out.append({"actor": name, "bit": bit, "pose": pose, "start": i, "end": j})
            i = j
    return out


ZOOM_PUNCH = 1.06                      # the punch-in on an emphasis word
ZOOM_PUSH = 1.04                       # the slow push on a hold longer than 2 s
PUSH_AFTER_FRAMES = 48


def zoom_track(per: dict, beats: list, fps: int) -> list:
    """Per frame the zoom factor (>= 1): a PUNCH-IN on every emphasis word (up over 3 frames, back over 7) and a SLOW PUSH while the picture has been
    still for more than 2 seconds (up to ZOOM_PUSH over the rest of the stillness, released in 6 frames when something moves). The renderer caps it so
    nobody is ever cropped."""
    ref = per[next(iter(per))]
    n = len(ref)
    z = [1.0] * n
    for bi, (a, e) in beat_spans(ref).items():
        b = beats[min(bi, len(beats) - 1)]
        ef = beat_emphasis_frame(b, e - a, fps) if b.get("emphasis") else None
        if ef is None:
            continue
        for k in range(10):
            f = a + ef + k
            if f < n:
                p = (k + 1) / 3.0 if k < 3 else max(0.0, 1.0 - (k - 2) / 7.0)
                p = min(1.0, p)
                z[f] = max(z[f], 1.0 + (ZOOM_PUNCH - 1.0) * (1 - (1 - p) ** 2))
    still = 0
    for i in range(n):
        if any(moves(sts, i) for sts in per.values()):
            still = 0
        else:
            still += 1
        if still > PUSH_AFTER_FRAMES:
            p = min(1.0, (still - PUSH_AFTER_FRAMES) / (3.0 * fps))
            z[i] = max(z[i], 1.0 + (ZOOM_PUSH - 1.0) * p * p * (3 - 2 * p))
    return z
