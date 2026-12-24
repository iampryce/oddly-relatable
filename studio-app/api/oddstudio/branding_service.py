"""What the branding routes do: keep kits, channel defaults, and each story's snapshot and overrides."""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from . import branding, captions, formats, media, workflow
from .errors import StudioError
from .models import BrandingKit, ChannelKit, Project, now
from .storage import storage

MOST = 100


def kit(db: Session, kid: int) -> BrandingKit:
    k = db.get(BrandingKit, kid)
    if k is None:
        raise StudioError("there is no such branding kit")
    return k


def users(db: Session, kid: int) -> int:
    return sum(1 for (b,) in db.query(Project.branding) if (b or {}).get("kit_id") == kid)


def view(k: BrandingKit, db: Session | None = None) -> dict:
    out = {"id": k.id, "name": k.name, "description": k.description, "version": k.version, "archived": k.archived,
           "config": k.config, "updated_at": k.updated_at, "logo": _url(k.config, "logo"), "watermark": _url(k.config, "watermark_image")}
    if db is not None:
        out["stories"] = users(db, k.id)
        out["channels"] = [c.channel for c in db.query(ChannelKit).filter_by(kit_id=k.id)]
    return out


def _url(config: dict, name: str) -> str:
    image = (config.get("identity") or {}).get(name)
    return storage().url(image["key"]) if image else ""


def listing(db: Session, archived: bool = False) -> list[dict]:
    rows = db.query(BrandingKit).filter_by(archived=archived).order_by(BrandingKit.name).all()
    return [view(k, db) for k in rows]


def defaults(db: Session) -> dict:
    return {c.channel: c.kit_id for c in db.query(ChannelKit)}


def name_of(name: str) -> str:
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise StudioError("give the kit a name")
    return name


def create(db: Session, name: str, description: str, config: dict) -> BrandingKit:
    if db.query(BrandingKit).filter_by(archived=False).count() >= MOST:
        raise StudioError(f"up to {MOST} branding kits")
    k = BrandingKit(name=name_of(name), description=description.strip()[:400], config=branding.clean(config), version=1)
    db.add(k)
    db.commit()
    return k


def update(db: Session, k: BrandingKit, name: str | None, description: str | None, config: dict | None, version: int | None) -> BrandingKit:
    if k.archived:
        raise StudioError("this kit was deleted; duplicate it to use it again")
    if version is not None and version != k.version:
        raise StudioError("the kit was changed elsewhere: reload it and make your change again")
    if name is not None:
        k.name = name_of(name)
    if description is not None:
        k.description = description.strip()[:400]
    if config is not None:
        k.config = branding.clean(config)
    k.version += 1
    db.commit()
    return k


def duplicate(db: Session, k: BrandingKit) -> BrandingKit:
    """A copy with its own life. It shares the picture files, which are never changed once stored."""
    return create(db, f"{k.name} copy"[:80], k.description, k.config)


def delete(db: Session, k: BrandingKit) -> dict:
    used = users(db, k.id)
    db.query(ChannelKit).filter_by(kit_id=k.id).delete()
    if used:
        k.archived = True
        db.commit()
        return {"deleted": False, "archived": True, "stories": used,
                "message": f"{used} stor{'y uses' if used == 1 else 'ies use'} this kit, so it was archived: they keep their branding"}
    db.delete(k)
    db.commit()
    return {"deleted": True, "archived": False, "stories": 0, "message": "deleted"}


def set_default(db: Session, channel: str, kid: int | None) -> dict:
    channel = channel.strip()[:80]
    if not channel:
        raise StudioError("name the channel")
    row = db.get(ChannelKit, channel)
    if kid is None:
        if row:
            db.delete(row)
    else:
        k = kit(db, kid)
        if k.archived:
            raise StudioError("that kit was deleted")
        if row:
            row.kit_id = k.id
        else:
            db.add(ChannelKit(channel=channel, kit_id=k.id))
    db.commit()
    return defaults(db)


# ---- stories -------------------------------------------------------------------------------------------------------

def story_view(db: Session, p: Project) -> dict:
    b = p.branding or {}
    if not b.get("snapshot"):
        suggested = db.get(ChannelKit, p.channel) if p.channel else None
        return {"story_id": p.id, "kit": None, "overrides": {}, "effective": None, "resolved": None,
                "suggested_kit_id": suggested.kit_id if suggested else None}
    master = db.get(BrandingKit, b["kit_id"]) if b.get("kit_id") else None
    effective = branding.raw(p)
    return {"story_id": p.id, "aspect": p.aspect,
            "kit": {"id": b.get("kit_id"), "name": b.get("kit_name"), "version": b.get("kit_version"),
                    "exists": master is not None, "archived": bool(master and master.archived),
                    "newer": bool(master and master.version != b.get("kit_version")),
                    "latest_version": master.version if master else None},
            "overrides": b.get("overrides") or {}, "snapshot": b["snapshot"], "effective": effective, "resolved": branding.for_shape(effective, p.aspect),
            "stamp": branding.stamp(p), "suggested_kit_id": None}


def apply(db: Session, p: Project, kid: int | None, user: str) -> dict:
    """A fresh snapshot of the kit replaces the story's branding (its overrides are cleared). Nothing about the kit changes."""
    if kid is None:
        p.branding = {}
        workflow.log(db, p.id, f"{user} took the branding kit off")
    else:
        k = kit(db, kid)
        if k.archived:
            raise StudioError("that kit was deleted; duplicate it to use it again")
        p.branding = {**branding.snapshot_of(k), "applied_at": datetime.now(timezone.utc).isoformat()}
        workflow.log(db, p.id, f"{user} applied branding kit {k.name} (version {k.version})")
    db.commit()
    return story_view(db, p)


def set_overrides(db: Session, p: Project, overrides: dict, user: str) -> dict:
    if not (p.branding or {}).get("snapshot"):
        raise StudioError("give the story a branding kit before changing its branding")
    clean = branding.clean(overrides, partial=True)
    clean = {k: v for k, v in clean.items() if v not in ({}, None)}
    p.branding = {**p.branding, "overrides": clean}
    workflow.log(db, p.id, f"{user} changed this story's branding" if clean else f"{user} cleared this story's branding changes")
    db.commit()
    return story_view(db, p)


def suggested(db: Session, channel: str) -> int | None:
    row = db.get(ChannelKit, channel) if channel else None
    return row.kit_id if row else None


# ---- preview -------------------------------------------------------------------------------------------------------

SAMPLE = {"headline": "Your headline goes here", "overlay": "Text on a clip", "words": ["THIS", "IS", "HOW", "SUBTITLES", "LOOK"]}


def preview(config: dict, aspect: str, moment: str) -> bytes:
    """One frame drawn by the video engine on a stand-in picture. The kit's own pictures are used when it has them."""
    if aspect not in formats.ASPECTS or moment not in ("video", "intro", "end"):
        raise StudioError("choose a shape (9:16, 16:9 or 1:1) and a moment (video, intro or end)")
    from . import emoji, render
    cfg = branding.clean(config)
    page = formats.ASPECTS[aspect]
    frame = (page[0] // 2, page[1] // 2)
    brand = branding.Brand(json.dumps(branding.for_shape(cfg, aspect), sort_keys=True), aspect)
    total, t = 10.0, 6.0
    at = {"video": 3.0, "intro": 0.5, "end": 8.0}[moment]
    looks = brand.looks(None)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        files = brand.fetch(work)
        words = [{"word": w, "start": 2.0 + i * 0.4, "end": 2.35 + i * 0.4} for i, w in enumerate(SAMPLE["words"])]
        scene = render.Scene(source=work / "none", start=0, end=t, has_audio=False, words=words, text=SAMPLE["overlay"],
                             text_from=2.0, text_to=5.0)
        ass = render.text_track([scene], page=page, band=0, total=total, looks=looks, show_captions=True, caption_words=3,
                                hook=SAMPLE["headline"], brand=brand)
        ass, found = emoji.layer(ass, work)
        found = [*found, *brand.overlays(files, work, frame, t, total, bool(brand.end(""))) ]
        (work / "p.ass").write_text(ass, encoding="utf-8")
        card = brand.end("")
        ground = card["color"][1:] if moment == "end" and card else "2A3140"
        pictures, over = emoji.overlay_graph(found, 1, "t", "v")
        _frame(work, ground, frame, pictures, over, at)
        return (work / "p.png").read_bytes()


def _frame(work: Path, ground: str, frame: tuple[int, int], pictures: list, over: str, at: float) -> None:
    """The ASS file is timed for a 10 s video: show the frame at `at` seconds into it."""
    media.ffmpeg("-f", "lavfi", "-i", f"color=c=0x{ground}:s={frame[0]}x{frame[1]}:r=10:d=10", *pictures, "-filter_complex",
                 f"[0:v]ass=p.ass:{captions.ASS}[t];{over}", "-map", "[v]", "-ss", f"{at:.2f}", "-frames:v", "1", "p.png", cwd=work)
