"""Channels (multi-channel safety). Each studio has a channel profile: name, YouTube / TikTok / Facebook handles, end-card text and caption style.
Stick Man Studio posts to Mister Archibald. Rules:

* a short stores its channel_id when it is created (from the selected studio) and the id never changes silently: only `move_short` changes it,
  and only with an explicit confirm that names the new channel; a move drops the approval (the end card changed, so the video is drawn again);
* the end card and the caption of a video use ONLY its own channel's handles (end_card_lines / caption_text take the one channel and nothing else);
* export file names start with the channel slug;
* (future auto-posting, DECISIONS.md) a video posts only to accounts connected to its own channel.
"""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import current_user
from ..db import get_db
from ..models import Channel, ExplainerShort, now

router = APIRouter(prefix="/api/explainer", dependencies=[Depends(current_user)])

DEFAULT_STUDIO = "stick-man"
DEFAULTS = {"stick-man": {"slug": "mister-archibald", "name": "Mister Archibald"}}     # the handles are filled in by the owner (never guessed)
PLATFORMS = (("youtube", "YouTube"), ("tiktok", "TikTok"), ("facebook", "Facebook"))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60] or "channel"


def ensure_default(db: Session, studio_id: str = DEFAULT_STUDIO) -> Channel:
    """The studio's channel (created empty the first time: name only, handles for the owner to fill in)."""
    ch = db.query(Channel).filter(Channel.studio_id == studio_id).order_by(Channel.id).first()
    if ch:
        return ch
    d = DEFAULTS.get(studio_id, {"slug": slugify(studio_id), "name": studio_id})
    ch = Channel(studio_id=studio_id, slug=d["slug"], name=d["name"], end_card_text=f"Follow {d['name']}", created_at=now(), updated_at=now())
    db.add(ch)
    db.commit()
    return ch


def profile(ch: Channel | None) -> dict | None:
    if ch is None:
        return None
    return {"id": ch.id, "studio_id": ch.studio_id, "slug": ch.slug, "name": ch.name, "youtube": ch.youtube, "tiktok": ch.tiktok, "facebook": ch.facebook,
            "end_card_text": ch.end_card_text, "caption_style": ch.caption_style}


def handle_lines(ch: Channel) -> list:
    """['YouTube  @x', 'TikTok  @y', ...]: only the handles THIS channel has set."""
    return [f"{label}  {getattr(ch, key).strip()}" for key, label in PLATFORMS if (getattr(ch, key) or "").strip()]


def end_card_lines(ch: Channel) -> list:
    """What the end card says: the channel's own text and its own handles, nothing from anywhere else."""
    head = (ch.end_card_text or "").strip() or f"Follow {ch.name}"
    return [head, *handle_lines(ch)]


def caption_text(ch: Channel, title: str) -> str:
    """The post caption: the title and this channel's own handles (hashtags style adds a channel tag)."""
    parts = [title.strip()] if title and title.strip() else []
    h = handle_lines(ch)
    if h:
        parts.append(f"{ch.name}: " + " · ".join(x.replace("  ", " ") for x in h))
    if ch.caption_style == "hashtags":
        parts.append("#" + ch.slug.replace("-", ""))
    return "\n\n".join(parts)


def file_prefix(ch: Channel | None) -> str:
    return (ch.slug + "-") if ch else ""


def channel_of(db: Session, short: ExplainerShort) -> Channel:
    """The short's own channel; a short made before channels existed is tied to its studio's channel the first time it is read."""
    ch = db.get(Channel, short.channel_id) if short.channel_id else None
    if ch is None:
        ch = ensure_default(db)
        short.channel_id = ch.id
        db.commit()
    return ch


# ---------------------------------------------------------------- API
@router.get("/channels")
def list_channels(studio: str = DEFAULT_STUDIO, db: Session = Depends(get_db)):
    ensure_default(db, studio)
    return [profile(c) for c in db.query(Channel).filter(Channel.studio_id == studio).order_by(Channel.id).all()]


class ChannelIn(BaseModel):
    name: str | None = None
    youtube: str | None = None
    tiktok: str | None = None
    facebook: str | None = None
    end_card_text: str | None = None
    caption_style: str | None = None


@router.put("/channels/{cid}")
def edit_channel(cid: int, body: ChannelIn, db: Session = Depends(get_db)):
    ch = db.get(Channel, cid)
    if not ch:
        raise HTTPException(404, "channel not found")
    data = body.model_dump(exclude_none=True)
    if "caption_style" in data and data["caption_style"] not in ("plain", "hashtags"):
        raise HTTPException(422, "caption style is plain or hashtags")
    if data.get("name") is not None and not data["name"].strip():
        raise HTTPException(422, "a channel needs a name")
    for k, v in data.items():
        setattr(ch, k, v.strip()[:300])
    db.commit()
    return profile(ch)


class MoveIn(BaseModel):
    channel_id: int
    confirm_channel: str                   # the target channel's name, typed or clicked in the confirm: moving a video is never an accident


@router.post("/shorts/{sid}/channel")
def move_short(sid: int, body: MoveIn, db: Session = Depends(get_db)):
    """The only way a short's channel changes. The confirm must name the new channel; the approval is dropped (the end card and caption change)."""
    s = db.get(ExplainerShort, sid)
    target = db.get(Channel, body.channel_id)
    if not s or not target:
        raise HTTPException(404, "not found")
    if body.confirm_channel.strip().lower() != target.name.lower():
        raise HTTPException(409, f"confirm by naming the channel: {target.name}")
    if s.channel_id == target.id:
        raise HTTPException(409, f"this video is already on {target.name}")
    s.channel_id = target.id
    s.approved_at = None
    if s.status in ("approved", "exported"):
        s.status = "rendered"
    db.commit()
    return {"short_id": s.id, "channel": profile(target), "needs": "render again and approve again: the end card and caption use the new channel's handles"}


class NewChannelIn(BaseModel):
    studio: str = DEFAULT_STUDIO
    name: str


@router.post("/channels")
def add_channel(body: NewChannelIn, db: Session = Depends(get_db)):
    """Another channel for a studio (profile to fill in). Its slug comes from the name and is unique."""
    name = body.name.strip()
    if not name:
        raise HTTPException(422, "a channel needs a name")
    base = slugify(name)
    slug, n = base, 2
    while db.query(Channel).filter(Channel.slug == slug).first():
        slug, n = f"{base}-{n}", n + 1
    ch = Channel(studio_id=body.studio, slug=slug, name=name[:120], end_card_text=f"Follow {name[:100]}", created_at=now(), updated_at=now())
    db.add(ch)
    db.commit()
    return profile(ch)
