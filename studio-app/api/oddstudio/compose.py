"""A story's timeline turned into what the video engine draws. The render job and the connector's previews both use this,
so a preview shows the text exactly where the finished video will have it."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from . import captions, clips, formats, options, reframe, render
from .models import Asset, Project


def settings(db: Session, p: Project, data: dict) -> dict:
    """The video's editing settings, with what the timeline itself says taking precedence."""
    edit = {**options.get(db, "edit"), **(p.edit or {})}
    brand = options.get(db, "brand")
    out = {**edit, "intro_text": edit.get("intro_text", brand["intro_text"]),
           "outro_text": edit.get("outro_text", brand["outro_text"]),
           "captions": edit["captions"] if data.get("captions") is None else data["captions"],
           "show_credits": brand["show_credits"]}
    out.update({k: data[k] for k in ("caption_words", "intro_text", "outro_text") if k in data})
    return out


def geometry(p: Project, edit: dict) -> tuple[tuple[int, int], tuple[int, int], int]:
    """The picture, the screen its text is laid out on, and the black band above a square picture (0 when none)."""
    picture = formats.ASPECTS[p.aspect]
    if edit.get("framed") and p.aspect == "1:1":      # a square clip is shown on a reel-sized black screen
        page = formats.ASPECTS["9:16"]
        return picture, page, (page[1] - picture[1]) // 2
    return picture, picture, 0


def owner_lines(c: dict, heard: list[dict]) -> list[dict]:
    """The owner's subtitle lines that fall inside a clip, timed from its start."""
    out, length = [], c["out"] - c["in"]
    for line in c["subs"]:
        start, end = max(line["start"] - c["in"], 0.0), min(line["end"] - c["in"], length)
        # a line with times of its own (an approved transcript) is used as it is; only older lines are re-timed from the words
        words = clips.between(line["words"] if line.get("words") else captions.edited_words(line, heard), c["in"], c["out"])
        if words and end - start >= 0.05:
            out.append({"start": round(start, 3), "end": round(end, 3), "words": words, "style": line.get("style")})
    return out


def scene(c: dict, asset: Asset, source: Path, heard: list[dict] | None) -> render.Scene:
    """One clip of the timeline. `heard` is the file's transcript, needed only for a clip that plays its own sound."""
    said = heard if c.get("sound") else None
    mine = owner_lines(c, said or []) if c.get("sound") and c.get("subs") is not None else None
    start = c.get("text_start")
    end = c.get("text_end")
    return render.Scene(
        source=source, start=c["in"], end=c["out"], has_audio=asset.has_audio,
        words=clips.between(said, c["in"], c["out"]) if said and mine is None else None, lines=mine,
        track=[[max(at - c["in"], 0), f] for at, f in c["track"]] if c.get("track") else None,
        reframe=reframe.segments(c["reframe"], c["in"], c["out"]) if reframe.status(c) in ("proposed", "approved") else None,
        focus=c.get("focus", 0.5), transition=c.get("transition", "cut"), fit=c.get("fit"), text=c.get("text", ""),
        text_from=0.0 if start is None else max(start - c["in"], 0.0), text_to=None if end is None else max(end - c["in"], 0.0),
        text_style=c.get("text_style"), sound=c.get("sound", False))


def credit(records: dict, show: bool) -> str:
    names = ", ".join(dict.fromkeys(r.creator for r in records.values() if r.attribution and r.creator))
    return f"Credit: {names}"[:90] if names and show else ""
