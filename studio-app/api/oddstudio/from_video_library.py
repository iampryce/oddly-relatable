"""The shared library (M4a of docs/production-dashboard-plan.md): characters and sets with one global identity and numbered
versions, and the shared acting bible. Free: no network call, no paid call.

The rules, and how this module keeps them:
- A LOCKED version never changes. Every write goes through `draft_only()`, which refuses a locked version (409). A change
  is made on a new draft ("Make a new version"), which starts as a copy of an earlier version.
- Locking happens only through the owner's "Lock this version" click (POST .../lock); nothing locks by itself.
- A project's reference points to one version. It moves to another version only by the owner's click ("Use version N",
  "Make a new version" on the project page) or when the project itself adds a new character.
- A Step 1 paste never edits a locked version: it makes a new draft "not yet locked" (see from_video_routes._apply_step1).
- Texts are stored exactly as given (no trimming, no rewriting). Nothing is deleted: archive only; replaced pictures and
  voices are kept in files_history / voice_history.
- The acting bible: every save is a new studio-wide version (from_video_texts, project_id NULL, kind acting_bible); a
  version is approved only by the owner's click; a project uses only the version it pinned.

  GET  /api/from-video/library/items?kind=character|set&archived=     the library
  GET  /api/from-video/library/items/{gid}                            one item, every version, the projects using it
  POST /api/from-video/library/items                                  {name, kind}: a new item with draft version 1
  POST /api/from-video/library/items/{gid}/new-version                a new draft copied from the newest version
  POST /api/from-video/library/items/{gid}/archive | unarchive        archive refuses an item a project still uses
  PUT  /api/from-video/library/versions/{vid}/texts                   {field: text}: drafts only
  PUT  /api/from-video/library/versions/{vid}/picture?file=           drafts only (the old picture is kept)
  PUT  /api/from-video/library/versions/{vid}/voice?file=             drafts only; PUT .../voice-library {id}
  PUT  /api/from-video/library/versions/{vid}/angles?label=&file=     an angle picture; drafts only
  POST /api/from-video/library/angles/{aid}/archive                   drafts only
  POST /api/from-video/library/versions/{vid}/lock                    the owner's click
  GET  /api/from-video/library/acting-bible                           every version, newest first
  POST /api/from-video/library/acting-bible                           {text}: a new version, exactly as given
  POST /api/from-video/library/acting-bible/{tid}/approve             the owner's click
"""
from __future__ import annotations

from datetime import timezone

import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .models import FromVideoProject, FromVideoRef, FromVideoText, LibraryAngle, LibraryItem, LibraryVersion, now
from . import from_video_routes as R

router = APIRouter(prefix="/api/from-video/library", dependencies=[Depends(current_user)])

TEXT_FIELDS = ("description", "headwear", "accessories", "torso_colour", "sheet_prompt", "set_notes")
IDENTITY = ("description", "headwear", "accessories", "torso_colour")
MAX_FIELD = 20_000
MAX_BIBLE = 200_000


# ---------------------------------------------------------------- versions
def new_gid(db: Session, kind: str) -> str:
    while True:
        gid = f"{'set' if kind == 'set' else 'chr'}_{secrets.token_hex(4)}"
        if not db.query(LibraryItem).filter_by(gid=gid).count():
            return gid


def create_item(db: Session, name: str, kind: str, texts: dict | None = None, source: str = "typed",
                paste_id: int | None = None) -> tuple[LibraryItem, LibraryVersion]:
    item = LibraryItem(gid=new_gid(db, kind), kind=kind, name=name.strip()[:120])
    db.add(item)
    db.flush()
    v = LibraryVersion(item_id=item.id, number=1, status="draft", files_history=[], voice_history=[], text_history=[],
                       source=source, source_paste_id=paste_id, **{k: (texts or {}).get(k, "") for k in TEXT_FIELDS})
    db.add(v)
    db.flush()
    return item, v


def version_of(db: Session, r: FromVideoRef) -> LibraryVersion:
    """The library version a project reference points to. A reference made before migration 0030 without one (only in a
    database built without the migration) is copied into the library the same way the migration does."""
    if r.library_version_id:
        v = db.get(LibraryVersion, r.library_version_id)
        if v is not None:
            return v
    item, v = create_item(db, r.name, r.kind, {k: getattr(r, k, "") or "" for k in TEXT_FIELDS if hasattr(r, k)},
                          source="moved from project")
    v.picture, v.files_history = r.picture, list(r.files_history or [])
    v.voice, v.voice_history, v.text_history = r.voice, list(r.voice_history or []), list(r.text_history or [])
    if r.locked_at is not None:
        v.status, v.locked_at = "locked", r.locked_at
    r.library_version_id = v.id
    db.flush()
    return v


def item_of(db: Session, v: LibraryVersion) -> LibraryItem:
    return db.get(LibraryItem, v.item_id)


def versions(db: Session, item_id: int) -> list[LibraryVersion]:
    return db.query(LibraryVersion).filter_by(item_id=item_id).order_by(LibraryVersion.number).all()


def angles(db: Session, vid: int, archived: bool = False) -> list[LibraryAngle]:
    q = db.query(LibraryAngle).filter_by(version_id=vid)
    q = q.filter(LibraryAngle.archived_at.isnot(None) if archived else LibraryAngle.archived_at.is_(None))
    return q.order_by(LibraryAngle.position, LibraryAngle.id).all()


def draft_only(db: Session, v: LibraryVersion) -> LibraryItem:
    item = item_of(db, v)
    if v.status == "locked":
        raise HTTPException(409, f"{item.name} version {v.number} is locked, and a locked version never changes. "
                                 "Press Make a new version, then change the new draft.")
    return item


def new_draft(db: Session, item: LibraryItem, base: LibraryVersion, source: str, paste_id: int | None = None,
              texts: dict | None = None) -> LibraryVersion:
    """A new draft copied from `base` (its texts, picture, voice and angle pictures), with `texts` applied on top."""
    number = 1 + max([x.number for x in versions(db, item.id)] or [0])
    v = LibraryVersion(item_id=item.id, number=number, status="draft", picture=base.picture, files_history=[],
                       voice=base.voice, voice_history=[], text_history=[], source=source[:40], source_paste_id=paste_id,
                       **{k: getattr(base, k) or "" for k in TEXT_FIELDS})
    for k, val in (texts or {}).items():
        setattr(v, k, val)
    db.add(v)
    db.flush()
    for a in angles(db, base.id):
        db.add(LibraryAngle(version_id=v.id, label=a.label, picture=a.picture, position=a.position))
    db.flush()
    return v


def lock_problem(item: LibraryItem, v: LibraryVersion) -> str:
    if not v.picture:
        return (f"Add the {'picture of the set' if item.kind == 'set' else 'full-body picture'} of {item.name} first, "
                "then lock it.")
    if item.kind == "character" and not any((getattr(v, k) or "").strip() for k in IDENTITY):
        return f"Write what identifies {item.name} (headwear, torso colour, accessories) first, then lock it."
    return ""


def lock(db: Session, v: LibraryVersion) -> None:
    item = item_of(db, v)
    if v.status == "locked":
        return
    problem = lock_problem(item, v)
    if problem:
        raise HTTPException(409, problem)
    v.status, v.locked_at = "locked", now()


def set_texts(db: Session, v: LibraryVersion, texts: dict, paste_id: int | None = None) -> dict:
    """Change a draft's texts, exactly as given; the old texts go to the draft's text history. Returns what changed."""
    draft_only(db, v)
    old = {k: getattr(v, k) or "" for k, val in texts.items() if k in TEXT_FIELDS and (getattr(v, k) or "") != val}
    if old:
        for k in old:
            setattr(v, k, texts[k])
        v.text_history = [*(v.text_history or []), {"paste_id": paste_id, "at": now().isoformat(), "old": old}]
    return old


async def store_upload(request: Request, item: LibraryItem, what: str, name: str, existing: list,
                       limit: int, accept: str) -> dict:
    """Store an uploaded picture or recording under library/{gid}/ with a new versioned key (never overwrites)."""
    tmp = await R._body_to_file(request, limit, "picture" if accept == "image" else "recording")
    try:
        if accept == "image":
            k = R._kind_of(tmp)
            if k is None or k[0] != "image":
                raise HTTPException(400, "That file is not a PNG, JPEG or WebP picture. Choose your own picture of this "
                                         "character or set.")
            ext = k[1]
        else:
            ext = R._audio_kind(tmp)
            if ext is None:
                raise HTTPException(400, "That file is not an MP3, WAV, M4A, OGG or FLAC recording. Export the recording "
                                         "as one of those and try again.")
        slug = re.sub(r"[^a-z0-9]+", "-", what.lower()).strip("-")[:40] or "file"
        return R._store(tmp, f"library/{item.gid}", slug, ext, name, existing)
    finally:
        tmp.unlink(missing_ok=True)


async def replace_picture(db: Session, v: LibraryVersion, request: Request, file: str) -> None:
    item = draft_only(db, v)
    olds = [f for f in [*(v.files_history or []), v.picture] if f]
    info = await store_upload(request, item, f"v{v.number}-picture", file, olds, R.MAX_IMAGE, "image")
    if v.picture:
        v.files_history = [*(v.files_history or []), {**v.picture, "replaced_at": now().isoformat()}]
    v.picture = info


def _keep_old_voice(v: LibraryVersion) -> None:
    if v.voice:
        v.voice_history = [*(v.voice_history or []), {**v.voice, "replaced_at": now().isoformat()}]


async def upload_voice(db: Session, v: LibraryVersion, request: Request, file: str) -> None:
    item = draft_only(db, v)
    if item.kind != "character":
        raise HTTPException(400, "Only a character has a voice.")
    olds = [x for x in [*(v.voice_history or []), v.voice] if x and x.get("source") != "library"]
    info = await store_upload(request, item, f"v{v.number}-voice", file, olds, R.MAX_VOICE, "audio")
    _keep_old_voice(v)
    v.voice = {"source": "upload", **info}


def library_voice(db: Session, v: LibraryVersion, voice_id: str) -> None:
    from .settings_store import get_section
    from .voice_library import parse_library
    item = draft_only(db, v)
    if item.kind != "character":
        raise HTTPException(400, "Only a character has a voice.")
    lib = {x.id: x for x in parse_library(get_section(db, "voice").get("library", ""))}
    x = lib.get(voice_id.strip().lower())
    if x is None:
        raise HTTPException(400, "That voice is not in the voice library. Add it in Settings > Voice, then pick it again.")
    _keep_old_voice(v)
    v.voice = {"source": "library", "id": x.id, "label": x.label, "gender": x.gender, "description": x.description}


# ---------------------------------------------------------------- output
def iso(dt) -> str | None:
    """The same text for a time whether it was just set (with a time zone) or read back from SQLite (without one)."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def angle_out(a: LibraryAngle) -> dict:
    return {"id": a.id, "label": a.label, "picture": R._file_out(a.picture), "archived": a.archived_at is not None}


def version_out(db: Session, v: LibraryVersion) -> dict:
    return {"id": v.id, "number": v.number, "status": v.status, "locked": v.status == "locked",
            "locked_at": iso(v.locked_at),
            "created_at": iso(v.created_at), "source": v.source,
            "picture": R._file_out(v.picture), "replaced": len(v.files_history or []), "voice": R._voice_out(v.voice),
            "angles": [angle_out(a) for a in angles(db, v.id)], "edits": len(v.text_history or []),
            **{k: getattr(v, k) or "" for k in TEXT_FIELDS}}


def used_by(db: Session, item: LibraryItem) -> list[dict]:
    vers = {v.id: v.number for v in versions(db, item.id)}
    if not vers:
        return []
    out = []
    for r in db.query(FromVideoRef).filter(FromVideoRef.library_version_id.in_(list(vers)), FromVideoRef.archived_at.is_(None)).all():
        p = db.get(FromVideoProject, r.project_id)
        out.append({"project_id": r.project_id, "title": p.title if p else "", "ref_id": r.id, "name": r.name,
                    "version": vers[r.library_version_id], "project_archived": bool(p and p.archived_at)})
    return sorted(out, key=lambda u: (u["title"].lower(), u["project_id"]))


def item_out(db: Session, item: LibraryItem, full: bool = False) -> dict:
    vs = versions(db, item.id)
    locked = [v for v in vs if v.status == "locked"]
    newest = vs[-1] if vs else None
    show = locked[-1] if locked else newest
    out = {"id": item.id, "gid": item.gid, "kind": item.kind, "name": item.name, "archived": item.archived_at is not None,
           "versions": len(vs), "newest_locked": locked[-1].number if locked else None,
           "newest": newest.number if newest else None, "drafts": [v.number for v in vs if v.status == "draft"],
           "picture": R._file_out(show.picture) if show else None, "used_by": used_by(db, item)}
    if full:
        out["all"] = [version_out(db, v) for v in reversed(vs)]
    return out


def ref_library(db: Session, r: FromVideoRef, v: LibraryVersion) -> dict:
    """What a project card shows about the library: the version used, and newer versions waiting."""
    item = item_of(db, v)
    vs = versions(db, item.id)
    return {"gid": item.gid, "item_id": item.id, "version_id": v.id, "number": v.number, "status": v.status,
            "versions": len(vs), "newer_locked": [x.number for x in vs if x.status == "locked" and x.number > v.number],
            "newer_drafts": [x.number for x in vs if x.status == "draft" and x.number > v.number]}


# ---------------------------------------------------------------- routes: characters and sets
def _item(db: Session, gid: str) -> LibraryItem:
    item = db.query(LibraryItem).filter_by(gid=gid).one_or_none()
    if item is None:
        raise HTTPException(404, "That character or set is not in the library.")
    return item


def _version(db: Session, vid: int) -> LibraryVersion:
    v = db.get(LibraryVersion, vid)
    if v is None:
        raise HTTPException(404, "That version is not in the library.")
    return v


@router.get("/items")
def list_items(kind: str = "", archived: bool = False, db: Session = Depends(get_db)):
    q = db.query(LibraryItem)
    if kind:
        q = q.filter_by(kind=kind)
    q = q.filter(LibraryItem.archived_at.isnot(None) if archived else LibraryItem.archived_at.is_(None))
    return [item_out(db, i) for i in q.order_by(LibraryItem.name, LibraryItem.id).all()]


@router.get("/items/{gid}")
def get_item(gid: str, db: Session = Depends(get_db)):
    return item_out(db, _item(db, gid), full=True)


class ItemIn(BaseModel):
    name: str
    kind: str = "character"


@router.post("/items")
def add_item(body: ItemIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "Give it a name (for example Kay).")
    if body.kind not in ("character", "set"):
        raise HTTPException(400, "Choose Character or Set.")
    item, _ = create_item(db, name, body.kind)
    db.commit()
    return item_out(db, item, full=True)


@router.post("/items/{gid}/{action}")
def item_action(gid: str, action: str, db: Session = Depends(get_db)):
    item = _item(db, gid)
    if action == "new-version":
        vs = versions(db, item.id)
        new_draft(db, item, vs[-1], f"copied from version {vs[-1].number}")
    elif action == "archive":
        if used_by(db, item):
            raise HTTPException(409, f"{item.name} is used by a project. Archive it there first; the library keeps every "
                                     "version that a project uses.")
        item.archived_at = item.archived_at or now()
    elif action == "unarchive":
        item.archived_at = None
    else:
        raise HTTPException(404, "Not found.")
    db.commit()
    return item_out(db, item, full=True)


@router.put("/versions/{vid}/texts")
def put_texts(vid: int, body: dict, db: Session = Depends(get_db)):
    v = _version(db, vid)
    unknown = [k for k in body if k not in TEXT_FIELDS]
    if unknown or not all(isinstance(x, str) for x in body.values()):
        raise HTTPException(400, f"These fields cannot be saved here: {', '.join(unknown) or 'a field that is not text'}.")
    if any(len(x) > MAX_FIELD for x in body.values()):
        raise HTTPException(413, f"A text is over {MAX_FIELD:,} characters. Paste a shorter one.")
    set_texts(db, v, body)
    db.commit()
    return item_out(db, item_of(db, v), full=True)


@router.put("/versions/{vid}/picture")
async def put_picture(vid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    v = _version(db, vid)
    await replace_picture(db, v, request, file)
    db.commit()
    return item_out(db, item_of(db, v), full=True)


@router.put("/versions/{vid}/voice")
async def put_voice(vid: int, request: Request, file: str = "", db: Session = Depends(get_db)):
    v = _version(db, vid)
    await upload_voice(db, v, request, file)
    db.commit()
    return item_out(db, item_of(db, v), full=True)


class VoiceIn(BaseModel):
    id: str


@router.put("/versions/{vid}/voice-library")
def put_library_voice(vid: int, body: VoiceIn, db: Session = Depends(get_db)):
    v = _version(db, vid)
    library_voice(db, v, body.id)
    db.commit()
    return item_out(db, item_of(db, v), full=True)


@router.put("/versions/{vid}/angles")
async def add_angle(vid: int, request: Request, label: str = "", file: str = "", db: Session = Depends(get_db)):
    v = _version(db, vid)
    item = draft_only(db, v)
    clean = label.strip()[:60]
    if not clean:
        raise HTTPException(400, "Name the angle (for example front, three-quarter, side or back).")
    olds = [a.picture for a in [*angles(db, v.id), *angles(db, v.id, archived=True)] if a.picture]
    info = await store_upload(request, item, f"v{v.number}-angle-{clean}", file, olds, R.MAX_IMAGE, "image")
    pos = 1 + max([a.position for a in angles(db, v.id)] or [0])
    db.add(LibraryAngle(version_id=v.id, label=clean, picture=info, position=pos))
    db.commit()
    return item_out(db, item, full=True)


@router.post("/angles/{aid}/archive")
def archive_angle(aid: int, db: Session = Depends(get_db)):
    a = db.get(LibraryAngle, aid)
    if a is None:
        raise HTTPException(404, "That angle picture is not in the library.")
    v = _version(db, a.version_id)
    item = draft_only(db, v)
    a.archived_at = a.archived_at or now()
    db.commit()
    return item_out(db, item, full=True)


@router.post("/versions/{vid}/lock")
def lock_version(vid: int, db: Session = Depends(get_db)):
    v = _version(db, vid)
    lock(db, v)
    db.commit()
    return item_out(db, item_of(db, v), full=True)


# ---------------------------------------------------------------- the shared acting bible
def bible_rows(db: Session) -> list[FromVideoText]:
    """Every version of the shared acting bible, oldest first (version N = position N)."""
    return (db.query(FromVideoText).filter(FromVideoText.kind == "acting_bible", FromVideoText.project_id.is_(None))
            .order_by(FromVideoText.id).all())


def bible_out(db: Session, rows: list[FromVideoText] | None = None) -> list[dict]:
    rows = bible_rows(db) if rows is None else rows
    pins: dict[int, list] = {}
    for p in db.query(FromVideoProject).filter(FromVideoProject.acting_bible_text_id.isnot(None)).all():
        pins.setdefault(p.acting_bible_text_id, []).append({"id": p.id, "title": p.title})
    return [{"id": t.id, "number": i + 1, "text": t.text, "at": iso(t.created_at),
             "approved_at": iso(t.approved_at), "source": t.source,
             "used_by": pins.get(t.id, [])} for i, t in reversed(list(enumerate(rows)))]


def bible_version(db: Session, tid: int | None) -> dict | None:
    if not tid:
        return None
    for b in bible_out(db):
        if b["id"] == tid:
            return b
    return None


@router.get("/acting-bible")
def get_bible(db: Session = Depends(get_db)):
    return bible_out(db)


class BibleIn(BaseModel):
    text: str


@router.post("/acting-bible")
def add_bible(body: BibleIn, db: Session = Depends(get_db)):
    """Saved exactly as given, as a new version. An unchanged text adds no version. Never approved here."""
    if not body.text.strip():
        raise HTTPException(400, "The box is empty. Paste the whole acting bible, then save.")
    if len(body.text) > MAX_BIBLE:
        raise HTTPException(413, f"That text is over {MAX_BIBLE:,} characters. Paste a shorter one.")
    rows = bible_rows(db)
    if not rows or rows[-1].text != body.text:
        db.add(FromVideoText(project_id=None, kind="acting_bible", text=body.text, source="typed"))
        db.commit()
    return bible_out(db)


@router.post("/acting-bible/{tid}/approve")
def approve_bible(tid: int, db: Session = Depends(get_db)):
    """The owner's click: approves this version (it can then be pinned by a project). Never called by the studio."""
    t = db.get(FromVideoText, tid)
    if t is None or t.kind != "acting_bible" or t.project_id is not None:
        raise HTTPException(404, "That acting bible version does not exist.")
    t.approved_at = t.approved_at or now()
    db.commit()
    return bible_out(db)
