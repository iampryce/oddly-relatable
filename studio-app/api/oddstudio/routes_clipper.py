"""The Movie & Entertainment Clipper's routes. Rules live in clipper.py and clips.py."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import captions, clipper, clips, detect, options, playback, review, timeline, workflow
from .auth import current_user
from .db import get_db
from .errors import StudioError
from .models import Candidate, Project
from .routes import asset_json, candidate_json, job_json, url
from .speech import service

router = APIRouter(prefix="/clipper")


def made_json(db: Session, clip: Project) -> dict:
    workflow.refresh_status(db, clip)
    r = workflow.latest_render(db, clip)
    current = bool(r) and workflow.is_current(db, clip, r)
    return {"story_id": clip.id, "title": clip.title, "status": clip.status, "error": clip.error,
            "video": url(r.video_key) if r else "", "thumbnail": url(r.thumbnail_key) if r else "",
            "approved": current and r.approved, "aspect": clip.aspect, "out_of_date": bool(r) and not current}


@router.get("/library")
def library(db: Session = Depends(get_db)):
    videos = []
    for p in db.query(Project).order_by(Project.id.desc()):
        if not clipper.is_source(p):
            continue
        asset = clipper.video_of(db, p)
        state = clipper.status_of(db, p, asset)
        job = state.pop("job")
        first = db.query(Candidate).filter_by(project_id=p.id).first()
        record = asset and workflow.current_rights(db, asset.id)
        videos.append({"story_id": p.id, "title": asset.title if asset else p.title, "imported": p.created_at,
                       "thumbnail": url(asset.thumbnail_key) if asset else (first.thumbnail_url if first else ""),
                       "duration": asset.duration if asset else None,
                       "source": (record.provider if record else first.provider if first else "") or "upload",
                       "progress": job.progress if job and job.status == "running" else None,
                       "error": job.error if job and job.status == "failed" else "",
                       "clips": [{"story_id": c.id, "title": c.title} for c in clipper.made_from(db, p)], **state})
    return {"videos": videos, "saved": [candidate_json(c) for c in clipper.saved(db)],
            "categories": list(clipper.CATEGORIES), "scenes": list(clipper.SCENES)}


class Find(BaseModel):
    text: str = Field("", max_length=100)
    field: str = "title"
    category: str = "any"
    scene: str = ""
    full_length: bool = True


@router.post("/search")
def search(body: Find, db: Session = Depends(get_db)):
    out = clipper.search(db, body.text, field=body.field, category=body.category, scene=body.scene, full_length=body.full_length)
    by_id = {c.id: c for c in db.query(Candidate).filter(Candidate.id.in_(out["results"]))}
    return {**out, "results": [candidate_json(by_id[i]) for i in out["results"]]}


class Address(BaseModel):
    url: str = Field(min_length=8, max_length=500)


@router.post("/url")
def from_url(body: Address, db: Session = Depends(get_db)):
    return candidate_json(clipper.look_up(db, body.url))


class Keep(BaseModel):
    keep: bool = True


@router.post("/found/{cid}/save")
def save(cid: int, body: Keep, db: Session = Depends(get_db)):
    clipper.save(db, cid, body.keep)
    return {}


class Checked(BaseModel):
    checked_source: bool = False


@router.post("/found/{cid}/import")
def import_found(cid: int, body: Checked, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return clipper.import_found(db, cid, user, checked_source=body.checked_source)


class NewSource(BaseModel):
    title: str = Field("", max_length=200)
    asset_id: int | None = None


@router.post("/videos")
def new_video(body: NewSource, db: Session = Depends(get_db)):
    """A place for an upload, or for a video already in the footage library."""
    p = clipper.add_existing(db, body.asset_id) if body.asset_id else clipper.new_source(db, body.title)
    return {"story_id": p.id}


@router.post("/videos/{pid}/analyse")
def analyse(pid: int, db: Session = Depends(get_db)):
    return job_json(clipper.request_analysis(db, clipper.source_project(db, pid)))


@router.get("/videos/{pid}")
def video(pid: int, db: Session = Depends(get_db)):
    p = clipper.source_project(db, pid)
    asset = clipper.video_of(db, p)
    state = clipper.status_of(db, p, asset)
    job = state.pop("job")
    items = review.views(db, clipper.read_suggestions(asset)) if asset else []
    # played through /stream behind the sign-in: the page is given no signed link to the file
    shown = {k: v for k, v in asset_json(db, asset).items() if k != "url"} if asset else None
    words = clips.read(asset) if asset else None
    return {"story_id": p.id, "title": asset.title if asset else p.title, **state,
            "job": job_json(job) if job else None, "video": shown,
            "suggestions": items, "kinds": detect.KINDS,
            "sentences": clips.sentences(words) if words is not None else None,
            "made": [made_json(db, c) for c in clipper.made_from(db, p)],
            "templates": options.get(db, "clip_captions")["templates"]}


@router.delete("/videos/{pid}")
def delete_video(pid: int, db: Session = Depends(get_db)):
    clipper.delete_video(db, workflow.project(db, pid))
    return {}


@router.delete("/clips/{pid}")
def delete_clip(pid: int, db: Session = Depends(get_db)):
    clipper.delete_clip(db, workflow.project(db, pid))
    return {}


class MoreMoments(BaseModel):
    shortest: float | None = None
    longest: float | None = None


def _asset(db: Session, pid: int):
    asset = clipper.video_of(db, clipper.source_project(db, pid))
    if asset is None:
        raise StudioError("import a video first")
    return asset


@router.post("/videos/{pid}/more")
def more(pid: int, body: MoreMoments, db: Session = Depends(get_db)):
    return {"added": len(clipper.more(db, _asset(db, pid), shortest=body.shortest, longest=body.longest))}


@router.get("/videos/{pid}/playback")
def playable(pid: int, db: Session = Depends(get_db)):
    return playback.check(_asset(db, pid))


@router.get("/videos/{pid}/stream")
def stream(pid: int, byte_range: str | None = Header(None, alias="Range"), db: Session = Depends(get_db)):
    return playback.stream(_asset(db, pid), byte_range)


class Review(BaseModel):
    start: float | None = None      # review.check_cut refuses NaN and infinity: echoing them back in a 422 fails
    end: float | None = None
    reset: bool = False
    status: str | None = None
    caption: str | None = Field(None, max_length=80)
    hook: str | None = Field(None, max_length=80)
    template: str | None = Field(None, max_length=40)


@router.post("/videos/{pid}/suggestions/{sid}")
def review_moment(pid: int, sid: str, body: Review, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return review.update(db, _asset(db, pid), sid, user, **body.model_dump())


class Shape(BaseModel):
    aspect: str = "1:1"


@router.post("/videos/{pid}/suggestions/{sid}/edit")
def edit_moment(pid: int, sid: str, body: Shape, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return review.open_in_editor(db, clipper.source_project(db, pid), sid, user, aspect=body.aspect)


# ---- caption templates ---------------------------------------------------------------------------------------------

class Template(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=80)
    font: str = "sans"
    size: int = 68
    color: str = "#FFFFFF"
    position: float = 0.12


class Templates(BaseModel):
    templates: list[Template] = Field(max_length=40)


@router.get("/templates")
def templates(db: Session = Depends(get_db)):
    return {**options.get(db, "clip_captions"), "fonts": captions.FONTS, "looks": captions.LOOKS}


@router.put("/templates")
def save_templates(body: Templates, db: Session = Depends(get_db)):
    clean = [{"name": t.name.strip(), "text": t.text.strip(), **captions.look("top", t.model_dump())} for t in body.templates]
    return options.put(db, "clip_captions", {"templates": clean})


# ---- subtitles of a clip -------------------------------------------------------------------------------------------

@router.get("/stories/{pid}/subtitles")
def subtitles(pid: int, clip: str, db: Session = Depends(get_db)):
    """The subtitle lines of one clip on a timeline: the owner's own, or as heard. Times are seconds in the file."""
    p = workflow.project(db, pid)
    c = next((c for c in timeline.current(db, p)["clips"] if c["id"] == clip), None)
    if c is None:
        raise StudioError("that clip is not on the timeline")
    asset, _ = workflow.require_usable(db, c["asset_id"])
    words = clips.read(asset)
    state = service.summary(db, p, clip)["state"]      # "unverified": the words as first heard, which nobody has checked
    if c.get("subs") is not None:
        return {"lines": c["subs"], "edited": True, "heard": words is not None, "state": state}
    size = {**options.get(db, "edit"), **(p.edit or {})}["caption_words"]
    inside = [w for w in words or [] if c["in"] <= (w["start"] + w["end"]) / 2 < c["out"]]
    return {"lines": [{"start": g[0]["start"], "end": max(g[-1]["end"], g[0]["start"] + 0.1), "text": " ".join(w["word"] for w in g)}
                      for g in captions.lines_of(inside, size)], "edited": False, "heard": words is not None, "state": state}
