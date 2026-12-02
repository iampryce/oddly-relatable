"""API of the Blender director stage: start a run for a story (plan only, or a full render on the blender worker) and read it back. Free ($0)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import Job
from ..queue import enqueue
from ..storage import storage

router = APIRouter(prefix="/api/explainer/blender-director", dependencies=[Depends(current_user)])


class StartIn(BaseModel):
    story: dict
    render: bool = False                 # false: compile only (plan.json per actor); true: the Blender render on the blender worker
    only: list | None = None             # optional [[panel, actor], ...]


@router.post("/runs")
def start(body: StartIn, db: Session = Depends(get_db)):
    from . import pipeline
    todo = pipeline.jobs_for(body.story)
    if not todo:
        raise HTTPException(422, "no actor has a step in this story")
    for j in todo:                                                      # compile now so a story that cannot be acted fails here, with its reason, not in the queue
        try:
            pipeline.director.build(body.story, j["panel"], j["actor"])
        except SystemExit as e:
            raise HTTPException(422, str(e))
        except Exception as e:
            raise HTTPException(422, f"{j['actor']} in {j['panel']}: {e}")
    job = enqueue(db, "blender_director", payload={"story": body.story, "render": body.render, "only": body.only})
    return {"job": job.id, "runs": todo, "render": body.render, "cost_usd": 0.0}


@router.get("/runs/{job_id}")
def status(job_id: int, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j or j.kind != "blender_director":
        raise HTTPException(404, "not found")
    res = j.result or {}
    runs = []
    for r in res.get("runs", []):
        runs.append({**{k: r[k] for k in ("panel", "actor", "duration", "steps", "events", "rendered")},
                     "assets": {k: storage().url(v) for k, v in (r.get("assets") or {}).items()}})
    return {"job": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error or "", "runs": runs}
