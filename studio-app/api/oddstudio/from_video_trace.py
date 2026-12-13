"""M4b of docs/production-dashboard-plan.md: traceability and the production snapshot. Free: no AI call, no network.

- Prompt versions (0032): each text a shot's image or video prompt has had, numbered 1, 2, … per shot and kind, exactly as
  pasted. A paste that changes a prompt adds a version; nothing is ever rewritten.
- Copies (0032): one row per Copy press of a prompt, with the version that was copied.
- Uploads (0033): each picture and clip is an attempt that records what it was made from at upload time: the newest COPIED
  prompt version of its kind (none when nothing was copied here), the picture a clip was animated from, the character and
  set versions the shot pointed to, and the style lock and prefix versions in force. Files from before M4b say "not
  recorded". The limit, shown on screen: the studio cannot see what was actually typed into Flow or Grok.
- Snapshots (0034): made only by the owner's Approve click, only when the shot has a picture and a clip. A frozen copy of
  every text with its sha256. The database refuses any change to a snapshot (immutability.py).
- M4d frames: a shot's picture is its start frame's picture. A picture upload records the frame it went into; a clip
  records the start frame it was animated from; Approve needs the frame approved and freezes it (label, prompt, picture).
"""
from __future__ import annotations

import hashlib

from fastapi import HTTPException
from sqlalchemy.orm import Session

from . import from_video_routes as R
from .models import (FromVideoCopy, FromVideoFrame, FromVideoProject, FromVideoPromptVersion, FromVideoShot, FromVideoSnapshot, FromVideoText,
                     FromVideoUpload, LibraryItem, LibraryVersion, now)

PROMPT_FIELD = {"image": "image_prompt", "video": "video_prompt"}
UPLOAD_KIND = {"image": "picture", "clip": "clip"}           # the shot's file slot -> the upload kind
NOT_RECORDED = "made from: not recorded (uploaded before 2026-12-13)"
NOT_COPIED = "No prompt was copied from this card before this upload."
LIMIT = ("Made from records what you copied here and what the shot pointed to when you uploaded. The studio cannot see "
         "what you actually typed into Flow or Grok.")


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- prompt versions and copies
def prompt_versions(db: Session, shot_id: int, kind: str) -> list[FromVideoPromptVersion]:
    return (db.query(FromVideoPromptVersion).filter_by(shot_id=shot_id, kind=kind)
            .order_by(FromVideoPromptVersion.number).all())


def sync_prompts(db: Session, s: FromVideoShot, paste_id: int | None) -> None:
    """Add a version when the shot's current prompt differs from its newest version (an empty prompt adds none)."""
    db.flush()
    for kind, field in PROMPT_FIELD.items():
        text = getattr(s, field) or ""
        vs = prompt_versions(db, s.id, kind)
        if not text or (vs and vs[-1].text == text):
            continue
        db.add(FromVideoPromptVersion(shot_id=s.id, kind=kind, number=(vs[-1].number if vs else 0) + 1, text=text,
                                      sha256=sha(text), paste_id=paste_id))
    db.flush()


def current_prompt(db: Session, s: FromVideoShot, kind: str) -> FromVideoPromptVersion | None:
    vs = prompt_versions(db, s.id, kind)
    return vs[-1] if vs and vs[-1].text == (getattr(s, PROMPT_FIELD[kind]) or "") else None


def record_copy(db: Session, s: FromVideoShot, version_id: int) -> FromVideoCopy:
    v = db.get(FromVideoPromptVersion, version_id)
    frame = db.get(FromVideoFrame, s.frame_id) if s.frame_id else None
    if v is not None and frame is not None and frame.prompt_version_id == v.id:
        pass                                                   # M4d: the start frame's prompt, copied from this shot's card
    elif v is None or v.shot_id != s.id:
        raise HTTPException(404, "That prompt version is not in this shot. Load the shot again and copy once more.")
    c = FromVideoCopy(shot_id=s.id, prompt_version_id=v.id)
    db.add(c)
    db.commit()
    return c


def last_copied(db: Session, s: FromVideoShot, kind: str) -> FromVideoPromptVersion | None:
    row = (db.query(FromVideoPromptVersion).join(FromVideoCopy, FromVideoCopy.prompt_version_id == FromVideoPromptVersion.id)
           .filter(FromVideoCopy.shot_id == s.id, FromVideoPromptVersion.kind == kind)
           .order_by(FromVideoCopy.id.desc()).first())
    return row


def copies_count(db: Session, version_id: int) -> int:
    return db.query(FromVideoCopy).filter_by(prompt_version_id=version_id).count()


# ---------------------------------------------------------------- uploads
def uploads(db: Session, s: FromVideoShot, kind: str | None = None) -> list[FromVideoUpload]:
    q = db.query(FromVideoUpload).filter_by(shot_id=s.id)
    if kind:
        q = q.filter_by(kind=kind)
    return q.order_by(FromVideoUpload.id).all()


def current_upload(db: Session, s: FromVideoShot, kind: str, create: bool = False) -> FromVideoUpload | None:
    """The upload row of the shot's current picture or clip (matched by its storage key). With create, a file that has no
    row (made before M4b on a database without the migration) gets one marked "not recorded"."""
    if kind == "picture" and s.frame_id:
        f = db.get(FromVideoFrame, s.frame_id)
        return frame_upload(db, f, s, create) if f is not None else None
    f = s.image if kind == "picture" else s.clip
    if not f or not f.get("key"):
        return None
    mine = [u for u in uploads(db, s, kind) if (u.file or {}).get("key") == f["key"]]
    if mine:
        return mine[-1]
    if not create:
        return None
    u = FromVideoUpload(shot_id=s.id, kind=kind, attempt=1 + len(uploads(db, s, kind)), file=dict(f), recorded=False,
                        character_version_ids=[], set_version_ids=[], note=NOT_RECORDED)
    db.add(u)
    db.flush()
    return u


def frame_upload(db: Session, f: FromVideoFrame, s: FromVideoShot, create: bool = False) -> FromVideoUpload | None:
    """The upload row of a frame's current picture (whichever shot it was uploaded on). With create, a picture without a row
    (from before M4d) gets one on `s`, marked "not recorded"."""
    if not f.picture or not f.picture.get("key"):
        return None
    rows = (db.query(FromVideoUpload).filter_by(kind="picture").filter(
        (FromVideoUpload.frame_id == f.id) | (FromVideoUpload.shot_id == s.id)).order_by(FromVideoUpload.id).all())
    mine = [u for u in rows if (u.file or {}).get("key") == f.picture["key"]]
    if mine:
        return mine[-1]
    if not create:
        return None
    u = FromVideoUpload(shot_id=s.id, kind="picture", attempt=1 + len(uploads(db, s, "picture")), file=dict(f.picture),
                        recorded=False, character_version_ids=[], set_version_ids=[], note=NOT_RECORDED, frame_id=f.id)
    db.add(u)
    db.flush()
    return u


def _shot_versions(db: Session, s: FromVideoShot) -> tuple[list[int], list[int]]:
    """The library versions of the characters and of the sets the shot names, in the shot's order."""
    by_name = {r.name.strip().lower(): r for r in R._active_refs(db, s.project_id)}
    chars, sets = [], []
    for name in s.refs or []:
        r = by_name.get(name.strip().lower())
        if r is None or not r.library_version_id:
            continue
        (sets if r.kind == "set" else chars).append(r.library_version_id)
    return chars, sets


def _style_lock_row(db: Session, pid: int) -> FromVideoText | None:
    rows = R._text_rows(db, pid, "style_lock")
    return rows[0] if rows and rows[0].text.strip() else None


def add_upload(db: Session, s: FromVideoShot, slot: str, info: dict, frame: FromVideoFrame | None = None) -> FromVideoUpload:
    """Record a new picture or clip and what it was made from, at this moment. A picture goes into `frame` (M4d); a clip
    records the shot's start frame."""
    kind = UPLOAD_KIND[slot]
    prompt_kind = "image" if kind == "picture" else "video"
    copied = last_copied(db, s, prompt_kind)
    if kind == "clip":
        frame = db.get(FromVideoFrame, s.frame_id) if s.frame_id else None
    chars, sets = _shot_versions(db, s)
    style = _style_lock_row(db, s.project_id)
    prefix = R.prefix_rows(db, f"{prompt_kind}_prefix")[0]
    pic = current_upload(db, s, "picture", create=True) if kind == "clip" else None
    u = FromVideoUpload(shot_id=s.id, kind=kind, attempt=1 + len(uploads(db, s, kind)), file=dict(info), recorded=True,
                        prompt_version_id=copied.id if copied else None, picture_upload_id=pic.id if pic else None,
                        character_version_ids=chars, set_version_ids=sets, style_lock_text_id=style.id if style else None,
                        prefix_text_id=prefix.id, note="" if copied else NOT_COPIED, frame_id=frame.id if frame else None)
    db.add(u)
    db.flush()
    return u


def _text_number(db: Session, t: FromVideoText | None) -> int | None:
    """Version N of a text = its place among the texts of the same kind and owner, oldest first."""
    if t is None:
        return None
    q = db.query(FromVideoText).filter(FromVideoText.kind == t.kind, FromVideoText.id <= t.id)
    q = q.filter(FromVideoText.project_id.is_(None)) if t.project_id is None else q.filter(FromVideoText.project_id == t.project_id)
    return q.count()


def _version_ref(db: Session, vid: int) -> dict | None:
    v = db.get(LibraryVersion, vid)
    item = db.get(LibraryItem, v.item_id) if v else None
    if v is None or item is None:
        return None
    return {"version_id": v.id, "gid": item.gid, "name": item.name, "kind": item.kind, "number": v.number,
            "locked": v.status == "locked"}


def upload_out(db: Session, u: FromVideoUpload, s: FromVideoShot) -> dict:
    prompt_kind = "image" if u.kind == "picture" else "video"
    from . import from_video_frames as FR
    now_file = (FR.start_picture(db, s) if u.kind == "picture" else s.clip) or {}
    fr = db.get(FromVideoFrame, u.frame_id) if u.frame_id else None
    out = {"id": u.id, "kind": u.kind, "attempt": u.attempt, "file": R._file_out(u.file),
           "added_at": u.added_at.isoformat() if u.added_at else None, "recorded": bool(u.recorded), "note": u.note or "",
           "current": bool(now_file.get("key")) and (u.file or {}).get("key") == now_file.get("key"),
           "frame": ({"id": fr.id, "label": FR.label(fr), "full_label": FR.full_label(fr), "locked": fr.status == "locked"}
                     if fr else None)}
    if not u.recorded:
        out["made_from"] = None
        return out
    pv = db.get(FromVideoPromptVersion, u.prompt_version_id) if u.prompt_version_id else None
    newest = prompt_versions(db, s.id, prompt_kind)
    pic = db.get(FromVideoUpload, u.picture_upload_id) if u.picture_upload_id else None
    style = db.get(FromVideoText, u.style_lock_text_id) if u.style_lock_text_id else None
    prefix = db.get(FromVideoText, u.prefix_text_id) if u.prefix_text_id else None
    out["made_from"] = {
        "prompt": {"kind": prompt_kind, "id": pv.id, "number": pv.number, "sha256": pv.sha256} if pv else None,
        "newest_prompt": newest[-1].number if newest else None,
        "older_prompt": bool(pv and newest and pv.number < newest[-1].number),
        "picture": {"id": pic.id, "attempt": pic.attempt, "recorded": bool(pic.recorded)} if pic else None,
        "characters": [x for x in (_version_ref(db, i) for i in u.character_version_ids or []) if x],
        "sets": [x for x in (_version_ref(db, i) for i in u.set_version_ids or []) if x],
        "style_lock": {"number": _text_number(db, style)} if style else {"studio": True},
        "prefix": {"kind": f"{prompt_kind}_prefix", "number": _text_number(db, prefix)} if prefix else None,
    }
    return out


# ---------------------------------------------------------------- Approve and the snapshot
def approve_problem(db: Session, s: FromVideoShot) -> str:
    """Why Approve is not possible yet ('' when it is). The same words as the button. M4d: the start frame must be approved."""
    from . import from_video_frames as FR
    pic = FR.start_picture(db, s)
    if not pic and not s.clip:
        return "Approve (add the picture and the clip first)"
    if not pic:
        return "Approve (add the picture first)"
    if not s.clip:
        return "Approve (add the clip first)"
    f = FR.frame_of(db, s)
    if f is not None and f.status != "locked":
        return f"Approve (approve {FR.label(f)} first)"
    return ""


def _freeze(what: str, label: str, text: str, name: str = "", version: int | None = None, field: str = "") -> dict:
    return {"what": what, "label": label, "name": name, "version": version, "field": field, "text": text, "sha256": sha(text)}


def make_snapshot(db: Session, p: FromVideoProject, s: FromVideoShot, user: str) -> FromVideoSnapshot:
    """The owner's Approve click: one new snapshot. Refused (409) without both a picture and a clip, and on a shot that is
    already approved (Redo first; the old snapshot is kept and a later Approve adds a new one)."""
    problem = approve_problem(db, s)
    if problem and "approve FRAME_" in problem:
        what = problem[len('Approve ('):-1]
        raise HTTPException(409, f"{what[0].upper()}{what[1:]} on Frames: a snapshot keeps only an approved, "
                                 "locked start frame.")
    if problem:
        raise HTTPException(409, f"{problem[len('Approve ('):-1].capitalize()}: Approve needs both, so the snapshot has both.")
    if s.status == "approved":
        raise HTTPException(409, "This shot is already approved. Press Redo first if you want to approve it again.")
    sync_prompts(db, s, None)
    pic, clip = current_upload(db, s, "picture", create=True), current_upload(db, s, "clip", create=True)
    frozen: list[dict] = []
    style = _style_lock_row(db, p.id)
    if style is not None:
        frozen.append(_freeze("style_lock", f"Style lock v{_text_number(db, style)}", style.text, version=_text_number(db, style)))
    else:
        from .settings_store import get_section
        studio = get_section(db, "voiced").get("style_lock", "")
        if studio:
            frozen.append(_freeze("style_lock", "Style lock (studio setting)", studio))
    bible = db.get(FromVideoText, p.acting_bible_text_id) if p.acting_bible_text_id else None
    if bible is not None:
        n = _text_number(db, bible)
        frozen.append(_freeze("acting_bible", f"Acting bible v{n}", bible.text, version=n))
    rules = R._text_rows(db, p.id, "rules")
    rules = rules[0] if rules else None
    if rules is not None:
        n = _text_number(db, rules)
        frozen.append(_freeze("rules", f"Rules v{n}", rules.text, version=n))
    chars, sets = _shot_versions(db, s)
    from . import from_video_library as L
    for vid in [*chars, *sets]:
        v = db.get(LibraryVersion, vid)
        item = db.get(LibraryItem, v.item_id)
        for field in L.TEXT_FIELDS:
            text = getattr(v, field) or ""
            if text:
                frozen.append(_freeze(item.kind, f"{item.name} v{v.number} · {field.replace('_', ' ')}", text, name=item.name,
                                      version=v.number, field=field))
    pvs = {}
    for kind in ("image", "video"):
        pvs[kind] = current_prompt(db, s, kind)
        if pvs[kind] is not None:
            frozen.append(_freeze(f"{kind}_prompt", f"{kind.capitalize()} prompt v{pvs[kind].number}", pvs[kind].text,
                                  version=pvs[kind].number))
    from . import from_video_frames as FR
    frame = FR.frame_of(db, s)
    if frame is not None:                                               # M4d: the start frame (approved, so locked)
        fp = FR.prompt_of(db, frame)
        if fp is not None:
            frozen.append(_freeze("frame", f"{FR.full_label(frame)} · prompt", fp.text, name=FR.full_label(frame),
                                  version=fp.number, field="prompt"))
        frozen.append(_freeze("frame", f"{FR.full_label(frame)} · picture", f"{frame.picture.get('name', '')} sha256 "
                              f"{frame.picture.get('sha256', '')}", name=FR.full_label(frame), field="picture"))
    at = now()
    snap = FromVideoSnapshot(shot_id=s.id, created_at=at, created_by=user, style_lock_text_id=style.id if style else None,
                             acting_bible_text_id=bible.id if bible else None, rules_text_id=rules.id if rules else None,
                             character_version_ids=chars, set_version_ids=sets,
                             image_prompt_version_id=pvs["image"].id if pvs["image"] else None,
                             video_prompt_version_id=pvs["video"].id if pvs["video"] else None,
                             picture_upload_id=pic.id, clip_upload_id=clip.id, frozen=frozen)
    db.add(snap)
    s.status = "approved"
    s.approved_at = at
    s.approved_by = user
    db.flush()
    n = db.query(FromVideoSnapshot).filter_by(shot_id=s.id).count()
    s.history = [*(s.history or []), {"at": at.isoformat(), "note": f"Approved (the owner's click). Snapshot {n} stored."}]
    return snap


def snapshot_out(db: Session, snap: FromVideoSnapshot, number: int) -> dict:
    pic = db.get(FromVideoUpload, snap.picture_upload_id)
    clip = db.get(FromVideoUpload, snap.clip_upload_id)
    fr = db.get(FromVideoFrame, pic.frame_id) if pic is not None and pic.frame_id else None
    pv = {k: db.get(FromVideoPromptVersion, i) if i else None
          for k, i in (("image", snap.image_prompt_version_id), ("video", snap.video_prompt_version_id))}
    style = db.get(FromVideoText, snap.style_lock_text_id) if snap.style_lock_text_id else None
    bible = db.get(FromVideoText, snap.acting_bible_text_id) if snap.acting_bible_text_id else None
    rules = db.get(FromVideoText, snap.rules_text_id) if snap.rules_text_id else None
    frozen = snap.frozen or []
    return {
        "id": snap.id, "number": number, "created_at": snap.created_at.isoformat() if snap.created_at else None,
        "created_by": snap.created_by,
        "style_lock": {"number": _text_number(db, style)} if style else
                      ({"studio": True} if any(f["what"] == "style_lock" for f in frozen) else None),
        "acting_bible": {"number": _text_number(db, bible)} if bible else None,
        "rules": {"number": _text_number(db, rules)} if rules else None,
        "characters": [x for x in (_version_ref(db, i) for i in snap.character_version_ids or []) if x],
        "sets": [x for x in (_version_ref(db, i) for i in snap.set_version_ids or []) if x],
        "image_prompt": {"number": pv["image"].number} if pv["image"] else None,
        "video_prompt": {"number": pv["video"].number} if pv["video"] else None,
        "picture": {"attempt": pic.attempt, "file": R._file_out(pic.file)} if pic else None,
        "clip": {"attempt": clip.attempt, "file": R._file_out(clip.file)} if clip else None,
        "frame": {"id": fr.id, "full_label": f"FRAME_{fr.number:02d} {fr.name}".strip()} if fr else None,
        "frozen": frozen,
    }


def snapshots(db: Session, s: FromVideoShot) -> list[dict]:
    """Every snapshot of the shot, newest first (each numbered in order of approval)."""
    rows = db.query(FromVideoSnapshot).filter_by(shot_id=s.id).order_by(FromVideoSnapshot.id).all()
    return [snapshot_out(db, r, i + 1) for i, r in reversed(list(enumerate(rows)))]


def shot_trace(db: Session, s: FromVideoShot) -> dict:
    """The M4b part of one shot's full view."""
    out = {"prompt_versions": {}, "prompt_now": {}}
    for kind in ("image", "video"):
        vs = prompt_versions(db, s.id, kind)
        cur = current_prompt(db, s, kind)
        last = last_copied(db, s, kind)
        out["prompt_versions"][kind] = [{"id": v.id, "number": v.number, "sha256": v.sha256, "paste_id": v.paste_id,
                                         "at": v.created_at.isoformat() if v.created_at else None,
                                         "copies": copies_count(db, v.id)} for v in reversed(vs)]
        out["prompt_now"][kind] = ({"id": cur.id, "number": cur.number, "last_copied": last.number if last else None}
                                   if cur else None)
    out["uploads"] = [upload_out(db, u, s) for u in reversed(uploads(db, s))]
    out["snapshots"] = snapshots(db, s)
    out["approve_problem"] = approve_problem(db, s)
    from . import from_video_frames as FR
    frame = FR.frame_of(db, s)
    fp = FR.prompt_of(db, frame) if frame is not None else None
    out["frame_prompt"] = ({**FR.prompt_out(db, frame), "frame": FR.full_label(frame),
                            "last_copied": bool(last_copied(db, s, "image") and last_copied(db, s, "image").id == fp.id)}
                           if fp is not None else None)
    out["made_from_limit"] = LIMIT
    return out
