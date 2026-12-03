"""The kit video pipeline in the worker: a story JSON -> finished landscape and/or shorts mp4 (studio-app/kit/build.py). Free: no provider is called.

Job `kit_build` (needs bpy, so it runs on the `blender` queue, served by its own container):
  payload {"story": {...}, "formats": ["landscape", "shorts"], "music_track_id": int | null}   (null: the track the story names in the kit, if any)
  result  {"outputs": {format: {key, seconds, width, height, music, build_seconds}}, "cost_usd": 0.0}
Storage keys: kit-video/job<id>/video_<format>.mp4. Intermediate frames are removed when the job ends.
API: /api/explainer/kit (sample story, start a run, read it back).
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
from .models import Job, MusicTrack
from .queue import enqueue
from .storage import storage
from .tasks import Ctx, task

SAMPLE = "video1_v5walk.json"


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


def track_or_none(db: Session, track_id):
    if not track_id:
        return None
    t = db.get(MusicTrack, int(track_id))
    if not t or t.deleted_at or t.claimed:
        raise RuntimeError("that music track cannot be used (missing, removed or claimed): pick another one")
    return t


@task
def kit_build(ctx: Ctx) -> dict:
    p = dict(ctx.job.payload or {})
    build = kit_build_module()
    story = p.get("story")
    build.check(story)
    todo = p.get("formats") or formats()
    track = track_or_none(ctx.db, p.get("music_track_id"))
    work = ctx.folder("kit-video", f"job{ctx.job.id}")
    st = storage()
    outputs = {}
    try:
        story_path = work / "story.json"
        story_path.write_text(json.dumps(story))
        music = st.get_to_file(track.storage_key, work / "music" / (track.storage_key.rsplit("/", 1)[-1])) if track else None
        for i, fmt in enumerate(todo):
            ctx.job.progress = {"done": i, "total": len(todo), "building": fmt}
            ctx.db.commit()
            out = work / f"video_{fmt}.mp4"
            info = build.build(story_path, fmt, out, work / "build", music=music, log=ctx.log)
            key = f"kit-video/job{ctx.job.id}/video_{fmt}.mp4"
            st.put_file(key, out, "video/mp4")
            outputs[fmt] = {**info, "key": key}
        ctx.job.progress = {"done": len(todo), "total": len(todo)}
        ctx.db.commit()
    finally:
        shutil.rmtree(work, ignore_errors=True)                  # frames are rebuildable and large
    return {"outputs": outputs, "cost_usd": 0.0}


router = APIRouter(prefix="/api/explainer/kit", dependencies=[Depends(current_user)])


class RunIn(BaseModel):
    story: dict | None = None                  # none: the kit's Video 1 story
    formats: list[str] | None = None           # none: every format
    music_track_id: int | None = None          # a track from the music library; none: the story's own kit track


@router.get("/sample")
def sample():
    return {"story": json.loads((kit_dir() / SAMPLE).read_text()), "formats": formats(), "cost_usd": 0.0}


@router.post("/runs")
def start(body: RunIn, db: Session = Depends(get_db)):
    story = body.story or sample()["story"]
    todo = body.formats or formats()
    unknown = [f for f in todo if f not in formats()]
    if unknown or not todo:
        raise HTTPException(422, f"unknown format: choose from {', '.join(formats())}")
    try:
        kit_build_module().check(story)
        track_or_none(db, body.music_track_id)
    except RuntimeError as e:
        raise HTTPException(422, str(e))
    job = enqueue(db, "kit_build", payload={"story": story, "formats": todo, "music_track_id": body.music_track_id})
    return {"job": job.id, "formats": todo, "cost_usd": 0.0}


@router.get("/runs/{job_id}")
def status(job_id: int, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j or j.kind != "kit_build":
        raise HTTPException(404, "not found")
    outputs = {f: {**{k: v for k, v in o.items() if k != "key"}, "url": storage().url(o["key"])} for f, o in (j.result or {}).get("outputs", {}).items()}
    return {"job": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error or "", "outputs": outputs}
