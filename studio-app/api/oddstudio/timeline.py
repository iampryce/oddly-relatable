"""The video editor's timeline: what gets rendered.

A clip is a window (`in` to `out`, seconds) into a stored file; the file itself is never changed. Clips play one after
another. A narration line starts with the first clip of its scene (or when the line before it ends) and never changes a
clip's length: a line that does not fit is reported, and the final render is refused.

    {"clips": [{id, asset_id, in, out, scene, focus, fit, transition, sfx_asset_id}], "muted": [scene, ...],
     "fit": "crop" | "blur" | None, "captions": bool | None, "script_version": n}

`fit` is how a picture fills the frame: "crop" is full screen, "blur" the whole picture over a blurred copy of itself. A
clip's own choice wins over the video's, which wins over the studio setting. None means "not chosen here".

`scene` is the 0-based script scene whose narration the clip belongs to (or None).
"""
from __future__ import annotations

from sqlalchemy.orm import Session, object_session

from . import captions as text_look
from .agents import writer
from .errors import StudioError
from .models import Asset, Project, RightsRecord, Timeline, TimelineRevision, now

FPS = 30
MIN_CLIP = 0.2
MAX_STILL = 60.0        # a picture has no length of its own
FITS = ("crop", "blur")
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
                      "sfx_asset_id": c.get("sfx_asset_id") or None, "fit": c.get("fit") if c.get("fit") in FITS else None,
                      "text": str(c.get("text") or "").strip()[:80], "sound": bool(c.get("sound"))})
        if track := followed(c.get("track"), focus):
            clips[-1]["track"] = track
        if (subs := subtitles(c.get("subs"), n)) is not None:
            clips[-1]["subs"] = subs
    muted = sorted({m for m in data.get("muted", []) if isinstance(m, int) and 0 <= m < scenes})
    captions = data.get("captions")
    out = {"clips": clips, "muted": muted, "script_version": p.script_version,
           "fit": data.get("fit") if data.get("fit") in FITS else None,
           "captions": captions if isinstance(captions, bool) else None}
    if look_ := looks(data.get("look")):
        out["look"] = look_
    if hook := str(data.get("hook") or "").strip()[:80]:
        out["hook"] = hook
    return out


def subtitles(lines, clip: int) -> list | None:
    """The owner's own subtitle lines for a clip, timed in seconds of the file so trimming keeps them in place. None means
    the words as they were heard."""
    if lines is None:
        return None
    try:
        if len(lines) > 200:
            raise StudioError(f"clip {clip} has too many subtitle lines")
        out = [{"start": round(float(x["start"]), 3), "end": round(float(x["end"]), 3), "text": " ".join(str(x["text"]).split())[:120]}
               for x in lines]
    except (KeyError, TypeError, ValueError):
        raise StudioError(f"clip {clip} has a subtitle without a start, end or text")
    if any(x["start"] < 0 or x["end"] - x["start"] < 0.1 for x in out):
        raise StudioError(f"clip {clip} has a subtitle that ends before it starts")
    return sorted((x for x in out if x["text"]), key=lambda x: x["start"])


def looks(chosen) -> dict:
    """The video's own text styles and volume; only what was chosen is kept."""
    if not isinstance(chosen, dict):
        return {}
    out = {k: text_look.look(k, chosen[k]) for k in text_look.LOOKS if isinstance(chosen.get(k), dict)}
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


def save(db: Session, p: Project, data: dict, base: int, user: str) -> None:
    """`base` is the revision the edit started from: an older one is refused rather than silently overwriting."""
    saved = row(db, p)
    if base != (saved.revision if saved else 0):
        raise StudioError("the timeline was changed elsewhere: reload it and make your edit again")
    clean = check(db, p, data)
    if saved is None:
        saved = Timeline(project_id=p.id, revision=0, data=clean, updated_by=user)
        db.add(saved)
    saved.revision, saved.data, saved.updated_by, saved.updated_at = saved.revision + 1, clean, user, now()
    db.add(TimelineRevision(project_id=p.id, revision=saved.revision, data=clean, saved_by=user))
    db.commit()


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
