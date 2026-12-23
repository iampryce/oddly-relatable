"""The video editor's timeline: what gets rendered.

A clip is a window (`in` to `out`, seconds) into a stored file; the file itself is never changed. Clips play one after
another. A narration line starts with the first clip of its scene (or when the line before it ends) and never changes a
clip's length: a line that does not fit is reported, and the final render is refused.

    {"clips": [{id, asset_id, in, out, scene, focus, fit, track, transition, sfx_asset_id}], "muted": [scene, ...],
     "fit": "crop" | "blur" | None, "captions": bool | None, "script_version": n}

`fit` is how a picture fills the frame: "crop" is full screen, "blur" the whole picture over a blurred copy of itself. A
clip's own choice wins over the video's, which wins over the studio setting. None means "not chosen here".

`scene` is the 0-based script scene whose narration the clip belongs to (or None).
"""
from __future__ import annotations

import hashlib
import json
import math

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from . import captions as text_look
from . import reframe
from .agents import writer
from .errors import StudioError
from .models import Asset, Project, RightsRecord, Timeline, TimelineRevision, now

FPS = 30
MIN_CLIP = 0.2
MAX_STILL = 60.0        # a picture has no length of its own
FITS = ("crop", "blur")
CLIP_FITS = (*FITS, "auto")     # one clip can also be left to follow faces
EXCERPT_MAX = 8.0       # seconds of someone's film in one piece
NARRATED = 0.4          # and this share of such a video, at least, is the owner's commentary


def row(db: Session, p: Project) -> Timeline | None:
    return db.get(Timeline, p.id)


def revision(db: Session, p: Project) -> int:
    saved = row(db, p)
    return saved.revision if saved else 0


def from_script(p: Project) -> dict:
    clips = [{"id": f"s{i + 1}", "asset_id": s["asset_id"], "in": s["start"], "out": s["end"], "scene": i,
              "focus": s.get("focus", 0.5), "transition": s.get("transition", "cut"), "sfx_asset_id": s.get("sfx_asset_id"),
              "text": s.get("text", ""), "sound": bool(s.get("sound"))}
             for i, s in enumerate(p.script.get("scenes", [])) if s.get("asset_id")]
    return {"clips": clips, "muted": [], "script_version": p.script_version}


def current(db: Session, p: Project) -> dict:
    """The saved timeline, or the one the script describes until something is edited."""
    saved = row(db, p)
    return saved.data if saved else from_script(p)


def check(db: Session, p: Project, data: dict) -> dict:
    footage = {a.id: a for a in writer.footage(db, p)}
    scenes = len(p.script.get("scenes", []))
    clips, seen = [], set()
    items = data.get("clips")
    if not isinstance(items, list) or len(items) > 100:
        raise StudioError("a timeline holds up to 100 clips")
    for n, c in enumerate(items, 1):
        try:
            cid, asset = str(c["id"])[:40], footage[c["asset_id"]]
            start, end = round(float(c["in"]), 3), round(float(c["out"]), 3)
            focus = min(max(float(c.get("focus", 0.5)), 0.0), 1.0)
        except KeyError:
            raise StudioError(f"clip {n} uses footage that is not part of this story")
        except (TypeError, ValueError):
            raise StudioError(f"clip {n} needs numeric start and end times")
        longest = asset.duration or MAX_STILL
        end = min(end, round(longest, 3))
        if not cid or cid in seen:
            raise StudioError(f"clip {n} needs its own id")
        if not (0 <= start and end - start >= MIN_CLIP - 1e-6):
            raise StudioError(f"clip {n} must be at least {MIN_CLIP} s long and inside its file")
        scene = c.get("scene")
        if scene is not None and not (isinstance(scene, int) and 0 <= scene < scenes):
            scene = None
        seen.add(cid)
        clips.append({"id": cid, "asset_id": asset.id, "in": start, "out": end, "scene": scene, "focus": focus,
                      "transition": "fade" if c.get("transition") == "fade" else "cut",
                      "sfx_asset_id": c.get("sfx_asset_id") or None, "fit": c.get("fit") if c.get("fit") in CLIP_FITS else None,
                      "text": str(c.get("text") or "").strip()[:80], "sound": bool(c.get("sound"))})
        if track := followed(c.get("track"), focus):
            clips[-1]["track"] = track
        if (framed := reframe.clean(c.get("reframe"))) is not None:
            clips[-1]["reframe"] = framed
        if (subs := subtitles(c.get("subs"), n)) is not None:
            clips[-1]["subs"] = subs
        if state := subtitle_state(c.get("subtitles")):
            clips[-1]["subtitles"] = state
        for key in ("text_start", "text_end"):     # when the clip's text shows, in seconds of the file
            if (value := seconds(c.get(key))) is not None:
                clips[-1][key] = value
        if own := text_look.overrides("top", c.get("text_style")):
            clips[-1]["text_style"] = own
    muted = sorted({m for m in data.get("muted", []) if isinstance(m, int) and 0 <= m < scenes})
    captions = data.get("captions")
    out = {"clips": clips, "muted": muted, "script_version": p.script_version,
           "fit": data.get("fit") if data.get("fit") in FITS else None,
           "captions": captions if isinstance(captions, bool) else None}
    if look_ := looks(data.get("look")):
        out["look"] = look_
    if hook := str(data.get("hook") or "").strip()[:80]:
        out["hook"] = hook
    if head := headline(data.get("headline")):
        out["headline"] = head
    words = data.get("caption_words")
    if isinstance(words, int) and not isinstance(words, bool) and 1 <= words <= 6:
        out["caption_words"] = words
    for key in ("intro_text", "outro_text"):     # None: the video's own setting; "": none
        if isinstance(data.get(key), str):
            out[key] = data[key].strip()[:80]
    return out


def seconds(value) -> float | None:
    """A time that may be left unsaid."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        return None
    return round(float(value), 3)


def headline(chosen) -> dict:
    """When the headline shows (seconds of the video; no end means the last frame) and its own look."""
    if not isinstance(chosen, dict):
        return {}
    out = {}
    if start := seconds(chosen.get("start")):
        out["start"] = start
    if (end := seconds(chosen.get("end"))) is not None:
        out["end"] = end
    if own := text_look.overrides("top", chosen.get("style")):
        out["style"] = own
    return out


def subtitles(lines, clip: int) -> list | None:
    """The owner's own subtitle lines for a clip, timed in seconds of the file so trimming keeps them in place. None means
    the words as they were heard."""
    if lines is None:
        return None
    try:
        if len(lines) > 600:
            raise StudioError(f"clip {clip} has too many subtitle lines")
        out = []
        for x in lines:
            line = {"start": round(float(x["start"]), 3), "end": round(float(x["end"]), 3),
                    "text": " ".join(str(x["text"]).split())[:120]}
            if x.get("id"):
                line["id"] = str(x["id"])[:20]
            if (heard := timed_words(x.get("words"))) is not None:        # the owner-approved timing of each word
                line["words"] = heard
                line["text"] = " ".join(w["word"] for w in heard)[:120]
            if own := text_look.overrides("subtitles", x.get("style")):
                line["style"] = own
            out.append(line)
    except (KeyError, TypeError, ValueError):
        raise StudioError(f"clip {clip} has a subtitle without a start, end or text")
    if any(x["start"] < 0 or x["end"] - x["start"] < 0.1 for x in out):
        raise StudioError(f"clip {clip} has a subtitle that ends before it starts")
    return sorted((x for x in out if x["text"]), key=lambda x: x["start"])


SUBTITLE_STATES = ("off", "pending", "review", "approved")


def timed_words(words) -> list | None:
    """Words with a time each, in seconds of the file; None when the line has no timing of its own. Never invents times:
    a list with any untimed word is dropped, and the line falls back to its text."""
    if not isinstance(words, list) or not words or len(words) > 60:
        return None
    out = []
    for w in words:
        try:
            start, end, text = float(w["start"]), float(w["end"]), " ".join(str(w["word"]).split())
        except (KeyError, TypeError, ValueError):
            return None
        if not text or not (math.isfinite(start) and math.isfinite(end)) or start < 0 or end <= start:
            return None
        out.append({"word": text[:40], "start": round(start, 3), "end": round(end, 3)})
    return sorted(out, key=lambda w: w["start"])


def subtitle_state(chosen) -> dict | None:
    """Where a clip's subtitles stand: off (the owner turned them off for it), pending (being heard), review (heard, not yet
    approved) or approved (what the lines say is what the owner checked). A clip without it uses the words as heard,
    which nobody has checked."""
    if not isinstance(chosen, dict) or chosen.get("state") not in SUBTITLE_STATES:
        return None
    out = {"state": chosen["state"]}
    if isinstance(chosen.get("transcript_id"), int) and not isinstance(chosen["transcript_id"], bool):
        out["transcript_id"] = chosen["transcript_id"]
    window = chosen.get("window")
    if isinstance(window, (list, tuple)) and len(window) == 2 and all(seconds(x) is not None for x in window):
        out["window"] = [seconds(window[0]), seconds(window[1])]
    return out


def subtitle_problems(data: dict) -> list[str]:
    """What stops a video being finished because of its subtitles. A clip that has never been through the speech review is
    left alone: it keeps using the words as they were heard."""
    if data.get("captions") is False:
        return []
    out = []
    for n, c in enumerate(data.get("clips", []), 1):
        state = c.get("subtitles") or {}
        if not c.get("sound") or not state:
            continue
        if state["state"] in ("pending", "review"):
            out.append(f"The subtitles of clip {n} are not ready: " + ("they are being made." if state["state"] == "pending"
                       else "check them and approve them, or turn subtitles off for the clip."))
        elif state["state"] == "approved" and state.get("window") and not (
                state["window"][0] - 0.05 <= c["in"] and c["out"] <= state["window"][1] + 0.05):
            out.append(f"Clip {n} now reaches outside the part its subtitles were made for: make its subtitles again.")
    return out


def looks(chosen) -> dict:
    """The video's own text styles and volume; only what was chosen is kept."""
    if not isinstance(chosen, dict):
        return {}
    out = {k: text_look.overrides(k, chosen[k]) for k in text_look.LOOKS if isinstance(chosen.get(k), dict)}
    if own := text_look.overrides("top", chosen.get("headline")):      # over the top style, so only what differs
        out["headline"] = own
    try:
        volume = round(min(max(float(chosen["volume"]), 0.0), 2.0), 2)
        if volume != 1.0:
            out["volume"] = volume
    except (KeyError, TypeError, ValueError):
        pass
    return out


def followed(track, focus: float) -> list | None:
    """Framing that follows faces: [[seconds into the file, focus, or -1 for the whole picture]]. It is dropped once
    the owner sets the focus."""
    try:
        points = sorted([round(float(t), 2), -1 if float(f) < 0 else min(float(f), 1.0)] for t, f in (track or [])[:60])
    except (TypeError, ValueError):
        return None
    first = next((f for _, f in points if f >= 0), None)
    return points if len(points) > 1 and first is not None and abs(first - focus) < 0.001 else None


def needs_voice(p: Project, data: dict) -> bool:
    """Whether any narration line is to be heard. A video with every line left out is a video without voiceover."""
    return any(s.get("narration") and i not in data.get("muted", []) for i, s in enumerate(p.script.get("scenes", [])))


STALE = "the timeline was changed elsewhere: reload it and make your edit again"


def save(db: Session, p: Project, data: dict, base: int, user: str) -> None:
    """`base` is the revision the edit started from: an older one is refused rather than silently overwriting."""
    if base != revision(db, p):
        raise StudioError(STALE)
    write(db, p, check(db, p, data), base, user)


def write(db: Session, p: Project, data: dict, base: int, user: str) -> None:
    """Store it only if nobody has saved since `base`. The test and the change are one statement, so two processes (the
    dashboard and the connector) cannot both win."""
    values = {"revision": base + 1, "data": data, "updated_by": user, "updated_at": now()}
    try:
        if base == 0 and row(db, p) is None:
            db.add(Timeline(project_id=p.id, **values))
        elif not db.query(Timeline).filter_by(project_id=p.id, revision=base).update(values, synchronize_session="fetch"):
            db.rollback()
            raise StudioError(STALE)
        db.add(TimelineRevision(project_id=p.id, revision=base + 1, data=data, saved_by=user))
        db.commit()
    except IntegrityError:          # two first saves at once
        db.rollback()
        raise StudioError(STALE)


def version(db: Session, p: Project) -> str:
    """Names exactly what was read. It also changes when a timeline nobody has saved changes with its script."""
    body = json.dumps(current(db, p), sort_keys=True)
    return f"{revision(db, p)}.{hashlib.sha256(body.encode()).hexdigest()[:12]}"


def segment(db: Session, p: Project, segment_id: str) -> dict:
    clips = current(db, p)["clips"]
    for c in clips:
        if c["id"] == segment_id:
            return c
    raise StudioError(f"there is no segment {str(segment_id)[:40]!r}; the segments are: "
                      f"{', '.join(c['id'] for c in clips) or 'none'}")


def window(db: Session, p: Project, clip: dict, start: float, end: float) -> tuple[float, float, Asset]:
    """A proposed in and out for a clip. Unlike a dragged edge, a wrong number is refused rather than moved."""
    asset = {a.id: a for a in writer.footage(db, p)}.get(clip["asset_id"])
    if asset is None:
        raise StudioError("that segment's footage is not part of this story")
    if not (math.isfinite(start) and math.isfinite(end)):
        raise StudioError("start and end must be numbers of seconds")
    start, end, longest = round(start, 3), round(end, 3), round(asset.duration or MAX_STILL, 3)
    if start < 0 or end > longest:
        raise StudioError(f"start and end must be inside the source, 0 to {longest} s")
    if end - start < MIN_CLIP - 1e-6:
        raise StudioError(f"a segment must end after it starts and be at least {MIN_CLIP} s long")
    return start, end, asset


def trim(db: Session, p: Project, segment_id: str, start: float, end: float, expected: str, user: str) -> bool:
    """Move one clip's in and out, leaving everything else as it is stored. False when nothing would change."""
    if expected != version(db, p):
        raise StudioError("the timeline has changed since it was read: read it again, and confirm the cut points with "
                          "the owner before saving them")
    base, data, clip = revision(db, p), current(db, p), segment(db, p, segment_id)
    start, end, _ = window(db, p, clip, start, end)
    if (start, end) == (clip["in"], clip["out"]):
        return False
    changed = {**data, "clips": [{**c, "in": start, "out": end} if c["id"] == segment_id else c for c in data["clips"]]}
    checked = check(db, p, changed)
    # an unsaved timeline is stored as the editor would store it; a saved one keeps every other value untouched
    write(db, p, changed if base else checked, base, user)
    return True


def frames(seconds: float) -> float:
    """Video is whole frames, so positions are worked out from what will actually be rendered."""
    return round(seconds * FPS) / FPS


def layout(p: Project, data: dict) -> dict:
    """Where every clip and narration line lands, and what is wrong."""
    clips, t = [], 0.0
    for c in data["clips"]:
        length = frames(c["out"] - c["in"])
        clips.append({**c, "start": round(t, 3), "length": round(length, 3)})
        t += length
    total = round(t, 3)

    scenes = p.script.get("scenes", [])
    vo = p.voiceover or {}
    voiced = bool(vo) and vo.get("script_version") == p.script_version
    lines = []
    for i, scene in enumerate(scenes):
        if not scene.get("narration"):
            continue
        mark = vo["scenes"][i] if voiced and i < len(vo["scenes"]) else None
        seconds = vo["clips"][mark]["seconds"] if mark else len(scene["narration"].split()) / 2.5
        anchor = next((c for c in clips if c["scene"] == i), None)
        lines.append({"scene": i, "text": scene["narration"], "seconds": round(seconds, 3), "voiced": bool(mark),
                      "mark": mark, "muted": i in data.get("muted", []), "start": anchor["start"] if anchor else None})
    free = 0.0
    for line in sorted((x for x in lines if x["start"] is not None and not x["muted"]), key=lambda x: x["start"]):
        line["start"] = round(max(line["start"], free), 3)
        free = line["start"] + line["seconds"]

    problems = [] if clips else ["The timeline has no clips."]
    for line in lines:
        if line["muted"] or not clips:
            continue
        if line["start"] is None:
            problems.append(f"Line {line['scene'] + 1} has no clip. Add a clip for its scene, or leave the line out.")
        elif line["start"] + line["seconds"] > total + 0.05:
            over = line["start"] + line["seconds"] - total
            problems.append(f"Line {line['scene'] + 1} runs {over:.1f} s past the end of the video. Lengthen a clip, "
                            "shorten the line, or leave it out.")
    problems += commentary_problems(p, clips, lines, total)
    return {"clips": clips, "lines": lines, "total": total, "problems": problems}


def excerpts(db: Session, asset_ids: set[int]) -> set[int]:
    """Which of these files are someone's film, used only as commentary excerpts."""
    latest = {r.asset_id: r.status for r in db.query(RightsRecord).filter(RightsRecord.asset_id.in_(asset_ids))
              .order_by(RightsRecord.id)}
    return {a for a, status in latest.items() if status == "commentary"}


def commentary_problems(p: Project, clips: list, lines: list, total: float) -> list[str]:
    films = excerpts(object_session(p), {c["asset_id"] for c in clips}) if clips else set()
    if not films:
        return []
    out = [f"Clip {n} shows {c['length']:.0f} s of a film. Keep each excerpt to {EXCERPT_MAX:.0f} s."
           for n, c in enumerate(clips, 1) if c["asset_id"] in films and c["length"] > EXCERPT_MAX + 0.05]
    said = sum(x["seconds"] for x in lines if x["start"] is not None and not x["muted"])
    if said < NARRATED * total:
        out.append(f"A video with film excerpts needs your commentary: narration covers {said:.0f} s of {total:.0f} s, "
                   f"and it needs at least {NARRATED * total:.0f} s.")
    return out
