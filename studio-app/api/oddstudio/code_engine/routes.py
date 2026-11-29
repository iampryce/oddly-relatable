"""Explainer Shorts API, part 1 (M1): the catalogue (styles, sets, props, the character schema), set previews and
uploaded image sets, character checks with a preview picture, and saved characters (optional reuse).

The drawing modules need pycairo; they are imported inside the handlers, so the API starts even where cairo is missing
(a handler then answers 503)."""
from __future__ import annotations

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


@router.post("/characters/check")
def check_character(body: SpecIn):
    characters, *_ = engine()
    full, flags = characters.check(body.spec)
    return {"spec": full, "flags": flags}


@router.post("/characters/preview")
def preview_character(body: SpecIn):
    """A picture of the character standing on a set (with their signature prop beside them), for the cast editor."""
    characters, props, sets, _ = engine()
    full, flags = characters.check(body.spec)
    if flags:
        raise HTTPException(422, "; ".join(f["message"] for f in flags))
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
    rig = Rig(x=470.0, tool=0.0, bub=0.0, **BODY0, **face)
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


@router.get("/characters/saved")
def saved(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name, "spec": c.spec, "created_at": c.created_at.isoformat() if c.created_at else None}
            for c in db.query(SavedCharacter).order_by(SavedCharacter.id.desc()).all()]


@router.post("/characters/saved")
def save(body: SaveIn, db: Session = Depends(get_db)):
    characters, *_ = engine()
    full, flags = characters.check(body.spec)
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
