"""Quality checks on a transcript and its cues. The report says what is wrong and where; it changes nothing."""
from __future__ import annotations

import math

from . import cues as cue_rules

LOW_CONFIDENCE = 0.5
SHORT_WORD, LONG_WORD = 0.04, 2.5       # seconds: a word outside these is usually a timing mistake
LONG_GAP = 3.0                           # seconds without a word in the middle of speech
EDGE = 0.25                              # how far past the clip a word may reach before it is out of range


def _item(code: str, message: str, at: float | None = None, words: list[str] | None = None) -> dict:
    return {"code": code, "message": message, "at": None if at is None else round(at, 2), "words": words or []}


def check(words: list[dict], unaligned: list[dict], cues: list[dict], window: tuple[float, float],
          chosen: dict | None = None) -> dict:
    """{status: passed|needs_review|failed, counts, errors, warnings, review_words}. `failed` means it cannot be approved
    as it is; `needs_review` means it can, once the owner has looked at what is listed."""
    s = cue_rules.settings(chosen)
    errors, warnings, review = [], [], []
    start, end = window
    if not words and not unaligned:
        errors.append(_item("no_transcript", "No speech was found in this part of the video. Add the words by hand, or turn "
                            "subtitles off for this clip."))
    for u in unaligned:
        errors.append(_item("unaligned_text", "This text was heard but its words could not be placed in time, so it cannot be "
                            "shown yet. Re-time it by hand, or remove it.", u["start"]))
    ordered = sorted(words, key=lambda w: (w["start"], w["end"]))
    for w in ordered:
        if not str(w["text"]).strip():
            errors.append(_item("empty_word", "A word has no text.", w["start"], [w["id"]]))
        if not (math.isfinite(w["start"]) and math.isfinite(w["end"])) or w["end"] <= w["start"]:
            errors.append(_item("bad_time", f"\"{w['text']}\" ends before it starts.", w["start"], [w["id"]]))
            continue
        if w["start"] < start - EDGE or w["end"] > end + EDGE:
            errors.append(_item("out_of_range", f"\"{w['text']}\" is outside the clip.", w["start"], [w["id"]]))
        if w["end"] - w["start"] < SHORT_WORD:
            warnings.append(_item("short_word", f"\"{w['text']}\" lasts only {1000 * (w['end'] - w['start']):.0f} ms.", w["start"], [w["id"]]))
            review.append(w["id"])
        elif w["end"] - w["start"] > LONG_WORD:
            warnings.append(_item("long_word", f"\"{w['text']}\" lasts {w['end'] - w['start']:.1f} s: its timing may be wrong.", w["start"], [w["id"]]))
            review.append(w["id"])
        conf = w.get("confidence")
        if conf is not None and conf < LOW_CONFIDENCE and not w.get("edited"):
            warnings.append(_item("low_confidence", f"\"{w['text']}\" was heard with low confidence ({conf:.2f}).", w["start"], [w["id"]]))
            review.append(w["id"])
    for a, b in zip(ordered, ordered[1:]):
        if b["start"] < a["end"] - 0.02:
            errors.append(_item("overlap", f"\"{a['text']}\" and \"{b['text']}\" overlap in time.", b["start"], [a["id"], b["id"]]))
        elif b["start"] - a["end"] > LONG_GAP:
            warnings.append(_item("long_gap", f"{b['start'] - a['end']:.1f} s with no words: was something missed?", a["end"]))
    run = 1
    for a, b in zip(ordered, ordered[1:]):
        run = run + 1 if a["text"].lower().strip(".,!?") == b["text"].lower().strip(".,!?") else 1
        if run == 3:
            warnings.append(_item("repeated_word", f"\"{b['text']}\" is repeated three times: check it was said.", b["start"], [b["id"]]))
    by_id = {w["id"]: w for w in words}
    for i, c in enumerate(cues):
        if not c["unaligned"] and (not c["words"] or not c["text"].strip()):
            errors.append(_item("empty_cue", "A subtitle has no words.", c["start"]))
            continue
        if c["start"] < start - EDGE or c["end"] > end + EDGE:
            errors.append(_item("cue_out_of_range", "A subtitle is outside the clip.", c["start"]))
        if i + 1 < len(cues) and c["end"] > cues[i + 1]["start"] + 1e-6:
            errors.append(_item("cue_overlap", "Two subtitles are on screen at once.", cues[i + 1]["start"]))
        if i and c["text"] == cues[i - 1]["text"] and not c["unaligned"]:
            warnings.append(_item("duplicate_cue", "The same subtitle appears twice in a row.", c["start"]))
        if len(c["words"]) > s["max_words"] + 1 or len(c["text"]) > s["max_chars"] + 8:
            warnings.append(_item("long_cue_text", "A subtitle has more text than reads well on a phone.", c["start"]))
        if c["end"] - c["start"] > s["max_seconds"] + 0.5:
            warnings.append(_item("long_cue", f"A subtitle stays for {c['end'] - c['start']:.1f} s.", c["start"]))
        if not c["unaligned"] and any(x not in by_id for x in c["words"]):
            errors.append(_item("missing_word", "A subtitle refers to a word that was removed.", c["start"]))
    # the subtitle that follows a long silence appears late: say so when the first word is far from the clip's start
    status = "failed" if any(e["code"] != "unaligned_text" for e in errors) else "needs_review" if errors or warnings else "passed"
    return {"status": status, "counts": {"words": len(words), "cues": len(cues), "unaligned": len(unaligned),
                                         "seconds": round(end - start, 2), "words_to_review": len(set(review))},
            "errors": errors, "warnings": warnings, "review_words": sorted(set(review))}
