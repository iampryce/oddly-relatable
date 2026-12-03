"""Publishing packs, phase A (docs/kit-dashboard-integration-spec.md "Publishing pack" and "Multi-platform publishing").

A pack is one finished project: its tall (9:16) and/or wide (16:9) video, imported here or taken from Kit studio finals. Each
platform has its own text, cover frame, upload checklist and approval (rules in publish_platforms.json). The owner edits,
approves and downloads one platform's zip and uploads it by hand. NOTHING here posts: there is no publish route (phase B adds
one, per platform, behind the owner's click). Free: no provider is called (AI drafting of the text comes later, with its price).
Storage: publish/pack<id>/<tall|wide><ext> and cover-<platform>-<n>.jpg.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import uuid
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from . import media
from .audio_first import MAX_VIDEO_BYTES, VIDEO_TYPES
from .auth import current_user
from .config import get_settings
from .db import get_db
from .models import KitProject, KitRenderJob, PublishPack, PublishPost, now
from .storage import storage

router = APIRouter(prefix="/api/publish-packs", dependencies=[Depends(current_user)])

MAX_SECONDS = 15 * 60
CUT_LABEL = {"tall": "tall (9:16)", "wide": "wide (16:9)"}
EMPTY = {"title": "", "title_options": [], "caption": "", "cta": "", "hashtags": [], "tags": [], "pinned_comment": "", "thumbnail_text": "",
         "ai_disclosure": None, "made_for_kids": None}


def platforms() -> list[dict]:
    return json.loads((Path(__file__).with_name("publish_platforms.json")).read_text())["platforms"]


def platform(pid: str) -> dict:
    for p in platforms():
        if p["id"] == pid:
            return p
    raise HTTPException(404, "unknown platform")


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = ""
    title_options: list[str] = []
    caption: str = ""
    cta: str = ""                             # call to action, added after the caption
    hashtags: list[str] = []
    tags: list[str] = []
    pinned_comment: str = ""
    thumbnail_text: str = ""
    ai_disclosure: str | None = None          # "yes" | "no": the owner's answer, never assumed
    made_for_kids: bool | None = None         # the owner's answer, never assumed


def caption_of(f: dict) -> str:
    """Exactly the text that gets pasted in the platform's caption or description box."""
    return "\n\n".join(x for x in (f["caption"], f["cta"], " ".join(f["hashtags"])) if x)


def problems(spec: dict, f: dict) -> list[str]:
    """What the platform would refuse, in plain words."""
    out, name = [], spec["label"]
    if spec["title"] and len(f["title"]) > spec["title"]:
        out.append(f"The title is over {spec['title']} characters.")
    if len(f["title_options"]) > 3 or any(len(t) > 70 for t in f["title_options"]):
        out.append("Keep up to 3 title ideas, each at most 70 characters.")
    if len(caption_of(f)) > spec["caption"]:
        out.append(f"The {spec['caption_label'].lower()} with its hashtags is over {spec['caption']} characters.")
    if name.startswith("YouTube") and any(c in f["title"] + caption_of(f) for c in "<>"):
        out.append("YouTube does not accept < or > in the title or description.")
    if len(f["hashtags"]) > spec["hashtags"] or any(not h.startswith("#") or " " in h for h in f["hashtags"]):
        out.append(f"Use up to {spec['hashtags']} hashtags, each starting with # and without spaces.")
    if spec["tags"] and sum(len(t) + 1 for t in f["tags"]) > spec["tags"]:
        out.append(f"The tags are over {spec['tags']} characters together.")
    if spec["pinned_comment"] and len(f["pinned_comment"]) > spec["pinned_comment"]:
        out.append(f"The pinned comment is over {spec['pinned_comment']} characters.")
    if spec["cover_text"] and len(f["thumbnail_text"].split()) > 4:
        out.append("Thumbnail text works best with 2 to 4 words.")
    if f["ai_disclosure"] not in (None, "yes", "no"):
        out.append("Answer the AI question with yes or no.")
    return out


def missing(spec: dict, f: dict, post, video: dict | None) -> list[str]:
    """What must be there before this platform can be approved."""
    need = [(f"the {CUT_LABEL[spec['cut']]} video", bool(video))]
    if spec["title"]:
        need.append(("a title", bool(f["title"].strip())))
    need += [(f"a {spec['caption_label'].lower()}", bool(f["caption"].strip())), ("a cover picture", bool(post and post.cover_key)),
             ("your answer to the AI-content question", f["ai_disclosure"] in ("yes", "no"))]
    if spec["kids"]:
        need.append(("your answer to the made-for-children question", f["made_for_kids"] is not None))
    return [name for name, have in need if not have]


def too_long(spec: dict, video: dict | None) -> str:
    if video and video.get("seconds", 0) > spec["max_seconds"]:
        return f"This video is longer than {spec['label']} takes ({spec['max_seconds']} s)."
    return ""


def _get(db: Session, pack_id: int) -> PublishPack:
    p = db.get(PublishPack, pack_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "this publishing pack does not exist")
    return p


def _post(db: Session, pack_id: int, platform_id: str) -> PublishPost:
    post = db.query(PublishPost).filter_by(pack_id=pack_id, platform=platform_id).first()
    if not post:
        post = PublishPost(pack_id=pack_id, platform=platform_id, fields=dict(EMPTY))
        db.add(post)
        db.flush()
    return post


def _platform_out(pack: PublishPack, spec: dict, post) -> dict:
    f = {**EMPTY, **((post.fields if post else None) or {})}
    video = (pack.videos or {}).get(spec["cut"])
    st = storage()
    bad = problems(spec, f) + ([too_long(spec, video)] if too_long(spec, video) else [])
    return {**spec, "fields": f, "full_caption": caption_of(f), "problems": bad, "missing": missing(spec, f, post, video), "has_video": bool(video),
            "approved": bool(post and post.approved_at), "cover_url": st.url(post.cover_key) if post and post.cover_key else "",
            "cover_at": post.cover_at if post else None}


def _out(db: Session, pack: PublishPack) -> dict:
    posts = {x.platform: x for x in db.query(PublishPost).filter_by(pack_id=pack.id)}
    st = storage()
    videos = {cut: {**{k: v[k] for k in ("seconds", "width", "height")}, "url": st.url(v["key"])} for cut, v in (pack.videos or {}).items()}
    return {"id": pack.id, "name": pack.name, "source": pack.source, "videos": videos,
            "platforms": [_platform_out(pack, spec, posts.get(spec["id"])) for spec in platforms()]}


def dimensions(path: Path) -> tuple[int, int]:
    s = get_settings()
    if not s.ffprobe:
        return 0, 0
    r = subprocess.run([s.ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", str(path)],
                       capture_output=True, text=True, timeout=60)
    try:
        v = json.loads(r.stdout or "{}")["streams"][0]
        return int(v["width"]), int(v["height"])
    except (ValueError, KeyError, IndexError):
        return 0, 0


def _attach(db: Session, pack: PublishPack | None, file: Path, ext: str, *, name: str, source: str, ctype: str = "video/mp4") -> PublishPack:
    """Put a finished video into a pack (a new one when none is given), in the tall or wide slot its shape says."""
    try:
        info = media.probe(file)
    except media.MediaError as e:
        raise HTTPException(422, str(e))
    if info["video"] is False:
        raise HTTPException(422, "this file has no picture: choose the finished video")
    seconds = info["duration"] or 0.0
    if seconds > MAX_SECONDS:
        raise HTTPException(422, f"the video runs {seconds / 60:.0f} minutes; the limit is {MAX_SECONDS // 60}")
    w, h = dimensions(file)
    if not (w and h):                                             # never guess the shape: it decides which platforms get the video
        raise HTTPException(422, "the video's size could not be read: export it again as MP4")
    cut = "tall" if h > w else "wide"
    if pack is None:
        pack = PublishPack(name=name[:200] or "Finished video", source=source, videos={})
        db.add(pack)
        db.flush()
    key = f"publish/pack{pack.id}/{cut}-{uuid.uuid4().hex[:8]}{ext}"
    storage().put_file(key, file, ctype)
    pack.videos = {**(pack.videos or {}), cut: {"key": key, "seconds": seconds, "width": w, "height": h}}
    for post in db.query(PublishPost).filter_by(pack_id=pack.id):          # a new video: that cut's platforms need a new cover and approval
        if platform(post.platform)["cut"] == cut:
            post.cover_key, post.cover_at, post.approved_at = "", None, None
    db.commit()
    return pack


@router.get("/platforms")
def platform_list():
    return {"platforms": platforms()}


@router.get("")
def packs(db: Session = Depends(get_db)):
    out = []
    for p in db.query(PublishPack).filter(PublishPack.deleted_at.is_(None)).order_by(PublishPack.id.desc()).limit(50):
        approved = db.query(PublishPost).filter(PublishPost.pack_id == p.id, PublishPost.approved_at.isnot(None)).count()
        out.append({"id": p.id, "name": p.name, "cuts": sorted(p.videos or {}), "approved": approved, "platforms": len(platforms())})
    return {"packs": out}


@router.put("/import")
async def import_video(request: Request, name: str = "", pack: int | None = None, db: Session = Depends(get_db)):
    """A finished video made anywhere (the raw request body, streamed to disk with the video size cap). `pack` adds the
    other cut to an existing pack (or replaces that cut)."""
    ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    if ctype not in VIDEO_TYPES:
        raise HTTPException(415, f"choose a video file ({', '.join(sorted(set(VIDEO_TYPES.values())))})")
    existing = _get(db, pack) if pack else None
    mb = MAX_VIDEO_BYTES // 1048576
    try:
        declared = int(request.headers.get("content-length") or 0)
    except ValueError:
        declared = 0
    if declared > MAX_VIDEO_BYTES:
        raise HTTPException(413, f"the video is larger than {mb} MB")
    folder = get_settings().work_dir / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        media.check_free_space(folder, declared or MAX_VIDEO_BYTES)
    except OSError as e:
        raise HTTPException(507, str(e))
    tmp = folder / f"publish-{uuid.uuid4().hex[:12]}{VIDEO_TYPES[ctype]}"
    size = 0
    try:
        with open(tmp, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_VIDEO_BYTES:
                    raise HTTPException(413, f"the video is larger than {mb} MB")
                out.write(chunk)
        if not size:
            raise HTTPException(422, "the uploaded file is empty")
        stem = name.rsplit(".", 1)[0].replace("_", " ").replace("-", " ").strip()
        return _out(db, _attach(db, existing, tmp, VIDEO_TYPES[ctype], name=stem, source="import", ctype=ctype))
    finally:
        tmp.unlink(missing_ok=True)


@router.post("/from-project/{project_id}")
def from_project(project_id: int, db: Session = Depends(get_db)):
    """The finished full-size videos of a Kit studio project (the newest story version that has any)."""
    project = db.get(KitProject, project_id)
    finals = db.query(KitRenderJob).filter(KitRenderJob.project_id == project_id, KitRenderJob.kind == "final", KitRenderJob.artifact_key != "") \
        .order_by(KitRenderJob.story_version.desc(), KitRenderJob.id.desc()).all()
    if not project or not finals:
        raise HTTPException(409, "this video has no finished full-size render yet")
    version, pack, done = finals[0].story_version, None, set()
    for r in finals:
        if r.story_version != version or r.format in done:
            continue
        done.add(r.format)
        with tempfile.TemporaryDirectory() as d:
            f = storage().get_to_file(r.artifact_key, Path(d) / "video.mp4")
            pack = _attach(db, pack, f, ".mp4", name=project.title, source="kit")
    return _out(db, pack)


@router.get("/{pack_id}")
def pack(pack_id: int, db: Session = Depends(get_db)):
    return _out(db, _get(db, pack_id))


@router.put("/{pack_id}/platforms/{platform_id}")
def save(pack_id: int, platform_id: str, body: Fields, db: Session = Depends(get_db)):
    p = _get(db, pack_id)
    platform(platform_id)
    f = body.model_dump()
    for key in ("title", "caption", "cta", "thumbnail_text", "pinned_comment"):
        f[key] = f[key].strip()
    for key in ("title_options", "tags", "hashtags"):
        f[key] = [x.strip() for x in f[key] if x.strip()]
    post = _post(db, pack_id, platform_id)
    if f != {**EMPTY, **(post.fields or {})}:
        post.fields, post.approved_at = f, None              # any change needs a fresh approval
    db.commit()
    return _out(db, p)


class Still(BaseModel):
    at: float


@router.post("/{pack_id}/platforms/{platform_id}/cover")
def cover(pack_id: int, platform_id: str, body: Still, db: Session = Depends(get_db)):
    p = _get(db, pack_id)
    spec = platform(platform_id)
    video = (p.videos or {}).get(spec["cut"])
    if not video:
        raise HTTPException(409, f"add the {CUT_LABEL[spec['cut']]} video first")
    ff = get_settings().ffmpeg or "ffmpeg"
    at = max(0.0, min(body.at, max(0.0, (video["seconds"] or body.at) - 0.2)))        # the very end has no frame
    with tempfile.TemporaryDirectory() as d:
        src = storage().get_to_file(video["key"], Path(d) / Path(video["key"]).name)
        out = Path(d) / "cover.jpg"
        r = subprocess.run([ff, "-v", "error", "-y", "-ss", f"{at:.3f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)], capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not out.is_file():
            raise HTTPException(422, "no picture could be taken at that moment: pick another one")
        key = f"publish/pack{p.id}/cover-{platform_id}-{uuid.uuid4().hex[:8]}.jpg"
        storage().put_file(key, out, "image/jpeg")
    post = _post(db, pack_id, platform_id)
    post.cover_key, post.cover_at, post.approved_at = key, round(at, 2), None
    db.commit()
    return _out(db, p)


@router.post("/{pack_id}/platforms/{platform_id}/approve")
def approve(pack_id: int, platform_id: str, db: Session = Depends(get_db)):
    p = _get(db, pack_id)
    spec = platform(platform_id)
    post = _post(db, pack_id, platform_id)
    out = _platform_out(p, spec, post)
    if out["missing"]:
        db.rollback()
        raise HTTPException(409, "still needed: " + ", ".join(out["missing"]))
    if out["problems"]:
        db.rollback()
        raise HTTPException(409, " ".join(out["problems"]))
    post.approved_at = now()
    db.commit()
    return _out(db, p)


def sheet(spec: dict, f: dict) -> str:
    """The copy-and-paste sheet and the upload checklist for one platform."""
    yes_no = {"yes": "Yes", "no": "No", True: "Yes", False: "No"}
    parts = []
    if spec["title"]:
        parts.append(("TITLE", f["title"]))
    parts.append((spec["caption_label"].upper(), caption_of(f)))
    if spec["tags"]:
        parts.append(("TAGS", ", ".join(f["tags"])))
    if spec["pinned_comment"]:
        parts.append(("PINNED COMMENT", f["pinned_comment"]))
    if spec["cover_text"]:
        parts.append(("THUMBNAIL TEXT", f["thumbnail_text"]))
    parts.append(("IS IT AI CONTENT?", yes_no.get(f["ai_disclosure"], "")))
    if spec["kids"]:
        parts.append(("MADE FOR CHILDREN?", yes_no.get(f["made_for_kids"], "")))
    parts.append(("BEFORE YOU POST", "\n".join(f"[ ] {line}" for line in spec["checklist"])))
    if spec["unverified"]:
        parts.append(("CHECK IN THE APP (not confirmed)", "\n".join(f"- {line}" for line in spec["unverified"])))
    return f"{spec['label']}\n\n" + "\n\n".join(f"== {name} ==\n{value}" for name, value in parts if value) + "\n"


@router.get("/{pack_id}/platforms/{platform_id}/download")
def download(pack_id: int, platform_id: str, db: Session = Depends(get_db)):
    """One approved platform as a zip: its video, its cover picture and the text with the checklist."""
    p = _get(db, pack_id)
    spec = platform(platform_id)
    post = db.query(PublishPost).filter_by(pack_id=pack_id, platform=platform_id).first()
    if not post or not post.approved_at:
        raise HTTPException(409, "approve this platform first")
    video = p.videos[spec["cut"]]
    tmp = Path(tempfile.mkdtemp(prefix="pack-"))
    st = storage()
    zpath = tmp / f"{platform_id}-{p.id}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
        z.write(st.get_to_file(video["key"], tmp / Path(video["key"]).name), "video" + Path(video["key"]).suffix)
        z.write(st.get_to_file(post.cover_key, tmp / "cover.jpg"), "cover.jpg")
        z.writestr("post.txt", sheet(spec, {**EMPTY, **post.fields}))
    return FileResponse(zpath, media_type="application/zip", filename=zpath.name, background=BackgroundTask(shutil.rmtree, tmp, True))
