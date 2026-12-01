"""A new character from ONE line of look (what ChatGPT wrote for a character it added): the words it uses are matched to the character spec's
fields (hair type and colour, headgear, glasses, body); what could not be matched is returned as a plain note, so nothing is guessed silently."""
from __future__ import annotations

import re

HAIR = {"bun": "bun", "messy": "messy", "curly": "curly", "long": "long", "short": "short", "neat": "neat", "bald": "none"}
HEADGEAR = {"cap": "cap", "beanie": "beanie", "hat": "hard_hat", "helmet": "hard_hat"}
COLOURS = {"black": "#2E2A29", "brown": "#A0522D", "blonde": "#D8B25A", "red": "#B5442B", "ginger": "#C8641E", "grey": "#8A8A8A", "gray": "#8A8A8A",
           "white": "#E9E9E9", "blue": "#3D6FA8", "green": "#3F8F5A", "yellow": "#D6A534", "orange": "#D9783A", "purple": "#7A4FA3", "pink": "#D97AA5"}
WIDTH = {"slim": "slim", "thin": "slim", "broad": "broad", "wide": "broad", "stocky": "stocky"}
HEIGHT = {"tall": "tall", "short_person": "short"}


def spec_from_look(name: str, look: str) -> dict:
    words = re.findall(r"[a-z]+", (look or "").lower())
    used, notes = set(), []
    spec = {"spec_version": 1, "name": name, "body": {"width": "average", "height": "average"}, "hair": {"type": "none"},
            "headgear": {"type": "none"}, "accessories": [], "description": (look or "").strip()[:200]}
    colour = None
    for i, w in enumerate(words):
        if w in COLOURS and colour is None:
            colour, _ = COLOURS[w], used.add(i)
    for i, w in enumerate(words):
        if w in HEADGEAR:
            spec["headgear"] = {"type": HEADGEAR[w], "colour": colour or "#D6A534"}
            used.add(i)
            colour = None if spec["headgear"]["colour"] == colour else colour
        elif w in HAIR and "hair" in " ".join(words) + " hair" and spec["hair"]["type"] == "none":
            spec["hair"] = {"type": HAIR[w], "colour": colour or "#3A2A20"}
            used.add(i)
        elif w in ("glasses", "spectacles"):
            spec["accessories"].append("glasses")
            used.add(i)
        elif w in WIDTH:
            spec["body"]["width"] = WIDTH[w]
            used.add(i)
        elif w == "tall":
            spec["body"]["height"] = "tall"
            used.add(i)
    if spec["headgear"]["type"] != "none":
        spec["hair"] = {"type": "none"}                                    # the style lock: one identity detail (headgear) shows
    left = [w for i, w in enumerate(words) if i not in used and w not in COLOURS and len(w) > 3 and w not in ("with", "and", "short", "round", "person", "a", "the")]
    if left:
        notes.append(f"these words in the look were not used (the style has one or two simple identity details): {', '.join(left[:6])}")
    if spec["hair"]["type"] == "none" and spec["headgear"]["type"] == "none" and not spec["accessories"]:
        notes.append("no hair, headgear or glasses were found, so this character is a plain round head")
    return {"spec": spec, "notes": notes}
