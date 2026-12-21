"""Reviewing suggested moments: play, trim, keep or reject, then hand a kept one to the editor.

The review is kept on the suggestion itself. `start` and `end` stay as they were first suggested; the owner's own cut is
`adjusted`, and what was approved is `approved`. Nothing here renders, publishes or changes the video file."""
from __future__ import annotations

import math
import threading

from sqlalchemy.orm import Session

from . import captions, clipper, clips, options, workflow
from .errors import StudioError
from .models import Asset, Job, Project, now

STATES = ("new", "reviewing", "kept", "rejected")
_opening = threading.Lock()       # two quick clicks must not make two clips


def cut(s: dict) -> tuple[float, float]:
    """The passage as it stands: the owner's own cut, or the one first suggested."""
    chosen = s.get("adjusted") or s
    return chosen["start"], chosen["end"]


def check_cut(start: float, end: float, duration: float) -> tuple[float, float]:
    if not (math.isfinite(start) and math.isfinite(end)) or start < 0 or end > duration + 0.05:
        raise StudioError("choose a start and an end inside the video")
    start, end = round(start, 3), round(min(end, duration), 3)
    if not clips.MIN_SECONDS - 0.001 <= end - start <= clips.MAX_SECONDS + 0.001:
        raise StudioError(f"a clip is {clips.MIN_SECONDS:.0f} to {clips.MAX_SECONDS:.0f} s long")
    return start, end


def _story(db: Session, s: dict) -> Project | None:
    """The clip made from a suggestion, unless it has been deleted since."""
    return db.get(Project, s["story_id"]) if s.get("story_id") else None


def views(db: Session, items: list[dict]) -> list[dict]:
    out = []
    for s in items:
        start, end = cut(s)
        story = _story(db, s)
        job = db.query(Job).filter_by(project_id=story.id, kind="frame").order_by(Job.id.desc()).first() if story else None
        out.append({**s, "status": clipper.state_of(s), "cut": {"start": start, "end": end},
                    "adjusted": bool(s.get("adjusted")), "story_id": story.id if story else None,
                    "preparing": bool(job) and job.status in ("queued", "running"),
                    "error": job.error if job and job.status == "failed" else ""})
    return out


def _find(items: list[dict], sid: str) -> dict:
    s = next((s for s in items if s["id"] == sid), None)
    if s is None:
        raise StudioError("that suggestion is not there any more")
    return s


def update(db: Session, asset: Asset, sid: str, user: str, *, start: float | None = None, end: float | None = None,
           reset: bool = False, status: str | None = None, caption: str | None = None, hook: str | None = None,
           template: str | None = None) -> dict:
    if status is not None and status not in STATES:
        raise StudioError("a moment is new, reviewing, kept or rejected")
    with clipper.writing(db, asset) as items:
        s = _find(items, sid)
        state, before = clipper.state_of(s), cut(s)
        moving = reset or start is not None or end is not None
        if _story(db, s) and (moving or status not in (None, "kept")):
            raise StudioError("this moment is already in the editor: trim or delete the clip there")
        if reset:
            s.pop("adjusted", None)
        elif moving:
            a, b = check_cut(before[0] if start is None else start, before[1] if end is None else end, asset.duration)
            if (a, b) == (s["start"], s["end"]):
                s.pop("adjusted", None)
            else:
                s["adjusted"] = {"start": a, "end": b}
        for key, value in (("caption", caption), ("hook", hook), ("template", template)):
            if value is not None:
                s["draft"] = {**s.get("draft", {}), key: value.strip()[:80]}
        if cut(s) != before and state != "reviewing":       # what was approved is no longer what is chosen
            state = "reviewing"
            s.pop("approved", None)
        elif state == "new" and status is None:
            state = "reviewing"
        if status == "kept":
            a, b = check_cut(*cut(s), asset.duration)
            state, s["approved"] = "kept", {"start": a, "end": b, "by": user, "at": now().isoformat()}
        elif status is not None:
            state = status
            s.pop("approved", None)
        s["status"] = state
    return views(db, [s])[0]


def open_in_editor(db: Session, p: Project, sid: str, user: str, *, aspect: str = "1:1") -> dict:
    """An ordinary clip on the ordinary editor's timeline, cut exactly where the owner approved. It is not rendered."""
    asset = clipper.video_of(db, p)
    if asset is None:
        raise StudioError("import a video first")
    with _opening:
        db.refresh(asset)
        s = _find(clipper.read_suggestions(asset), sid)
        if story := _story(db, s):
            return {"story_id": story.id, "made": False}
        if clipper.state_of(s) != "kept":
            raise StudioError("keep this moment first: only a kept one goes to the editor")
        chosen = s.get("approved") or dict(zip(("start", "end"), cut(s)))
        draft = s.get("draft", {})
        template = next((t for t in options.get(db, "clip_captions")["templates"] if t["name"] == draft.get("template")), None)
        made = clips.make(db, p, asset.id, [{
            "start": chosen["start"], "end": chosen["end"], "title": s["title"], "aspect": aspect,
            "headline": draft.get("caption", s.get("caption", "")), "hook": draft.get("hook", ""),
            "look": {"top": captions.look("top", template)} if template else None,
            "exact": True, "render": False}], user)[0]
        with clipper.writing(db, asset) as items:
            _find(items, sid)["story_id"] = made["story_id"]
    workflow.log(db, p.id, f"{user} sent a kept moment to the editor: {s['title']}")
    db.commit()
    return {"story_id": made["story_id"], "made": True}
