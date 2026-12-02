"""Explainer Shorts API, part 1 (M1): the catalogue (styles, sets, props, the character schema), set previews and
uploaded image sets, character checks with a preview picture, and saved characters (optional reuse).

The drawing modules need pycairo; they are imported inside the handlers, so the API starts even where cairo is missing
(a handler then answers 503)."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import current_user
from ..config import get_settings
from ..db import get_db
from ..models import SavedCharacter, now

router = APIRouter(prefix="/api/explainer", dependencies=[Depends(current_user)])

MAX_SET_IMAGE = 25 * 1024 * 1024


def engine():
    """The code engine modules (503 when pycairo is missing on this machine)."""
    try:
        from . import characters, props, sets, styles
    except ImportError as e:  # pragma: no cover - the image always has pycairo
        raise HTTPException(503, f"code engine unavailable: {e}")
    sets.load_image_sets(sets_dir())
    return characters, props, sets, styles


def sets_dir() -> Path:
    p = get_settings().work_dir / "code-engine" / "sets"
    p.mkdir(parents=True, exist_ok=True)
    return p


def cache_dir() -> Path:
    p = get_settings().work_dir / "code-engine" / "cache"
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.get("/catalog")
def catalog():
    """Everything a story may use, for the dashboard and for the ChatGPT prompt."""
    characters, props, sets, styles = engine()
    from . import actions
    return {"styles": styles.list_styles(),
            "sets": [dict(s, preview=f"/api/explainer/sets/{s['id']}/preview.png") for s in sets.list_sets()],
            "props": [p.as_json() for p in props.PROPS.values()],
            "character_schema": characters.schema(),
            "actions": actions.list_actions(), "emotions": sorted(actions.EMOTIONS)}


@router.get("/sets/{sid}/preview.png")
def set_preview(sid: str):
    _, _, sets, _ = engine()
    try:
        sid = sets.set_id(sid)
    except KeyError as e:
        raise HTTPException(404, str(e))
    st = sets.SETS[sid]
    src = Path(st["file"]) if st.get("file") else None
    tag = f"{int(src.stat().st_mtime)}" if src else "code"
    out = cache_dir() / f"set-{sid}-{tag}.png"
    if not out.exists():
        sets.preview_png(sid, out, 540)
    return Response(out.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40]
    return s or "set"


@router.put("/sets/upload")
async def upload_set(request: Request, label: str, floor_y: float = 840.0, tags: str = ""):
    """An uploaded background (PNG, JPEG or WebP; e.g. made in ChatGPT) becomes an image set. floor_y: where the floor
    line is on the 1080x960 stage (the picture is scaled to cover it)."""
    _, _, sets, _ = engine()
    body = await request.body()
    if not body:
        raise HTTPException(400, "empty upload")
    if len(body) > MAX_SET_IMAGE:
        raise HTTPException(413, "image larger than 25 MB")
    if not label.strip():
        raise HTTPException(400, "give the set a name")
    head = body[:16]
    if not (head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff") or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")):
        raise HTTPException(400, "not a picture ffmpeg can read (PNG, JPEG or WebP)")
    sid = _slug(label)
    if sid in sets.SETS and sets.SETS[sid]["type"] == "code":
        sid = sid + "_img"
    base, n = sid, 2
    while (sets_dir() / f"{sid}.json").exists():
        sid, n = f"{base}_{n}", n + 1
    folder = sets_dir()
    with tempfile.TemporaryDirectory() as d:
        raw = Path(d) / "upload"
        raw.write_bytes(body)
        png = folder / f"{sid}.png"
        ff = shutil.which("ffmpeg") or "ffmpeg"
        r = subprocess.run([ff, "-v", "error", "-y", "-protocol_whitelist", "file", "-i", str(raw), "-frames:v", "1", "-vf",
                            "scale='min(2160,iw)':-2", str(png)], capture_output=True, text=True)
        if r.returncode != 0 or not png.exists():
            raise HTTPException(400, "not a picture ffmpeg can read (PNG, JPEG or WebP)")
    import json
    meta = {"label": label.strip()[:80], "file": f"{sid}.png", "floor_y": float(floor_y),
            "tags": [t.strip() for t in tags.split(",") if t.strip()]}
    try:
        sets.register_image_set(sid, str(folder / meta["file"]), meta["label"], meta["floor_y"], meta["tags"])
    except ValueError as e:
        (folder / meta["file"]).unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    (folder / f"{sid}.json").write_text(json.dumps(meta, indent=1))
    return {"id": sid, **meta, "preview": f"/api/explainer/sets/{sid}/preview.png"}


class FloorIn(BaseModel):
    floor_y: float


@router.put("/sets/{sid}/floor")
def set_floor(sid: str, body: FloorIn):
    """Move an image set's floor line (where characters stand)."""
    import json
    _, _, sets, _ = engine()
    f = sets_dir() / f"{sid}.json"
    if not f.exists():
        raise HTTPException(404, "only uploaded image sets have an adjustable floor")
    meta = json.loads(f.read_text())
    meta["floor_y"] = float(body.floor_y)
    try:
        sets.register_image_set(sid, str(sets_dir() / meta["file"]), meta["label"], meta["floor_y"], meta.get("tags"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    f.write_text(json.dumps(meta, indent=1))
    return {"id": sid, **meta}


class SpecIn(BaseModel):
    spec: dict
    set: str = "plain"
    emotion: str = "calm"


def _locked(spec: dict):
    """The character as the studio's stickman style lock wants it (fixed fields filled in), its check and the lock's flags."""
    from . import style_lock
    characters, *_ = engine()
    lock = style_lock.load("stickman")
    full, flags = characters.check(style_lock.apply_defaults(spec, lock))
    lflags = [{"field": f["field"], "value": f["value"], "message": f["message"]} for f in (style_lock.check(full, lock) if full else [])]
    return full, flags + lflags, lock


@router.post("/characters/check")
def check_character(body: SpecIn):
    full, flags, _ = _locked(body.spec)
    return {"spec": full, "flags": flags}


@router.post("/characters/preview")
def preview_character(body: SpecIn):
    """A picture of the character standing on a set (with their signature prop beside them), for the cast editor. The character is
    drawn exactly as it will be in a story: the stickman style lock's body, and its expression heads when it has them."""
    characters, props, sets, _ = engine()
    full, flags, lock = _locked(body.spec)
    if flags:
        raise HTTPException(422, "; ".join(f["message"] for f in flags))
    from . import heads
    from .actions import EMOTIONS, face_for
    from .rig import BODY0, FACE0
    from .scene import frame
    from .timeline import Rig
    if body.emotion not in EMOTIONS:
        raise HTTPException(422, f"emotion {body.emotion!r} unknown; known: {', '.join(sorted(EMOTIONS))}")
    try:
        sid = sets.set_id(body.set)
    except KeyError as e:
        raise HTTPException(422, str(e))
    face = {**FACE0, **{k: v for k, v in full.get("face", {}).items() if k in FACE0}, **face_for(body.emotion)}
    if full.get("heads"):
        try:
            full = heads.attach(full, lock)
            idx = float(full["heads"]["emotion_index"].get(body.emotion, 0))
            face = {**face, "ex_a": idx, "ex_b": idx, "exmix": 1.0}
        except KeyError:
            full = {k: v for k, v in full.items() if k != "heads"}      # the heads were removed: draw the code face
    rig = Rig(x=470.0, tool=0.0, bub=0.0, **{**BODY0, **face})
    objects = []
    sp = full.get("signature_prop")
    if sp:
        p = props.get_prop(sp)
        if p.kind == "object":
            objects.append({"id": "sig", "prop": sp, "rig": Rig(bx=640.0, by=p.rest_y, br=0.0, bf=1.0, bs=p.s0), "z": 0, "holds": []})
        else:
            from .actions import tool_pose
            rig = Rig(x=470.0, **{**BODY0, **face, **tool_pose(p, 470.0)})
    scene = {"fps": 24, "seconds": 1, "size": [1080, 960], "layout": {"type": "single"}, "end_card": None,
             "panels": [{"id": "p", "set": sid, "label": None, "camera": {"x": 520, "zoom": 1.35, "fit": "cover"},
                         "actors": [{"id": "a", "spec": full, "rig": rig, "blinks": []}], "objects": objects}]}
    s = frame(scene, 0.5)
    import io
    buf = io.BytesIO()
    s.write_to_png(buf)
    return Response(buf.getvalue(), media_type="image/png")


class SaveIn(BaseModel):
    name: str
    spec: dict


def _is_archived(cid: int) -> bool:
    return (_poses_dir(cid) / "archived.json").is_file()


@router.get("/characters/saved")
def saved(db: Session = Depends(get_db)):
    """Saved characters with what the Library shows: the approved state, the thumbnail (stand pose as the kit renders it), the money spent on
    the pose sheet, and whether the character is archived (hidden, data kept)."""
    from .posekit import sheet
    out = []
    for c in db.query(SavedCharacter).order_by(SavedCharacter.id.desc()).all():
        folder = _poses_dir(c.id)
        man = sheet.approved_manifest(folder)
        out.append({"id": c.id, "name": c.name, "spec": c.spec, "created_at": c.created_at.isoformat() if c.created_at else None,
                    "archived": _is_archived(c.id), "approved": bool(man), "spent_usd": round(sheet.ledger(folder).spent, 4),
                    "look": (c.spec or {}).get("description", ""),
                    "thumb": f"/api/explainer/characters/saved/{c.id}/posesheet/stand.png" if man else None})
    return out


@router.post("/characters/saved/{cid}/archive")
def archive(cid: int, restore: bool = False, db: Session = Depends(get_db)):
    """Hide a character from the Library (and from the story picker) without deleting anything; restore=true brings it back."""
    if not db.get(SavedCharacter, cid):
        raise HTTPException(404, "not found")
    f = _poses_dir(cid) / "archived.json"
    if restore:
        f.unlink(missing_ok=True)
    else:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text('{"archived": true}')
    return {"id": cid, "archived": not restore}


@router.post("/characters/saved")
def save(body: SaveIn, db: Session = Depends(get_db)):
    full, flags, _ = _locked(body.spec)
    if flags:
        raise HTTPException(422, "; ".join(f["message"] for f in flags))
    c = SavedCharacter(name=body.name.strip()[:120] or full["name"], spec=body.spec, created_at=now())
    db.add(c)
    db.commit()
    return {"id": c.id, "name": c.name, "spec": c.spec}


@router.delete("/characters/saved/{cid}")
def unsave(cid: int, db: Session = Depends(get_db)):
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    db.delete(c)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- expression heads (cut-out look) for a saved character
class HeadsIn(BaseModel):
    confirm_usd: float


def _heads_dir(cid: int) -> Path:
    from . import heads
    return heads.work_cast_dir() / f"sc{cid}"


def _heads_view(db: Session, c: SavedCharacter) -> dict:
    from ..models import Job
    from . import heads, style_lock
    lock = style_lock.load("stickman")
    folder = _heads_dir(c.id)
    pl = heads.plan(c.spec, folder, lock)
    job = None
    for j in db.query(Job).filter(Job.kind == "character_heads").order_by(Job.id.desc()).limit(20).all():
        if (j.payload or {}).get("saved_id") == c.id:
            job = {"id": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error or ""}
            break
    return {"character": c.id, "name": c.name, "expressions": pl["expressions"], "have": pl["have"], "ready": not pl["missing"],
            "price_usd": pl["usd"], "per_image": pl["missing"], "spent_usd": pl["spent"], "cap_usd": pl["cap"], "over_cap": pl["over_cap"],
            "model": pl["model"], "job": job,
            "images": {e: f"/api/explainer/characters/saved/{c.id}/heads/{e}.png" for e in pl["have"]}}


@router.get("/characters/saved/{cid}/heads")
def heads_status(cid: int, db: Session = Depends(get_db)):
    """The expression heads of a saved character: which exist, what making the rest costs (shown before anything is spent), what
    this character has spent of its $1 cap, and the running job."""
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    engine()
    return _heads_view(db, c)


@router.post("/characters/saved/{cid}/heads")
def heads_make(cid: int, body: HeadsIn, db: Session = Depends(get_db)):
    """Make the missing heads. The caller must send the price it showed (confirm_usd): a changed price or a pass over the
    per-character cap refuses, and nothing is sent to the provider."""
    from ..models import Job
    from ..queue import enqueue
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    engine()
    v = _heads_view(db, c)
    if v["job"] and v["job"]["status"] in ("queued", "running"):
        raise HTTPException(409, "the heads are already being made")
    if v["ready"]:
        raise HTTPException(409, "this character already has all its heads")
    if v["over_cap"]:
        raise HTTPException(409, f"this would pass the ${v['cap_usd']:.2f} cap for one character (${v['spent_usd']:.2f} spent): nothing was sent")
    if abs(body.confirm_usd - v["price_usd"]) > 0.0005:
        raise HTTPException(409, f"the price is ${v['price_usd']:.2f}; confirm that amount to continue")
    enqueue(db, "character_heads", payload={"saved_id": cid})
    return _heads_view(db, c)


@router.get("/characters/saved/{cid}/heads/{expr}.png")
def heads_image(cid: int, expr: str):
    f = _heads_dir(cid) / f"{expr}.png"
    if not re.fullmatch(r"[a-z]+", expr) or not f.is_file():
        raise HTTPException(404, "no such head")
    return Response(f.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=60"})


# ---------------------------------------------------------------- pose sheet (the cast step of the pose-sheet renderer)
class PoseSheetIn(BaseModel):
    confirm_usd: float
    pose: str | None = None                     # a redo of this one pose


def _poses_dir(cid: int) -> Path:
    return _heads_dir(cid) / "poses"


def _sheet_view(db: Session, c: SavedCharacter) -> dict:
    from ..models import Job
    from .posekit import sheet
    folder = _poses_dir(c.id)
    pl = sheet.plan(folder)
    man = sheet.load_manifest(folder) or {"poses": {}}
    job = None
    for j in db.query(Job).filter(Job.kind == "posekit_sheet").order_by(Job.id.desc()).limit(20).all():
        if (j.payload or {}).get("saved_id") == c.id:
            job = {"id": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error or "", "only": (j.payload or {}).get("only")}
            break
    base = f"/api/explainer/characters/saved/{c.id}/posesheet"
    return {"character": c.id, "name": c.name, "pose_count": sheet.POSE_COUNT, "poses": pl["poses"], "have": pl["have"], "ready": not pl["missing"],
            "price_usd": pl["usd"], "per_pose": pl["missing"], "redo_usd": pl["redo_usd"], "attempts": pl["attempts"], "spent_usd": pl["spent"],
            "cap_usd": pl["cap"], "over_cap": pl["over_cap"], "model": pl["model"], "approved": sheet.is_approved(folder), "job": job,
            "images": {n: f"{base}/{n}.png" for n in pl["have"] if n in man["poses"]},
            "anchors": {n: {k: p[k] for k in ("head", "feet_x", "floor_y", "hip", "hands", "bbox") if k in p} for n, p in man["poses"].items()},
            "identity": man.get("identity")}


@router.get("/characters/saved/{cid}/posesheet")
def posesheet_status(cid: int, db: Session = Depends(get_db)):
    """The pose sheet of a saved character: which poses exist, what making the rest costs (shown before anything is spent), the ledger
    (retries counted inside the cap), the approval, the anchors found in each pose, and the running job."""
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    return _sheet_view(db, c)


def _posesheet_start(cid: int, body: PoseSheetIn, db: Session, only: list | None):
    from ..queue import enqueue
    from .posekit import sheet
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    folder = _poses_dir(cid)
    v = _sheet_view(db, c)
    if v["job"] and v["job"]["status"] in ("queued", "running"):
        raise HTTPException(409, "the pose sheet is already being made")
    pl = sheet.plan(folder, redo=only)
    if not pl["missing"]:
        raise HTTPException(409, "this character already has its whole pose sheet")
    if pl["over_cap"]:
        raise HTTPException(409, f"this would pass the ${pl['cap']:.2f} cap for one character (${pl['spent']:.2f} spent): nothing was sent")
    if abs(body.confirm_usd - pl["usd"]) > 0.0005:
        raise HTTPException(409, f"the price is ${pl['usd']:.2f}; confirm that amount to continue")
    enqueue(db, "posekit_sheet", payload={"saved_id": cid, "only": only})
    return _sheet_view(db, c)


@router.post("/characters/saved/{cid}/posesheet")
def posesheet_make(cid: int, body: PoseSheetIn, db: Session = Depends(get_db)):
    """Make the missing poses. The caller must send the price it showed (confirm_usd); a changed price or a pass over the cap refuses and
    nothing is sent to the provider."""
    return _posesheet_start(cid, body, db, None)


@router.post("/characters/saved/{cid}/posesheet/redo")
def posesheet_redo(cid: int, body: PoseSheetIn, db: Session = Depends(get_db)):
    """Redo one pose (its price is shown on the button and counted inside the cap); the sheet has to be approved again."""
    from .posekit import sheet
    if body.pose not in sheet.NAMES:
        raise HTTPException(422, f"unknown pose {body.pose!r}")
    return _posesheet_start(cid, body, db, [body.pose])


@router.post("/characters/saved/{cid}/posesheet/approve")
def posesheet_approve(cid: int, db: Session = Depends(get_db)):
    """Approve the sheet: it is reused for every later video with this character."""
    from .posekit import sheet
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    try:
        sheet.approve(_poses_dir(cid))
    except ValueError as e:
        raise HTTPException(409, str(e))
    return _sheet_view(db, c)


@router.get("/characters/saved/{cid}/posesheet/{pose}.png")
def posesheet_image(cid: int, pose: str, raw: int = 0):
    """A pose as the kit renders it (v3 face, kit-drawn bun, default head angle); ?raw=1 is the plain keyed cut-out."""
    from .posekit import sheet
    f = _poses_dir(cid) / f"{pose}.png"
    if not re.fullmatch(r"[a-z_]+", pose) or not f.is_file():
        raise HTTPException(404, "no such pose")
    if raw:
        return Response(f.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=60"})
    import io
    buf = io.BytesIO()
    sheet.preview(_poses_dir(cid), pose).save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=60"})


# ---------------------------------------------------------------- the kit's set library (pose-sheet renderer)
class PickIn(BaseModel):
    text: str = ""
    set: str | None = None


@router.get("/posekit/sets")
def posekit_sets():
    """The kit-drawn sets: id, label, tags, width (sets are wider than the frame; the camera follows) and the anchors a pose snaps to."""
    from .posekit import sets
    return [{**sets.describe(i), "preview": f"/api/explainer/posekit/sets/{i}.png"} for i in sets.ids()]


@router.post("/posekit/sets/pick")
def posekit_sets_pick(body: PickIn):
    """The nearest kit set for a story: its own set id, or the best match to its words."""
    from .posekit import sets
    return sets.pick(body.text, body.set)


@router.get("/posekit/sets/{set_id}.png")
def posekit_set_preview(set_id: str):
    import io
    from PIL import Image
    from .posekit import sets
    if set_id not in sets.ids():
        raise HTTPException(404, "no such set")
    back, front, _ = sets.draw(set_id)
    im = Image.alpha_composite(back, front).convert("RGB")
    im = im.resize((540, round(540 * im.height / im.width)))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


# ---------------------------------------------------------------- render an Explainer story with the pose-sheet kit
class KitRenderIn(BaseModel):
    saved_id: int
    story: dict
    music_key: str | None = None
    choices: dict | None = None                    # {a plain-words pose: the pose to use instead}
    music_track_id: int | None = None              # a track of the music library (its licence rules apply)
    short_id: int | None = None                    # the Explainer Short this video belongs to (its status follows the render)


def _kit_compile(db: Session, saved_id: int, story: dict, choices: dict | None = None) -> dict:
    from .posekit import cast, compile as C
    try:
        mans, _ = cast.resolve(db, saved_id, story)
    except LookupError as e:
        raise HTTPException(404 if "not found" in str(e) else 409, str(e))
    return C.compile_story(story, mans, 24, choices)


@router.post("/posekit/compile")
def posekit_compile(body: KitRenderIn, db: Session = Depends(get_db)):
    """Check an Explainer story against the character's approved pose sheet: the kit story (pose, face, facing, look, set per beat) and every
    flag that says what to change. Free; nothing is rendered."""
    return _kit_compile(db, body.saved_id, body.story, body.choices)


@router.post("/posekit/render")
def posekit_render_start(body: KitRenderIn, db: Session = Depends(get_db)):
    """Render the story with the pose-sheet kit (a job; $0). A story with flags is refused with the list of changes."""
    from ..queue import enqueue
    comp = _kit_compile(db, body.saved_id, body.story, body.choices)
    if comp["flags"]:
        raise HTTPException(422, "; ".join(f["message"] for f in comp["flags"]))
    music_key = body.music_key
    if body.music_track_id:
        from ..models import MusicTrack
        t = db.get(MusicTrack, body.music_track_id)
        if not t or t.deleted_at is not None:
            raise HTTPException(404, "that music track is not in the library")
        if getattr(t, "claimed", False):
            raise HTTPException(409, "that track has a copyright claim: pick another one")
        music_key = t.storage_key
    job = enqueue(db, "posekit_render", payload={"saved_id": body.saved_id, "story": body.story, "music_key": music_key, "choices": body.choices,
                                                  "short_id": body.short_id, "music_track_id": body.music_track_id})
    return {"job": job.id, "set": comp["set"], "set_why": comp["set_why"], "seconds": comp["seconds"], "notes": comp["notes"], "cost_usd": 0.0}


@router.get("/posekit/renders/{job_id}")
def posekit_render_status(job_id: int, db: Session = Depends(get_db)):
    from ..models import Job
    from ..storage import storage
    j = db.get(Job, job_id)
    if not j or j.kind != "posekit_render":
        raise HTTPException(404, "not found")
    res = j.result or {}
    return {"job": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error or "",
            "url": storage().url(res["storage_key"]) if res.get("storage_key") else None, "seconds": res.get("seconds"), "set": res.get("set"),
            "poster": storage().url(res["poster_key"]) if res.get("poster_key") else None, "file_name": res.get("file_name"), "music": res.get("music_title") or ("" if not res.get("music") else "music")}


class RenderApproveIn(BaseModel):
    short_id: int


@router.post("/posekit/renders/{job_id}/approve")
def posekit_render_approve(job_id: int, body: RenderApproveIn, db: Session = Depends(get_db)):
    """Approve the previewed video of a short: it is saved with the short (All shorts) and marked approved. Nothing is posted from here."""
    from ..models import ExplainerShort, Job
    j = db.get(Job, job_id)
    s = db.get(ExplainerShort, body.short_id)
    if not j or j.kind != "posekit_render" or not s:
        raise HTTPException(404, "not found")
    if j.status != "succeeded" or s.render_job_id != j.id or not s.render_key:
        raise HTTPException(409, "this is not the latest finished preview of the short")
    from . import channels as CH
    ch = CH.channel_of(db, s)
    if (j.result or {}).get("channel_id") != ch.id:
        raise HTTPException(409, f"this preview was drawn for another channel: render again for {ch.name}")
    s.approved_at, s.status = now(), "approved"
    db.commit()
    return {"approved_at": s.approved_at.isoformat(), "short_id": s.id}


class ChangePromptIn(BaseModel):
    saved_id: int
    story: dict
    change: str


@router.post("/posekit/change-prompt")
def posekit_change_prompt(body: ChangePromptIn, db: Session = Depends(get_db)):
    """'Redo': the ChatGPT prompt that applies the owner's change to the current story (one copy, one paste); the short loses its approval."""
    from .posekit import cast, prompt as P
    if not body.change.strip():
        raise HTTPException(422, "say what to change")
    try:
        mans, _ = cast.resolve(db, body.saved_id, body.story)
    except LookupError as e:
        raise HTTPException(404 if "not found" in str(e) else 409, str(e))
    allp = mans["poses"] if "poses" in mans else next(iter(mans.values()))["poses"]
    return {"prompt": P.change_prompt(json.dumps(body.story, indent=1), body.change, allp)}


# ---------------------------------------------------------------- the ChatGPT prompt and the paste-back check (one copy, one paste)
class KitPromptIn(BaseModel):
    saved_id: int
    idea: str = ""
    mode: str = "idea"                           # "idea" (a short idea) or "concept" (a rough story in prose, converted without changing it)


class KitValidateIn(BaseModel):
    saved_id: int
    text: str | dict
    choices: dict | None = None


@router.get("/posekit/characters")
def posekit_characters(db: Session = Depends(get_db)):
    """The saved characters whose pose sheet is APPROVED (the ones a video can be made with), with the poses each can act."""
    from .posekit import prompt as P, sheet
    out = []
    for c in db.query(SavedCharacter).order_by(SavedCharacter.id.desc()).all():
        man = sheet.approved_manifest(_poses_dir(c.id))
        if man and not _is_archived(c.id):
            out.append({"id": c.id, "name": c.name, "poses": [n for n, _ in P.pose_list(man["poses"])], "pose_count": len(man["poses"]),
                        "identity": man.get("identity")})
    return out


@router.post("/posekit/prompt")
def posekit_prompt(body: KitPromptIn, db: Session = Depends(get_db)):
    """The ChatGPT prompt for an idea, built from the character's approved pose list, the face's emotions and the kit's sets."""
    from .posekit import prompt as P, sets, sheet
    c = db.get(SavedCharacter, body.saved_id)
    if not c:
        raise HTTPException(404, "character not found")
    man = sheet.approved_manifest(_poses_dir(c.id))
    if man is None:
        raise HTTPException(409, f"approve {c.name}'s pose sheet first (Library > Characters > Pose sheet)")
    text = body.idea.strip() or "(describe the idea here)"
    cast = [(c.name, man["poses"])]                                  # the chosen character first, then every other character with an approved sheet
    for o in db.query(SavedCharacter).filter(SavedCharacter.id != c.id).order_by(SavedCharacter.id).all():
        om = sheet.approved_manifest(_poses_dir(o.id))
        if om and len(cast) < 3:
            cast.append((o.name, om["poses"]))
    prompt = P.build_concept_prompt(text, cast) if body.mode == "concept" else P.build_prompt(text, cast)
    return {"prompt": prompt,
            "poses": [{"name": n, "text": d} for n, d in P.pose_list(man["poses"])], "emotions": P.emotion_list(), "sets": sets.ids()}


def _cast_list(db: Session, chosen_id: int, story: dict) -> list:
    """Who is in the story and where each stands: approved (can act now), needs approval (saved, sheet not approved) or new (to be made)."""
    from .posekit import cast, sheet
    names = cast.names_in(story)
    if not names:
        c = db.get(SavedCharacter, chosen_id)
        names = [c.name] if c else []
    looks = {x.get("name", "").lower(): x.get("look", "") for x in (story.get("characters") or []) if isinstance(x, dict)}
    price = sheet.plan(Path("/nonexistent-new-character"))["usd"]
    rows = db.query(SavedCharacter).order_by(SavedCharacter.id).all()
    out = []
    for n in names[:3]:
        c = next((x for x in rows if x.name.lower() == n.lower() and not _is_archived(x.id)), None)
        if c is None and len(names) == 1:
            c = db.get(SavedCharacter, chosen_id)
        if c is None:
            out.append({"name": n, "state": "new", "saved_id": None, "look": looks.get(n.lower(), ""), "price_usd": price})
        else:
            ok = sheet.approved_manifest(_poses_dir(c.id)) is not None
            out.append({"name": c.name, "state": "approved" if ok else "needs_approval", "saved_id": c.id, "look": (c.spec or {}).get("description", ""),
                        "thumb": f"/api/explainer/characters/saved/{c.id}/posesheet/stand.png" if ok else None, "price_usd": price})
    return out


@router.post("/posekit/validate")
def posekit_validate(body: KitValidateIn, db: Session = Depends(get_db)):
    """Check ChatGPT's pasted answer: the story with every close miss mapped to the nearest real pose/emotion (a plain note each), the flags
    that remain, and, when something has to be fixed by ChatGPT, a ready-made 'fix this' prompt."""
    from .posekit import cast, compile as C, prompt as P
    try:
        story = P.extract_json(body.text)
    except Exception as e:
        return {"ok": False, "story": None, "notes": [], "flags": [{"where": "answer", "message": f"I could not read that as JSON ({e}). Paste ChatGPT's whole answer."}],
                "fix_prompt": None, "missing_poses": [], "new_characters": []}
    try:
        mans, _ = cast.resolve(db, body.saved_id, story)
    except LookupError as e:
        raise HTTPException(404 if "not found" in str(e) else 409, str(e))
    comp = C.compile_story(story, mans, 24, body.choices)
    issues = [f["message"] for f in comp["flags"] if not f["message"].startswith("choose how to draw")]
    original = json.dumps(story, indent=1) if isinstance(story, dict) else str(story)
    allp = mans["poses"] if "poses" in mans else next(iter(mans.values()))["poses"] if mans else {}
    return {"ok": not comp["flags"], "story": story, "cast": _cast_list(db, body.saved_id, story), "notes": comp["notes"], "flags": comp["flags"], "set": comp["set"], "set_why": comp["set_why"],
            "seconds": comp["seconds"], "missing_poses": comp.get("missing_poses", []), "new_characters": comp.get("new_characters", []),
            "fix_prompt": P.fix_prompt(original, issues, allp) if issues else None}


@router.get("/posekit/ideas-prompt")
def posekit_ideas_prompt(db: Session = Depends(get_db)):
    """'Get ideas': a prompt asking ChatGPT for 10 ideas that fit the format and the poses, emotions and sets the kit can draw (the poses are the
    union over the characters with an approved sheet, else the standard pose set)."""
    from .posekit import prompt as P, sheet
    names = []
    for c in db.query(SavedCharacter).all():
        man = sheet.approved_manifest(_poses_dir(c.id))
        if man:
            names += [n for n, _ in P.pose_list(man["poses"]) if n not in names]
    return {"prompt": P.ideas_prompt(names or [n for n, _ in P.pose_list(sheet.NAMES)])}


# ---------------------------------------------------------------- new characters from a one-line look; extra poses on request
class NewCharIn(BaseModel):
    name: str
    look: str = ""


class CustomPoseIn(BaseModel):
    name: str
    description: str
    confirm_usd: float


@router.post("/posekit/characters/create")
def posekit_character_create(body: NewCharIn, db: Session = Depends(get_db)):
    """A character ChatGPT added to the story: a saved character built from its one-line look (what could not be matched is listed as a note).
    Its pose sheet is then made in the cast step (price on the button)."""
    from . import style_lock
    from .characters import check as check_spec
    from .posekit import looks
    if not body.name.strip():
        raise HTTPException(422, "the character needs a name")
    r = looks.spec_from_look(body.name.strip(), body.look)
    spec = style_lock.apply_defaults(r["spec"], style_lock.load("stickman"))
    full, flags = check_spec(spec, "character")
    if flags:
        raise HTTPException(422, "; ".join(f["message"] for f in flags))
    existing = db.query(SavedCharacter).filter(SavedCharacter.name == body.name.strip()).first()
    if existing:
        return {"id": existing.id, "name": existing.name, "spec": existing.spec, "notes": ["this character already exists"], "created": False}
    sc = SavedCharacter(name=body.name.strip(), spec=spec)
    db.add(sc)
    db.commit()
    return {"id": sc.id, "name": sc.name, "spec": sc.spec, "notes": r["notes"], "created": True}


@router.post("/characters/saved/{cid}/posesheet/custom")
def posesheet_custom(cid: int, body: CustomPoseIn, db: Session = Depends(get_db)):
    """Draw ONE extra pose from plain words (about $0.04, counted inside the cap): the price must be confirmed. The sheet is approved again after."""
    from ..queue import enqueue
    from .posekit import sheet
    c = db.get(SavedCharacter, cid)
    if not c:
        raise HTTPException(404, "not found")
    folder = _poses_dir(cid)
    if "stand" not in sheet.have_raw(folder):
        raise HTTPException(409, "make the character's pose sheet first")
    v = _sheet_view(db, c)
    if v["job"] and v["job"]["status"] in ("queued", "running"):
        raise HTTPException(409, "the pose sheet is already being made")
    price = sheet.pose_price(False)
    lg = sheet.ledger(folder)
    if lg.spent + price > lg.cap + 1e-9:
        raise HTTPException(409, f"this would pass the ${lg.cap:.2f} cap for one character (${lg.spent:.2f} spent): nothing was sent")
    if abs(body.confirm_usd - price) > 0.0005:
        raise HTTPException(409, f"the price is ${price:.2f}; confirm that amount to continue")
    enqueue(db, "posekit_sheet", payload={"saved_id": cid, "custom": {"name": body.name, "description": body.description}})
    return _sheet_view(db, c)
