"""Content formats: what kind of video a project is, and how its script is planned.

"real" formats are built from researched footage of real events. "original" formats are planned as a storyboard and
illustrated with pictures and clips the owner makes (or has the rights to). Channels are destinations, not formats.
"""
from __future__ import annotations

from .errors import StudioError

FORMATS = {
    "comedy": {"name": "Comedy", "kind": "original", "factual": False,
               "about": "Skits, relatable situations, parody and unexpected endings.",
               "guidance": "One clear situation, escalate it, land one surprising ending. Dialogue over narration where it helps."},
    "storytelling": {"name": "Storytelling", "kind": "original", "factual": False,
                     "about": "Original fiction: mysteries, adventures and plot twists.",
                     "guidance": "A character who wants something, an obstacle, a turn that was set up earlier."},
    "action": {"name": "Action", "kind": "original", "factual": False,
               "about": "Fights, superheroes and cinematic sequences.",
               "guidance": "Readable stakes in the first shot, short scenes, one physical beat per scene. Little narration."},
    "education": {"name": "Educational entertainment", "kind": "original", "factual": True,
                  "about": "Explainers and learning through humour.",
                  "guidance": "One idea only. Open with the question, show it, pay it off with something memorable."},
    "facts": {"name": "Facts and curiosities", "kind": "original", "factual": True,
              "about": "Bizarre facts, strange events and discoveries.",
              "guidance": "Lead with the strangest true part, then explain it. No exaggeration."},
    "documentary": {"name": "Documentary", "kind": "real", "factual": True,
                    "about": "Real stories from verified sources and real footage.",
                    "guidance": "Show what happened and say plainly what is not known."},
}
DEFAULT = "documentary"
ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}


def get(key: str) -> dict:
    if key not in FORMATS:
        raise StudioError("content format must be one of: " + ", ".join(FORMATS))
    return FORMATS[key]


def is_original(key: str) -> bool:
    return get(key)["kind"] == "original"
