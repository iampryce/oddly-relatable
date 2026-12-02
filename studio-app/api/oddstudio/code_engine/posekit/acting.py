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
             "nod": "two small nods", "weight_shift": "shifts the weight from one side to the other"}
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
            "phone_shake": round(0.5 * fps), "sigh": round(1.0 * fps), "fidget": round(0.8 * fps), "nod": round(0.6 * fps), "weight_shift": round(1.0 * fps)}[name]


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
        for c in chunks(b.get("text", ""), (z - a) / fps, fps, b.get("emphasis")):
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
        ef = emphasis_frame(b.get("text", ""), (z - a) / fps, fps, b.get("emphasis"))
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
        ef = emphasis_frame(b.get("text", ""), (z - a) / fps, fps, b.get("emphasis"))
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
