"""Voiced Skit "From video" API (docs/voiced-from-video-plan-v2.md). Free: no AI call, no paid service, no network.

  GET    /api/from-video/projects                       recent projects (?archived=1: the archived ones)
  POST   /api/from-video/projects                       {title?, notes?}
  GET    /api/from-video/projects/{id}                  project, shots with status and flags, references, last paste
  PUT    /api/from-video/projects/{id}                  {title?, notes?, done_setup?}
  POST   /api/from-video/projects/{id}/archive | unarchive
  POST   /api/from-video/projects/{id}/paste            {text}: stored verbatim, read into shots (adds or updates by number)
  GET    /api/from-video/projects/{id}/pastes           every paste (summary); /pastes/{pid}: the verbatim text
  GET    /api/from-video/projects/{id}/shots/{n}        one shot in full (texts exactly as stored, references, history)
  PUT    /api/from-video/projects/{id}/shots/{n}/image  the picture as the request body (PNG, JPEG, WebP)
  PUT    /api/from-video/projects/{id}/shots/{n}/clip   the clip as the request body (MP4, MOV, WebM)
  PUT    /api/from-video/projects/{id}/shots/{n}/notes  {notes}: the owner's own notes
  POST   /api/from-video/projects/{id}/shots/{n}/looks-good   the owner's approval click (the ONLY way to Approved)
  POST   /api/from-video/projects/{id}/shots/{n}/redo | archive | unarchive
  PUT    /api/from-video/projects/{id}/refs?name=&kind=  a new reference picture (body); refs/{rid}/picture replaces it
  POST   /api/from-video/projects/{id}/refs/{rid}/archive | unarchive
  PUT    /api/from-video/projects/{id}/refs/{rid}/description | voice | voice-library; POST refs/{rid}/lock | unlock
  GET    /api/from-video/style-lock | voice-library      the studio style lock (one setting) and the Settings voice list
  GET    /api/from-video/projects/{id}/texts             style lock, acting bible, rules, speakers table, opening template
  PUT    /api/from-video/projects/{id}/texts/{kind}      {text}: saved exactly as given, as a new version; /history: all versions
A paste with no shots that reads as a Step 1 answer (who speaks and listens, cast, character sheets, master room) adds or
updates the characters and the set, and keeps the speakers table as a project text.
Nothing is deleted: archive only, and a replaced file stays stored (files_history).
"""
from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import from_video as F
from .auth import current_user
from .db import get_db
from .models import FromVideoPaste, FromVideoProject, FromVideoRef, FromVideoShot, FromVideoText, now
from .storage import storage

router = APIRouter(prefix="/api/from-video", dependencies=[Depends(current_user)])

MAX_PASTE = 2 * 1024 * 1024
MAX_IMAGE = 30 * 1024 * 1024
MAX_CLIP = 300 * 1024 * 1024
DEFAULT_TITLE = "New shot list"
MERGE_FIELDS = ("start_s", "end_s", "seconds", "speaker", "line", "image_prompt", "video_prompt", "refs", *F.ACTING_FIELDS)
STEP1_FIELDS = ("role", "headwear", "accessories", "torso_colour", "sheet_prompt")
# Project texts (Style and rules page). The opening template is studio-wide (project_id NULL); the rest belong to a project.
TEXT_KINDS = ("style_lock", "acting_bible", "rules", "speakers", "opening_template")
STUDIO_TEXT_KINDS = ("opening_template",)
MAX_TEXT = 200_000


class ProjectIn(BaseModel):
    title: str | None = None
    notes: str | None = None
    done_setup: bool | None = None


class PasteIn(BaseModel):
    text: str


class NotesIn(BaseModel):
    notes: str


# ---------------------------------------------------------------- helpers
def _project(db: Session, pid: int) -> FromVideoProject:
    p = db.get(FromVideoProject, pid)
    if p is None:
        raise HTTPException(404, "This shot list does not exist. Go back to Home and open it from the list.")
    return p


def _shot(db: Session, pid: int, n: int) -> FromVideoShot:
    s = db.query(FromVideoShot).filter_by(project_id=pid, number=n).one_or_none()
    if s is None:
        raise HTTPException(404, f"There is no shot {n} in this list. Paste ChatGPT's answer that has shot {n}.")
    return s


def _active_refs(db: Session, pid: int) -> list[FromVideoRef]:
    return db.query(FromVideoRef).filter_by(project_id=pid, archived_at=None).order_by(FromVideoRef.position, FromVideoRef.id).all()


def _file_out(info: dict | None) -> dict | None:
    if not info:
        return None
    return {"name": info.get("name", ""), "size": info.get("size", 0), "type": info.get("type", ""),
            "added_at": info.get("added_at"), "url": storage().url(info["key"])}


def _voice_out(v: dict | None) -> dict | None:
    if not v:
        return None
    if v.get("source") == "library":
        return {k: v.get(k, "") for k in ("source", "id", "label", "gender", "description")}
    return {"source": "upload", **(_file_out(v) or {})}


def _ref_out(r: FromVideoRef) -> dict:
    return {"id": r.id, "name": r.name, "kind": r.kind, "position": r.position, "picture": _file_out(r.picture),
            "archived": r.archived_at is not None, "replaced": len(r.files_history or []),
            "description": r.description or "", "locked": r.locked_at is not None,
            "locked_at": r.locked_at.isoformat() if r.locked_at else None, "voice": _voice_out(r.voice),
            **{k: getattr(r, k) or "" for k in STEP1_FIELDS}}


def _shot_dict(s: FromVideoShot) -> dict:
    return {"number": s.number, "line": s.line, "seconds": s.seconds, "image_prompt": s.image_prompt,
            "video_prompt": s.video_prompt, "refs": s.refs or []}


def _shot_out(s: FromVideoShot, flags: list, refs_by_name: dict, full: bool = False) -> dict:
    out = {"number": s.number, "start_s": s.start_s, "end_s": s.end_s, "seconds": s.seconds, "speaker": s.speaker,
           "line": s.line, "image_prompt": s.image_prompt, "video_prompt": s.video_prompt, "refs": s.refs or [],
           "extra": s.extra or {}, "status": s.status, "status_label": F.STATUS_LABEL.get(s.status, s.status),
           "status_text": F.STATUS_TEXT.get(s.status, s.status), "image": _file_out(s.image), "clip": _file_out(s.clip),
           "notes": s.notes, "flags": flags, "archived": s.archived_at is not None,
           "approved_at": s.approved_at.isoformat() if s.approved_at else None,
           **{k: getattr(s, k) or "" for k in F.ACTING_FIELDS}}
    if full:
        out["references"] = [{"name": name, "ref": _ref_out(refs_by_name[name.strip().lower()])
                              if name.strip().lower() in refs_by_name else None} for name in (s.refs or [])]
        out["history"] = s.history or []
        out["files_history"] = [{k: v for k, v in (f or {}).items() if k != "key"} | {"url": storage().url(f["key"])}
                                for f in (s.files_history or []) if f and f.get("key")]
    return out


def _flags_for(db: Session, pid: int, shots: list[FromVideoShot]) -> dict[int, list]:
    with_picture = {r.name for r in _active_refs(db, pid) if r.picture}
    return F.shot_flags([_shot_dict(s) for s in shots if s.archived_at is None], with_picture)


def project_status(p: FromVideoProject, shots: list[FromVideoShot]) -> dict:
    active = [s for s in shots if s.archived_at is None]
    if p.archived_at is not None:
        return {"tone": "", "text": "Archived"}
    if p.step == "setup":
        return {"tone": "warn", "text": "Waiting for you: name it and add your notes"}
    if not active:
        return {"tone": "warn", "text": "Waiting for you: paste ChatGPT's answer"}
    done = sum(1 for s in active if s.status == "approved")
    if done == len(active):
        return {"tone": "good", "text": f"All {len(active)} shots approved"}
    return {"tone": "warn", "text": f"Waiting for you: {len(active) - done} of {len(active)} shots to finish"}


def _project_out(db: Session, p: FromVideoProject, detail: bool = False) -> dict:
    shots = db.query(FromVideoShot).filter_by(project_id=p.id).order_by(FromVideoShot.number).all()
    active = [s for s in shots if s.archived_at is None]
    out = {"id": p.id, "title": p.title, "notes": p.notes, "step": p.step, "archived": p.archived_at is not None,
           "created_at": p.created_at.isoformat() if p.created_at else None,
           "updated_at": p.updated_at.isoformat() if p.updated_at else None, "status": project_status(p, shots),
           "counts": {"shots": len(active), "approved": sum(s.status == "approved" for s in active),
                      "images": sum(1 for s in active if s.image), "clips": sum(1 for s in active if s.clip)}}
    if detail:
        flags = _flags_for(db, p.id, shots)
        refs = _active_refs(db, p.id)
        by_name = {r.name.strip().lower(): r for r in refs}
        out["shots"] = [_shot_out(s, flags.get(s.number, []), by_name) for s in active]
        out["archived_shots"] = [{"number": s.number, "line": s.line} for s in shots if s.archived_at is not None]
        out["counts"]["flagged"] = sum(1 for s in active if flags.get(s.number))
        out["references"] = [_ref_out(r) for r in refs]
        named = []
        for s in active:
            for name in s.refs or []:
                if name.strip().lower() not in {r.name.strip().lower() for r in refs if r.picture} and name not in named:
                    named.append(name)
        out["missing_references"] = named
        last = db.query(FromVideoPaste).filter_by(project_id=p.id).order_by(FromVideoPaste.id.desc()).first()
        out["pastes"] = db.query(FromVideoPaste).filter_by(project_id=p.id).count()
        out["last_paste"] = {"id": last.id, "at": last.created_at.isoformat() if last.created_at else None,
                             **(last.result or {})} if last else None
    return out


async def _body_to_file(request: Request, limit: int, what: str) -> Path:
    tmp = Path(tempfile.mkstemp(prefix="fv-upload-")[1])
    size = 0
    with open(tmp, "wb") as f:
        async for chunk in request.stream():
            size += len(chunk)
            if size > limit:
                f.close()
                tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"The {what} is larger than {limit // (1024 * 1024)} MB. Export a smaller file and try again.")
            f.write(chunk)
    if size == 0:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, f"The {what} was empty. Choose the file again.")
    return tmp


def _kind_of(path: Path) -> tuple[str, str] | None:
    """(kind, extension) from the file's first bytes, never from its name."""
    head = path.read_bytes()[:16]
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image", "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image", "jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image", "webp"
    if head[4:8] == b"ftyp":
        return "clip", "mov" if head[8:10] == b"qt" else "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "clip", "webm"
    return None


def _store(tmp: Path, folder: str, stem: str, ext: str, name: str, existing: list) -> dict:
    """Store under a NEW versioned key (never overwrites)."""
    v = 1 + len([f for f in existing if f])
    key = f"{folder}/{stem}-v{v}.{ext}"
    st = storage()
    while True:
        try:
            exists = st.local_path(key).exists() if hasattr(st, "local_path") else False
        except ValueError:
            exists = False
        if not exists:
            break
        v += 1
        key = f"{folder}/{stem}-v{v}.{ext}"
    types = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp", "mp4": "video/mp4", "mov": "video/quicktime", "webm": "video/webm",
             "mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4", "ogg": "audio/ogg", "flac": "audio/flac"}
    st.put_file(key, tmp, types[ext])
    data = tmp.read_bytes()
    return {"key": key, "name": re.sub(r"[^\w .()-]+", "_", name or f"{stem}.{ext}")[:120], "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "type": types[ext], "added_at": now().isoformat()}


# ---------------------------------------------------------------- projects
@router.get("/projects")
def list_projects(archived: bool = False, db: Session = Depends(get_db)):
    q = db.query(FromVideoProject)
    q = q.filter(FromVideoProject.archived_at.isnot(None)) if archived else q.filter(FromVideoProject.archived_at.is_(None))
    return [_project_out(db, p) for p in q.order_by(FromVideoProject.updated_at.desc()).all()]


@router.post("/projects")
def create_project(body: ProjectIn, db: Session = Depends(get_db)):
    p = FromVideoProject(title=(body.title or "").strip()[:200] or DEFAULT_TITLE, notes=body.notes or "", step="setup")
    db.add(p)
    db.commit()
    return _project_out(db, p, detail=True)


@router.get("/projects/{pid}")
def get_project(pid: int, db: Session = Depends(get_db)):
    return _project_out(db, _project(db, pid), detail=True)


@router.put("/projects/{pid}")
def update_project(pid: int, body: ProjectIn, db: Session = Depends(get_db)):
    p = _project(db, pid)
    if body.title is not None:
        if not body.title.strip():
            raise HTTPException(400, "Give the shot list a name.")
        p.title = body.title.strip()[:200]
    if body.notes is not None:
        p.notes = body.notes
    if body.done_setup and p.step == "setup":
        p.step = "paste"
    p.updated_at = now()
    db.commit()
    return _project_out(db, p, detail=True)


@router.post("/projects/{pid}/archive")
def archive_project(pid: int, db: Session = Depends(get_db)):
    p = _project(db, pid)
    p.archived_at = p.archived_at or now()
    db.commit()
    return _project_out(db, p)


@router.post("/projects/{pid}/unarchive")
def unarchive_project(pid: int, db: Session = Depends(get_db)):
    p = _project(db, pid)
    p.archived_at = None
    p.updated_at = now()
    db.commit()
    return _project_out(db, p)


# ---------------------------------------------------------------- paste
def apply_paste(db: Session, p: FromVideoProject, text: str) -> FromVideoPaste:
    """Store the paste verbatim, read it, and add or update shots by number. Attached files are always kept; a shot's
    replaced text goes to its history. An Approved shot whose text changes loses the approval (never gains one)."""
    paste = FromVideoPaste(project_id=p.id, text=text, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(), result={})
    db.add(paste)
    db.flush()
    parsed = F.parse_answer(text)
    if not parsed.shots:
        step1 = F.parse_step1(text)
        if step1.found:
            return _apply_step1(db, p, paste, step1)
    added, updated, unchanged, archived_touched = [], [], [], []
    for ps in parsed.shots:
        s = db.query(FromVideoShot).filter_by(project_id=p.id, number=ps.number).one_or_none()
        if s is None:
            s = FromVideoShot(project_id=p.id, number=ps.number, refs=[], extra={}, files_history=[], history=[], status="todo",
                              paste_id=paste.id)
            for k in MERGE_FIELDS:
                if k in ps.fields:
                    setattr(s, k, ps.fields[k])
            s.extra = dict(ps.extra)
            db.add(s)
            added.append(ps.number)
            continue
        old = {}
        for k in MERGE_FIELDS:
            if k in ps.fields and getattr(s, k) != ps.fields[k]:
                old[k] = getattr(s, k)
                setattr(s, k, ps.fields[k])
        new_extra = {**(s.extra or {}), **ps.extra}
        if new_extra != (s.extra or {}):
            old["extra"] = s.extra or {}
            s.extra = new_extra
        if not old:
            unchanged.append(ps.number)
            continue
        entry = {"paste_id": paste.id, "at": now().isoformat(), "old": old}
        if s.status == "approved":
            s.status = F.file_status(s.image, s.clip)
            s.approved_at = None
            entry["note"] = "The text changed, so the approval was removed. Check the shot again."
        s.history = [*(s.history or []), entry]
        s.paste_id = paste.id
        s.updated_at = now()
        updated.append(ps.number)
        if s.archived_at is not None:
            archived_touched.append(ps.number)
    paste.result = {"added": added, "updated": updated, "unchanged": unchanged, "archived_updated": archived_touched,
                    "flags": parsed.flags, "found": len(parsed.shots)}
    if p.step != "shots" and db.query(FromVideoShot).filter_by(project_id=p.id).count():
        p.step = "shots"
    p.updated_at = now()
    db.commit()
    return paste


def _apply_step1(db: Session, p: FromVideoProject, paste: FromVideoPaste, st: "F.Step1") -> FromVideoPaste:
    """A Step 1 answer: each character becomes (or updates) a character reference with its texts, the master room a set,
    and the who-speaks-and-listens table is kept as a project text. A locked reference is never changed: its new text is
    flagged instead. Pictures and voices are never touched."""
    flags = list(st.flags)
    added, updated, unchanged = [], [], []
    refs = {r.name.strip().lower(): r for r in _active_refs(db, p.id)}
    pos = max([r.position for r in db.query(FromVideoRef).filter_by(project_id=p.id).all()] or [0])
    for kind, items in (("character", st.characters), ("set", st.rooms)):
        for item in items:
            name = item["name"].strip()[:120]
            texts = {k: item[k] for k in STEP1_FIELDS if item.get(k)}
            r = refs.get(name.lower())
            if r is None:
                pos += 1
                r = FromVideoRef(project_id=p.id, name=name, kind=kind, picture=None, files_history=[], position=pos,
                                 text_history=[], **texts)
                db.add(r)
                refs[name.lower()] = r
                added.append(name)
                continue
            if r.kind != kind:
                flags.append({"kind": "unplaced", "message": f"{name} is already a {r.kind}, not a {kind}; this text was not used.",
                              "raw": "\n".join(f"{k}: {v}" for k, v in texts.items())})
                continue
            changed = {k: getattr(r, k) or "" for k, v in texts.items() if (getattr(r, k) or "") != v}
            if not changed:
                unchanged.append(name)
                continue
            if r.locked_at is not None:
                flags.append({"kind": "locked", "message": f"{name} is locked, so its new Step 1 text was not used. Press Unlock to "
                              "change on the Characters page, then paste again.", "raw": "\n".join(f"{k}: {texts[k]}" for k in changed)})
                continue
            for k in changed:
                setattr(r, k, texts[k])
            r.text_history = [*(r.text_history or []), {"paste_id": paste.id, "at": now().isoformat(), "old": changed}]
            r.updated_at = now()
            updated.append(name)
    if st.speakers is not None and _text_now(db, p.id, "speakers") != st.speakers:
        db.add(FromVideoText(project_id=p.id, kind="speakers", text=st.speakers, source="step1 paste"))
    paste.result = {"step1": True, "refs_added": added, "refs_updated": updated, "refs_unchanged": unchanged,
                    "speakers": st.speakers is not None, "added": [], "updated": [], "unchanged": [], "archived_updated": [],
                    "flags": flags, "found": 0}
    p.updated_at = now()
    db.commit()
    return paste


# ---------------------------------------------------------------- project texts (Style and rules)
def _text_rows(db: Session, pid: int, kind: str) -> list[FromVideoText]:
    owner = None if kind in STUDIO_TEXT_KINDS else pid
    return (db.query(FromVideoText).filter(FromVideoText.kind == kind,
            FromVideoText.project_id.is_(None) if owner is None else FromVideoText.project_id == owner)
            .order_by(FromVideoText.id.desc()).all())


def _text_now(db: Session, pid: int, kind: str) -> str:
    rows = _text_rows(db, pid, kind)
    return rows[0].text if rows else ""


def _text_out(rows: list[FromVideoText]) -> dict:
    cur = rows[0] if rows else None
    return {"text": cur.text if cur else "", "at": cur.created_at.isoformat() if cur and cur.created_at else None,
            "source": cur.source if cur else "", "versions": len(rows)}


@router.get("/projects/{pid}/texts")
def get_texts(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    return {k: {**_text_out(_text_rows(db, pid, k)), "studio_wide": k in STUDIO_TEXT_KINDS} for k in TEXT_KINDS}


class TextIn(BaseModel):
    text: str


@router.put("/projects/{pid}/texts/{kind}")
def put_text(pid: int, kind: str, body: TextIn, db: Session = Depends(get_db)):
    """Saved exactly as given (no trimming, no edits). An unchanged text adds no version."""
    _project(db, pid)
    if kind not in TEXT_KINDS:
        raise HTTPException(404, "Not found.")
    if len(body.text) > MAX_TEXT:
        raise HTTPException(413, f"That text is over {MAX_TEXT:,} characters. Paste a shorter one.")
    if _text_now(db, pid, kind) != body.text:
        db.add(FromVideoText(project_id=None if kind in STUDIO_TEXT_KINDS else pid, kind=kind, text=body.text, source="typed"))
        db.commit()
    return {**_text_out(_text_rows(db, pid, kind)), "studio_wide": kind in STUDIO_TEXT_KINDS}


@router.get("/projects/{pid}/texts/{kind}/history")
def text_history(pid: int, kind: str, db: Session = Depends(get_db)):
    """Every saved version, newest first, each exactly as saved."""
    _project(db, pid)
    if kind not in TEXT_KINDS:
        raise HTTPException(404, "Not found.")
    return [{"id": r.id, "text": r.text, "source": r.source, "at": r.created_at.isoformat() if r.created_at else None}
            for r in _text_rows(db, pid, kind)]


@router.post("/projects/{pid}/paste")
def paste_answer(pid: int, body: PasteIn, db: Session = Depends(get_db)):
    p = _project(db, pid)
    if not body.text.strip():
        raise HTTPException(400, "The box is empty. Paste ChatGPT's whole answer, then press Read it.")
    if len(body.text.encode("utf-8")) > MAX_PASTE:
        raise HTTPException(413, "That paste is over 2 MB. Paste one batch of shots at a time.")
    paste = apply_paste(db, p, body.text)
    return {"paste_id": paste.id, **paste.result, "project": _project_out(db, p, detail=True)}


@router.get("/projects/{pid}/pastes")
def list_pastes(pid: int, db: Session = Depends(get_db)):
    _project(db, pid)
    rows = db.query(FromVideoPaste).filter_by(project_id=pid).order_by(FromVideoPaste.id).all()
    return [{"id": r.id, "at": r.created_at.isoformat() if r.created_at else None, "chars": len(r.text), "sha256": r.sha256,
             **{k: (r.result or {}).get(k, []) for k in ("added", "updated", "unchanged")},
             "flags": len((r.result or {}).get("flags", []))} for r in rows]


@router.get("/projects/{pid}/pastes/{paste_id}")
def get_paste(pid: int, paste_id: int, db: Session = Depends(get_db)):
    r = db.get(FromVideoPaste, paste_id)
    if r is None or r.project_id != pid:
        raise HTTPException(404, "That paste is not in this shot list.")
    return {"id": r.id, "at": r.created_at.isoformat() if r.created_at else None, "text": r.text, "sha256": r.sha256,
            "result": r.result or {}}


# ---------------------------------------------------------------- shots
@router.get("/projects/{pid}/shots/{n}")
def get_shot(pid: int, n: int, db: Session = Depends(get_db)):
    _project(db, pid)
    shots = db.query(FromVideoShot).filter_by(project_id=pid).order_by(FromVideoShot.number).all()
    s = next((x for x in shots if x.number == n), None)
    if s is None:
        raise HTTPException(404, f"There is no shot {n} in this list. Paste ChatGPT's answer that has shot {n}.")
    flags = _flags_for(db, pid, shots)
    by_name = {r.name.strip().lower(): r for r in _active_refs(db, pid)}
    out = _shot_out(s, flags.get(n, []), by_name, full=True)
    numbers = [x.number for x in shots if x.archived_at is None]
    i = numbers.index(n) if n in numbers else -1
    out["prev"] = numbers[i - 1] if i > 0 else None
    out["next"] = numbers[i + 1] if 0 <= i < len(numbers) - 1 else None
    out["of"] = len(numbers)
    return out


@router.put("/projects/{pid}/shots/{n}/{what}")
async def attach(pid: int, n: int, what: str, request: Request, name: str = "", db: Session = Depends(get_db)):
    if what == "notes":
        body = NotesIn.model_validate(await request.json())
        s = _shot(db, pid, n)
        s.notes = body.notes
        db.commit()
        return {"notes": s.notes}
    if what not in ("image", "clip"):
        raise HTTPException(404, "Not found.")
    _project(db, pid)
    s = _shot(db, pid, n)
    label = "picture" if what == "image" else "clip"
    tmp = await _body_to_file(request, MAX_IMAGE if what == "image" else MAX_CLIP, label)
    try:
        k = _kind_of(tmp)
        if k is None or k[0] != what:
            want = "a PNG, JPEG or WebP picture" if what == "image" else "an MP4, MOV or WebM video"
            raise HTTPException(400, f"That file is not {want}. Choose the {label} you saved from "
                                     f"{'ChatGPT' if what == 'image' else 'the video app'}.")
        current = getattr(s, what)
        info = _store(tmp, f"from-video/{pid}/shot-{n:02d}", what, k[1], name, [*(s.files_history or []), current])
    finally:
        tmp.unlink(missing_ok=True)
    if current:
        s.files_history = [*(s.files_history or []), {**current, "was": what, "replaced_at": now().isoformat()}]
    setattr(s, what, info)
    if s.status == "approved":
        s.history = [*(s.history or []), {"at": now().isoformat(), "note": f"A new {label} was added, so the approval was removed."}]
    s.approved_at = None
    s.status = "image_ready" if what == "image" else "clip_ready"
    s.updated_at = now()
    db.commit()
    return get_shot(pid, n, db)


@router.post("/projects/{pid}/shots/{n}/looks-good")
def looks_good(pid: int, n: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The owner's click. The only code path that sets Approved."""
    s = _shot(db, pid, n)
    if not s.clip:
        raise HTTPException(400, "Add the clip first: Looks good approves the finished clip.")
    s.status = "approved"
    s.approved_at = now()
    s.approved_by = user
    s.history = [*(s.history or []), {"at": s.approved_at.isoformat(), "note": "Looks good (the owner's click)."}]
    db.commit()
    return get_shot(pid, n, db)


@router.post("/projects/{pid}/shots/{n}/{action}")
def shot_action(pid: int, n: int, action: str, db: Session = Depends(get_db)):
    s = _shot(db, pid, n)
    if action == "redo":
        s.status = "redo"
        s.approved_at = None
        s.history = [*(s.history or []), {"at": now().isoformat(), "note": "Redo."}]
    elif action == "archive":
        s.archived_at = s.archived_at or now()
    elif action == "unarchive":
        s.archived_at = None
    else:
        raise HTTPException(404, "Not found.")
    s.updated_at = now()
    db.commit()
    return get_shot(pid, n, db)


# ---------------------------------------------------------------- references
@router.get("/projects/{pid}/refs")
def list_refs(pid: int, archived: bool = False, db: Session = Depends(get_db)):
    _project(db, pid)
    q = db.query(FromVideoRef).filter_by(project_id=pid)
    q = q.filter(FromVideoRef.archived_at.isnot(None)) if archived else q.filter(FromVideoRef.archived_at.is_(None))
    return [_ref_out(r) for r in q.order_by(FromVideoRef.position, FromVideoRef.id).all()]


async def _ref_picture(request: Request, pid: int, stem: str, name: str, existing: list) -> dict:
    tmp = await _body_to_file(request, MAX_IMAGE, "picture")
    try:
        k = _kind_of(tmp)
        if k is None or k[0] != "image":
            raise HTTPException(400, "That file is not a PNG, JPEG or WebP picture. Choose your own picture of this character or set.")
        return _store(tmp, f"from-video/{pid}/refs", stem, k[1], name, existing)
    finally:
        tmp.unlink(missing_ok=True)


@router.put("/projects/{pid}/refs")
async def add_ref(pid: int, request: Request, name: str, kind: str = "character", file: str = "", db: Session = Depends(get_db)):
    _project(db, pid)
    clean = name.strip()
    if not clean:
        raise HTTPException(400, "Give the reference a name, the same name the shots use (for example Kay).")
    if kind not in ("character", "set"):
        raise HTTPException(400, "Choose Character or Set.")
    if any(r.name.strip().lower() == clean.lower() for r in _active_refs(db, pid)):
        raise HTTPException(409, f"There is already a reference called {clean}. Use Replace picture on it instead.")
    pos = 1 + max([r.position for r in db.query(FromVideoRef).filter_by(project_id=pid).all()] or [0])
    slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")[:40] or "ref"
    info = await _ref_picture(request, pid, f"{pos:02d}-{slug}", file, [])
    r = FromVideoRef(project_id=pid, name=clean[:120], kind=kind, picture=info, files_history=[], position=pos)
    db.add(r)
    db.commit()
    return _ref_out(r)


def _ref(db: Session, pid: int, rid: int, unlocked: bool = False) -> FromVideoRef:
    r = db.get(FromVideoRef, rid)
    if r is None or r.project_id != pid:
        raise HTTPException(404, "That reference is not in this shot list.")
    if unlocked and r.locked_at is not None:
        raise HTTPException(409, f"{r.name} is locked. Press Unlock to change first.")
    return r


@router.put("/projects/{pid}/refs/{rid}/picture")
async def replace_ref_picture(pid: int, rid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    r = _ref(db, pid, rid, unlocked=True)
    slug = re.sub(r"[^a-z0-9]+", "-", r.name.lower()).strip("-")[:40] or "ref"
    info = await _ref_picture(request, pid, f"{r.position:02d}-{slug}", file, [*(r.files_history or []), r.picture])
    if r.picture:
        r.files_history = [*(r.files_history or []), {**r.picture, "replaced_at": now().isoformat()}]
    r.picture = info
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


# ---------------------------------------------------------------- characters (milestone 3)
MAX_VOICE = 50 * 1024 * 1024


def _audio_kind(path: Path) -> str | None:
    """The audio file's extension from its first bytes, never from its name."""
    head = path.read_bytes()[:16]
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "mp3"
    if head[4:8] == b"ftyp" and head[8:11] in (b"M4A", b"M4B", b"mp4", b"iso", b"dash"):
        return "m4a"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"fLaC"):
        return "flac"
    return None


class StyleLockIn(BaseModel):
    text: str


@router.get("/style-lock")
def get_style_lock(db: Session = Depends(get_db)):
    from .settings_store import get_section
    return {"text": get_section(db, "voiced").get("style_lock", "")}


@router.put("/style-lock")
def put_style_lock(body: StyleLockIn, db: Session = Depends(get_db)):
    from .settings_store import put_section
    text = body.text.strip()
    if len(text) > 4000:
        raise HTTPException(400, "The style lock is longer than 4000 characters. Shorten it and save again.")
    return {"text": put_section(db, "voiced", {"style_lock": text}).get("style_lock", "")}


@router.get("/voice-library")
def voice_library(db: Session = Depends(get_db)):
    """The approved voices listed in Settings > Voice (one per line). Reading the list makes no call."""
    from .settings_store import get_section
    from .voice_library import parse_library
    return [{"id": v.id, "label": v.label, "gender": v.gender, "description": v.description}
            for v in parse_library(get_section(db, "voice").get("library", ""))]


class DescriptionIn(BaseModel):
    description: str


@router.put("/projects/{pid}/refs/{rid}/description")
def put_ref_description(pid: int, rid: int, body: DescriptionIn, db: Session = Depends(get_db)):
    r = _ref(db, pid, rid, unlocked=True)
    r.description = body.description.strip()[:1000]
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


def _keep_old_voice(r: FromVideoRef) -> None:
    if r.voice:
        r.voice_history = [*(r.voice_history or []), {**r.voice, "replaced_at": now().isoformat()}]


@router.put("/projects/{pid}/refs/{rid}/voice")
async def put_ref_voice(pid: int, rid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    """The owner's own recording for this character (stored under a new versioned key; the old one is kept)."""
    r = _ref(db, pid, rid, unlocked=True)
    if r.kind != "character":
        raise HTTPException(400, "Only a character has a voice.")
    tmp = await _body_to_file(request, MAX_VOICE, "recording")
    try:
        ext = _audio_kind(tmp)
        if ext is None:
            raise HTTPException(400, "That file is not an MP3, WAV, M4A, OGG or FLAC recording. Export the recording as one of those and try again.")
        slug = re.sub(r"[^a-z0-9]+", "-", r.name.lower()).strip("-")[:40] or "voice"
        olds = [v for v in [*(r.voice_history or []), r.voice] if v and v.get("source") != "library"]
        info = _store(tmp, f"from-video/{pid}/voices", f"{r.position:02d}-{slug}", ext, file, olds)
    finally:
        tmp.unlink(missing_ok=True)
    _keep_old_voice(r)
    r.voice = {"source": "upload", **info}
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


class LibraryVoiceIn(BaseModel):
    id: str


@router.put("/projects/{pid}/refs/{rid}/voice-library")
def put_ref_library_voice(pid: int, rid: int, body: LibraryVoiceIn, db: Session = Depends(get_db)):
    from .settings_store import get_section
    from .voice_library import parse_library
    r = _ref(db, pid, rid, unlocked=True)
    if r.kind != "character":
        raise HTTPException(400, "Only a character has a voice.")
    lib = {v.id: v for v in parse_library(get_section(db, "voice").get("library", ""))}
    v = lib.get(body.id.strip().lower())
    if v is None:
        raise HTTPException(400, "That voice is not in the voice library. Add it in Settings > Voice, then pick it again.")
    _keep_old_voice(r)
    r.voice = {"source": "library", "id": v.id, "label": v.label, "gender": v.gender, "description": v.description}
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


@router.post("/projects/{pid}/refs/{rid}/{action}")
def ref_action(pid: int, rid: int, action: str, db: Session = Depends(get_db)):
    r = _ref(db, pid, rid)
    if action == "lock":
        if not r.picture:
            raise HTTPException(409, f"Add the {'picture of the set' if r.kind == 'set' else 'full-body picture'} of {r.name} first, then lock it.")
        if r.kind == "character" and not any((getattr(r, k) or "").strip() for k in ("description", "headwear", "accessories", "torso_colour")):
            raise HTTPException(409, f"Write what identifies {r.name} (headwear, torso colour, accessories) first, then lock it.")
        r.locked_at = r.locked_at or now()
    elif action == "unlock":
        r.locked_at = None
    elif action == "archive":
        if r.locked_at is not None:
            raise HTTPException(409, f"{r.name} is locked. Press Unlock to change first.")
        r.archived_at = r.archived_at or now()
    elif action == "unarchive":
        if any(x.id != r.id and x.name.strip().lower() == r.name.strip().lower() for x in _active_refs(db, pid)):
            raise HTTPException(409, f"Another reference is already called {r.name}. Archive that one first.")
        r.archived_at = None
    else:
        raise HTTPException(404, "Not found.")
    db.commit()
    return _ref_out(r)
