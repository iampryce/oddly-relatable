"""Voiced Skit "From video" API (docs/voiced-from-video-plan-v2.md). Free: no AI call, no paid service, no network.

  GET    /api/from-video/projects                       recent projects (?archived=1: the archived ones)
  POST   /api/from-video/projects                       {title?, notes?}
  GET    /api/from-video/projects/{id}                  project, shots with status and flags, references, last paste
  PUT    /api/from-video/projects/{id}                  {title?, notes?, done_setup?}
  POST   /api/from-video/projects/{id}/archive | unarchive
  POST   /api/from-video/projects/{id}/paste            {text}: stored verbatim, read into shots (adds or updates by number)
  GET    /api/from-video/projects/{id}/pastes           every paste (summary); /pastes/{pid}: the verbatim text
  GET    /api/from-video/projects/{id}/shots/{n}        one shot in full (texts exactly as stored, references, history)
  PUT    /api/from-video/projects/{id}/shots/{n}/image  the picture as the request body (PNG, JPEG, WebP); M4d: it goes into
                                                        the shot's start frame (a new draft frame when the shot has none)
  PUT    /api/from-video/projects/{id}/shots/{n}/clip   the clip as the request body (MP4, MOV, WebM)
  PUT    /api/from-video/projects/{id}/shots/{n}/notes  {notes}: the owner's own notes
  PUT    /api/from-video/projects/{id}/shots/{n}/frame  {frame_id | null}: the shot's start frame (M4d, from_video_frames.py)
  POST   /api/from-video/projects/{id}/shots/{n}/approve      the owner's Approve click: the ONLY way to Approved, and the
                                                              ONLY way a production snapshot is made (M4b; needs picture and clip)
  POST   /api/from-video/projects/{id}/shots/{n}/copies       {version_id}: a Copy press of a prompt version (M4b)
  POST   /api/from-video/projects/{id}/shots/{n}/redo | archive | unarchive
  PUT    /api/from-video/projects/{id}/refs?name=&kind=  a new reference picture (body); refs/{rid}/picture replaces it
  POST   /api/from-video/projects/{id}/refs/{rid}/archive | unarchive
  PUT    /api/from-video/projects/{id}/refs/{rid}/description | voice | voice-library; POST refs/{rid}/lock | unlock
  GET    /api/from-video/style-lock | voice-library      the studio style lock (one setting) and the Settings voice list
  GET    /api/from-video/projects/{id}/texts             style lock, acting bible, rules, speakers table, opening template
  PUT    /api/from-video/projects/{id}/texts/{kind}      {text}: saved exactly as given, as a new version; /history: all versions
M4a (docs/production-dashboard-plan.md): a reference points to ONE version in the shared library (from_video_library.py);
its picture, identity texts and voice are that version's. A locked version never changes (the server refuses, and the
database rejects it: immutability.py). The acting bible is shared and pinned per project; the two prompt prefixes are
shared, locked and versioned, and only warn.
  POST   /api/from-video/projects/{id}/refs/{rid}/new-version   a new draft copied from the version used; the project uses it
  POST   /api/from-video/projects/{id}/refs/{rid}/use           {number}: use another version of the same library item
  POST   /api/from-video/projects/{id}/refs/library             {gid}: add a library character or set to this project
  POST   /api/from-video/projects/{id}/step1/resolve            {paste_id, name, choice: library|new, gid}: the owner's choice
  PUT    /api/from-video/projects/{id}/acting-bible             {text_id}: pin an approved shared acting bible version
A paste with no shots that reads as a Step 1 answer (who speaks and listens, cast, character sheets, master room) adds or
updates the characters and the set, and keeps the speakers table as a project text.
Nothing is deleted: archive only, and a replaced file stays stored (files_history).
"""
from __future__ import annotations

import hashlib
import io
import re
import tempfile
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session, object_session

from . import from_video as F
from .auth import current_user
from .db import get_db
from .models import FromVideoPaste, FromVideoProject, FromVideoRef, FromVideoShot, FromVideoText, LibraryItem, now
from .storage import storage

router = APIRouter(prefix="/api/from-video", dependencies=[Depends(current_user)])

MAX_PASTE = 2 * 1024 * 1024
MAX_IMAGE = 30 * 1024 * 1024
MAX_CLIP = 300 * 1024 * 1024
DEFAULT_TITLE = "New shot list"
MERGE_FIELDS = ("start_s", "end_s", "seconds", "speaker", "line", "image_prompt", "video_prompt", "refs", *F.ACTING_FIELDS)
STEP1_FIELDS = ("role", "headwear", "accessories", "torso_colour", "sheet_prompt")
# Project texts (Style and rules page). The opening template is studio-wide (project_id NULL); the rest belong to a project.
TEXT_KINDS = ("style_lock", "acting_bible", "rules", "speakers", "opening_template", "image_prefix", "video_prefix")
STUDIO_TEXT_KINDS = ("opening_template", "image_prefix", "video_prefix")
PREFIX_KINDS = ("image_prefix", "video_prefix")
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
    """A project reference with the texts, picture and voice of the library version it uses (M4a). `role` is the project's."""
    db = object_session(r)
    v = L.version_of(db, r)
    return {"id": r.id, "name": r.name, "kind": r.kind, "position": r.position, "picture": _file_out(v.picture),
            "archived": r.archived_at is not None, "replaced": len(v.files_history or []),
            "description": v.description or "", "locked": v.status == "locked",
            "locked_at": v.locked_at.isoformat() if v.locked_at else None, "voice": _voice_out(v.voice),
            "role": r.role or "", **{k: getattr(v, k) or "" for k in ("headwear", "accessories", "torso_colour", "sheet_prompt", "set_notes")},
            "library": L.ref_library(db, r, v)}


def _picture_of(r: FromVideoRef):
    return L.version_of(object_session(r), r).picture


def _shot_dict(s: FromVideoShot) -> dict:
    return {"number": s.number, "line": s.line, "seconds": s.seconds, "image_prompt": s.image_prompt,
            "video_prompt": s.video_prompt, "refs": s.refs or []}


def _shot_out(s: FromVideoShot, flags: list, refs_by_name: dict, full: bool = False) -> dict:
    db = object_session(s)
    frame = FR.frame_of(db, s)
    out = {"number": s.number, "start_s": s.start_s, "end_s": s.end_s, "seconds": s.seconds, "speaker": s.speaker,
           "line": s.line, "image_prompt": s.image_prompt, "video_prompt": s.video_prompt, "refs": s.refs or [],
           "extra": s.extra or {}, "status": s.status, "status_label": F.STATUS_LABEL.get(s.status, s.status),
           "status_text": F.STATUS_TEXT.get(s.status, s.status), "image": _file_out(FR.start_picture(db, s)), "clip": _file_out(s.clip),
           "frame": FR.frame_out(db, frame, brief=True) if frame else None,
           "notes": s.notes, "flags": flags, "archived": s.archived_at is not None,
           "approved_at": s.approved_at.isoformat() if s.approved_at else None,
           **{k: getattr(s, k) or "" for k in F.ACTING_FIELDS}}
    if full:
        out["references"] = [{"name": name, "ref": _ref_out(refs_by_name[name.strip().lower()])
                              if name.strip().lower() in refs_by_name else None} for name in (s.refs or [])]
        out["history"] = s.history or []
        olds = [*(s.files_history or []),                       # M4d: the start frame's replaced pictures are listed too
                *[{**f, "was": "image", "frame": FR.full_label(frame)} for f in ((frame.files_history or []) if frame else [])]]
        out["files_history"] = [{k: v for k, v in (f or {}).items() if k != "key"} | {"url": storage().url(f["key"])}
                                for f in olds if f and f.get("key")]
    return out


def _flags_for(db: Session, pid: int, shots: list[FromVideoShot]) -> dict[int, list]:
    with_picture = {r.name for r in _active_refs(db, pid) if _picture_of(r)}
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
                      "images": sum(1 for s in active if FR.start_picture(db, s)), "clips": sum(1 for s in active if s.clip),
                      "frames": len(FR.frames(db, p.id))}}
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
                if name.strip().lower() not in {r.name.strip().lower() for r in refs if _picture_of(r)} and name not in named:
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


def _store(tmp: Path, folder: str, stem: str, ext: str, name: str, existing: list, allow_private: bool = False,
           voice_track: bool = False) -> dict:
    """Store under a NEW versioned key (never overwrites). Every production upload passes here, so this is where a file of
    the private reference pack (M4c) is refused: by its sha256, and by a destination under private/. A project's voice
    track (M4d) is refused here too, by its sha256, everywhere but the voice-track route itself."""
    if not allow_private:
        RF.refuse_reference_file(tmp, folder)
    if not voice_track:
        FR.refuse_voice_track(tmp)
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
    added, updated, unchanged, archived_touched, touched = [], [], [], [], []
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
            touched.append(s)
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
            s.status = F.file_status(FR.start_picture(db, s), s.clip)
            s.approved_at = None
            entry["note"] = "The text changed, so the approval was removed. Check the shot again."
        s.history = [*(s.history or []), entry]
        s.paste_id = paste.id
        s.updated_at = now()
        updated.append(ps.number)
        touched.append(s)
        if s.archived_at is not None:
            archived_touched.append(ps.number)
    for s in touched:                                   # M4b: a changed prompt becomes a new prompt version
        T.sync_prompts(db, s, paste.id)
    paste.result = {"added": added, "updated": updated, "unchanged": unchanged, "archived_updated": archived_touched,
                    "flags": parsed.flags, "found": len(parsed.shots)}
    if p.step != "shots" and db.query(FromVideoShot).filter_by(project_id=p.id).count():
        p.step = "shots"
    p.updated_at = now()
    db.commit()
    return paste


STEP1_TEXTS = ("headwear", "accessories", "torso_colour", "sheet_prompt")


def _step1_texts(item: dict) -> dict:
    """The library texts a Step 1 entry gives (role stays on the project reference)."""
    return {k: item[k] for k in STEP1_TEXTS if item.get(k)}


def _step1_entry(db: Session, p: FromVideoProject, paste: FromVideoPaste, kind: str, item: dict, r: FromVideoRef,
                 result: dict) -> None:
    """One Step 1 character or set that this project already has. No existing version is ever changed (locked or draft):
    a text that differs makes a NEW draft version marked "not yet locked"; the project keeps the version it uses. A text
    identical to an existing version of the item makes nothing new. A differing role (the project's own) is updated with
    its old value kept in the reference's text_history."""
    name = r.name
    texts = _step1_texts(item)
    role = item.get("role") or ""
    if role and role != (r.role or ""):
        r.text_history = [*(r.text_history or []), {"paste_id": paste.id, "at": now().isoformat(), "old": {"role": r.role or ""}}]
        r.role = role
    v = L.version_of(db, r)
    differs = {k: t for k, t in texts.items() if (getattr(v, k) or "") != t}
    if not differs:
        result["unchanged"].append(name)
        return
    lib_item = L.item_of(db, v)
    for other in L.versions(db, lib_item.id):
        merged = {k: getattr(v, k) or "" for k in L.TEXT_FIELDS} | texts
        if all((getattr(other, k) or "") == merged[k] for k in L.TEXT_FIELDS) and other.id != v.id:
            result["unchanged"].append(name)
            result["flags"].append({"kind": "draft exists", "raw": "\n".join(f"{k}: {t}" for k, t in differs.items()),
                                    "message": f"{name}: this Step 1 text is already in version {other.number} "
                                               f"({'locked' if other.status == 'locked' else 'draft, not yet locked'}). "
                                               f"This project still uses version {v.number}; nothing new was made."})
            return
    d = L.new_draft(db, lib_item, v, "step1 paste", paste_id=paste.id, texts=texts)
    result["drafts"].append({"name": name, "number": d.number, "uses": v.number})


def _step1_add(db: Session, p: FromVideoProject, paste: FromVideoPaste, kind: str, item: dict, lib_item=None) -> FromVideoRef:
    """Add a Step 1 character or set to this project: as a NEW library item (draft version 1), or, when the owner chose a
    library item, pointing to that item's newest locked version (else its newest version)."""
    name = item["name"].strip()[:120]
    pos = 1 + max([x.position for x in db.query(FromVideoRef).filter_by(project_id=p.id).all()] or [0])
    if lib_item is None:
        _, v = L.create_item(db, name, kind, _step1_texts(item), source="step1 paste", paste_id=paste.id)
    else:
        vs = L.versions(db, lib_item.id)
        locked = [x for x in vs if x.status == "locked"]
        v = (locked or vs)[-1]
    r = FromVideoRef(project_id=p.id, name=name, kind=kind, picture=None, files_history=[], position=pos, text_history=[],
                     role=item.get("role") or "", library_version_id=v.id)
    db.add(r)
    db.flush()
    return r


def _library_matches(db: Session, name: str, kind: str, taken: set) -> list:
    return [i for i in db.query(LibraryItem).filter(LibraryItem.kind == kind, LibraryItem.archived_at.is_(None)).all()
            if i.name.strip().lower() == name.strip().lower() and i.gid not in taken]


def _apply_step1(db: Session, p: FromVideoProject, paste: FromVideoPaste, st: "F.Step1") -> FromVideoPaste:
    """A Step 1 answer (M4a). For a name this project already has: see _step1_entry (never changes a version; a different
    text becomes a new draft). For a new name: when the shared library already has an item with that name, nothing is linked
    by guess: a "library_match" flag asks the owner to choose (POST step1/resolve). Otherwise a new library item is made with
    draft version 1. The who-speaks-and-listens table is kept as a project text. Pictures and voices are never touched."""
    result = {"flags": list(st.flags), "added": [], "drafts": [], "unchanged": []}
    refs = {r.name.strip().lower(): r for r in _active_refs(db, p.id)}
    taken = {L.item_of(db, L.version_of(db, r)).gid for r in refs.values()}
    for kind, items in (("character", st.characters), ("set", st.rooms)):
        for item in items:
            name = item["name"].strip()[:120]
            r = refs.get(name.lower())
            if r is not None:
                if r.kind != kind:
                    result["flags"].append({"kind": "unplaced", "message": f"{name} is already a {r.kind}, not a {kind}; this text was not used.",
                                            "raw": "\n".join(f"{k}: {v}" for k, v in item.items() if k != "name")})
                    continue
                _step1_entry(db, p, paste, kind, item, r, result)
                continue
            matches = _library_matches(db, name, kind, taken)
            if matches:
                result["flags"].append({
                    "kind": "library_match", "name": name, "ref_kind": kind,
                    "message": f"{name} is already in the library ({', '.join(m.gid for m in matches)}). Nothing was linked by "
                               f"guess: choose to use the library's {name}, or make a new {name}.",
                    "raw": "\n".join(f"{k}: {v}" for k, v in item.items() if k != "name"),
                    "options": [{"gid": m.gid, "name": m.name, "used_by": len(L.used_by(db, m))} for m in matches]})
                continue
            refs[name.lower()] = _step1_add(db, p, paste, kind, item)
            result["added"].append(name)
    if st.speakers is not None and _text_now(db, p.id, "speakers") != st.speakers:
        db.add(FromVideoText(project_id=p.id, kind="speakers", text=st.speakers, source="step1 paste"))
    paste.result = {"step1": True, "refs_added": result["added"], "refs_updated": [], "refs_drafts": result["drafts"],
                    "refs_unchanged": result["unchanged"], "speakers": st.speakers is not None, "added": [], "updated": [],
                    "unchanged": [], "archived_updated": [], "flags": result["flags"], "found": 0}
    p.updated_at = now()
    db.commit()
    return paste


class ResolveIn(BaseModel):
    paste_id: int
    name: str
    choice: str               # library | new
    gid: str = ""


@router.post("/projects/{pid}/step1/resolve")
def resolve_step1(pid: int, body: ResolveIn, db: Session = Depends(get_db)):
    """The owner's choice for a Step 1 name that is already in the library. The paste is read again from its stored text."""
    p = _project(db, pid)
    paste = db.get(FromVideoPaste, body.paste_id)
    if paste is None or paste.project_id != pid:
        raise HTTPException(404, "That paste is not in this shot list.")
    flags = list((paste.result or {}).get("flags") or [])
    idx = next((i for i, f in enumerate(flags) if f.get("kind") == "library_match" and f.get("name") == body.name), None)
    if idx is None:
        raise HTTPException(404, f"There is no open choice for {body.name} in that paste.")
    if flags[idx].get("resolved"):
        raise HTTPException(409, f"{body.name} was already chosen: {flags[idx]['resolved']}.")
    kind = flags[idx].get("ref_kind") or "character"
    st = F.parse_step1(paste.text)
    item = next((x for x in (st.characters if kind == "character" else st.rooms) if x["name"].strip()[:120] == body.name), None)
    if item is None:
        raise HTTPException(409, f"{body.name} is no longer in that paste's text.")
    if any(r.name.strip().lower() == body.name.strip().lower() for r in _active_refs(db, pid)):
        raise HTTPException(409, f"This shot list already has {body.name}. Archive it first to choose again.")
    if body.choice == "library":
        lib_item = db.query(LibraryItem).filter_by(gid=body.gid).one_or_none()
        if lib_item is None or lib_item.gid not in {o["gid"] for o in flags[idx].get("options") or []}:
            raise HTTPException(400, "Choose one of the library items offered for this name.")
        r = _step1_add(db, p, paste, kind, item, lib_item=lib_item)
        result = {"flags": [], "added": [], "drafts": [], "unchanged": []}
        _step1_entry(db, p, paste, kind, item, r, result)
        v = L.version_of(db, r)
        done = (f"uses the library's {body.name} ({lib_item.gid}), version {v.number}"
                + (f"; the different Step 1 text is in new draft version {result['drafts'][0]['number']}" if result["drafts"] else ""))
    elif body.choice == "new":
        _step1_add(db, p, paste, kind, item)
        done = f"made a new {body.name} (draft version 1)"
    else:
        raise HTTPException(400, "Choose library or new.")
    flags[idx] = {**flags[idx], "resolved": done}
    paste.result = {**(paste.result or {}), "flags": flags}
    p.updated_at = now()
    db.commit()
    return {"project": _project_out(db, p, detail=True), "resolved": done}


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


def prefix_rows(db: Session, kind: str) -> list[FromVideoText]:
    """The versions of a shared prompt prefix, newest first. Version 1 is the owner's sentence (migration 0031); a database
    made without the migration (tests) stores it here the first time it is read."""
    rows = _text_rows(db, 0, kind)
    if not rows:
        db.add(FromVideoText(project_id=None, kind=kind, text=F.PREFIXES[kind], source="owner 2026-12-13"))
        db.commit()
        rows = _text_rows(db, 0, kind)
    return rows


def _bible_info(db: Session, p: FromVideoProject) -> dict:
    """The shared acting bible as this project sees it: the pinned version, the approved versions it may choose, and how
    many of its own pre-M4a acting-bible texts are kept (read-only)."""
    own = _text_rows(db, p.id, "acting_bible")
    approved = [{"id": b["id"], "number": b["number"]} for b in L.bible_out(db) if b["approved_at"]]
    return {**_text_out(own), "text": "", "studio_wide": True, "pinned": L.bible_version(db, p.acting_bible_text_id),
            "approved": sorted(approved, key=lambda a: a["number"])}


@router.get("/projects/{pid}/texts")
def get_texts(pid: int, db: Session = Depends(get_db)):
    p = _project(db, pid)
    out = {}
    for k in TEXT_KINDS:
        if k == "acting_bible":
            out[k] = _bible_info(db, p)
        elif k in PREFIX_KINDS:
            out[k] = {**_text_out(prefix_rows(db, k)), "studio_wide": True}
        else:
            out[k] = {**_text_out(_text_rows(db, pid, k)), "studio_wide": k in STUDIO_TEXT_KINDS}
    return out


class TextIn(BaseModel):
    text: str
    confirm: bool = False      # a prefix is only changed with the owner's confirmation (a new version)


@router.put("/projects/{pid}/texts/{kind}")
def put_text(pid: int, kind: str, body: TextIn, db: Session = Depends(get_db)):
    """Saved exactly as given (no trimming, no edits). An unchanged text adds no version."""
    _project(db, pid)
    if kind not in TEXT_KINDS:
        raise HTTPException(404, "Not found.")
    if kind == "acting_bible":
        raise HTTPException(409, "The acting bible is shared now: paste it in Library › Acting bible, approve it there, then "
                                 "choose that version on this project's Style and rules page.")
    if kind in PREFIX_KINDS:
        prefix_rows(db, kind)
        if not body.text.strip():
            raise HTTPException(400, "A prefix cannot be empty. Paste the whole opening sentence.")
        if not body.confirm:
            raise HTTPException(409, "Changing a prefix makes a new version. Confirm to save it.")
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
    out["prefix_warnings"] = F.prefix_warnings(s.image_prompt or "", s.video_prompt or "", prefix_rows(db, "image_prefix")[0].text,
                                               prefix_rows(db, "video_prefix")[0].text)
    frame = FR.frame_of(db, s)
    out["frame"] = FR.frame_out(db, frame) if frame else None
    out["frames"] = [{"id": f.id, "full_label": FR.full_label(f), "locked": f.status == "locked"} for f in FR.frames(db, pid)]
    plan = _zip_plan(db, s, by_name)
    out["references_zip"] = {**plan, "files": [{k: v for k, v in f.items() if k != "key"} for f in plan["files"]]}
    out.update(T.shot_trace(db, s))
    return out


# ---------------------------------------------------------------- P2: Download references (one zip per shot; free, read-only)
ZIP_UNSAFE = re.compile(r'[/\\:*?"<>|\x00-\x1f]')


def _zip_plan(db: Session, s: FromVideoShot, by_name: dict) -> dict:
    """What "Download references" gives for one shot: for each character or set the shot names, in the shot's order, the
    picture of the library version this project uses. File names: "1 Kay.png", "3 Set - Flat living room.png" (the number is
    the place in the shot's list, so two names never clash; characters a file name cannot hold become "-"). A reference
    without a picture is left out and listed as missing; a draft version goes in and is listed. Only these pictures: never
    reference video, reference audio, contact sheets, angle pictures or the voice track. M4d: the shot's start frame, when it
    has a picture, goes first ("0 Start frame - FRAME_01 Wide office.png"; a draft frame is listed with the drafts)."""
    files, missing, drafts = [], [], []
    frame = FR.frame_of(db, s)                                                   # M4d: the start frame goes in first
    fpic = frame.picture if frame is not None else None
    if fpic and fpic.get("key") and not RF.is_private_key(fpic.get("key")):
        ext = Path(fpic["key"]).suffix.lower()
        ext = ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else ".png"
        draft = frame.status != "locked"
        if draft:
            drafts.append(FR.full_label(frame))
        files.append({"file": f"0 Start frame - {ZIP_UNSAFE.sub('-', FR.full_label(frame)).strip()}{ext}",
                      "name": FR.full_label(frame), "kind": "frame", "draft": draft, "key": fpic["key"]})
    for i, name in enumerate(s.refs or [], 1):
        r = by_name.get(name.strip().lower())
        v = L.version_of(db, r) if r is not None else None
        pic = v.picture if v is not None else None
        if not pic or not pic.get("key") or RF.is_private_key(pic.get("key")):     # never a reference-pack file (M4c)
            missing.append(name)
            continue
        ext = Path(pic["key"]).suffix.lower()
        ext = ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else ".png"
        label = f"Set - {r.name}" if r.kind == "set" else r.name
        draft = v.status != "locked"
        if draft:
            drafts.append(r.name)
        files.append({"file": f"{i} {ZIP_UNSAFE.sub('-', label).strip() or 'reference'}{ext}", "name": r.name, "kind": r.kind,
                      "draft": draft, "key": pic["key"]})
    return {"files": files, "missing": missing, "drafts": drafts}


@router.get("/projects/{pid}/shots/{n}/references.zip")
def references_zip(pid: int, n: int, db: Session = Depends(get_db)):
    """The shot's reference pictures as one zip, read from the studio's own storage. Read-only: nothing in the project
    changes and nothing is stored; no outside service is called."""
    _project(db, pid)
    s = db.query(FromVideoShot).filter_by(project_id=pid, number=n).first()
    if s is None or s.archived_at is not None:
        raise HTTPException(404, f"There is no shot {n} in this list.")
    plan = _zip_plan(db, s, {r.name.strip().lower(): r for r in _active_refs(db, pid)})
    if not plan["files"]:
        raise HTTPException(404, f"Shot {n} has no reference pictures yet. Add them on Characters, or a start frame on Frames.")
    st, buf = storage(), io.BytesIO()
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for i, f in enumerate(plan["files"]):
            src = st.local_path(f["key"])
            if src is None or not src.exists():
                try:
                    src = st.get_to_file(f["key"], Path(td) / f"{i}")
                except Exception:  # noqa: BLE001
                    raise HTTPException(409, f"The picture of {f['name']} is missing from storage. Add it again on Characters.")
            z.write(src, f["file"])
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="shot-{n:02d}-references.zip"'})


@router.put("/projects/{pid}/shots/{n}/{what}")
async def attach(pid: int, n: int, what: str, request: Request, name: str = "", db: Session = Depends(get_db)):
    if what == "notes":
        body = NotesIn.model_validate(await request.json())
        s = _shot(db, pid, n)
        s.notes = body.notes
        db.commit()
        return {"notes": s.notes}
    if what == "frame":                                                 # M4d: link the shot to a frame, or to none
        return FR.link_frame(pid, n, FR.LinkIn.model_validate(await request.json()), db)
    if what not in ("image", "clip"):
        raise HTTPException(404, "Not found.")
    _project(db, pid)
    s = _shot(db, pid, n)
    if what == "image":                                                 # M4d: a shot's picture is its start frame's picture
        frame = FR.frame_of(db, s)
        if frame is not None:
            FR.draft_only(frame)
        else:
            frame = FR.new_frame(db, pid, f"Shot {n:02d}", s)
            FR.link(db, s, frame)
        await FR.store_picture(db, frame, request, name, s)
        db.commit()
        return get_shot(pid, n, db)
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
        T.current_upload(db, s, T.UPLOAD_KIND[what], create=True)     # the replaced file keeps (or gets) its upload row
        s.files_history = [*(s.files_history or []), {**current, "was": what, "replaced_at": now().isoformat()}]
    setattr(s, what, info)
    T.add_upload(db, s, what, info)                                    # M4b: what this picture or clip was made from
    if s.status == "approved":
        s.history = [*(s.history or []), {"at": now().isoformat(), "note": f"A new {label} was added, so the approval was removed."}]
    s.approved_at = None
    s.status = "image_ready" if what == "image" else "clip_ready"
    s.updated_at = now()
    db.commit()
    return get_shot(pid, n, db)


@router.post("/projects/{pid}/shots/{n}/approve")
def approve(pid: int, n: int, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """The owner's Approve click (M4b; it replaces Looks good). The only code path that sets Approved and the only one that
    makes a production snapshot. Refused (409) unless the shot has both a picture and a clip."""
    p = _project(db, pid)
    s = _shot(db, pid, n)
    T.make_snapshot(db, p, s, user)
    db.commit()
    return get_shot(pid, n, db)


class CopyIn(BaseModel):
    version_id: int


@router.post("/projects/{pid}/shots/{n}/copies")
def log_copy(pid: int, n: int, body: CopyIn, db: Session = Depends(get_db)):
    """A Copy press of a prompt (M4b): records which version was copied. The shot itself does not change."""
    _project(db, pid)
    s = _shot(db, pid, n)
    c = T.record_copy(db, s, body.version_id)
    return {"id": c.id, "prompt_version_id": c.prompt_version_id, "copied_at": c.copied_at.isoformat() if c.copied_at else None}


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
    item, v = L.create_item(db, clean, kind)
    v.picture = await L.store_upload(request, item, "v1-picture", file, [], MAX_IMAGE, "image")
    r = FromVideoRef(project_id=pid, name=clean[:120], kind=kind, picture=None, files_history=[], position=pos,
                     library_version_id=v.id)
    db.add(r)
    db.commit()
    return _ref_out(r)


def _ref(db: Session, pid: int, rid: int, unlocked: bool = False) -> FromVideoRef:
    r = db.get(FromVideoRef, rid)
    if r is None or r.project_id != pid:
        raise HTTPException(404, "That reference is not in this shot list.")
    if unlocked:
        L.draft_only(db, L.version_of(db, r))
    return r


@router.put("/projects/{pid}/refs/{rid}/picture")
async def replace_ref_picture(pid: int, rid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    r = _ref(db, pid, rid, unlocked=True)
    await L.replace_picture(db, L.version_of(db, r), request, file)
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
    L.set_texts(db, L.version_of(db, r), {"description": body.description.strip()[:1000]})
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


@router.put("/projects/{pid}/refs/{rid}/voice")
async def put_ref_voice(pid: int, rid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    """The owner's own recording for this character's draft version (a new versioned key; the old one is kept)."""
    r = _ref(db, pid, rid, unlocked=True)
    await L.upload_voice(db, L.version_of(db, r), request, file)
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


class LibraryVoiceIn(BaseModel):
    id: str


@router.put("/projects/{pid}/refs/{rid}/voice-library")
def put_ref_library_voice(pid: int, rid: int, body: LibraryVoiceIn, db: Session = Depends(get_db)):
    r = _ref(db, pid, rid, unlocked=True)
    L.library_voice(db, L.version_of(db, r), body.id)
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


class LibraryRefIn(BaseModel):
    gid: str


@router.post("/projects/{pid}/refs/library")
def add_library_ref(pid: int, body: LibraryRefIn, db: Session = Depends(get_db)):
    """Add a library character or set: this project uses its newest locked version (else its newest version)."""
    p = _project(db, pid)
    item = db.query(LibraryItem).filter_by(gid=body.gid).one_or_none()
    if item is None or item.archived_at is not None:
        raise HTTPException(404, "That character or set is not in the library.")
    if any(r.name.strip().lower() == item.name.strip().lower() for r in _active_refs(db, pid)):
        raise HTTPException(409, f"This shot list already has a reference called {item.name}. Archive it first.")
    if any(L.item_of(db, L.version_of(db, r)).id == item.id for r in _active_refs(db, pid)):
        raise HTTPException(409, f"{item.name} is already in this shot list.")
    vs = L.versions(db, item.id)
    v = ([x for x in vs if x.status == "locked"] or vs)[-1]
    pos = 1 + max([r.position for r in db.query(FromVideoRef).filter_by(project_id=pid).all()] or [0])
    r = FromVideoRef(project_id=pid, name=item.name, kind=item.kind, picture=None, files_history=[], position=pos,
                     text_history=[], library_version_id=v.id)
    db.add(r)
    p.updated_at = now()
    db.commit()
    return _ref_out(r)


class UseVersionIn(BaseModel):
    number: int


@router.post("/projects/{pid}/refs/{rid}/use")
def use_version(pid: int, rid: int, body: UseVersionIn, db: Session = Depends(get_db)):
    """The owner's click: this project uses another version of the same library item. Nothing else changes."""
    r = _ref(db, pid, rid)
    item = L.item_of(db, L.version_of(db, r))
    v = next((x for x in L.versions(db, item.id) if x.number == body.number), None)
    if v is None:
        raise HTTPException(404, f"{item.name} has no version {body.number}.")
    r.library_version_id = v.id
    r.updated_at = now()
    db.commit()
    return _ref_out(r)


class BiblePinIn(BaseModel):
    text_id: int


@router.put("/projects/{pid}/acting-bible")
def pin_bible(pid: int, body: BiblePinIn, db: Session = Depends(get_db)):
    """The owner's click: this project uses this APPROVED version of the shared acting bible."""
    p = _project(db, pid)
    t = db.get(FromVideoText, body.text_id)
    if t is None or t.kind != "acting_bible" or t.project_id is not None:
        raise HTTPException(404, "That acting bible version does not exist.")
    if t.approved_at is None:
        raise HTTPException(409, "That version is not approved yet. Approve it in Library › Acting bible first.")
    p.acting_bible_text_id = t.id
    p.updated_at = now()
    db.commit()
    return _bible_info(db, p)


@router.post("/projects/{pid}/refs/{rid}/{action}")
def ref_action(pid: int, rid: int, action: str, db: Session = Depends(get_db)):
    r = _ref(db, pid, rid)
    v = L.version_of(db, r)
    if action == "lock":
        L.lock(db, v)                              # the owner's click; needs a picture (and identity text for a character)
    elif action == "unlock":
        raise HTTPException(409, f"A locked version never changes. Press Make a new version to change {r.name}.")
    elif action == "new-version":
        r.library_version_id = L.new_draft(db, L.item_of(db, v), v, f"copied from version {v.number}").id
    elif action == "archive":
        r.archived_at = r.archived_at or now()     # out of this project only; the library keeps every version
    elif action == "unarchive":
        if any(x.id != r.id and x.name.strip().lower() == r.name.strip().lower() for x in _active_refs(db, pid)):
            raise HTTPException(409, f"Another reference is already called {r.name}. Archive that one first.")
        r.archived_at = None
    else:
        raise HTTPException(404, "Not found.")
    db.commit()
    return _ref_out(r)


from . import from_video_library as L  # noqa: E402  (the shared library; imported last: it uses this module's file helpers)
from . import from_video_trace as T  # noqa: E402  (M4b traceability and snapshots; it uses this module's helpers too)
from . import from_video_reference as RF  # noqa: E402  (M4c reference pack, test only: its guard refuses its files here)
from . import from_video_frames as FR  # noqa: E402  (M4d frames and the voice track: start pictures and the voice-track guard)
