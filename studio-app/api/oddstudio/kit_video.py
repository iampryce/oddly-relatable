"""Kit studio (docs/kit-dashboard-integration-spec.md): a story JSON -> previews and finished videos with studio-app/kit/build.py.
Free: no provider is called.

A project holds numbered story versions (never edited in place). A render is one version in one format:
  preview  small, 12 fps, about a minute            job `kit_preview`, queue "preview" (its own worker, so it never waits behind a final)
  final    full size, several minutes               job `kit_final`,   queue "blender" (one at a time); only after a preview of that version
Artifacts: kit/project<id>/v<n>/<preview|final>_<format>_<render id>.mp4. Intermediate frames are removed when a job ends.
API under /api/kit.
"""
from __future__ import annotations

import importlib.util
import json
import shutil

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .auth import current_user
from .config import REPO_ROOT
from .db import get_db
from .models import Job, KitProject, KitRenderJob, KitStoryVersion, MusicTrack, now
from .queue import enqueue
from .storage import storage
from .tasks import Ctx, task

SAMPLE = "video1_v5walk.json"
KINDS = {"preview": "kit_preview", "final": "kit_final"}


def kit_dir():
    return REPO_ROOT / "studio-app" / "kit"


def kit_build_module():
    """studio-app/kit/build.py, loaded by path (the kit is a folder of scripts, not a package)."""
    spec = importlib.util.spec_from_file_location("oddstudio_kit_build", kit_dir() / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def formats() -> list:
    return list(json.loads((kit_dir() / "formats.json").read_text()))


def sample_story() -> dict:
    return json.loads((kit_dir() / SAMPLE).read_text())


def track_or_none(db: Session, track_id):
    if not track_id:
        return None
    t = db.get(MusicTrack, int(track_id))
    if not t or t.deleted_at or t.claimed:
        raise RuntimeError("that music track cannot be used (missing, removed or claimed): pick another one")
    return t


def version_of(db: Session, project_id: int, n: int) -> KitStoryVersion | None:
    return db.query(KitStoryVersion).filter_by(project_id=project_id, n=n).first()


def _render(ctx: Ctx) -> dict:
    render = ctx.db.get(KitRenderJob, int((ctx.job.payload or {}).get("render_id") or 0))
    version = version_of(ctx.db, render.project_id, render.story_version) if render else None
    if not version:
        raise RuntimeError("this render's story version no longer exists")
    build = kit_build_module()
    build.check(version.story)
    track = track_or_none(ctx.db, (ctx.job.payload or {}).get("music_track_id"))
    work = ctx.folder("kit", f"job{ctx.job.id}")
    st = storage()
    try:
        story_path = work / "story.json"
        story_path.write_text(json.dumps(version.story))
        music = st.get_to_file(track.storage_key, work / "music" / track.storage_key.rsplit("/", 1)[-1]) if track else None
        out = work / "video.mp4"

        def step(line):                                                # the newest build step is the progress the page shows
            ctx.job.progress = {"step": line}
            ctx.log(line)

        info = build.build(story_path, render.format, out, work / "build", music=music, log=step, preview=render.kind == "preview")
        key = f"kit/project{render.project_id}/v{render.story_version}/{render.kind}_{render.format}_{render.id}.mp4"
        st.put_file(key, out, "video/mp4")
        render.artifact_key, render.build_seconds = key, info["build_seconds"]
        ctx.db.commit()
    finally:
        shutil.rmtree(work, ignore_errors=True)                        # frames are rebuildable and large
    return {**info, "key": key, "render_id": render.id, "cost_usd": 0.0}


@task
def kit_preview(ctx: Ctx) -> dict:
    return _render(ctx)


@task
def kit_final(ctx: Ctx) -> dict:
    return _render(ctx)


# ---------------------------------------------------------------- API
router = APIRouter(prefix="/api/kit", dependencies=[Depends(current_user)])


class ProjectIn(BaseModel):
    title: str = ""
    idea: str = ""
    story: dict | None = None              # none: start from the kit's Video 1 story
    channel_id: int | None = None


class RenderIn(BaseModel):
    kind: str = "preview"                  # preview | final
    formats: list[str] | None = None       # none: a preview in the first format, a final in every format
    version: int | None = None             # none: the newest story version
    music_track_id: int | None = None      # a track from the music library; none: the story's own kit track


def _project(db: Session, pid: int) -> KitProject:
    p = db.get(KitProject, pid)
    if not p or p.deleted_at:
        raise HTTPException(404, "this project does not exist")
    return p


def _latest(db: Session, pid: int) -> KitStoryVersion:
    return db.query(KitStoryVersion).filter_by(project_id=pid).order_by(KitStoryVersion.n.desc()).first()


def _render_out(db: Session, r: KitRenderJob) -> dict:
    j = db.get(Job, r.job_id) if r.job_id else None
    status = {"queued": "queued", "running": "running", "succeeded": "done"}.get(j.status, "failed") if j else "failed"
    return {"id": r.id, "version": r.story_version, "kind": r.kind, "format": r.format, "status": status, "step": (j.progress or {}).get("step", "") if j else "",
            "error": (j.error or "") if j and status != "done" else "", "build_seconds": r.build_seconds,
            "url": storage().url(r.artifact_key) if r.artifact_key else "", "created_at": r.created_at.isoformat() if r.created_at else ""}


def _renders(db: Session, pid: int) -> list:
    return [_render_out(db, r) for r in db.query(KitRenderJob).filter_by(project_id=pid).order_by(KitRenderJob.id.desc()).limit(40)]


def _project_out(db: Session, p: KitProject) -> dict:
    v = _latest(db, p.id)
    beats = (v.story or {}).get("beats") or []
    return {"id": p.id, "title": p.title, "idea": p.idea, "set": p.set_name, "formats": p.formats, "version": v.n, "story": v.story,
            "seconds": sum(b.get("seconds", 0) for b in beats), "beats": len(beats), "renders": _renders(db, p.id)}


@router.get("/sample")
def sample():
    return {"story": sample_story(), "formats": formats(), "cost_usd": 0.0}


@router.get("/projects")
def projects(db: Session = Depends(get_db)):
    out = []
    for p in db.query(KitProject).filter(KitProject.deleted_at.is_(None)).order_by(KitProject.id.desc()).limit(50):
        done = db.query(KitRenderJob).filter(KitRenderJob.project_id == p.id, KitRenderJob.artifact_key != "").count()
        out.append({"id": p.id, "title": p.title, "version": _latest(db, p.id).n, "videos": done})
    return {"projects": out}


@router.post("/projects")
def create(body: ProjectIn, db: Session = Depends(get_db)):
    story = body.story or sample_story()
    try:
        kit_build_module().check(story)
    except RuntimeError as e:
        raise HTTPException(422, str(e))
    title = (body.title.strip() or str(story.get("title") or "Untitled"))[:200]
    p = KitProject(title=title, idea=body.idea.strip() or str(story.get("idea") or ""), channel_id=body.channel_id,
                   set_name=str(story.get("set") or "plain")[:60], formats=formats())
    db.add(p)
    db.flush()
    db.add(KitStoryVersion(project_id=p.id, n=1, story=story, author="user", note="Started from the Video 1 story" if not body.story else "Story given"))
    db.commit()
    return _project_out(db, p)


@router.get("/projects/{pid}")
def project(pid: int, db: Session = Depends(get_db)):
    return _project_out(db, _project(db, pid))


@router.post("/projects/{pid}/render")
def render(pid: int, body: RenderIn, db: Session = Depends(get_db)):
    p = _project(db, pid)
    if body.kind not in KINDS:
        raise HTTPException(422, "kind must be preview or final")
    v = version_of(db, pid, body.version) if body.version else _latest(db, pid)
    if not v:
        raise HTTPException(404, "that story version does not exist")
    todo = body.formats or (formats()[:1] if body.kind == "preview" else formats())
    if not todo or any(f not in formats() for f in todo):
        raise HTTPException(422, f"unknown format: choose from {', '.join(formats())}")
    try:
        kit_build_module().check(v.story)
        track_or_none(db, body.music_track_id)
    except RuntimeError as e:
        raise HTTPException(422, str(e))
    mine = db.query(KitRenderJob).filter_by(project_id=pid, story_version=v.n)
    if body.kind == "final" and not mine.filter(KitRenderJob.kind == "preview", KitRenderJob.artifact_key != "").first():
        raise HTTPException(409, "make a preview of this version first, then render the final")
    busy = {(r.kind, r.format) for r in mine if r.job_id and (j := db.get(Job, r.job_id)) and j.status in ("queued", "running")}
    started = []
    for fmt in todo:
        if (body.kind, fmt) in busy:
            raise HTTPException(409, f"a {body.kind} of this version in {fmt} is already being made")
        r = KitRenderJob(project_id=pid, story_version=v.n, kind=body.kind, format=fmt)
        db.add(r)
        db.flush()
        job = enqueue(db, KINDS[body.kind], payload={"render_id": r.id, "music_track_id": body.music_track_id})
        r.job_id = job.id
        db.commit()
        started.append(_render_out(db, r))
    p.updated_at = now()
    db.commit()
    return {"renders": started, "cost_usd": 0.0}


@router.get("/projects/{pid}/jobs")
def jobs(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    return {"renders": _renders(db, pid)}


@router.get("/projects/{pid}/artifacts")
def artifacts(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    return {"artifacts": [r for r in _renders(db, pid) if r["url"]]}
