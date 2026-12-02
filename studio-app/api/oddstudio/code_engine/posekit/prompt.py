"""The ChatGPT prompt of the pose-sheet renderer and the paste-back check (slice 3). ONE copy and ONE paste for the owner: the prompt is built from
the registries (the character's APPROVED pose list, the face's emotion list, the kit's set library), so a new pose, emotion or set appears in it
without a code change; the answer is checked against the same lists, close misses are mapped to the nearest real name with a plain note,
and anything else comes with a ready-made "fix this" prompt."""
from __future__ import annotations

import difflib
import json
import re

from .. import figure_v3
from . import acting, sets
from . import sheet as S

SCHEMA = "posekit-1"
WALK = "walk"
WALK_KEYS = ("walk_contact_a", "walk_pass", "walk_contact_b")
INTERNAL = set(WALK_KEYS)                               # the walk cycle frames are one pose to the writer: "walk"


def pose_list(poses) -> list:
    """[(name, plain description)] of what the writer may use: the approved sheet's poses (+ 'walk' when the walk cycle exists)."""
    have = set(poses)
    text = {n: t for n, t, _ in S.POSES}
    out = [(n, text[n].rstrip(".")) for n in S.NAMES if n in have and n not in INTERNAL and n != "lie"]
    out += [(n, "a pose drawn on request: " + n.replace("_", " ")) for n in sorted(have) if n not in text and n not in INTERNAL]
    if all(k in have for k in WALK_KEYS):
        out.insert(0, (WALK, "walks in from the left to the chair (ONLY as the first beat)"))
    return out


def emotion_list() -> list:
    return list(figure_v3.ORDER)


def example(poses: list, name: str, second: str | None = None) -> dict:
    names = [p[0] for p in poses]
    pick = lambda i: names[i % len(names)]
    ex = {"schema": SCHEMA, "title": "Why we hit snooze", "idea": "short idea sentence", "hook": "WHY DO WE ALWAYS HIT SNOOZE?", "set": sets.DEFAULT, "music_mood": "funny",
          "characters": [{"name": name, "new": False}],
          "beats": [{"character": name, "pose": pick(0), "emotion": "calm", "facing": "right", "text": "SIX THIRTY. ALARM.", "emphasis": "ALARM", "intent": "bargaining with the alarm",
                     "eyes": "camera", "sfx": "alarm", "seconds": 2.5},
                    {"character": name, "pose": pick(1), "emotion": "happy", "look": "camera", "text": "FIVE MORE MINUTES", "emphasis": "MINUTES", "intent": "pleading",
                     "hold": 0.5, "secondary": "sigh", "seconds": 2.5}]}
    if second:
        ex["characters"].append({"name": second, "new": True, "look": "tall, short black hair, round glasses"})
        ex["beats"].append({"character": second, "pose": "a plain-words action, for example: pours a coffee", "emotion": "unsure", "text": "", "intent": "asking",
                            "eyes": "other", "seconds": 2.0})
    return ex


def acting_rules() -> str:
    """The ACTING block of the ChatGPT prompt: the optional per-beat fields of the acting layer (acting.py), the SFX library and the timing rules."""
    sfx = "\n".join(f"  - {k}: {v}" for k, v in acting.SFX.items())
    return f"""
ACTING (all of these are optional; use them, they make the video feel alive):
- "hook" (top level): 3 to 8 words in a title bubble at the top for the first 2 seconds: a question or a bold claim that makes people stay.
- "emphasis": ONE word of the beat's "text", the point of the beat. It is drawn in an accent colour, and the other characters react right after it appears.
- "intent": 2 to 5 words, what the character wants or feels in the beat (for example "complaining", "pleading", "lying", "surprised", "asking", "panicking"). The OTHER
  characters then react silently (wince, raised eyebrows, head tilt, glance away, phone shake): do not write their reactions yourself.
- "hold": 0.3 to 0.8 seconds the final pose stays perfectly still at the end of the beat so the beat lands (never more than 40 % of the beat).
- "eyes": where the character looks: {", ".join(acting.EYES_NAMES)} ("other" = at the other character).
- "secondary": one small BODY action late in the beat: {", ".join(acting.SECONDARY)}. Every beat should move the body (a different pose, or a secondary); if you leave it out
  and the pose does not change, the studio adds one that fits the emotion.
- "sfx": a sound effect for the beat, at most 3 in the whole video, chosen from:
{sfx}
- TIMING: "seconds" is at least the caption's words divided by 3, plus 0.2; the first beat at least 1.5 seconds; the last beat (the punchline) 2 to 3.5 seconds.
- With two or three characters, each one reacts on screen by itself while another acts; give each a reason to be there.
"""


def build_prompt(idea: str, characters, poses=None, intro: str | None = None) -> str:
    """`characters`: [(name, poses)] of the characters with an APPROVED pose sheet (a plain name + poses still works for one character)."""
    if isinstance(characters, str):
        characters = [(characters, poses)]
    names = [n for n, _ in characters]
    union = {}
    for _, ps in characters:
        for n, d in pose_list(ps):
            union.setdefault(n, d)
    ex = json.dumps(example(list(union.items()), names[0], "Bo" if len(names) < 3 else None), indent=1)
    sl = "\n".join(f"  - {i}: {sets.get(i)['label']} ({', '.join(sets.get(i)['tags'].split()[:6])}...)" for i in sets.ids())
    per = "\n".join(f"  - {n} can do: {', '.join(x for x, _ in pose_list(ps))}" for n, ps in characters) if len(characters) > 1 or True else ""
    who = ", ".join(names)
    return f"""You write a short animated explainer video (a YouTube Short / TikTok / Reel, 9:16, about 15 seconds) acted by 1 to 3 stick-figure characters.
SILENT: no voiceover, no dialogue, no speech, no voices; the acting, the sound effects and the short on-screen captions tell the story. Do not write dialogue fields.

CHARACTERS WE ALREADY HAVE (ready to use, with their approved pose sheets): {who}.
You may add up to {3 - min(len(names), 3) if len(names) < 3 else 0} new character(s) (3 characters at most in all): list each new one in "characters" with "new": true and ONE line for its look
(for example "tall, short black hair, round glasses"). We draw them before the video is made.

{intro or "IDEA: " + idea}

Answer with ONE JSON object only (no text before or after), exactly in this shape (schema "{SCHEMA}"):

{ex}

RULES
- "character" in each beat is one of the characters above or a new one you listed. One character acts per beat; the others stand by.
- "pose": PREFER one of these, spelled exactly (what each character can do is listed per character):
{chr(10).join(f'  - {n}: {d}' for n, d in union.items())}
{per}
  If the story needs another action, write it in plain words in "pose" (for example "pours a coffee"): the renderer uses the closest listed pose for free,
  or offers to draw a new pose for about $0.04.
- "emotion" must be ONE of: {', '.join(emotion_list())}.
- "facing" ("left" or "right") and "look" ("camera" or one of front, 3q_left, 3q_right, side_left, side_right) are optional; leave them out and the
  kit decides (a walker faces where he goes, someone at the desk faces the desk, the last beat looks at the camera). Use "look": "camera" for a reaction or the punchline.
- "text" is the on-screen caption of the beat (at most 8 words, or an empty string). It appears in chunks of 2 to 4 words, about 3 words a second. "seconds" is 1.5 to 4 per
  beat; 5 to 8 beats; about 15 seconds in all.
- "set" is ONE of these ids, or a short description of the place (the kit picks the nearest set):
{sl}
- Sitting poses happen at the set's seats (a set has a limited number of chairs; the kit only stands a character up when no free seat is left).
{acting_rules()}- CURRENT LIMITS (they may be lifted later, not permanent rules): a "walk" is only supported as the very first beat; one set per video.
"""


def fix_prompt(original: str, issues: list, poses) -> str:
    pl = pose_list(poses)
    lines = "\n".join(f"- {i}" for i in issues)
    return f"""Your JSON used things the renderer does not have:
{lines}

Allowed poses: {', '.join(n for n, _ in pl)}.
Allowed emotions: {', '.join(emotion_list())}.
Allowed sets: {', '.join(sets.ids())} (or a short description of the place).

Return the SAME story as ONE corrected JSON object only (schema "{SCHEMA}"), changing only what is needed.

YOUR JSON:
{original}
"""


def change_prompt(original: str, change: str, poses) -> str:
    """The prompt for the owner's 'what to change' note after a preview: the current story and the change, in the same format and vocabulary."""
    pl = pose_list(poses)
    return f"""Here is the story I made a video from. Change it like this: {change.strip()}

Allowed poses: {', '.join(n for n, _ in pl)}.
Allowed emotions: {', '.join(emotion_list())}.
Allowed sets: {', '.join(sets.ids())} (or a short description of the place).

Return the SAME story as ONE JSON object only (schema "{SCHEMA}"), changing only what the change needs. Keep the other beats exactly as they are.

CURRENT STORY:
{original}
"""


def extract_json(text: str):
    """The JSON object in ChatGPT's answer (it may be wrapped in a code fence or have a sentence around it)."""
    if isinstance(text, dict):
        return text
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S)
    try:
        return json.loads(t)
    except Exception:
        a, b = t.find("{"), t.rfind("}")
        if a >= 0 and b > a:
            return json.loads(t[a:b + 1])
        raise ValueError("no JSON object found in the answer")


def _key(w) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(w or "").lower()).strip("_")


def nearest(word, allowed, aliases=None):
    """(match, how) for a name the writer used: exact, an alias (the engine's action words), or the closest allowed name; (None, '') when nothing is close."""
    k = _key(word)
    if k in allowed:
        return k, "exact"
    if aliases and k in aliases and aliases[k] in allowed:
        return aliases[k], "alias"
    pool = list(allowed) + list(aliases or {})
    m = difflib.get_close_matches(k, pool, n=1, cutoff=0.55)
    # 'typing' -> 'type' and 'waving' -> 'wave' (the same stem), but 'moonwalk' is NOT 'walk' (only the ending matches)
    m = [x for x in m if difflib.SequenceMatcher(None, k, x).ratio() >= 0.72 or k[:3] == x[:3]]
    if m:
        hit = m[0]
        hit = aliases[hit] if aliases and hit in aliases and hit not in allowed else hit
        return (hit, "close") if hit in allowed else (None, "")
    return None, ""


def build_concept_prompt(concept: str, characters, poses=None) -> str:
    """For a rough story the owner already wrote (prose): the SAME schema and rules as build_prompt, with the concept embedded verbatim and an
    instruction to convert it without changing the idea."""
    base = build_prompt("(see the concept below)", characters, poses)
    head, rules = base.split("IDEA: (see the concept below)", 1)
    return (head + "CONCEPT (written by the creator; keep its idea, its order of events and its jokes exactly: you only CONVERT it into the schema below, "
            "choosing poses, emotions, captions and timing for it; do not add, remove or rewrite what happens):\n<<<\n" + concept.strip() + "\n>>>\n" + rules)


def ideas_prompt(pose_names: list, n: int = 10) -> str:
    """Ask ChatGPT for ideas that fit the format and the vocabulary the kit can draw (from the registries)."""
    pl = ", ".join(pose_names)
    return f"""Give me {n} ideas for short animated explainer videos (YouTube Shorts / TikTok / Reels, 9:16, 15 to 45 seconds each).

FORMAT: a relatable "why do we always..." or "X vs Y" explainer acted by 1 to 3 stick-figure characters, no voiceover, short on-screen captions. Each idea
must be something the animation can SHOW with these poses: {pl}; and these emotions: {', '.join(emotion_list())}; in one of these places: {', '.join(sets.ids())}
(or a similar everyday place: a room, a desk, a kitchen).

For each idea give: a title, ONE sentence that says the whole story, the setting, the emotion arc (for example calm -> frustrated -> proud), and the
punchline in the last beat. Make them relatable and funny, not generic. Number them 1 to {n}.
"""


def closest(word, allowed) -> str:
    """The best free substitute for a plain-words action no pose matches: the most similar name, else the plain standing pose."""
    k = _key(word)
    m = difflib.get_close_matches(k, list(allowed), n=1, cutoff=0.0)
    for tok in k.split("_"):                                                  # a word of the action may match a pose ('pours coffee' ~ 'carry'? no: only exact tokens)
        if tok in allowed:
            return tok
    return m[0] if m and difflib.SequenceMatcher(None, k, m[0]).ratio() > 0.35 else ("stand" if "stand" in allowed else list(allowed)[0])
