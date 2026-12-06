"""AI shots API (routes only; the screens come in step 3). Every paid action needs the owner's explicit call carrying
the exact price that was shown: the run's total (approve), or one step's price (retry / re-make a picture).

  POST   /api/ai-shots/runs                         create from a shot list: flags, or the itemised price
  GET    /api/ai-shots/runs                         recent runs (archived and deleted ones hidden; ?archived=1 shows archived)
  GET    /api/ai-shots/runs/{id}                    status in plain words, flags, price, per-shot/per-panel steps, links
  PUT    /api/ai-shots/runs/{id}/shot-list          edit the list (voids an earlier approval); only before Start
  GET    /api/ai-shots/runs/{id}/estimate           the itemised price (free)
  POST   /api/ai-shots/runs/{id}/approve            {"usd": the shown total}: the money gate
  POST   /api/ai-shots/runs/{id}/start              makes the pictures (keyframes), then waits
  POST   /api/ai-shots/runs/{id}/continue           the owner's Continue after checking the pictures: the clips and the preview
  GET    /api/ai-shots/runs/{id}/steps/{sid}/retry  the price of re-doing one step (free)
  POST   /api/ai-shots/runs/{id}/steps/{sid}/retry  {"usd", "prompt"?}: re-do a failed step, or re-make a picture before Continue
  PUT    /api/ai-shots/runs/{id}/music              {"track_id": n | null}: a track from the Music library
  POST   /api/ai-shots/runs/{id}/final-approve      approve the preview
  POST   /api/ai-shots/runs/{id}/export             the export job (music, thumbnail, caption)
  GET    /api/ai-shots/runs/{id}/files/{what}       preview | final | thumbnail | step-<id>
  POST   /api/ai-shots/runs/{id}/archive | unarchive, DELETE /api/ai-shots/runs/{id} (soft: hidden, never removed)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import ai_shots as A
from . import ai_shots_job as J
from .auth import current_user
from .db import get_db
from .models import AiShotRun, AiShotStep, Job, MusicTrack, now
from .queue import enqueue
from .storage import storage

router = APIRouter(prefix="/api/ai-shots", dependencies=[Depends(current_user)])

RUNNING = ("keyframes", "clips", "assembling")


class ListIn(BaseModel):
    shot_list: dict


class UsdIn(BaseModel):
    usd: float


class RetryIn(BaseModel):
    usd: float
    prompt: str | None = None


class MusicIn(BaseModel):
    track_id: int | None = None


def _run(db: Session, rid: int) -> AiShotRun:
    r = db.get(AiShotRun, rid)
    if r is None or r.deleted_at is not None:
        raise HTTPException(404, "this run does not exist (it may have been deleted)")
    return r


def _job_active(db, jid) -> bool:
    j = db.get(Job, jid) if jid else None
    return bool(j and j.status in ("queued", "running"))


def _flags(db, shot_list) -> list:
    flags = A.validate(shot_list)
    if flags:
        return flags
    for i, shot in enumerate(shot_list["shots"]):
        cap = (shot.get("caption") or "").strip()
        if cap and not J.caption_fits(cap):
            flags.append({"where": f"shots[{i}].caption", "message": "the caption is too long for one line: shorten it"})
    tid = (shot_list.get("music") or {}).get("track_id")
    if tid is not None:
        t = db.get(MusicTrack, tid)
        if t is None or t.deleted_at is not None:
            flags.append({"where": "music.track_id", "message": f"track {tid} is not in the Music library"})
        elif t.claimed:
            flags.append({"where": "music.track_id", "message": f"track {tid} was marked claimed: choose another"})
    return flags


def _set_list(db, r: AiShotRun, shot_list: dict) -> None:
    """A new or edited list: flags or price; any earlier approval is void (it was for another list or price)."""
    r.shot_list, r.list_hash = shot_list, A.fingerprint(shot_list)
    r.title = str(shot_list.get("title") or "")[:200] if isinstance(shot_list, dict) else ""
    r.flags = _flags(db, shot_list)
    r.approved_usd, r.approved_hash, r.approved_at = None, "", None
    if r.flags:
        r.estimate, r.estimate_usd, r.status = {}, None, "draft"
    else:
        est = A.estimate_shot_list(shot_list)
        r.estimate, r.estimate_usd, r.status = est, est["usd"], "estimated"
        r.music_track_id = (shot_list.get("music") or {}).get("track_id")
    r.error = ""


def view(db, r: AiShotRun) -> dict:
    steps = J.view_steps(db, r)
    kinds = ("clip",) if r.status in ("clips", "assembling") else ("keyframe", "variant")
    mine = [s for s in steps if s["kind"] in kinds]
    done = sum(1 for s in mine if s["status"] in ("done", "reused"))
    text = A.status_text(r.status, done, len(mine), r.estimate_usd, r.error)
    if r.status == "approved_final" and _job_active(db, r.export_job_id):
        text = "Exporting"
    off = A.engines_off(A.plan(r.shot_list)) if not r.flags and r.shot_list else []
    return {"id": r.id, "title": r.title, "status": r.status, "status_text": text, "error": r.error, "flags": r.flags,
            "estimate": r.estimate, "estimate_usd": r.estimate_usd, "approved_usd": r.approved_usd,
            "approved": J.approval_problem(r) is None, "tools_off": bool(off),
            "tools_off_text": A.OFF_MESSAGE if off else "", "steps": steps, "music_track_id": r.music_track_id,
            "preview": bool(r.preview_key), "final": bool(r.final_key), "thumbnail": bool(r.thumbnail_key),
            "caption": r.caption, "archived": r.archived_at is not None, "shot_list": r.shot_list,
            "details": {"job_id": r.job_id, "export_job_id": r.export_job_id, "list_hash": r.list_hash}}


@router.post("/runs")
def create_run(body: ListIn, db: Session = Depends(get_db)):
    from .code_engine import channels as CH
    r = AiShotRun(channel_id=CH.ensure_default(db).id, created_at=now(), updated_at=now(), flags=[], estimate={})
    _set_list(db, r, body.shot_list)
    db.add(r)
    db.commit()
    return view(db, r)


@router.get("/runs")
def list_runs(archived: int = 0, db: Session = Depends(get_db)):
    q = db.query(AiShotRun).filter(AiShotRun.deleted_at.is_(None))
    q = q.filter(AiShotRun.archived_at.isnot(None) if archived else AiShotRun.archived_at.is_(None))
    return [{"id": r.id, "title": r.title, "status": r.status,
             "status_text": A.status_text(r.status, price=r.estimate_usd, error=r.error)}
            for r in q.order_by(AiShotRun.id.desc()).limit(50)]


@router.get("/runs/{rid}")
def get_run(rid: int, db: Session = Depends(get_db)):
    return view(db, _run(db, rid))


@router.put("/runs/{rid}/shot-list")
def edit_list(rid: int, body: ListIn, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.status not in ("draft", "estimated", "approved"):
        raise HTTPException(409, "this run has started: its list can no longer change. Start a new run with the edited list")
    _set_list(db, r, body.shot_list)
    db.commit()
    return view(db, r)


@router.get("/runs/{rid}/estimate")
def estimate(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.flags:
        raise HTTPException(422, "fix the shot list first: " + r.flags[0]["message"])
    return r.estimate


@router.post("/runs/{rid}/approve")
def approve(rid: int, body: UsdIn, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.flags or r.estimate_usd is None:
        raise HTTPException(422, "fix the shot list first: it has no price yet")
    if r.status not in ("estimated", "approved"):
        raise HTTPException(409, "this run has already started")
    if (r.estimate or {}).get("over_ceiling"):
        raise HTTPException(422, f"${r.estimate_usd:.2f} is above the per-run limit of ${r.estimate['ceiling_usd']:.2f}: "
                                 "split the list into smaller runs")
    if abs(round(body.usd, 4) - round(r.estimate_usd, 4)) > 1e-6:
        raise HTTPException(409, f"the price is ${r.estimate_usd:.3f}, not ${body.usd:.3f}: reload and approve the shown price")
    r.approved_usd, r.approved_hash, r.approved_at, r.status = r.estimate_usd, r.list_hash, now(), "approved"
    db.commit()
    return view(db, r)


@router.post("/runs/{rid}/start")
def start(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    why = J.approval_problem(r)
    if why:
        raise HTTPException(409, why[0].upper() + why[1:])
    if _job_active(db, r.job_id):
        raise HTTPException(409, "this run is already working")
    if r.status not in ("approved", "failed", *RUNNING):          # RUNNING with no live job: the worker stopped
        raise HTTPException(409, "this run has already started")
    if A.engines_off(A.plan(r.shot_list)):
        raise HTTPException(409, A.OFF_MESSAGE)
    kfs = J._picture_steps(db, r)
    kf_ready = bool(kfs) and all(s.status in ("done", "reused") for s in kfs)
    phase = "clips" if (r.continued_at and kf_ready) else "keyframes"   # never past the pictures without Continue
    job = enqueue(db, "ai_shots_render", payload={"run_id": r.id, "phase": phase})
    r.job_id, r.status, r.error = job.id, phase, ""
    db.commit()
    return view(db, r)


@router.post("/runs/{rid}/continue")
def cont(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.status != "keyframes_ready":
        raise HTTPException(409, "Continue is for after the pictures are ready")
    why = J.approval_problem(r)
    if why:
        raise HTTPException(409, why[0].upper() + why[1:])
    if A.engines_off(A.plan(r.shot_list)):
        raise HTTPException(409, A.OFF_MESSAGE)
    job = enqueue(db, "ai_shots_render", payload={"run_id": r.id, "phase": "clips"})
    r.job_id, r.status, r.continued_at = job.id, "clips", now()
    db.commit()
    return view(db, r)


def _step(db, r, sid) -> AiShotStep:
    s = db.get(AiShotStep, sid)
    if s is None or s.run_id != r.id:
        raise HTTPException(404, "this step is not part of the run")
    return s


def _retry_rule(r: AiShotRun, s: AiShotStep) -> str | None:
    if s.kind == "keyframe" and (s.request or {}).get("reuse_url"):
        return "this picture is reused from a link: change the link in a new run instead"
    if s.status == "failed":
        return None
    if s.kind in ("keyframe", "variant") and s.status == "done" and r.status == "keyframes_ready":
        return None                                       # re-make a picture before Continue
    return "only a failed step, or a picture before Continue, can be done again"


def _dependents(db, r: AiShotRun, s: AiShotStep) -> list[AiShotStep]:
    """Making a base picture again makes its face variants stale (they are edits of the old base): they are made again
    too, and their price is part of the price shown."""
    if s.kind != "keyframe":
        return []
    return [v for v in J.steps_of(db, r, "variant") if v.shot_id == s.shot_id and v.panel == s.panel]


def _retry_usd(db, r: AiShotRun, s: AiShotStep) -> float:
    return round(s.estimated_usd + sum(v.estimated_usd for v in _dependents(db, r, s)), 4)


@router.get("/runs/{rid}/steps/{sid}/retry")
def retry_price(rid: int, sid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    s = _step(db, r, sid)
    why = _retry_rule(r, s)
    if why:
        raise HTTPException(409, why)
    usd, deps = _retry_usd(db, r, s), _dependents(db, r, s)
    more = f" and its {len(deps)} face variant(s), which are edits of it" if deps else ""
    return {"usd": usd, "text": f"${usd:.3f} at list price for this {s.kind}{more}. {A.REAL_CHARGE_NOTE}"}


@router.post("/runs/{rid}/steps/{sid}/retry")
def retry(rid: int, sid: int, body: RetryIn, db: Session = Depends(get_db)):
    r = _run(db, rid)
    s = _step(db, r, sid)
    why = _retry_rule(r, s)
    if why:
        raise HTTPException(409, why)
    if s.kind == "keyframe" and body.prompt and body.prompt.strip():     # the neutral-base rule holds for a new prompt too
        shot = next((x for x in r.shot_list["shots"] if x["id"] == s.shot_id), {})
        panels = shot.get("panels") or []
        panel = panels[s.panel] if 0 <= s.panel < len(panels) else {}
        words = A.expression_words(body.prompt) if panel.get("animation") is not None else []
        if words:
            raise HTTPException(422, A.neutral_base_message(words)[0].upper() + A.neutral_base_message(words)[1:])
    price = _retry_usd(db, r, s)
    if abs(round(body.usd, 4) - price) > 1e-6:
        raise HTTPException(409, f"the price is ${price:.3f}, not ${body.usd:.3f}: approve the shown price")
    if _job_active(db, r.job_id):
        raise HTTPException(409, "this run is already working: wait for it")
    if A.engines_off(A.plan(r.shot_list)):
        raise HTTPException(409, A.OFF_MESSAGE)
    s.history = list(s.history or []) + [{"task_id": s.prediction_id, "status": s.status, "error": s.error,
                                          "result_url": s.result_url, "prompt": s.prompt, "at": now().isoformat()}]
    if body.prompt and body.prompt.strip():
        s.prompt = body.prompt.strip()
    for x in [s, *_dependents(db, r, s)]:                 # a remade base takes its variants with it (price shown above)
        if x is not s and x.status != "pending":
            x.history = list(x.history or []) + [{"task_id": x.prediction_id, "status": x.status, "error": x.error,
                                                  "result_url": x.result_url, "prompt": x.prompt, "at": now().isoformat()}]
        x.status, x.prediction_id, x.result_url, x.error, x.storage_key = "pending", "", "", "", ""
        x.retry_approved_usd = x.estimated_usd
    phase = "keyframes" if s.kind in ("keyframe", "variant") else "clips"
    job = enqueue(db, "ai_shots_render", payload={"run_id": r.id, "phase": phase})
    r.job_id, r.status, r.error = job.id, phase, ""
    db.commit()
    return view(db, r)


@router.put("/runs/{rid}/music")
def music(rid: int, body: MusicIn, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if body.track_id is not None:
        t = db.get(MusicTrack, body.track_id)
        if t is None or t.deleted_at is not None:
            raise HTTPException(404, "this track is not in the Music library")
        if t.claimed:
            raise HTTPException(409, "this track was marked claimed: choose another")
    if _job_active(db, r.export_job_id):
        raise HTTPException(409, "an export is running: wait for it")
    r.music_track_id = body.track_id
    db.commit()
    return view(db, r)


@router.post("/runs/{rid}/final-approve")
def final_approve(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.status != "ready" or not r.preview_key:
        raise HTTPException(409, "there is no preview to approve yet")
    r.final_approved_at, r.status = now(), "approved_final"
    db.commit()
    return view(db, r)


@router.post("/runs/{rid}/export")
def export(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.final_approved_at is None or r.status not in ("approved_final", "exported"):
        raise HTTPException(409, "approve the preview first")
    if _job_active(db, r.export_job_id):
        raise HTTPException(409, "an export is already running")
    job = enqueue(db, "ai_shots_export", payload={"run_id": r.id})
    r.export_job_id, r.status = job.id, "approved_final"
    db.commit()
    return view(db, r)


@router.get("/runs/{rid}/files/{what}")
def files(rid: int, what: str, db: Session = Depends(get_db)):
    r = _run(db, rid)
    key = {"preview": r.preview_key, "final": r.final_key, "thumbnail": r.thumbnail_key}.get(what)
    if what.startswith("step-") and what[5:].isdigit():
        key = _step(db, r, int(what[5:])).storage_key
    if not key:
        raise HTTPException(404, "this file is not made yet")
    return RedirectResponse(storage().url(key))


@router.post("/runs/{rid}/archive")
def archive(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    r.archived_at = now()
    db.commit()
    return view(db, r)


@router.post("/runs/{rid}/unarchive")
def unarchive(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    r.archived_at = None
    db.commit()
    return view(db, r)


@router.delete("/runs/{rid}")
def delete(rid: int, db: Session = Depends(get_db)):
    r = _run(db, rid)
    if r.status in RUNNING and _job_active(db, r.job_id):
        raise HTTPException(409, "this run is working: wait for it to stop first")
    r.deleted_at = now()                                  # hidden; the row and its files stay
    db.commit()
    return {"deleted": True, "id": r.id}
