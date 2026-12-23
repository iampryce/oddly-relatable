"""Every piece of text on a video, read and changed one element at a time. It all lives in the same timeline the
dashboard edits (timeline.py); layout and previews use the renderer's own code (render.py, compose.py), so what is
shown here is what will be rendered. Nothing here renders a video, approves or publishes.

Times given and returned are seconds of the finished video. Clip-bound text (overlays and subtitles) is stored in seconds
of the source file, so it stays with its footage when the timeline is trimmed or reordered."""
from __future__ import annotations

import copy
import math
import re
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from . import captions, clips, compose, emoji, media, reframe, render, timeline, workflow
from .agents import writer
from .errors import StudioError
from .models import Project
from .storage import storage

FRAME = 1 / render.FPS
PREVIEW_WIDTH = 540
STYLE_KEYS = {"font": "font", "size": "size", "color": "color", "highlight_color": "highlight", "outline_color": "outline_color",
              "outline_width": "outline", "background_color": "background", "background_opacity": "background_opacity",
              "align": "align", "position": "position", "band_gap": "band_gap"}
OUTWARD = {v: k for k, v in STYLE_KEYS.items()}
TARGETS = {"headline": "headline", "overlays": "top", "subtitles": "subtitles"}


class Story:
    """One story's timeline, or a proposed version of it, with what is needed to draw it."""

    def __init__(self, db: Session, p: Project, data: dict):
        self.db, self.p, self.data = db, p, data
        self.plan = timeline.layout(p, data)
        self.edit = compose.settings(db, p, data)
        self.picture, self.page, self.band = compose.geometry(p, self.edit)
        self.assets = {a.id: a for a in writer.footage(db, p)}
        self.footage_seconds = self.plan["total"]
        self.total = round(self.footage_seconds + (render.OUTRO if self.edit["outro_text"] else 0), 3)
        self._words: dict[int, list | None] = {}

    def heard(self, asset_id: int) -> list | None:
        if asset_id not in self._words:
            asset = self.assets.get(asset_id)
            self._words[asset_id] = clips.read(asset) if asset else None
        return self._words[asset_id]

    def clip(self, clip_id: str) -> dict:
        for c in self.plan["clips"]:
            if c["id"] == clip_id:
                return c
        raise StudioError(f"there is no clip {str(clip_id)[:40]!r}; the clips are: "
                          f"{', '.join(c['id'] for c in self.plan['clips']) or 'none'}")

    def raw(self, clip_id: str) -> dict:
        self.clip(clip_id)
        return next(c for c in self.data["clips"] if c["id"] == clip_id)

    def lines(self, c: dict) -> list[dict]:
        """A clip's subtitle lines in file seconds, each with an id: the owner's own, or as heard."""
        if c.get("subs") is not None:
            found = [dict(x) for x in c["subs"]]
        else:
            inside = [w for w in self.heard(c["asset_id"]) or [] if c["in"] <= (w["start"] + w["end"]) / 2 < c["out"]]
            found = [{"start": round(g[0]["start"], 3), "end": round(max(g[-1]["end"], g[0]["start"] + 0.1), 3),
                      "text": " ".join(w["word"] for w in g)} for g in captions.lines_of(inside, self.edit["caption_words"])]
        seen = set()
        for x in found:
            name = x.get("id") or f"s{round(x['start'] * 1000)}"
            while name in seen:
                name += "x"
            x["id"] = name
            seen.add(name)
        return found

    def look(self, kind: str, own: dict | None = None) -> dict:
        return captions.resolve(kind, self.data.get("look"), self.page[1], self.band, own)


def shown_style(kind: str, chosen: dict, page_height: int) -> dict:
    keys = ["font", "size", "color", "outline_color", "outline", "background", "align"]
    out = {OUTWARD[k]: chosen[k] for k in keys}
    if chosen["background"] != "none":
        out["background_opacity"] = chosen["background_opacity"]
    if kind == "subtitles":
        out["highlight_color"] = chosen["highlight"]
    if chosen["from"] == "top":
        out["position"] = round(chosen["mv"] / page_height, 3)
    else:
        out["pixels_above_bottom"] = chosen["mv"]
    return out


def outward(own: dict | None) -> dict:
    return {OUTWARD[k]: v for k, v in (own or {}).items()}


def element(story: Story, eid: str, type_: str, text: str, start: float, end: float, *, kind: str = "", own=None,
            clip_id: str | None = None, visible: bool = True, editable: bool = True, note: str = "") -> dict:
    out = {"id": eid, "type": type_, "text": text, "start_seconds": round(start, 3), "end_seconds": round(end, 3),
           "duration_seconds": round(max(end - start, 0), 3), "clip_id": clip_id, "visible": visible and end - start >= 0.01,
           "editable": editable}
    if kind:
        out["style"] = shown_style(kind, story.look(kind, own), story.page[1])
        out["own_style"] = outward(own)
    if note:
        out["note"] = note
    return out


def elements(story: Story) -> list[dict]:
    data, out = story.data, []
    if hook := data.get("hook"):
        head = data.get("headline", {})
        start = min(head.get("start", 0.0), story.total)
        end = story.total if head.get("end") is None else min(head["end"], story.total)
        e = element(story, "headline", "headline", hook, start, end, kind="headline", own=head.get("style"))
        e["until_end_of_video"] = head.get("end") is None
        out.append(e)
    if story.edit["intro_text"]:
        out.append(element(story, "intro", "intro", story.edit["intro_text"], 0, min(2.5, story.footage_seconds),
                           note="Fixed style and timing: the first 2.5 s."))
    for c in story.plan["clips"]:
        at, length = c["start"], c["length"]

        def video(t: float, c=c, at=at, length=length) -> float:
            return at + min(max(t - c["in"], 0.0), length)
        if c.get("text"):
            a = video(c["text_start"]) if c.get("text_start") is not None else at
            b = video(c["text_end"]) if c.get("text_end") is not None else at + length
            e = element(story, f"overlay:{c['id']}", "overlay", c["text"], a, b, kind="overlay", own=c.get("text_style"),
                        clip_id=c["id"])
            e["whole_clip"] = c.get("text_start") is None and c.get("text_end") is None
            out.append(e)
        if c.get("sound") or c.get("subs") is not None:
            shown = bool(c.get("sound")) and story.edit["captions"]
            why = "" if shown else ("Subtitles are switched off." if c.get("sound") else "This clip does not play its own sound.")
            for line in story.lines(c):
                e = element(story, f"subtitle:{c['id']}:{line['id']}", "subtitle", line["text"], video(line["start"]),
                            video(line["end"]), kind="subtitles", own=line.get("style"), clip_id=c["id"], visible=shown, note=why)
                e["source"] = "edited" if c.get("subs") is not None else "as heard"
                out.append(e)
    for x in story.plan["lines"]:
        if not x["muted"] and x["start"] is not None:
            out.append(element(story, f"narration:{x['scene']}", "narration_subtitle", x["text"], x["start"],
                               x["start"] + x["seconds"], kind="subtitles", editable=False,
                               visible=story.edit["captions"] and x["voiced"],
                               note="Follows the narration: change the words in the script and voice it again."))
    if story.edit["outro_text"]:
        out.append(element(story, "outro", "outro", story.edit["outro_text"], story.footage_seconds, story.total,
                           note="The end card. Removing it shortens the video."))
    if credit := credit_text(story):
        out.append(element(story, "credit", "credit", credit, 0, story.total, editable=False,
                           note="Attribution required by the footage's licence."))
    return out


def credit_text(story: Story) -> str:
    records = {}
    for c in story.plan["clips"]:
        try:
            records[c["asset_id"]] = workflow.require_usable(story.db, c["asset_id"])[1]
        except StudioError:
            pass
    return compose.credit(records, story.edit["show_credits"])


def view(db: Session, p: Project, data: dict | None = None) -> dict:
    story = Story(db, p, data or timeline.current(db, p))
    unread = sorted({c["asset_id"] for c in story.plan["clips"] if c.get("sound") and story.heard(c["asset_id"]) is None})
    out = {
        "story_id": p.id, "title": p.title, "timeline_version": timeline.version(db, p), "revision": timeline.revision(db, p),
        "aspect": p.aspect, "canvas": {"width": story.page[0], "height": story.page[1]},
        "picture": {"x": 0, "y": (story.page[1] - story.picture[1]) // 2, "width": story.picture[0], "height": story.picture[1]},
        "black_band_above_picture": story.band,
        "safe_area": {"note": "Keep text between these; apps lay buttons and descriptions over the edges.",
                      "left": 70, "right": story.page[0] - 70, "top": 0 if story.band else round(story.page[1] * 0.08),
                      "bottom": round(story.page[1] * 0.8)},
        "video_seconds": story.total, "footage_seconds": story.footage_seconds,
        "clips": [{"clip_id": c["id"], "start_seconds": c["start"], "end_seconds": round(c["start"] + c["length"], 3),
                   "source_start_seconds": c["in"], "source_end_seconds": c["out"], "plays_source_sound": bool(c.get("sound")),
                   "subtitle_lines_are": "edited" if c.get("subs") is not None else "as heard"} for c in story.plan["clips"]],
        "settings": {"subtitles_enabled": story.edit["captions"], "words_per_line": story.edit["caption_words"],
                     "intro_text": story.edit["intro_text"], "outro_text": story.edit["outro_text"],
                     "default_styles": {name: shown_style(kind, story.look(kind), story.page[1])
                                        for name, kind in (("headline", "headline"), ("overlays", "overlay"), ("subtitles", "subtitles"))}},
        "elements": elements(story)}
    if unread:
        out["speech_not_read"] = {"asset_ids": unread, "how": "Call get_transcript for these to have their speech read."}
    return out


def styles(db: Session, p: Project | None = None) -> dict:
    out = {"fonts": captions.FONTS, "colours": "any #RRGGBB", "background_color": "#RRGGBB or \"none\"",
           "align": list(captions.ALIGNS), "size": dict(zip(("min", "max"), captions.SIZES)),
           "position": {**dict(zip(("min", "max"), captions.POSITIONS)), "meaning": "how far down the canvas the text starts"},
           "outline_width": dict(zip(("min", "max"), captions.OUTLINES)),
           "band_gap": {**dict(zip(("min", "max"), captions.BAND_GAPS)),
                        "meaning": "square video only: pixels between the top text and the picture"},
           "background_opacity": {"min": 0, "max": 1}, "words_per_line": {"min": 1, "max": 6},
           "highlight_color": "subtitles only", "standard_styles": captions.LOOKS,
           "style_targets": {"headline": "the headline; anything not set is taken from overlays",
                             "overlays": "the default for every clip's text", "subtitles": "the default for every subtitle line",
                             "<element id>": "one element; it keeps this whatever the defaults become"}}
    if p is not None:
        band = Story(db, p, timeline.current(db, p)).band
        out["this_video"] = {"square_in_reel": bool(band), "note": "Top text sits in the black band: use band_gap and align, "
                             "not position." if band else "Use position and align."}
    return out


# ---- changes -------------------------------------------------------------------------------------------------------

def style_in(chosen: dict, kind: str, band: int) -> tuple[dict, list[str]]:
    """What was asked for, in the stored form, and the keys to clear (given as null). Wrong values are refused."""
    if not isinstance(chosen, dict) or not chosen:
        raise StudioError("give the style as an object with at least one property")
    if unknown := sorted(set(chosen) - set(STYLE_KEYS)):
        raise StudioError(f"unknown style properties: {', '.join(unknown)}. They are: {', '.join(STYLE_KEYS)}")
    given = {STYLE_KEYS[k]: v for k, v in chosen.items() if v is not None}
    if "highlight" in given and kind != "subtitles":
        raise StudioError("highlight_color is for subtitles only")
    if band and kind != "subtitles" and "position" in given:
        raise StudioError("in this square video the top text sits in the black band above the picture: use band_gap "
                          "(pixels above the picture) and align instead of position")
    if "band_gap" in given and (not band or kind == "subtitles"):
        raise StudioError("band_gap is only for the top text of a square video")
    clean = captions.overrides("subtitles" if kind == "subtitles" else "top", given)
    for k, v in given.items():
        wrong = k not in clean or (isinstance(v, (int, float)) and abs(clean[k] - v) > 1e-9)
        if wrong:
            raise StudioError(f"{OUTWARD[k]} = {v!r} is not allowed; see get_caption_styles")
    return clean, [STYLE_KEYS[k] for k, v in chosen.items() if v is None]


def merged(old: dict | None, change: dict, band: int, kind: str, reset: bool = False) -> dict:
    clean, cleared = style_in(change, kind, band)
    out = {} if reset else dict(old or {})
    out.update(clean)
    for k in cleared:
        out.pop(k, None)
    return out


def words_of(text, limit: int = 80) -> str:
    text = " ".join(str(text or "").split())
    if not text:
        raise StudioError("text cannot be empty; to remove an element use delete")
    if len(text) > limit:
        raise StudioError(f"text is at most {limit} characters")
    return text


def span(change: dict, start: float, end: float, low: float, high: float, what: str) -> tuple[float, float]:
    start = start if change.get("start_seconds") is None else float(change["start_seconds"])
    end = end if change.get("end_seconds") is None else float(change["end_seconds"])
    if not (math.isfinite(start) and math.isfinite(end)):
        raise StudioError("times must be numbers of seconds")
    if start < low - 0.001 or end > high + 0.001:
        raise StudioError(f"{what} must be between {low:.3f} and {high:.3f} s of the video")
    if end - start < 0.1 - 1e-6:
        raise StudioError(f"{what} must end at least 0.1 s after it starts")
    return max(start, low), min(end, high)


def apply(story: Story, changes: list[dict]) -> tuple[dict, list[str]]:
    """The timeline as it would be after these changes, in order, and what each one touched. Nothing is saved."""
    db, p = story.db, story.p
    data, touched = copy.deepcopy(story.data), []
    for n, change in enumerate(changes, 1):
        try:
            now = Story(db, p, data)
            now._words = story._words
            touched.append(one(now, data, change))
        except StudioError as e:
            raise StudioError(f"change {n}: {e}. Nothing was saved.")
        except (TypeError, ValueError):
            raise StudioError(f"change {n} has a value of the wrong kind. Nothing was saved.")
    checked = timeline.check(db, p, data)
    return {**checked, "script_version": story.data.get("script_version", p.script_version)}, touched


def one(story: Story, data: dict, change: dict) -> str:
    action = change.get("action")
    given = {k for k, v in change.items() if v is not None} - {"action"}
    if action == "settings":
        allow(given, {"subtitles_enabled", "words_per_line"})
        if change.get("subtitles_enabled") is not None:
            data["captions"] = bool(change["subtitles_enabled"])
        if (words := change.get("words_per_line")) is not None:
            if not 1 <= words <= 6:
                raise StudioError("words_per_line is 1 to 6")
            data["caption_words"] = int(words)
        if not given:
            raise StudioError("say which setting to change")
        return "settings"
    if action == "style":
        return style(story, data, change, given)
    if action == "create":
        return create(story, data, change, given)
    if action not in ("update", "delete"):
        raise StudioError("action is create, update, delete, style or settings")
    eid = str(change.get("id") or "")
    kind, _, rest = eid.partition(":")
    if action == "delete":
        allow(given, {"id"})
        return delete(story, data, eid, kind, rest)
    allow(given, {"id", "text", "start_seconds", "end_seconds", "to_end", "style", "reset_style"})
    if not given - {"id"}:
        raise StudioError("say what to change")
    timed = change.get("start_seconds") is not None or change.get("end_seconds") is not None
    if kind == "headline":
        if not data.get("hook"):
            raise StudioError("there is no headline yet: create it")
        head = dict(data.get("headline", {}))
        if change.get("text") is not None:
            data["hook"] = words_of(change["text"])
        if change.get("to_end"):
            head.pop("end", None)
        if timed:
            end = story.total if head.get("end") is None else min(head["end"], story.total)
            a, b = span(change, head.get("start", 0.0), end, 0.0, story.total, "the headline")
            head["start"] = a
            if change.get("end_seconds") is not None:
                head["end"] = b
        if change.get("style") is not None or change.get("reset_style"):
            head["style"] = restyled(head.get("style"), change, story.band, "headline")
        data["headline"] = head
    elif kind == "overlay":
        c, at = story.raw(rest), story.clip(rest)
        if not c.get("text"):
            raise StudioError("that clip has no text yet: create it")
        target = next(x for x in data["clips"] if x["id"] == rest)
        if change.get("text") is not None:
            target["text"] = words_of(change["text"])
        if change.get("to_end"):
            target.pop("text_start", None)
            target.pop("text_end", None)
        if timed:
            place(target, change, at)
        if change.get("style") is not None or change.get("reset_style"):
            target["text_style"] = restyled(target.get("text_style"), change, story.band, "overlay")
    elif kind == "subtitle":
        clip_id, _, line_id = rest.rpartition(":")
        at = story.clip(clip_id)
        lines = story.lines(story.raw(clip_id))
        line = next((x for x in lines if x["id"] == line_id), None)
        if line is None:
            raise StudioError(f"there is no subtitle {eid!r}; read get_caption_timeline again")
        if change.get("to_end"):
            raise StudioError("to_end is for the headline and overlays")
        if change.get("text") is not None:
            line["text"] = words_of(change["text"], 120)
        if timed:
            a, b = span(change, at["start"] + max(line["start"] - at["in"], 0), at["start"] + min(line["end"] - at["in"], at["length"]),
                        at["start"], at["start"] + at["length"], "a subtitle")
            line["start"], line["end"] = round(at["in"] + a - at["start"], 3), round(at["in"] + b - at["start"], 3)
            clash(lines, line)
        if change.get("style") is not None or change.get("reset_style"):
            line["style"] = restyled(line.get("style"), change, story.band, "subtitles")
        keep(data, clip_id, lines)
    elif kind in ("intro", "outro"):
        if timed or change.get("style") is not None:
            raise StudioError(f"the {kind} has a fixed style and timing; only its text can change")
        if not story.edit[f"{kind}_text"]:
            raise StudioError(f"there is no {kind} yet: create it")
        data[f"{kind}_text"] = words_of(change.get("text"))
    else:
        raise StudioError(f"{eid!r} cannot be edited; see the ids in get_caption_timeline")
    return eid


def allow(given: set, allowed: set) -> None:
    if extra := sorted(given - allowed):
        raise StudioError(f"{', '.join(extra)} does not apply to this change")


def restyled(old: dict | None, change: dict, band: int, kind: str) -> dict:
    if change.get("style") is None:
        return {}
    return merged(old, change["style"], band, kind, reset=bool(change.get("reset_style")))


def place(target: dict, change: dict, at: dict) -> None:
    """Video seconds for a clip's text, kept as seconds of its file."""
    start = at["start"] if target.get("text_start") is None else at["start"] + max(target["text_start"] - at["in"], 0)
    end = at["start"] + at["length"] if target.get("text_end") is None else at["start"] + min(target["text_end"] - at["in"], at["length"])
    a, b = span(change, start, end, at["start"], at["start"] + at["length"], "an overlay")
    target["text_start"] = round(at["in"] + a - at["start"], 3)
    target["text_end"] = round(at["in"] + b - at["start"], 3)


def clash(lines: list[dict], line: dict) -> None:
    for other in lines:
        if other is not line and line["start"] < other["end"] - 0.002 and other["start"] < line["end"] - 0.002:
            raise StudioError(f"that overlaps the subtitle {other['text']!r}: two cannot be on screen at once")


def keep(data: dict, clip_id: str, lines: list[dict]) -> None:
    target = next(x for x in data["clips"] if x["id"] == clip_id)
    target["subs"] = sorted(({k: v for k, v in x.items() if k != "style" or v} for x in lines), key=lambda x: x["start"])


def create(story: Story, data: dict, change: dict, given: set) -> str:
    type_ = change.get("type")
    allow(given, {"type", "clip_id", "text", "start_seconds", "end_seconds", "style"})
    text = words_of(change.get("text"), 120 if type_ == "subtitle" else 80)
    own = change.get("style")
    if type_ == "headline":
        allow(given, {"type", "text", "start_seconds", "end_seconds", "style"})
        if data.get("hook"):
            raise StudioError("there is already a headline: update it")
        data["hook"], head = text, {}
        if change.get("start_seconds") is not None or change.get("end_seconds") is not None:
            a, b = span(change, 0.0, story.total, 0.0, story.total, "the headline")
            head["start"] = a
            if change.get("end_seconds") is not None:
                head["end"] = b
        if own is not None:
            head["style"] = merged(None, own, story.band, "headline")
        data["headline"] = head
        return "headline"
    if type_ in ("intro", "outro"):
        allow(given, {"type", "text"})
        if story.edit[f"{type_}_text"]:
            raise StudioError(f"there is already an {type_}: update it")
        data[f"{type_}_text"] = text
        return type_
    if type_ not in ("overlay", "subtitle"):
        raise StudioError("type is headline, overlay, subtitle, intro or outro")
    clip_id = str(change.get("clip_id") or "")
    at, c = story.clip(clip_id), story.raw(clip_id)
    target = next(x for x in data["clips"] if x["id"] == clip_id)
    if type_ == "overlay":
        if c.get("text"):
            raise StudioError(f"that clip already has text: update overlay:{clip_id}")
        target["text"] = text
        for k in ("text_start", "text_end", "text_style"):
            target.pop(k, None)
        if change.get("start_seconds") is not None or change.get("end_seconds") is not None:
            place(target, change, at)
        if own is not None:
            target["text_style"] = merged(None, own, story.band, "overlay")
        return f"overlay:{clip_id}"
    if not c.get("sound"):
        raise StudioError("subtitles show only on a clip that plays its own sound, and this one does not")
    if change.get("start_seconds") is None or change.get("end_seconds") is None:
        raise StudioError("a subtitle needs start_seconds and end_seconds")
    lines = story.lines(c)
    a, b = span(change, 0, 0, at["start"], at["start"] + at["length"], "a subtitle")
    number = 1
    while any(x["id"] == f"n{number}" for x in lines):
        number += 1
    line = {"id": f"n{number}", "text": text, "start": round(at["in"] + a - at["start"], 3),
            "end": round(at["in"] + b - at["start"], 3)}
    if own is not None:
        line["style"] = merged(None, own, story.band, "subtitles")
    clash(lines, line)
    keep(data, clip_id, lines + [line])
    return f"subtitle:{clip_id}:{line['id']}"


def delete(story: Story, data: dict, eid: str, kind: str, rest: str) -> str:
    if kind == "headline" and data.get("hook"):
        data.pop("hook")
        data.pop("headline", None)
    elif kind == "overlay" and story.raw(rest).get("text"):
        target = next(x for x in data["clips"] if x["id"] == rest)
        target["text"] = ""
        for k in ("text_start", "text_end", "text_style"):
            target.pop(k, None)
    elif kind == "subtitle":
        clip_id, _, line_id = rest.rpartition(":")
        lines = story.lines(story.raw(clip_id))
        left = [x for x in lines if x["id"] != line_id]
        if len(left) == len(lines):
            raise StudioError(f"there is no subtitle {eid!r}; read get_caption_timeline again")
        keep(data, clip_id, left)
    elif kind == "subtitles":       # every edit to one clip's lines: back to the words as heard
        story.clip(rest)
        next(x for x in data["clips"] if x["id"] == rest).pop("subs", None)
    elif kind in ("intro", "outro") and story.edit[f"{kind}_text"]:
        data[f"{kind}_text"] = ""
    else:
        raise StudioError(f"there is no {eid!r} to delete")
    return eid


def style(story: Story, data: dict, change: dict, given: set) -> str:
    allow(given, {"target", "style", "reset_style"})
    target = str(change.get("target") or "")
    if change.get("style") is None and not change.get("reset_style"):
        raise StudioError("give a style, or reset_style")
    if target in TARGETS:
        key, kind = TARGETS[target], {"headline": "headline", "overlays": "overlay", "subtitles": "subtitles"}[target]
        look = dict(data.get("look", {}))
        if change.get("style") is None:
            look.pop(key, None)
        else:
            look[key] = merged(look.get(key), change["style"], story.band, kind, reset=bool(change.get("reset_style")))
        data["look"] = look
        return target
    return one(story, data, {"action": "update", "id": target, "style": change.get("style"),
                             "reset_style": change.get("reset_style")})


# ---- layout, measured by drawing it --------------------------------------------------------------------------------

def measure(page: tuple[int, int], row: str, text: str, work: Path) -> tuple[int, int, int, int] | None:
    """The box (left, top, right, bottom) the renderer paints for this text in this style: drawn on black, all white."""
    white = row.split(",")
    white[3] = white[4] = white[5] = "&H00FFFFFF&"
    white[6] = "&H00FFFFFF"
    doc = captions.header(*page, extra=[",".join(white).replace("{}", "Probe", 1)]) + captions.event(0, 10, "Probe", captions.clean(text))
    doc = emoji.prepare(doc, "ink")        # an emoji takes room in the line, so it counts in the box
    (work / "probe.ass").write_text(doc, encoding="utf-8")
    log = media.ffmpeg("-f", "lavfi", "-i", f"color=c=black:s={page[0]}x{page[1]}:d=0.04:r=25", "-vf", "ass=probe.ass,bbox",
                       "-frames:v", "1", "-f", "null", "-", cwd=work).stderr
    found = re.search(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", log)
    if not found:
        return None
    x1, x2, y1, y2 = map(int, found.groups())
    return x1, y1, x2 + 1, y2 + 1


KINDS = {"headline": "headline", "overlay": "overlay", "subtitle": "subtitles", "narration_subtitle": "subtitles"}


def own_style(story: Story, e: dict) -> dict:
    return {STYLE_KEYS[k]: v for k, v in e.get("own_style", {}).items()}


def boxes(story: Story, found: list[dict]) -> dict[str, tuple]:
    out, cache = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for e in found:
            if e["type"] not in KINDS or not e["visible"]:
                continue
            row = captions.style_row("{}", story.look(KINDS[e["type"]], own_style(story, e)))
            text = e["text"].upper() if KINDS[e["type"]] == "subtitles" else e["text"]
            if (row, text) not in cache:
                cache[row, text] = measure(story.page, row, text, Path(tmp))
            if cache[row, text]:
                out[e["id"]] = cache[row, text]
    return out


def together(a: dict, b: dict) -> bool:
    return a["start_seconds"] < b["end_seconds"] - 0.001 and b["start_seconds"] < a["end_seconds"] - 0.001


def check_layout(story: Story, found: list[dict]) -> dict:
    """Where the given elements are painted, what is wrong (`errors`, which stop a save) and what to look at."""
    where, errors, warnings = boxes(story, found), [], []
    shown = [e for e in found if e["id"] in where]
    width, height = story.page
    for e in shown:
        x1, y1, x2, y2 = where[e["id"]]
        if x1 <= 0 or y1 <= 0 or x2 >= width or y2 >= height:
            errors.append(f"{e['id']} runs off the canvas: make it smaller, shorter or move it")
        elif story.band and e["type"] in ("headline", "overlay") and y2 > story.band:
            errors.append(f"{e['id']} would cover the footage: make it smaller or shorter, or lower band_gap")
    for i, a in enumerate(shown):
        for b in shown[i + 1:]:
            if a["type"] == b["type"] == "subtitle" or not together(a, b):
                continue
            (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = where[a["id"]], where[b["id"]]
            if ax1 < bx2 and bx1 < ax2 and ay1 < by2 and by1 < ay2:
                warnings.append(f"{a['id']} and {b['id']} want the same place at the same time: the renderer pushes one "
                                "aside. Preview it, or move or retime one.")
                tall = (ay2 - ay1) + (by2 - by1)
                if story.band and {a["type"], b["type"]} <= {"headline", "overlay"} and tall > story.band:
                    errors.append(f"{a['id']} and {b['id']} do not both fit in the black band")
    return {"boxes": {k: {"x": v[0], "y": v[1], "width": v[2] - v[0], "height": v[3] - v[1]} for k, v in where.items()},
            "errors": errors, "warnings": warnings}


def affected(story: Story, touched: list[str]) -> list[dict]:
    """The elements whose look or place a set of changes could have altered, with the text they might collide with."""
    found = elements(story)
    if "settings" in touched:
        return []
    named = {t for t in touched if ":" in t or t in ("headline",)}
    types = set()
    if "headline" in touched:
        types.add("headline")
    if "overlays" in touched:
        types |= {"overlay", "headline"}
    if "subtitles" in touched:
        types.add("subtitle")
    out = [e for e in found if e["id"] in named or e["type"] in types]
    if any(e["type"] == "subtitle" for e in out) and "subtitles" in touched:      # the longest lines are the ones at risk
        subs = sorted((e for e in out if e["type"] == "subtitle"), key=lambda e: -len(e["text"]))
        out = [e for e in out if e["type"] != "subtitle"] + subs[:6] + [e for e in subs[6:] if e["id"] in named]
    if any(e["type"] in ("headline", "overlay") for e in out):
        ids = {e["id"] for e in out}
        out += [e for e in found if e["type"] in ("headline", "overlay") and e["id"] not in ids]
    return out


def problems(before: Story, after: Story, touched: list[str]) -> dict:
    """The layout of what changed. A problem that was there before does not stop an unrelated change."""
    now = check_layout(after, affected(after, touched))
    if now["errors"]:
        old = set(check_layout(before, affected(before, touched))["errors"])
        now["errors"] = [x for x in now["errors"] if x not in old]
    return now


# ---- saving ----------------------------------------------------------------------------------------------------------

def save(db: Session, p: Project, changes: list[dict], expected: str, user: str) -> dict:
    """All the changes, or none of them."""
    if expected != timeline.version(db, p):
        raise StudioError("the timeline has changed since it was read: read get_caption_timeline again, and confirm the "
                          "change with the owner. Nothing was saved.")
    base = timeline.revision(db, p)
    before = Story(db, p, timeline.current(db, p))
    data, touched = apply(before, changes)
    after = Story(db, p, data)
    layout = problems(before, after, touched)
    if layout["errors"]:
        raise StudioError("; ".join(layout["errors"]) + ". Nothing was saved.")
    length, limit = after.total, min(float(after.edit["max_seconds"]), 180)
    if length > limit + 1e-6 and length > before.total + 1e-6:
        raise StudioError(f"the video would be {length:.1f} s; this story's limit is {limit:.0f} s. Nothing was saved.")
    saved = data != before.data
    if saved:
        timeline.write(db, p, data, base, user)
        workflow.refresh_status(db, p)      # an earlier render is out of date from now
        db.commit()
    return {"saved": saved, "changed": touched, "warnings": layout["warnings"], **view(db, p)}


# ---- previews ------------------------------------------------------------------------------------------------------

def focus_at(c: dict, at: float, fit: str) -> float:
    """Where the framing is, `at` seconds into a clip. -1, the whole picture, only happens with automatic framing."""
    value = c.get("focus", 0.5)
    for when, f in c.get("track") or []:
        if at >= max(when - c["in"], 0) and (f >= 0 or fit == "auto"):
            value = f
    return value


def picture_at(story: Story, t: float, work: Path, files: dict) -> Path:
    """One frame of the video without its text: the clip's footage framed as the renderer frames it, or the end card."""
    dst = work / "base.png"
    (pw, ph), (width, height) = story.picture, story.page
    pad = f",pad={width}:{height}:0:{(height - ph) // 2}:black" if story.band else ""
    c = next((c for c in story.plan["clips"] if c["start"] <= t < c["start"] + c["length"]), None)
    if c is None:
        media.ffmpeg("-f", "lavfi", "-i", f"color=c=0x0d1117:s={pw}x{ph}:d=1", "-vf", "format=rgb24" + pad, "-frames:v", "1", str(dst))
        return dst
    asset = story.assets[c["asset_id"]]
    if asset.id not in files:
        local = storage().local_path(asset.storage_key)
        files[asset.id] = local if local and local.is_file() else \
            storage().get_to_file(asset.storage_key, work / f"asset{asset.id}{Path(asset.storage_key).suffix}")
    into = t - c["start"]
    fit = c.get("fit") or story.data.get("fit") or story.edit["fit"]
    focus = focus_at(c, into, fit)
    path = reframe.segments(c["reframe"], c["in"], c["out"]) if reframe.status(c) in ("proposed", "approved") else None
    graph = render.video_filter("blur" if focus < 0 else fit, max(focus, 0.0), FRAME, False, story.picture, reframe=path, at=into)
    seek = ["-ss", f"{c['in'] + into:.3f}"] if asset.duration else []
    media.ffmpeg(*seek, *media.SAFE, "-i", str(files[asset.id]), "-filter_complex", graph.removesuffix("[v]") + pad + "[v]",
                 "-map", "[v]", "-frames:v", "1", str(dst))
    return dst


def track(story: Story) -> str:
    """The renderer's own subtitle file for this timeline."""
    scenes = [compose.scene(c, story.assets[c["asset_id"]], Path(), story.heard(c["asset_id"]) if c.get("sound") else None)
              for c in story.plan["clips"]]
    voiceover = story.p.voiceover or {}
    lines = [render.Line(audio=Path(), at=x["start"], words=voiceover["clips"][x["mark"]]["words"])
             for x in story.plan["lines"] if not x["muted"] and x["start"] is not None and x["mark"]]
    return render.text_track(scenes, lines=lines, page=story.page, band=story.band, total=story.total,
                             looks=story.data.get("look"), show_captions=story.edit["captions"],
                             caption_words=story.edit["caption_words"], intro_text=story.edit["intro_text"],
                             outro_text=story.edit["outro_text"], credit_text=credit_text(story),
                             hook=story.data.get("hook", ""), headline=story.data.get("headline"))


def frames(story: Story, times: list[float]) -> list[tuple[float, bytes]]:
    out, files = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        text, emoji_on = emoji.layer(track(story), work)
        (work / "text.ass").write_text(text, encoding="utf-8")
        for t in times:
            picture_at(story, t, work, files)
            height = round(story.page[1] * PREVIEW_WIDTH / story.page[0] / 2) * 2
            pictures, over = emoji.overlay_graph(emoji_on, 1, "t", "u", offset=t)
            media.ffmpeg("-loop", "1", "-i", "base.png", *pictures, "-filter_complex",
                         f"[0:v]setpts=PTS+{t:.3f}/TB,ass=text.ass[t];{over};[u]scale={PREVIEW_WIDTH}:{height}[o]", "-map", "[o]",
                         "-frames:v", "1", "-q:v", "3", "shot.jpg", cwd=work)
            out.append((t, (work / "shot.jpg").read_bytes()))
    return out


def preview(db: Session, p: Project, changes: list[dict], times: list[float] | None) -> tuple[dict, list[tuple[float, bytes]]]:
    """The video's text as it is, or as it would be with these changes. Nothing is saved."""
    before = Story(db, p, timeline.current(db, p))
    if not before.plan["clips"]:
        raise StudioError("put at least one clip on the timeline first")
    data, touched = apply(before, changes) if changes else (before.data, [])
    story = Story(db, p, data)
    found = elements(story)
    last = max(story.total - FRAME, 0.0)
    if times:
        if any(not (math.isfinite(t) and 0 <= t <= story.total) for t in times):
            raise StudioError(f"preview times are 0 to {story.total} s of the video")
        picked = [min(t, last) for t in times][:6]
    else:
        picked = [0.0, story.total / 2, last]        # beginning, middle and end
        if changes:
            middles = [(e["start_seconds"] + e["end_seconds"]) / 2 for e in found if e["id"] in touched and e["visible"]]
            picked = (middles[:2] + picked)[:4]
    picked = sorted({round(t, 3) for t in picked})

    def showing(t: float) -> list[dict]:
        return [e for e in found if e["visible"] and e["start_seconds"] <= t < e["end_seconds"]]
    seen = {e["id"]: e for t in picked for e in showing(t)}
    if changes:
        seen.update({e["id"]: e for e in affected(story, touched)})
    layout = problems(before, story, touched) if changes else None
    painted = check_layout(story, list(seen.values()))
    report = {"story_id": p.id, "saved": False, "proposed_changes": len(changes), "timeline_version": timeline.version(db, p),
              "video_seconds": story.total, "canvas": {"width": story.page[0], "height": story.page[1]},
              "black_band_above_picture": story.band,
              "frames": [{"at_seconds": t, "on_screen": [e["id"] for e in showing(t)]} for t in picked],
              "boxes": painted["boxes"], "warnings": sorted(set(painted["warnings"])),
              "would_be_refused_because": layout["errors"] if layout else [],
              "elements_changed": [e for e in found if e["id"] in touched],
              "not_shown": "Sound, motion and fades are not in still frames."}
    return report, frames(story, picked)
