"""Routes of the speech and subtitle review. The rules live in speech/."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import workflow
from .auth import current_user
from .db import get_db
from .models import Job
from .routes import job_json
from .speech import service

router = APIRouter(prefix="/speech")


class Start(BaseModel):
    language: str | None = Field(None, max_length=8)
    retry: bool = False


class Words(BaseModel):
    revision: int
    edits: list[dict] = Field(max_length=500)


class Regenerate(BaseModel):
    revision: int
    settings: dict = {}


class CueEdit(BaseModel):
    revision: int
    op: str
    cue: str = Field(max_length=20)
    word: str | None = Field(None, max_length=20)


class Approve(BaseModel):
    revision: int
    reviewed: bool = False
    timeline_version: str | None = None


def answer(db: Session, tr) -> dict:
    return service.view(tr)


@router.get("/stories/{pid}/clips/{clip}")
def state(pid: int, clip: str, db: Session = Depends(get_db)):
    """Where one clip's subtitles stand, and its latest transcript without the words."""
    return service.summary(db, workflow.project(db, pid), clip)


@router.post("/stories/{pid}/clips/{clip}/transcribe")
def transcribe(pid: int, clip: str, body: Start, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Hear this clip's own sound in the background. The same request twice gives the same job."""
    tr = service.start(db, workflow.project(db, pid), clip, user, language=body.language, retry=body.retry)
    job = db.get(Job, tr.job_id) if tr.job_id else None
    return {"transcript": service.view(tr, full=False), "job": job_json(job) if job else None}


@router.post("/stories/{pid}/clips/{clip}/disable")
def disable(pid: int, clip: str, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """No subtitles on this clip: it keeps its own sound and shows no words."""
    return service.disable(db, workflow.project(db, pid), clip, user)


@router.get("/transcripts/{tid}")
def get(tid: int, db: Session = Depends(get_db)):
    return answer(db, service.transcript(db, tid))


@router.get("/transcripts/{tid}/words")
def words(tid: int, db: Session = Depends(get_db)):
    tr = service.transcript(db, tid)
    return {"id": tr.id, "revision": tr.revision, "window": [tr.src_start, tr.src_end], "words": tr.words, "unaligned": tr.unaligned}


@router.patch("/transcripts/{tid}/words")
def edit_words(tid: int, body: Words, db: Session = Depends(get_db)):
    return answer(db, service.edit_words(db, service.transcript(db, tid), body.revision, body.edits))


@router.post("/transcripts/{tid}/cues/generate")
def regenerate(tid: int, body: Regenerate, db: Session = Depends(get_db)):
    return answer(db, service.regenerate(db, service.transcript(db, tid), body.revision, body.settings))


@router.post("/transcripts/{tid}/cues/edit")
def edit_cues(tid: int, body: CueEdit, db: Session = Depends(get_db)):
    return answer(db, service.edit_cues(db, service.transcript(db, tid), body.revision, body.op, body.cue, body.word))


@router.get("/transcripts/{tid}/qc")
def quality(tid: int, db: Session = Depends(get_db)):
    tr = service.transcript(db, tid)
    service.check(tr)
    return {"id": tr.id, "revision": tr.revision, **tr.qc}


@router.post("/transcripts/{tid}/approve")
def approve(tid: int, body: Approve, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Only the owner approves; the studio never does it by itself."""
    tr = service.transcript(db, tid)
    p = workflow.project(db, tr.project_id)
    return answer(db, service.approve(db, p, tr, body.revision, user, reviewed=body.reviewed, expected=body.timeline_version))


@router.post("/transcripts/{tid}/retry")
def retry(tid: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    tr = service.transcript(db, tid)
    again = service.start(db, workflow.project(db, tr.project_id), tr.clip_id, user, language=tr.language or None, retry=True)
    return {"transcript": service.view(again, full=False)}
