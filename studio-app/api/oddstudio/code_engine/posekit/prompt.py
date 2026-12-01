"""The ChatGPT prompt of the pose-sheet renderer and the paste-back check (slice 3). ONE copy and ONE paste for the owner: the prompt is built from
the registries (the character's APPROVED pose list, the face's emotion list, the kit's set library), so a new pose, emotion or set appears in it
without a code change; the answer is checked against the same lists, close misses are mapped to the nearest real name with a plain note,
and anything else comes with a ready-made "fix this" prompt."""
from __future__ import annotations

import difflib
import json
import re

from .. import figure_v3
from . import sets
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
    if all(k in have for k in WALK_KEYS):
        out.insert(0, (WALK, "walks in from the left to the chair (ONLY as the first beat)"))
    return out


def emotion_list() -> list:
    return list(figure_v3.ORDER)


def example(poses: list, name: str) -> dict:
    names = [p[0] for p in poses]
    pick = lambda i: names[i % len(names)]
    return {"schema": SCHEMA, "title": "Why we hit snooze", "idea": "short idea sentence", "set": sets.DEFAULT, "music_mood": "funny",
            "beats": [{"character": name, "pose": pick(0), "emotion": "calm", "facing": "right", "text": "SHORT CAPTION", "seconds": 2.5},
                      {"character": name, "pose": pick(1), "emotion": "happy", "look": "camera", "text": "", "seconds": 2.5}]}


def build_prompt(idea: str, character: str, poses) -> str:
    pl = pose_list(poses)
    ex = json.dumps(example(pl, character), indent=1)
    sl = "\n".join(f"  - {i}: {sets.get(i)['label']} ({', '.join(sets.get(i)['tags'].split()[:6])}...)" for i in sets.ids())
    return f"""You write a short animated explainer video (a YouTube Short / TikTok / Reel, 9:16, about 15 seconds) acted by ONE stick-figure character
called {character}. No voiceover: the acting and the short on-screen captions tell the story.

IDEA: {idea}

Answer with ONE JSON object only (no text before or after), exactly in this shape (schema "{SCHEMA}"):

{ex}

RULES
- "character" is always "{character}" (one character per video).
- "pose" must be ONE of these, spelled exactly:
{chr(10).join(f'  - {n}: {d}' for n, d in pl)}
- "emotion" must be ONE of: {', '.join(emotion_list())}.
- "facing" ("left" or "right") and "look" ("camera" or one of front, 3q_left, 3q_right, side_left, side_right) are optional; leave them out and the
  kit decides (a walker faces where he goes, someone at the desk faces the desk, the last beat looks at the camera). Use "look": "camera" for a reaction or the punchline.
- "text" is the on-screen caption of the beat (at most 6 words, or an empty string). "seconds" is 1.5 to 4 per beat; 5 to 8 beats; about 15 seconds in all.
- "set" is ONE of these ids, or a short description of the place (the kit picks the nearest set):
{sl}
- Sitting poses (sit, type) happen at the desk; a "walk" is only allowed as the very first beat.
- Do not invent poses, emotions or sets: anything not listed is rejected.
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
    m = difflib.get_close_matches(k, pool, n=1, cutoff=0.72)             # 'typing' -> 'type', but 'moonwalk' is NOT 'walk'
    if m:
        hit = m[0]
        hit = aliases[hit] if aliases and hit in aliases and hit not in allowed else hit
        return (hit, "close") if hit in allowed else (None, "")
    return None, ""


def build_concept_prompt(concept: str, character: str, poses) -> str:
    """For a rough story the owner already wrote (prose): the SAME schema and rules as build_prompt, with the concept embedded verbatim and an
    instruction to convert it without changing the idea."""
    base = build_prompt("(see the concept below)", character, poses)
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
