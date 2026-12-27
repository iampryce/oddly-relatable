"""The dashboard's routes. Rules live in workflow.py; these only read, validate and call it."""
from __future__ import annotations

from urllib.parse import urlsplit

import mimetypes
import re
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import ConfigDict, BaseModel, Field
from sqlalchemy.orm import Session

from . import assets, branding_service, clipper, clips, discovery, editor, formats, moments, net, options, playback, providers, rights, secrets_store, timeline, usage, voice, workflow, youtube
from .agents import publisher, research, writer
from .auth import current_user
from .config import get_settings
from .db import get_db
from .errors import StudioError
from .models import (ApiUsage, Asset, Candidate, Event, Job, McpOperation, Project, ProjectAsset, Publication, Render, Timeline, TimelineRevision,
                     ResearchSession, ScriptRevision,
                     OAuthRecord)
from .queue import enqueue
from .storage import storage

router = APIRouter()


def url(key: str) -> str:
    return storage().url(key) if key else ""


def row(obj, *names) -> dict:
    return {n: getattr(obj, n) for n in names}


def job_json(j: Job, titles: dict | None = None) -> dict:
    return {**row(j, "id", "kind", "project_id", "status", "progress", "error", "log", "created_at", "finished_at"),
            "story": (titles or {}).get(j.project_id, "")}


def candidate_json(c: Candidate) -> dict:
    p = providers.ALL.get(c.provider)
    downloads = bool(p) and rights.downloadable(p.downloads, c.license_name)
    permitted = bool((c.permission or {}).get("confirmed_by"))
    gate = rights.acquisition(p.name if p else c.provider, bool(p) and p.downloads, c.rights, c.license_name, permitted)
    return {**row(c, "id", "project_id", "provider", "title", "description", "creator", "source_url", "thumbnail_url",
                  "preview_url", "duration", "width", "height", "license_name", "license_url", "rights", "score", "reason", "status",
                  "permission"),
            "downloads": downloads, "acquisition": gate, "source_type": p.kind if p else ""}


def asset_json(db: Session, a: Asset) -> dict:
    r = workflow.current_rights(db, a.id)
    return {**row(a, "id", "kind", "title", "duration", "width", "height", "has_audio", "size_bytes", "sha256", "created_at", "analysis"),
            "url": url(a.storage_key), "thumbnail": url(a.thumbnail_key),
            "origin": "original" if r and r.status == "own" else "sourced",
            "rights": row(r, "status", "provider", "source_url", "creator", "license_name", "license_url", "commercial_use",
                          "modification", "share_alike", "attribution", "restrictions", "evidence", "confirmed_by",
                          "created_at") if r else None}


def render_json(db: Session, r: Render, p: Project) -> dict:
    return {**row(r, "id", "script_version", "duration", "credits", "share_alike", "approved", "created_at"),
            "url": url(r.video_key), "thumbnail": url(r.thumbnail_key), "current": workflow.is_current(db, p, r)}


def project_json(db: Session, p: Project) -> dict:
    workflow.refresh_status(db, p)      # the state is derived from what exists, so it is never stale
    thumb = db.query(Asset.thumbnail_key).join(ProjectAsset, ProjectAsset.asset_id == Asset.id) \
        .filter(ProjectAsset.project_id == p.id, Asset.thumbnail_key != "").first()
    render = workflow.latest_render(db, p)
    fmt = formats.get(p.content_format)
    return {**row(p, "id", "title", "prompt", "status", "error", "script_approved", "script_version", "created_at", "updated_at",
                  "content_format", "channel", "target_seconds", "aspect"),
            "format_name": fmt["name"], "original": fmt["kind"] == "original",
            "thumbnail": url(render.thumbnail_key if render else (thumb[0] if thumb else ""))}


# ---- overview ------------------------------------------------------------------------------------------------------

@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    projects = [p for p in db.query(Project).order_by(Project.updated_at.desc()) if not clipper.is_source(p)]
    titles = {p.id: p.title for p in projects}
    counts: dict[str, int] = {}
    for p in projects:
        workflow.refresh_status(db, p)      # or a state saved by an older release shows as unknown
        counts[p.status] = counts.get(p.status, 0) + 1
    return {"counts": counts, "stories": [project_json(db, p) for p in projects[:6]],
            "media": db.query(Asset).count(), "published": db.query(Publication).filter(Publication.video_id != "").count(),
            "spend": round(usage.month_spend(db), 4), "limit": options.get(db, "spending")["monthly_limit_usd"],
            "claude": [row(o, "id", "tool", "project_id", "ok", "error", "created_at")
                       for o in db.query(McpOperation).order_by(McpOperation.id.desc()).limit(20)],
            "jobs": [job_json(j, titles) for j in db.query(Job).order_by(Job.id.desc()).limit(8)],
            "events": [row(e, "id", "project_id", "message", "created_at")
                       for e in db.query(Event).order_by(Event.id.desc()).limit(12)]}


# ---- stories -------------------------------------------------------------------------------------------------------

@router.get("/stories")
def stories(db: Session = Depends(get_db)):
    return [project_json(db, p) for p in db.query(Project).order_by(Project.updated_at.desc()) if not clipper.is_source(p)]


@router.get("/formats")
def content_formats(db: Session = Depends(get_db)):
    used = [c for (c,) in db.query(Project.channel).distinct() if c]
    return {"formats": [{"key": k, **{f: v[f] for f in ("name", "about", "kind")}} for k, v in formats.FORMATS.items()],
            "aspects": list(formats.ASPECTS), "channels": sorted({*used, "Kids Animation", "Action Animation"})}


class NewStory(BaseModel):
    model_config = ConfigDict(extra="forbid")      # a misnamed setting must not be silently replaced by a default
    title: str = ""
    prompt: str = ""
    content_format: str = formats.DEFAULT
    channel: str = ""
    target_seconds: int | None = None
    aspect: str = "9:16"
    branding_kit_id: int | None = None      # None: no kit. The page suggests the channel's own kit; it is never applied unasked


@router.post("/stories")
def new_story(body: NewStory, db: Session = Depends(get_db), user: str = Depends(current_user)):
    if not (body.title.strip() or body.prompt.strip()):
        raise StudioError("describe the story first")
    p = workflow.create_project(
        db, body.title, body.prompt, content_format=body.content_format, channel=body.channel,
        target_seconds=body.target_seconds, aspect=body.aspect)
    if body.branding_kit_id is not None:
        branding_service.apply(db, p, body.branding_kit_id, user)
    return project_json(db, p)


class StorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content_format: str | None = None
    channel: str | None = None
    target_seconds: int | None = None
    aspect: str | None = None


@router.patch("/stories/{pid}/settings")
def story_settings(pid: int, body: StorySettings, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = workflow.project(db, pid)
    workflow.update_settings(db, p, user, **body.model_dump())
    return project_json(db, p)


@router.get("/stories/{pid}")
def story(pid: int, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    footage = db.query(Asset).join(ProjectAsset, ProjectAsset.asset_id == Asset.id).filter(ProjectAsset.project_id == pid) \
        .order_by(Asset.id).all()
    vo = p.voiceover or {}
    clips = []
    for i, mark in enumerate(vo.get("scenes", [])):
        c = vo["clips"].get(mark) if mark else None
        clips.append({"scene": i + 1, "url": url(c["key"]), "seconds": c["seconds"], "text": c["text"]} if c else None)
    render = workflow.latest_render(db, p)
    return {**project_json(db, p), "script": p.script, "edit": p.edit, "branding": branding_service.story_view(db, p),
            "has_narration": any(s.get("narration") for s in p.script.get("scenes", [])),
            "research": [row(x, "id", "queries", "providers", "errors", "added", "initiated_by", "created_at")
                         for x in db.query(ResearchSession).filter_by(project_id=pid).order_by(ResearchSession.id.desc()).limit(10)],
            "voiceover": {"current": bool(vo) and vo.get("script_version") == p.script_version, "provider": vo.get("provider", ""),
                          "clips": clips},
            "youtube": p.youtube, "footage": [asset_json(db, a) for a in footage],
            # the last search: what each source did, and its results in order ("research" above is the history)
            "search": {k: (p.research or {}).get(k, empty) for k, empty in (("report", []), ("latest", []), ("errors", {}))},
            "candidates": [candidate_json(c) for c in db.query(Candidate).filter_by(project_id=pid).order_by(Candidate.score.desc())
                           if discovery.shown(c)],
            "scene_plan": (p.research or {}).get("scene_plan", []),
            "render": render_json(db, render, p) if render else None, "timeline_revision": timeline.revision(db, p),
            "publications": [row(x, "id", "status", "privacy", "publish_at", "video_id", "error", "approved_by", "created_at")
                             for x in db.query(Publication).filter_by(project_id=pid).order_by(Publication.id.desc())],
            "jobs": [job_json(j) for j in db.query(Job).filter_by(project_id=pid).order_by(Job.id.desc()).limit(10)],
            "events": [row(e, "id", "message", "created_at")
                       for e in db.query(Event).filter_by(project_id=pid).order_by(Event.id.desc()).limit(30)]}


@router.delete("/stories/{pid}")
def delete_story(pid: int, db: Session = Depends(get_db)):
    """Removes the story; media and its rights records stay in the library."""
    p = workflow.project(db, pid)
    if db.query(Publication).filter_by(project_id=pid).count():
        raise StudioError("a published story is kept as a record and cannot be deleted")
    db.query(ProjectAsset).filter_by(project_id=pid).delete()
    for model in (Candidate, Render, Job, ResearchSession, ScriptRevision, Timeline, TimelineRevision):
        db.query(model).filter_by(project_id=pid).delete()
    db.delete(p)
    db.commit()
    return {}


class Search(BaseModel):
    queries: list[str] = []
    providers: list[str] | None = None


@router.post("/stories/{pid}/search")
def search(pid: int, body: Search, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    queries = body.queries or research.queries_for(p.prompt or p.title)
    return research.search(db, p, queries, body.providers)


class Approval(BaseModel):
    checked_source: bool = False


class Permission(BaseModel):
    granted_by: str
    evidence: str


@router.post("/candidates/{cid}/permission")
def add_permission(cid: int, body: Permission, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.register_permission(db, cid, body.granted_by, body.evidence, user, confirmed=True)
    return {}


@router.post("/candidates/{cid}/permission/confirm")
def confirm_permission(cid: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.confirm_permission(db, cid, user)
    return {}


@router.post("/candidates/{cid}/approve")
def approve_candidate(cid: int, body: Approval, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return job_json(workflow.approve_candidate(db, cid, user, checked_source=body.checked_source))


@router.post("/stories/{pid}/search-scenes")
def search_scenes(pid: int, db: Session = Depends(get_db)):
    """Footage for each scene of the script (or for the idea, before there is one)."""
    p = workflow.project(db, pid)
    plan = discovery.auto_plan(p.prompt or p.title, p.script.get("scenes", []), p.content_format)
    return research.search_scenes(db, p, plan)


class More(BaseModel):
    scene: int | None = None


@router.post("/stories/{pid}/search-more")
def search_more(pid: int, body: More, db: Session = Depends(get_db)):
    """Further results when none of those shown will do."""
    return research.more(db, workflow.project(db, pid), body.scene)


@router.post("/candidates/{cid}/reject")
def reject_candidate(cid: int, db: Session = Depends(get_db)):
    c = db.get(Candidate, cid)
    if c is None:
        raise StudioError("candidate not found")
    c.status = "rejected"
    workflow.refresh_status(db, workflow.project(db, c.project_id))
    db.commit()
    return {}


@router.get("/candidates/{cid}/permission-request")
def permission_request(cid: int, db: Session = Depends(get_db)):
    c = db.get(Candidate, cid)
    if c is None:
        raise StudioError("candidate not found")
    return {"text": rights.permission_request(c.title, c.creator, c.source_url, options.get(db, "brand")["name"])}


@router.post("/stories/{pid}/assets/{aid}")
def add_asset_to_story(pid: int, aid: int, db: Session = Depends(get_db)):
    workflow.project(db, pid)
    workflow.require_usable(db, aid)
    workflow.link_asset(db, pid, aid)
    workflow.refresh_status(db, workflow.project(db, pid))
    db.commit()
    return {}


@router.post("/stories/{pid}/script/outline")
def outline_script(pid: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = workflow.project(db, pid)
    workflow.save_script(db, p, writer.outline_from_footage(db, p), user)
    return {}


class Script(BaseModel):
    title: str = ""
    scenes: list[dict]
    claims_to_check: list[str] = []


@router.put("/stories/{pid}/script")
def put_script(pid: int, body: Script, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.save_script(db, workflow.project(db, pid), body.model_dump(), user)
    return {}


class Version(BaseModel):
    version: int


@router.post("/stories/{pid}/script/approve")
def approve_script(pid: int, body: Version, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.approve_script(db, workflow.project(db, pid), user, body.version)
    return {}


class Edit(BaseModel):
    voice: dict = {}
    fit: str | None = None
    captions: bool | None = None
    caption_words: int | None = Field(None, ge=1, le=6)
    original_audio_volume: float | None = Field(None, ge=0, le=1)
    music_volume: float | None = Field(None, ge=0, le=1)
    music_asset_id: int | None = None
    intro_text: str | None = Field(None, max_length=80)


@router.put("/stories/{pid}/edit")
def put_edit(pid: int, body: Edit, db: Session = Depends(get_db)):
    return workflow.set_edit(db, workflow.project(db, pid), body.model_dump(exclude_unset=True))


def timeline_json(db: Session, p: Project) -> dict:
    data = timeline.current(db, p)
    saved = timeline.row(db, p)
    vo = p.voiceover or {}
    preview = db.query(Job).filter_by(project_id=p.id, kind="preview").order_by(Job.id.desc()).first()
    render = workflow.latest_render(db, p)
    return {**timeline.layout(p, data), "revision": saved.revision if saved else 0, "muted": data.get("muted", []),
            "fit": data.get("fit") or (p.edit or {}).get("fit") or options.get(db, "edit")["fit"],
            "captions": data["captions"] if data.get("captions") is not None else (p.edit or {}).get("captions", options.get(db, "edit")["captions"]),
            "needs_voice": timeline.needs_voice(p, data), "look": data.get("look", {}), "hook": data.get("hook", ""),
            **{k: data.get(k) for k in ("headline", "caption_words", "intro_text", "outro_text")},
            "script_changed": bool(saved) and data.get("script_version") != p.script_version,
            "title": p.title, "aspect": p.aspect, "script_version": p.script_version, "script_approved": p.script_approved,
            "has_script": bool(p.script.get("scenes")),
            "has_narration": any(s.get("narration") for s in p.script.get("scenes", [])),
            "voice_current": bool(vo) and vo.get("script_version") == p.script_version,
            "footage": [asset_json(db, a) for a in writer.footage(db, p)],
            "preview": preview and {"status": preview.status, "progress": preview.progress, "error": preview.error,
                                    "url": url(preview.result.get("video_key", "")), "notes": preview.result.get("notes", []),
                                    "current": preview.payload.get("revision") == (saved.revision if saved else 0)
                                    and preview.payload.get("script") == p.script_version and preview.payload.get("edit") == (p.edit or {})},
            "render": render_json(db, render, p) if render else None,
            "jobs": [job_json(j) for j in db.query(Job).filter_by(project_id=p.id).order_by(Job.id.desc()).limit(3)]}


@router.get("/stories/{pid}/timeline")
def get_timeline(pid: int, db: Session = Depends(get_db)):
    return timeline_json(db, workflow.project(db, pid))


class TimelineSave(BaseModel):
    revision: int
    clips: list[dict]
    muted: list[int] = []
    fit: str | None = None
    captions: bool | None = None
    look: dict | None = None
    hook: str = ""
    headline: dict | None = None
    caption_words: int | None = None
    intro_text: str | None = None
    outro_text: str | None = None


@router.get("/stories/{pid}/footage/{asset_id}/stream")
def stream_footage(pid: int, asset_id: int, request: Request, db: Session = Depends(get_db)):
    """A story's footage in byte ranges, behind the sign-in: where the connector's preview links lead."""
    return playback.stream(editor.source(db, pid, asset_id), request.headers.get("range"))


@router.put("/stories/{pid}/timeline")
def put_timeline(pid: int, body: TimelineSave, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = workflow.project(db, pid)
    timeline.save(db, p, body.model_dump(exclude={"revision"}), body.revision, user)
    workflow.refresh_status(db, p)      # an earlier render is out of date from now
    db.commit()
    return timeline_json(db, p)


class Revision(BaseModel):
    revision: int


@router.post("/stories/{pid}/timeline/rebuild")
def rebuild_timeline(pid: int, body: Revision, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Start again from the script's clips. The edits replaced stay in the saved revisions."""
    p = workflow.project(db, pid)
    timeline.save(db, p, timeline.from_script(p), body.revision, user)
    workflow.refresh_status(db, p)
    db.commit()
    return timeline_json(db, p)


@router.post("/stories/{pid}/timeline/preview")
def preview_timeline(pid: int, db: Session = Depends(get_db)):
    return job_json(workflow.request_preview(db, workflow.project(db, pid)))


@router.post("/stories/{pid}/voiceover")
def make_voiceover(pid: int, db: Session = Depends(get_db)):
    return job_json(workflow.request_voiceover(db, workflow.project(db, pid)))


@router.post("/stories/{pid}/render")
def make_render(pid: int, db: Session = Depends(get_db)):
    return job_json(workflow.request_render(db, workflow.project(db, pid)))


class RenderId(BaseModel):
    render_id: int


@router.post("/stories/{pid}/render/approve")
def approve_render(pid: int, body: RenderId, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.approve_render(db, workflow.project(db, pid), user, body.render_id)
    return {}


@router.post("/stories/{pid}/youtube/draft")
def draft_youtube(pid: int, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    p.youtube = publisher.compose(p, workflow.latest_render(db, p))
    db.commit()
    return p.youtube


class Metadata(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str = Field("", max_length=5000)
    hashtags: list[str] = []
    thumbnail_text: str = Field("", max_length=60)


@router.put("/stories/{pid}/youtube")
def put_youtube(pid: int, body: Metadata, db: Session = Depends(get_db)):
    workflow.set_youtube(db, workflow.project(db, pid), body.model_dump())
    return {}


class PostedByHand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    link: str = Field("", max_length=500)


@router.post("/stories/{pid}/published")
def mark_published(pid: int, body: PostedByHand, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The owner posted it themselves: record that, so the video shows as published."""
    pub = workflow.mark_published(db, workflow.project(db, pid), user, body.link)
    return row(pub, "id", "status", "video_id")


@router.delete("/stories/{pid}/published/{pub_id}")
def unmark_published(pid: int, pub_id: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.unmark_published(db, workflow.project(db, pid), user, pub_id)
    return {}


class Publish(BaseModel):
    render_id: int
    privacy: str = "private"
    publish_at: str = ""
    confirm: bool = False


@router.post("/stories/{pid}/publish")
def publish(pid: int, body: Publish, db: Session = Depends(get_db), user: str = Depends(current_user)):
    if not youtube.configured():
        raise StudioError("YouTube is awaiting credentials (Settings). Download the video and upload it by hand meanwhile.")
    pub = workflow.publish(db, workflow.project(db, pid), user, **body.model_dump())
    return row(pub, "id", "status")


# ---- jobs ----------------------------------------------------------------------------------------------------------

@router.get("/jobs")
def jobs(db: Session = Depends(get_db)):
    titles = dict(db.query(Project.id, Project.title).all())
    return [job_json(j, titles) for j in db.query(Job).order_by(Job.id.desc()).limit(60)]


@router.post("/jobs/{jid}/cancel")
def cancel(jid: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return {"status": workflow.cancel_job(db, jid, user)}


@router.post("/jobs/{jid}/retry")
def retry(jid: int, db: Session = Depends(get_db)):
    j = db.get(Job, jid)
    if j is None or j.status not in ("failed", "cancelled"):
        raise StudioError("only a failed or cancelled job can be retried")
    return job_json(enqueue(db, j.kind, project_id=j.project_id, payload=j.payload))


# ---- moments from long videos ----------------------------------------------------------------------------------------

@router.get("/films")
def films(q: str = ""):
    with net.client() as http:
        return moments.films(http, q[:100])


class Film(BaseModel):
    identifier: str = Field(pattern=moments.IDENTIFIER.pattern)
    checked: bool = False


@router.post("/stories/{pid}/films")
def add_film(pid: int, body: Film, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.project(db, pid)
    return job_json(enqueue(db, "film", project_id=pid, payload={"identifier": body.identifier, "user": user}))


@router.get("/stories/{pid}/moments")
def list_moments(pid: int, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    videos = [{"id": a.id, "title": a.title, "duration": a.duration, "url": url(a.storage_key),
               "shots": None if (found := moments.read(a)) is None else
               [{"n": s["n"], "start": s["start"], "end": s["end"], "move": s["move"], "picture": url(s["picture"])} for s in found]}
              for a in moments.long_videos(db, p)]
    jobs = db.query(Job).filter(Job.project_id == pid, Job.kind.in_(["film", "shots"])).order_by(Job.id.desc()).limit(3)
    return {"title": p.title, "videos": videos, "jobs": [job_json(j) for j in jobs],
            "clips": len(timeline.current(db, p)["clips"])}


class Cut(BaseModel):
    asset_id: int


@router.post("/stories/{pid}/moments/cut")
def cut_moments(pid: int, body: Cut, db: Session = Depends(get_db)):
    if body.asset_id not in [a.id for a in moments.long_videos(db, workflow.project(db, pid))]:
        raise StudioError("choose a long video that is part of this story")
    return job_json(enqueue(db, "shots", project_id=pid, payload={"asset_id": body.asset_id}))


class Picked(BaseModel):
    asset_id: int
    shots: list[int] = Field(min_length=1, max_length=40)


@router.post("/stories/{pid}/moments")
def add_moments(pid: int, body: Picked, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return {"added": moments.add(db, workflow.project(db, pid), body.asset_id, body.shots, user)}


# ---- clipping ------------------------------------------------------------------------------------------------------

@router.get("/stories/{pid}/clips")
def list_clips(pid: int, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    videos = []
    for a in writer.footage(db, p):
        if a.kind == "footage" and a.has_audio and (a.duration or 0) >= clips.MIN_SECONDS:
            words = clips.read(a)
            videos.append({"id": a.id, "title": a.title, "duration": a.duration, "url": url(a.storage_key),
                           "sentences": None if words is None else clips.sentences(words)})
    made = []
    for sid in reversed((p.research or {}).get("clips", [])):
        clip = db.get(Project, sid)
        if clip is None:        # deleted since
            continue
        workflow.refresh_status(db, clip)
        r = workflow.latest_render(db, clip)
        made.append({"story_id": clip.id, "title": clip.title, "status": clip.status, "error": clip.error,
                     "video": url(r.video_key) if r else "", "thumbnail": url(r.thumbnail_key) if r else "",
                     "approved": bool(r and r.approved)})
    jobs = db.query(Job).filter(Job.project_id == pid, Job.kind == "transcribe").order_by(Job.id.desc()).limit(1)
    return {"title": p.title, "videos": videos, "made": made, "jobs": [job_json(j) for j in jobs]}


class Speech(BaseModel):
    asset_id: int


@router.post("/stories/{pid}/speech")
def read_speech(pid: int, body: Speech, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    if body.asset_id not in {a.id for a in writer.footage(db, p)}:
        raise StudioError("that video is not part of this story")
    clips.source(db, body.asset_id)
    return job_json(enqueue(db, "transcribe", project_id=pid, payload={"asset_id": body.asset_id}))


class Passage(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    title: str = Field("", max_length=200)
    headline: str = Field("", max_length=80)
    aspect: str = "9:16"


class Passages(BaseModel):
    asset_id: int
    clips: list[Passage] = Field(min_length=1, max_length=10)


@router.post("/stories/{pid}/clips")
def make_clips(pid: int, body: Passages, db: Session = Depends(get_db), user: str = Depends(current_user)):
    p = workflow.project(db, pid)
    if body.asset_id not in {a.id for a in writer.footage(db, p)}:
        raise StudioError("that video is not part of this story")
    return {"clips": clips.make(db, p, body.asset_id, [c.model_dump() for c in body.clips], user)}


# ---- media library -------------------------------------------------------------------------------------------------

@router.get("/assets")
def list_assets(db: Session = Depends(get_db)):
    return [asset_json(db, a) for a in db.query(Asset).order_by(Asset.id.desc())]


# licence name -> (provider whose rules apply, the only site the original link may be on, the licence's page)
STOCK_LICENCES = {"Pexels License": ("pexels", "pexels.com", "https://www.pexels.com/license/"),
                  "Pixabay Content License": ("pixabay", "pixabay.com", "https://pixabay.com/service/license-summary/")}


def _terms(db: Session, *, title: str, basis: str, kind: str, creator: str, source_url: str, license_name: str, license_url: str,
           evidence: str, project_id: int | None, candidate_id: int | None, confirm: bool) -> dict:
    """The rules for importing a file, checked before any of it is sent. Returns what the rights record is made from."""
    if kind not in ("footage", "music", "sfx"):
        raise StudioError("kind must be footage, music or sfx")
    if basis == "unrecorded":
        if kind != "footage" or candidate_id:
            raise StudioError("only a video file of your own choosing can be added without saying why you may use it")
        evidence = "Added without recording a licence or permission."
    elif basis not in ("own", "permission", "licensed", "commentary"):
        raise StudioError("say why you may use it: own, permission, licensed, or commentary")
    if basis == "commentary":
        if kind != "footage" or candidate_id:
            raise StudioError("commentary excerpts come from a film file you upload yourself")
        license_name, evidence = "No licence: short excerpts for commentary", "The owner accepted that it may be claimed or blocked."
    if not confirm and basis != "unrecorded":
        raise StudioError("confirm that you have the right to use this file")
    if basis == "permission" and (len(evidence.strip()) < 30 or not creator.strip()):
        raise StudioError("record the creator and who agreed, how and when (at least 30 characters)")
    assessment, provider = None, "manual"
    if basis == "licensed":
        stock = STOCK_LICENCES.get(license_name.strip())
        if stock:       # a stock site: the same rules as a clip found there, and the link must really be that site's
            provider, domain, license_url = stock[0], stock[1], license_url or stock[2]
            host = (urlsplit(source_url.strip()).hostname or "").lower()
            if urlsplit(source_url.strip()).scheme not in ("http", "https") or not (host == domain or host.endswith("." + domain)):
                raise StudioError(f"the original link must be a page on {domain}")
        assessment = rights.assess(provider, license_name, license_url, creator)
        if assessment["status"] != "allowed" or not source_url.strip():
            raise StudioError("a licensed file needs a source link and a licence that allows commercial use and editing "
                              "(CC0, CC BY, CC BY-SA, Public domain, Pexels License or Pixabay Content License)")
    candidate = db.get(Candidate, candidate_id) if candidate_id else None
    if candidate:
        project_id = candidate.project_id or project_id      # one saved in the clipper has no story yet
        source_url, creator = source_url or candidate.source_url, creator or candidate.creator
    if project_id:
        workflow.project(db, project_id)
    return dict(kind=kind, title=title, basis=basis, creator=creator, source_url=source_url, license_name=license_name,
                license_url=license_url, evidence=evidence, assessment=assessment, candidate=candidate, project_id=project_id,
                provider=provider)


async def _import(db: Session, t: dict, path: Path, user: str, staged: str | None = None) -> dict:
    candidate = t["candidate"]
    record = workflow.make_rights(status=t["basis"], confirmed_by=user, provider=candidate.provider if candidate else t.get("provider", "manual"),
                                  source_url=t["source_url"], creator=t["creator"], title=t["title"], license_name=t["license_name"],
                                  license_url=t["license_url"], evidence=t["evidence"], assessment=t["assessment"])
    asset = await run_in_threadpool(assets.store, db, path, kind=t["kind"], title=t["title"], record=record, staged=staged,
                                    metadata={"imported": True, "upload_id": uuid.uuid4().hex,
                                              "description": candidate.description if candidate else ""})
    if candidate:
        candidate.status, candidate.project_id = "approved", t["project_id"]
    if t["project_id"]:
        workflow.link_asset(db, t["project_id"], asset.id)
        workflow.refresh_status(db, workflow.project(db, t["project_id"]))
    db.commit()
    return asset_json(db, asset)


@router.put("/media/upload")
async def upload(request: Request, title: str, basis: str, kind: str = "footage", creator: str = "", source_url: str = "",
                 license_name: str = "", license_url: str = "", evidence: str = "", project_id: int | None = None,
                 candidate_id: int | None = None, confirm: bool = False, db: Session = Depends(get_db),
                 user: str = Depends(current_user)):
    """Import a file. The file is the request body. A video may be added without a reason (`unrecorded`)."""
    t = _terms(db, title=title, basis=basis, kind=kind, creator=creator, source_url=source_url, license_name=license_name,
               license_url=license_url, evidence=evidence, project_id=project_id, candidate_id=candidate_id, confirm=confirm)
    limit = get_settings().max_upload_bytes
    with tempfile.TemporaryDirectory() as tmp:
        path, size = Path(tmp) / "upload", 0
        with open(path, "wb") as f:
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise StudioError(f"the file is larger than {limit >> 20} MB")
                f.write(chunk)
        if not size:
            raise StudioError("the upload was empty")
        return await _import(db, t, path, user)


# ---- uploads straight from the browser to the bucket (S3 storage only) -----------------------------------------------

PART_SIZE = 16 << 20        # S3 wants at least 5 MiB a part (except the last) and at most 10,000 parts
STAGING = re.compile(r"^rf/incoming/[0-9a-f]{32}$")


class Terms(BaseModel):
    """What the ordinary upload sends in its address, plus the file's own name and size."""
    filename: str = Field("", max_length=300)
    size: int = Field(0, ge=0)
    content_type: str = Field("", max_length=100)
    title: str = Field(max_length=500)
    basis: str
    kind: str = "footage"
    creator: str = ""
    source_url: str = ""
    license_name: str = ""
    license_url: str = ""
    evidence: str = ""
    project_id: int | None = None
    candidate_id: int | None = None
    confirm: bool = False

    def checked(self, db: Session) -> dict:
        return _terms(db, title=self.title, basis=self.basis, kind=self.kind, creator=self.creator, source_url=self.source_url,
                      license_name=self.license_name, license_url=self.license_url, evidence=self.evidence,
                      project_id=self.project_id, candidate_id=self.candidate_id, confirm=self.confirm)


class Part(BaseModel):
    number: int = Field(ge=1, le=10000)
    etag: str = Field(min_length=1, max_length=200)


class Finish(Terms):
    key: str
    upload_id: str = Field(max_length=2000)
    parts: list[Part] = Field(min_length=1, max_length=10000)


class Abort(BaseModel):
    key: str
    upload_id: str = Field(max_length=2000)


def _bucket():
    """The S3 storage, or None when files are kept on this server (the browser then uses the ordinary upload)."""
    st = storage()
    return st if st.kind == "s3" else None


def _staging(key: str) -> str:
    if not STAGING.match(key):
        raise StudioError("that is not an upload of this studio")
    return key


@router.post("/media/upload/start")
def upload_start(body: Terms, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Begin an upload that goes from the browser to the bucket in parts. `direct: false`: send the file to the studio instead."""
    st = _bucket()
    if st is None:
        return {"direct": False}
    body.checked(db)
    limit = get_settings().max_upload_bytes
    if not body.size:
        raise StudioError("the file is empty")
    if body.size > limit:
        raise StudioError(f"the file is larger than {limit >> 20} MB")
    part = max(PART_SIZE, -(-body.size // 10000))
    key = f"rf/incoming/{uuid.uuid4().hex}"
    upload_id = st.start_multipart(key, body.content_type or mimetypes.guess_type(body.filename)[0] or "")
    return {"direct": True, "key": key, "upload_id": upload_id, "part_size": part,
            "parts": [{"number": n, "url": st.part_url(key, upload_id, n, 6 * 3600)} for n in range(1, -(-body.size // part) + 1)]}


@router.post("/media/upload/finish")
async def upload_finish(body: Finish, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The parts are in the bucket: put them together, check the file, and make it an asset."""
    st, key = _bucket(), _staging(body.key)
    if st is None:
        raise StudioError("files are not kept in a bucket")
    limit = get_settings().max_upload_bytes
    joined = False
    try:
        t = body.checked(db)
        try:
            await run_in_threadpool(st.finish_multipart, key, body.upload_id, [(x.number, x.etag) for x in body.parts])
        except Exception:
            raise StudioError("the upload did not arrive in full: send the file again")
        joined = True
        if await run_in_threadpool(st.size, key) > limit:
            raise StudioError(f"the file is larger than {limit >> 20} MB")
        with tempfile.TemporaryDirectory() as tmp:
            path = await run_in_threadpool(st.get_to_file, key, Path(tmp) / "upload")
            return await _import(db, t, path, user, staged=key)
    except BaseException:
        try:     # nothing is kept of a file that was refused: the parts that were sent, or the whole once put together
            await run_in_threadpool(st.delete if joined else st.abort_multipart, *((key,) if joined else (key, body.upload_id)))
        except Exception:      # already gone
            pass
        raise


@router.post("/media/upload/abort")
def upload_abort(body: Abort, user: str = Depends(current_user)):
    st = _bucket()
    if st is not None:
        try:
            st.abort_multipart(_staging(body.key), body.upload_id)
        except StudioError:
            raise
        except Exception:      # already finished or gone
            pass
    return {}


@router.post("/assets/{aid}/analyze")
def analyze_asset(aid: int, project_id: int | None = None, db: Session = Depends(get_db)):
    if db.get(Asset, aid) is None:
        raise StudioError("media not found")
    return job_json(enqueue(db, "analyze", project_id=project_id, payload={"asset_id": aid}))


class Reason(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


@router.post("/assets/{aid}/revoke")
def revoke(aid: int, body: Reason, db: Session = Depends(get_db), user: str = Depends(current_user)):
    workflow.revoke(db, aid, user, body.reason)
    return {}


# ---- voiceovers ----------------------------------------------------------------------------------------------------

@router.get("/voices")
def voices(db: Session = Depends(get_db)):
    try:
        eleven, error = voice.elevenlabs_voices(), ""
    except StudioError as e:
        eleven, error = [], str(e)
    return {"settings": options.get(db, "voice"), "piper": voice.piper_voices(), "elevenlabs": eleven, "error": error,
            "elevenlabs_configured": bool(secrets_store.secret("elevenlabs_api_key"))}


class Preview(BaseModel):
    text: str = Field("Hello, I'm Barnaby. Here is a small true story.", max_length=200)
    voice: dict = {}


@router.post("/voices/preview")
def preview(body: Preview, db: Session = Depends(get_db)):
    return {"url": url(workflow.preview_voice(db, body.text, body.voice))}


# ---- scripts and integrations --------------------------------------------------------------------------------------

@router.get("/scripts")
def scripts(db: Session = Depends(get_db)):
    return [{"story_id": p.id, "title": p.title, "status": p.status, "version": p.script_version,
             "approved": p.script_approved, "scenes": [s["narration"] for s in p.script["scenes"]]}
            for p in db.query(Project).order_by(Project.updated_at.desc()) if p.script.get("scenes")]


@router.get("/integrations")
def integrations(db: Session = Depends(get_db)):
    clients = {r.key: r.data.get("client_name") or "Unnamed client" for r in db.query(OAuthRecord).filter_by(kind="client")}
    live = {r.data["client_id"] for r in db.query(OAuthRecord).filter(
        OAuthRecord.kind == "refresh", OAuthRecord.expires_at > int(time.time()))}
    s = get_settings()
    return {"mcp_url": s.mcp_public_url + "/mcp", "mcp_public": s.mcp_public_url.startswith("https://"),
            "password_ready": bool(s.owner_email and s.owner_password_hash),
            "connections": [{"client_id": c, "name": clients.get(c, "Unnamed client")} for c in sorted(live)],
            "providers": providers.status(), "youtube_upload": youtube.configured(),
            "elevenlabs": bool(secrets_store.secret("elevenlabs_api_key")),
            "operations": [row(o, "id", "tool", "project_id", "ok", "error", "milliseconds", "created_at")
                           for o in db.query(McpOperation).order_by(McpOperation.id.desc()).limit(40)]}


@router.post("/integrations/disconnect")
def disconnect(db: Session = Depends(get_db)):
    """Sign every Claude connection out. The next use asks for the owner password again."""
    db.query(OAuthRecord).filter(OAuthRecord.kind.in_(["access", "refresh", "code", "pending"])).delete()
    db.commit()
    return {}


# ---- published, settings -------------------------------------------------------------------------------------------

@router.get("/published")
def published(db: Session = Depends(get_db)):
    out = []
    for pub in db.query(Publication).order_by(Publication.id.desc()):
        p, r = db.get(Project, pub.project_id), db.get(Render, pub.render_id)
        out.append({**row(pub, "id", "status", "privacy", "publish_at", "video_id", "error", "approved_by", "created_at"),
                    "story_id": p.id, "title": p.youtube.get("title", p.title), "thumbnail": url(r.thumbnail_key)})
    return out


@router.get("/settings")
def get_all_settings(db: Session = Depends(get_db)):
    calls = [row(u, "id", "service", "purpose", "cost_usd", "created_at")
             for u in db.query(ApiUsage).order_by(ApiUsage.id.desc()).limit(20)]
    return {"options": {k: options.get(db, k) for k in options.DEFAULTS}, "secrets": secrets_store.presence(db),
            "providers": providers.status(), "youtube_upload": youtube.configured(), "usage": calls,
            "spend": round(usage.month_spend(db), 4), "mcp_url": get_settings().mcp_public_url + "/mcp"}


@router.put("/settings/{section}")
def put_settings(section: str, values: dict, db: Session = Depends(get_db)):
    return options.put(db, section, values)


@router.put("/secrets")
def put_secrets(values: dict[str, str | None], db: Session = Depends(get_db)):
    try:
        return secrets_store.put_secrets(db, values)
    except ValueError as e:
        raise StudioError(str(e))
