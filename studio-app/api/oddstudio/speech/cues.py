"""Subtitle cues cut from timed words. The words' own times are never changed: only where one cue ends and the next
begins is decided here, so this can run again after an edit without hearing the sound again."""
from __future__ import annotations

import re

DEFAULTS = {"max_words": 4, "max_chars": 28, "min_seconds": 0.9, "max_seconds": 4.0, "gap": 0.04, "pause": 0.6}
LIMITS = {"max_words": (1, 8), "max_chars": (8, 60), "min_seconds": (0.1, 3.0), "max_seconds": (1.0, 8.0),
          "gap": (0.0, 0.5), "pause": (0.1, 3.0)}
SENTENCE = re.compile(r"[.?!…]['\")\]]*$")
CLAUSE = re.compile(r"[,;:–—]['\")\]]*$")


def settings(chosen: dict | None) -> dict:
    out = dict(DEFAULTS)
    for k, (low, high) in LIMITS.items():
        try:
            v = float((chosen or {})[k])
        except (KeyError, TypeError, ValueError):
            continue
        if low <= v <= high:
            out[k] = int(v) if isinstance(DEFAULTS[k], int) else v
    return out


def _text(words: list[dict]) -> str:
    return " ".join(w["text"] for w in words)


def make(words: list[dict], unaligned: list[dict], chosen: dict | None = None) -> list[dict]:
    """Cues for the words, in time order. Text that could not be timed gets a cue of its own, marked `unaligned`."""
    s = settings(chosen)
    ordered = sorted(words, key=lambda w: (w["start"], w["end"]))
    groups: list[list[dict]] = []
    cur: list[dict] = []
    for w in ordered:
        if cur:
            last = cur[-1]
            full = (len(cur) >= s["max_words"] or len(_text(cur + [w])) > s["max_chars"]
                    or w["end"] - cur[0]["start"] > s["max_seconds"])
            if (full or w["start"] - last["end"] >= s["pause"] or SENTENCE.search(last["text"])
                    or (CLAUSE.search(last["text"]) and len(cur) >= max(2, s["max_words"] // 2))):
                groups.append(cur)
                cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    merged: list[list[dict]] = []      # a stray word or a flash of text reads badly: join it to a neighbour when it fits
    for g in groups:
        if merged:
            prev = merged[-1]
            joined = prev + g
            brief = g[-1]["end"] - g[0]["start"] < s["min_seconds"] or prev[-1]["end"] - prev[0]["start"] < s["min_seconds"]
            if (brief and not SENTENCE.search(prev[-1]["text"]) and g[0]["start"] - prev[-1]["end"] < s["pause"]
                    and len(joined) <= s["max_words"] + (1 if s["max_words"] >= 3 else 0) and len(_text(joined)) <= s["max_chars"]
                    and joined[-1]["end"] - joined[0]["start"] <= s["max_seconds"]):
                merged[-1] = joined
                continue
        merged.append(g)
    cues = [{"start": g[0]["start"], "end": g[-1]["end"], "words": [w["id"] for w in g], "text": _text(g), "unaligned": False}
            for g in merged]
    cues += [{"start": u["start"], "end": u["end"], "words": [], "text": u["text"], "unaligned": True} for u in unaligned]
    cues.sort(key=lambda c: (c["start"], c["end"]))
    return finish(cues, s)


def finish(cues: list[dict], chosen: dict | None = None) -> list[dict]:
    """Give each cue time to be read (up to the next one's start) and number them. Never overlaps the next cue."""
    s = settings(chosen)
    for i, c in enumerate(cues):
        limit = cues[i + 1]["start"] - s["gap"] if i + 1 < len(cues) else float("inf")
        c["end"] = round(max(c["end"], min(c["start"] + s["min_seconds"], limit)), 3) if limit > c["end"] else c["end"]
        c["start"], c["id"] = round(c["start"], 3), f"c{i + 1}"
    return cues


def merge(cues: list[dict], cue_id: str, words: dict[str, dict], chosen: dict | None = None) -> list[dict]:
    """Join a cue to the one after it."""
    i = next((n for n, c in enumerate(cues) if c["id"] == cue_id), None)
    if i is None or i + 1 >= len(cues):
        raise ValueError("there is no cue after that one to join")
    a, b = cues[i], cues[i + 1]
    if a["unaligned"] or b["unaligned"]:
        raise ValueError("text that was not timed cannot be joined to another cue: fix its timing first")
    ids = a["words"] + b["words"]
    joined = {"start": words[ids[0]]["start"], "end": words[ids[-1]]["end"], "words": ids,
              "text": _text([words[x] for x in ids]), "unaligned": False}
    return finish([*cues[:i], joined, *cues[i + 2:]], chosen)


def split(cues: list[dict], cue_id: str, before_word: str, words: dict[str, dict], chosen: dict | None = None) -> list[dict]:
    """Cut a cue in two, the second beginning at `before_word`."""
    i = next((n for n, c in enumerate(cues) if c["id"] == cue_id), None)
    if i is None or cues[i]["unaligned"] or before_word not in cues[i]["words"] or cues[i]["words"][0] == before_word:
        raise ValueError("choose a word inside the cue, other than its first, to start the second half")
    ids = cues[i]["words"]
    k = ids.index(before_word)
    parts = [{"start": words[x[0]]["start"], "end": words[x[-1]]["end"], "words": x,
              "text": _text([words[y] for y in x]), "unaligned": False} for x in (ids[:k], ids[k:])]
    return finish([*cues[:i], *parts, *cues[i + 1:]], chosen)
