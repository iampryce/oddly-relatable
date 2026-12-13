"""M4d of docs/production-dashboard-plan.md: frames (named master pictures) and the project's voice track. Free: no AI
call, no network.

- A frame ("FRAME_01 Wide office") is a picture that shots link to as their start picture, so several shots share one
  picture instead of each holding its own copy. A draft frame can be renamed and its picture replaced (the old file stays
  stored); a replaced picture reaches every shot that uses the frame. The owner's "Approve this frame" click locks it; a
  locked frame never changes (the routes refuse, and the database refuses UPDATE and DELETE: immutability.py).
- A shot links to at most one frame (`from_video_shots.frame_id`). Its picture is the frame's picture; a shot without a
  frame keeps showing its own pre-0036 picture.
- The voice track: one optional recording per project, used only by Build full video (M10a). Never a generation
  reference: every other upload route refuses its bytes (from_video_routes._store), and no references zip holds it.

  GET    /api/from-video/projects/{id}/frames                  the frames, with the shots that use each
  POST   /api/from-video/projects/{id}/frames                  {name, shot?}: a new draft frame (with that shot's image prompt)
  PUT    /api/from-video/projects/{id}/frames/{fid}            {name}: rename a draft frame
  PUT    /api/from-video/projects/{id}/frames/{fid}/picture    the picture as the body (a draft frame only)
  POST   /api/from-video/projects/{id}/frames/{fid}/approve    the owner's click: locks the frame (needs a picture)
  POST   /api/from-video/projects/{id}/frames/{fid}/archive | unarchive   a draft frame no shot uses
  PUT    /api/from-video/projects/{id}/shots/{n}/frame         {frame_id | null}: link the shot to a frame, or to none
                                                                (served by from_video_routes' shots/{n}/{what} route)
  GET    /api/from-video/projects/{id}/voice-track             the voice track and its history
  PUT    /api/from-video/projects/{id}/voice-track             the recording as the body (MP3, WAV, M4A, OGG, FLAC)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import from_video_routes as R
from .auth import current_user
from .db import get_db, new_session
from .models import FromVideoFrame, FromVideoProject, FromVideoPromptVersion, FromVideoShot, now
from .storage import sha256_file

router = APIRouter(prefix="/api/from-video", dependencies=[Depends(current_user)])

VOICE_LABEL = "Voice track: used only by Build full video, never as a generation reference"
LOCKED = ("{label} is approved and locked, so it never changes. Pick another frame for the shot, or make a new frame.")


def label(f: FromVideoFrame) -> str:
    return f"FRAME_{f.number:02d}"


def full_label(f: FromVideoFrame) -> str:
    return f"{label(f)} {f.name}".strip()


# ---------------------------------------------------------------- reading
def frame_of(db: Session, s: FromVideoShot) -> FromVideoFrame | None:
    return db.get(FromVideoFrame, s.frame_id) if s.frame_id else None


def start_picture(db: Session, s: FromVideoShot) -> dict | None:
    """The shot's start picture: its frame's picture; a shot with no frame shows its own pre-0036 picture."""
    if s.frame_id:
        f = db.get(FromVideoFrame, s.frame_id)
        return f.picture if f else None
    return s.image


def frames(db: Session, pid: int, archived: bool = False) -> list[FromVideoFrame]:
    q = db.query(FromVideoFrame).filter_by(project_id=pid)
    q = q.filter(FromVideoFrame.archived_at.isnot(None)) if archived else q.filter(FromVideoFrame.archived_at.is_(None))
    return q.order_by(FromVideoFrame.number).all()


def users(db: Session, f: FromVideoFrame) -> list[FromVideoShot]:
    return (db.query(FromVideoShot).filter_by(frame_id=f.id, archived_at=None).order_by(FromVideoShot.number).all())


def prompt_of(db: Session, f: FromVideoFrame) -> FromVideoPromptVersion | None:
    return db.get(FromVideoPromptVersion, f.prompt_version_id) if f.prompt_version_id else None


def prompt_out(db: Session, f: FromVideoFrame) -> dict | None:
    pv = prompt_of(db, f)
    if pv is None:
        return None
    shot = db.get(FromVideoShot, pv.shot_id)
    return {"id": pv.id, "number": pv.number, "shot": shot.number if shot else None, "text": pv.text, "sha256": pv.sha256}


def frame_out(db: Session, f: FromVideoFrame, brief: bool = False) -> dict:
    out = {"id": f.id, "number": f.number, "label": label(f), "name": f.name, "full_label": full_label(f),
           "status": f.status, "locked": f.status == "locked", "picture": R._file_out(f.picture),
           "locked_at": f.locked_at.isoformat() if f.locked_at else None, "archived": f.archived_at is not None,
           "used_by": [s.number for s in users(db, f)]}
    if not brief:
        out["prompt"] = prompt_out(db, f)
        out["replaced"] = len(f.files_history or [])
        out["created_at"] = f.created_at.isoformat() if f.created_at else None
        out["approve_problem"] = approve_problem(f)
    return out


def approve_problem(f: FromVideoFrame) -> str:
    if f.status == "locked":
        return ""
    if not f.picture:
        return "Approve this frame (add its picture first)"
    return ""


# ---------------------------------------------------------------- writing
def _frame(db: Session, pid: int, fid: int) -> FromVideoFrame:
    f = db.get(FromVideoFrame, fid)
    if f is None or f.project_id != pid:
        raise HTTPException(404, "That frame is not in this shot list. Open Frames and pick it again.")
    return f


def draft_only(f: FromVideoFrame) -> None:
    if f.status == "locked":
        raise HTTPException(409, LOCKED.format(label=full_label(f)))


def new_frame(db: Session, pid: int, name: str, shot: FromVideoShot | None = None) -> FromVideoFrame:
    n = 1 + max([x.number for x in db.query(FromVideoFrame).filter_by(project_id=pid).all()] or [0])
    pv = None
    if shot is not None:
        from . import from_video_trace as T
        T.sync_prompts(db, shot, None)
        pv = T.current_prompt(db, shot, "image")
    f = FromVideoFrame(project_id=pid, number=n, name=name.strip()[:120], status="draft",
                       prompt_version_id=pv.id if pv else None, picture=None, files_history=[], locked_by="")
    db.add(f)
    db.flush()
    return f


def picture_changed(db: Session, s: FromVideoShot, note: str) -> None:
    """A shot's start picture changed (a new frame picture, or another frame linked): it goes back to Picture ready, and an
    approval it had is removed (its snapshots stay)."""
    if s.status == "approved":
        s.history = [*(s.history or []), {"at": now().isoformat(), "note": f"{note}, so the approval was removed."}]
    s.approved_at = None
    s.status = "image_ready" if start_picture(db, s) else "todo"
    s.updated_at = now()


async def store_picture(db: Session, f: FromVideoFrame, request: Request, name: str, shot: FromVideoShot | None) -> dict:
    """Store a new picture for a DRAFT frame (the old file stays in files_history), record the upload and what it was made
    from (M4b; against `shot`, or the frame's first shot), and update every shot that uses the frame."""
    draft_only(f)
    owner = shot or _upload_shot(db, f)
    if owner is None:
        raise HTTPException(409, f"Link a shot to {full_label(f)} first: a picture is recorded against the shot whose prompt "
                                 "it was made from.")
    tmp = await R._body_to_file(request, R.MAX_IMAGE, "picture")
    try:
        k = R._kind_of(tmp)
        if k is None or k[0] != "image":
            raise HTTPException(400, "That file is not a PNG, JPEG or WebP picture. Choose the picture you made for this frame.")
        info = R._store(tmp, f"from-video/{f.project_id}/frames/{label(f).lower()}", "picture", k[1], name,
                        [*(f.files_history or []), f.picture])
    finally:
        tmp.unlink(missing_ok=True)
    from . import from_video_trace as T
    if f.picture:
        T.frame_upload(db, f, owner, create=True)                         # the replaced file keeps (or gets) its upload row
        f.files_history = [*(f.files_history or []), {**f.picture, "replaced_at": now().isoformat()}]
    f.picture = info
    T.add_upload(db, owner, "image", info, frame=f)
    for s in users(db, f):
        picture_changed(db, s, f"A new picture was added to {full_label(f)}")
    return info


def _upload_shot(db: Session, f: FromVideoFrame) -> FromVideoShot | None:
    pv = prompt_of(db, f)
    if pv is not None:
        s = db.get(FromVideoShot, pv.shot_id)
        if s is not None and s.frame_id == f.id:
            return s
    us = users(db, f)
    return us[0] if us else None


class FrameIn(BaseModel):
    name: str | None = None
    shot: int | None = None


class LinkIn(BaseModel):
    frame_id: int | None = None


@router.get("/projects/{pid}/frames")
def list_frames(pid: int, archived: bool = False, db: Session = Depends(get_db)):
    R._project(db, pid)
    shots = db.query(FromVideoShot).filter_by(project_id=pid, archived_at=None).order_by(FromVideoShot.number).all()
    return {"frames": [frame_out(db, f) for f in frames(db, pid, archived)],
            "shots": [{"number": s.number, "line": s.line, "frame_id": s.frame_id} for s in shots]}


@router.post("/projects/{pid}/frames")
def create_frame(pid: int, body: FrameIn, db: Session = Depends(get_db)):
    R._project(db, pid)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "Give the frame a name, for example Wide office.")
    shot = R._shot(db, pid, body.shot) if body.shot is not None else None
    f = new_frame(db, pid, name, shot)
    if shot is not None:
        link(db, shot, f)
    db.commit()
    return frame_out(db, f)


@router.put("/projects/{pid}/frames/{fid}")
def rename_frame(pid: int, fid: int, body: FrameIn, db: Session = Depends(get_db)):
    f = _frame(db, pid, fid)
    draft_only(f)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "Give the frame a name, for example Wide office.")
    f.name = name[:120]
    db.commit()
    return frame_out(db, f)


@router.put("/projects/{pid}/frames/{fid}/picture")
async def put_frame_picture(pid: int, fid: int, request: Request, name: str = "", db: Session = Depends(get_db)):
    f = _frame(db, pid, fid)
    await store_picture(db, f, request, name, None)
    db.commit()
    return frame_out(db, f)


@router.post("/projects/{pid}/frames/{fid}/approve")
def approve_frame(pid: int, fid: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The owner's click: locks the frame. The only route that sets a frame's status to locked."""
    f = _frame(db, pid, fid)
    if f.status == "locked":
        raise HTTPException(409, f"{full_label(f)} is already approved and locked.")
    if not f.picture:
        raise HTTPException(409, f"Add the picture of {full_label(f)} first: Approve locks the picture.")
    f.status, f.locked_at, f.locked_by = "locked", now(), user
    db.commit()
    return frame_out(db, f)


@router.post("/projects/{pid}/frames/{fid}/{action}")
def frame_action(pid: int, fid: int, action: str, db: Session = Depends(get_db)):
    f = _frame(db, pid, fid)
    if action not in ("archive", "unarchive"):
        raise HTTPException(404, "Not found.")
    draft_only(f)
    if action == "archive":
        if users(db, f):
            raise HTTPException(409, f"Shots {', '.join(f'{n:02d}' for n in [s.number for s in users(db, f)])} use "
                                     f"{full_label(f)}. Link them to another frame first.")
        f.archived_at = f.archived_at or now()
    else:
        f.archived_at = None
    db.commit()
    return frame_out(db, f)


def link(db: Session, s: FromVideoShot, f: FromVideoFrame | None) -> None:
    if (f.id if f else None) == s.frame_id:
        return
    if f is not None and f.archived_at is not None:
        raise HTTPException(409, f"{full_label(f)} is archived. Unarchive it on Frames first.")
    old = frame_of(db, s)
    s.frame_id = f.id if f else None
    s.history = [*(s.history or []), {"at": now().isoformat(),
                                      "note": f"Start frame: {full_label(f) if f else 'none'} (was {full_label(old) if old else 'none'})."}]
    picture_changed(db, s, "The start frame changed")


def link_frame(pid: int, n: int, body: LinkIn, db: Session = Depends(get_db)):
    R._project(db, pid)
    s = R._shot(db, pid, n)
    link(db, s, _frame(db, pid, body.frame_id) if body.frame_id is not None else None)
    db.commit()
    return R.get_shot(pid, n, db)


# ---------------------------------------------------------------- the voice track (M4d; used by M10a only)
def voice_hashes(db: Session) -> set[str]:
    out = set()
    for p in db.query(FromVideoProject).all():
        for f in [p.voice_track, *(p.voice_track_history or [])]:
            if f and f.get("sha256"):
                out.add(f["sha256"])
    return out


def refuse_voice_track(path) -> None:
    """Refuse (409) a picture, clip, character, set, angle or voice upload whose bytes are a project's voice track."""
    digest = sha256_file(path)
    with new_session() as db:
        hit = digest in voice_hashes(db)
    if hit:
        raise HTTPException(409, "That file is a project's voice track. It is used only by Build full video and is never a "
                                 "picture, clip, character, set, angle or voice reference. Use your own file.")


def voice_out(p: FromVideoProject) -> dict:
    return {"track": ({**R._file_out(p.voice_track), "sha256": p.voice_track.get("sha256", ""),
                       "seconds": p.voice_track.get("seconds")} if p.voice_track else None),
            "history": [{**R._file_out(f), "replaced_at": f.get("replaced_at")} for f in (p.voice_track_history or []) if f],
            "label": VOICE_LABEL}


@router.get("/projects/{pid}/voice-track")
def get_voice_track(pid: int, db: Session = Depends(get_db)):
    return voice_out(R._project(db, pid))


@router.put("/projects/{pid}/voice-track")
async def put_voice_track(pid: int, request: Request, name: str = "", db: Session = Depends(get_db)):
    p = R._project(db, pid)
    tmp = await R._body_to_file(request, R.MAX_VOICE, "recording")
    try:
        ext = R._audio_kind(tmp)
        if ext is None:
            raise HTTPException(400, "That file is not an MP3, WAV, M4A, OGG or FLAC recording. Export the voice track as one of "
                                     "those and try again.")
        from . import from_video_assemble as A
        seconds = A.probe_seconds(tmp, "a")
        info = R._store(tmp, f"from-video/{pid}/voice-track", "voice-track", ext, name,
                        [p.voice_track, *(p.voice_track_history or [])], voice_track=True)
    finally:
        tmp.unlink(missing_ok=True)
    if p.voice_track:
        p.voice_track_history = [*(p.voice_track_history or []), {**p.voice_track, "replaced_at": now().isoformat()}]
    p.voice_track = {**info, "seconds": seconds}
    db.commit()
    return voice_out(p)
