"""Routes of the shot-by-shot framing review. The rules live in reframe.py, the steps in reframe_service.py."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.responses import Response

from . import reframe_service as service, workflow
from .auth import current_user
from .db import get_db
from .routes import job_json

router = APIRouter(prefix="/reframe")


class Analyse(BaseModel):
    clip: str | None = Field(None, max_length=40)
    settings: dict = {}
    replace: bool = False


class Adjust(BaseModel):
    revision: int
    centre: float | None = None
    keys: list[list[float]] | None = Field(None, max_length=16)


class Revision(BaseModel):
    revision: int


class Everywhere(BaseModel):
    revision: int
    centre: float


@router.get("/stories/{pid}")
def state(pid: int, db: Session = Depends(get_db)):
    """Every clip's framing: its shots, where the crop sits in each, and whether it is approved."""
    return service.view(db, workflow.project(db, pid))


@router.post("/stories/{pid}/analyse")
def analyse(pid: int, body: Analyse, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Work out a framing proposal in the background (one clip, or all). It renders nothing and approves nothing."""
    return job_json(service.start(db, workflow.project(db, pid), user, body.clip, body.settings, body.replace))


@router.put("/stories/{pid}/clips/{clip}/shots/{shot}")
def adjust(pid: int, clip: str, shot: int, body: Adjust, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return service.adjust(db, workflow.project(db, pid), clip, shot, body.revision, user, centre=body.centre, keys=body.keys)


@router.put("/stories/{pid}/clips/{clip}/shots")
def adjust_all(pid: int, clip: str, body: Everywhere, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """One position for every shot of the clip."""
    return service.adjust_all(db, workflow.project(db, pid), clip, body.revision, user, body.centre)


@router.post("/stories/{pid}/clips/{clip}/restore")
def restore(pid: int, clip: str, body: Revision, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Bring back the framing the last analysis replaced."""
    return service.restore(db, workflow.project(db, pid), clip, body.revision, user)


@router.post("/stories/{pid}/clips/{clip}/approve")
def approve(pid: int, clip: str, body: Revision, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The owner's approval of the framing as it stands. A video cannot be rendered with a framing that has not been approved."""
    return service.approve(db, workflow.project(db, pid), clip, body.revision, user)


@router.post("/stories/{pid}/clips/{clip}/discard")
def discard(pid: int, clip: str, body: Revision, db: Session = Depends(get_db), user: str = Depends(current_user)):
    return service.discard(db, workflow.project(db, pid), clip, body.revision, user)


@router.get("/stories/{pid}/clips/{clip}/shots/{shot}.jpg")
async def picture(pid: int, clip: str, shot: int, at: float | None = None, centre: float | None = None, db: Session = Depends(get_db)):
    p = workflow.project(db, pid)
    data = await run_in_threadpool(service.picture, db, p, clip, shot, at, centre)
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
