"""The connector's view of the video editor: read the timeline, look at a segment, move its in and out points. All of it
goes through the same timeline the dashboard edits (timeline.py); nothing here renders, approves or publishes."""
from __future__ import annotations

from sqlalchemy.orm import Session

from . import options, playback, timeline, workflow
from .agents import writer
from .config import get_settings
from .errors import StudioError
from .models import Asset, Job, Project


def view(db: Session, p: Project) -> dict:
    data = timeline.current(db, p)
    plan = timeline.layout(p, data)
    edit = {**options.get(db, "edit"), **(p.edit or {})}
    sources = {a.id: a for a in writer.footage(db, p)}
    render = workflow.latest_render(db, p)
    job = db.query(Job).filter(Job.project_id == p.id, Job.status.in_(("queued", "running", "cancelling"))) \
        .order_by(Job.id.desc()).first()
    length, limit = workflow.render_length(db, p, plan["total"])
    return {
        "story_id": p.id, "title": p.title, "timeline_version": timeline.version(db, p),
        "revision": timeline.revision(db, p), "aspect": p.aspect,
        "segments": [{"segment_id": c["id"], "asset_id": c["asset_id"], "start_seconds": c["in"], "end_seconds": c["out"],
                      "duration_seconds": c["length"], "position_seconds": c["start"], "scene": c["scene"],
                      "text": c.get("text", ""), "plays_source_sound": bool(c.get("sound")), "focus": c.get("focus", 0.5),
                      "fit": c.get("fit"), "transition": c.get("transition", "cut"),
                      "follows_faces": bool(c.get("track")), "own_subtitle_lines": len(c.get("subs") or [])}
                     for c in plan["clips"]],
        "total_seconds": plan["total"], "video_seconds_with_end_card": round(length, 3), "longest_allowed_seconds": limit,
        "sources": [{"asset_id": i, "title": sources[i].title, "duration_seconds": sources[i].duration,
                     "has_sound": sources[i].has_audio}
                    for i in dict.fromkeys(c["asset_id"] for c in plan["clips"]) if i in sources],
        "settings": {"fit": data.get("fit") or edit["fit"],
                     "captions": edit["captions"] if data.get("captions") is None else data["captions"],
                     "headline": data.get("hook", ""), "text_styles": data.get("look", {}),
                     "muted_narration_scenes": data.get("muted", [])},
        "problems": plan["problems"],
        "render": None if render is None else {"render_id": render.id, "seconds": render.duration,
                                               "approved": render.approved,
                                               "current": workflow.is_current(db, p, render)},
        "running_job": None if job is None else {"job_id": job.id, "kind": job.kind, "status": job.status},
    }


def update(db: Session, p: Project, segment_id: str, start: float, end: float, expected: str, user: str) -> dict:
    """Save new cut points for one segment. A trim that would make the video too long to render is refused; shortening
    one that already is too long is fine."""
    clip = timeline.segment(db, p, segment_id)
    old = {"start_seconds": clip["in"], "end_seconds": clip["out"]}
    start, end, _ = timeline.window(db, p, clip, start, end)
    total = timeline.layout(p, timeline.current(db, p))["total"]
    was = workflow.render_length(db, p, total)[0]
    length, limit = workflow.render_length(db, p, total - timeline.frames(clip["out"] - clip["in"]) + timeline.frames(end - start))
    if length > limit + 1e-6 and length > was + 1e-6:
        raise StudioError(f"the video would be {length:.1f} s; this story's limit is {limit:.0f} s. Nothing was saved.")
    saved = timeline.trim(db, p, segment_id, start, end, expected, user)
    if saved:
        workflow.refresh_status(db, p)      # an earlier render is out of date from now
        db.commit()
    return {**view(db, p), "saved": saved,
            "change": {"segment_id": segment_id, "before": old, "after": {"start_seconds": start, "end_seconds": end}}}


def preview(db: Session, p: Project, segment_id: str, start: float | None, end: float | None) -> dict:
    """Where to watch a segment as saved, or a proposed range of its source. Changes nothing."""
    clip = timeline.segment(db, p, segment_id)
    start, end, asset = timeline.window(db, p, clip, clip["in"] if start is None else start,
                                        clip["out"] if end is None else end)
    if not asset.duration:
        raise StudioError("that segment is a still picture: there is nothing to play")
    can = playback.check(asset)
    if not can["available"]:
        raise StudioError(can["reason"])
    base, range_ = get_settings().public_url.rstrip("/"), f"#t={start},{end}"
    return {"story_id": p.id, "segment_id": segment_id, "asset_id": asset.id, "start_seconds": start,
            "end_seconds": end, "duration_seconds": round(end - start, 3),
            "is_saved_range": (start, end) == (clip["in"], clip["out"]),
            "watch_url": f"{base}/api/stories/{p.id}/footage/{asset.id}/stream{range_}",
            "stream_url": f"{get_settings().mcp_public_url}/mcp/preview/{p.id}/{asset.id}",
            "warnings": can["warnings"],
            "how_to_use": "Give the owner watch_url: it opens in their browser, where they are signed in to the studio, "
                          "and plays this range of the source (without the editor's framing or captions). stream_url is "
                          "the same file for a client that sends this connection's bearer token; it accepts byte ranges. "
                          "To see the cut points yourself, use get_video_frames."}


def source(db: Session, story_id: int, asset_id: int) -> Asset:
    """A story's own footage, for playing. Anything else is not found."""
    p = db.get(Project, story_id)
    asset = p and {a.id: a for a in writer.footage(db, p)}.get(asset_id)
    if asset is None:
        raise StudioError("that video is not part of this story")
    return asset
