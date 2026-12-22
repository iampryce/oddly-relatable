"""Branding kits: their routes. The rules live in branding.py."""
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import branding, branding_service as service, workflow
from .auth import current_user
from .db import get_db
from .errors import StudioError
from .storage import storage

router = APIRouter(prefix="/branding")


class Kit(BaseModel):
    name: str = Field(max_length=80)
    description: str = Field("", max_length=400)
    config: dict = {}


class KitChange(BaseModel):
    name: str | None = Field(None, max_length=80)
    description: str | None = Field(None, max_length=400)
    config: dict | None = None
    version: int | None = None          # the version the editor started from: a stale save is refused


class Preview(BaseModel):
    config: dict = {}
    aspect: str = "9:16"
    moment: str = "video"


class Channel(BaseModel):
    channel: str = Field(max_length=80)
    kit_id: int | None = None


class Apply(BaseModel):
    kit_id: int | None = None           # None takes the kit off


class Overrides(BaseModel):
    overrides: dict = {}


@router.get("/kits")
def kits(archived: bool = False, db: Session = Depends(get_db)):
    return {"kits": service.listing(db, archived), "defaults": service.defaults(db), "shapes": list(branding.SHAPES),
            "fonts": branding.captions.FONTS, "limits": {"image_mb": branding.MAX_IMAGE_BYTES >> 20}}


@router.get("/defaults")
def template():
    """A new kit's starting values, and what each setting accepts."""
    return {"config": branding.default()}


@router.post("/kits")
def create(body: Kit, db: Session = Depends(get_db)):
    return service.view(service.create(db, body.name, body.description, body.config))


@router.get("/kits/{kid}")
def one(kid: int, db: Session = Depends(get_db)):
    return service.view(service.kit(db, kid), db)


@router.patch("/kits/{kid}")
def update(kid: int, body: KitChange, db: Session = Depends(get_db)):
    return service.view(service.update(db, service.kit(db, kid), body.name, body.description, body.config, body.version))


@router.post("/kits/{kid}/duplicate")
def duplicate(kid: int, db: Session = Depends(get_db)):
    return service.view(service.duplicate(db, service.kit(db, kid)))


@router.delete("/kits/{kid}")
def delete(kid: int, db: Session = Depends(get_db)):
    """Deleted if no story uses it; otherwise archived, so the stories that use it keep their branding."""
    return service.delete(db, service.kit(db, kid))


@router.post("/images")
async def image(request: Request, kind: str = "logo"):
    """A logo or watermark picture (PNG, JPEG or WebP). Returns what to put in the kit."""
    if kind not in ("logo", "watermark"):
        raise StudioError("kind must be logo or watermark")
    data = await request.body()
    stored = await run_in_threadpool(branding.store_image, data)
    return {**stored, "url": storage().url(stored["key"])}


@router.post("/preview")
async def preview(body: Preview):
    """A picture of what the settings look like, drawn by the same engine as the video, on a stand-in picture."""
    png = await run_in_threadpool(service.preview, body.config, body.aspect, body.moment)
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/channels")
def channel(body: Channel, db: Session = Depends(get_db)):
    """The kit suggested for new stories of a channel (None removes it)."""
    return service.set_default(db, body.channel, body.kit_id)


@router.get("/stories/{pid}")
def story(pid: int, db: Session = Depends(get_db)):
    """The effective branding of a story: its kit snapshot with its own overrides, and whether the kit has moved on."""
    return service.story_view(db, workflow.project(db, pid))


@router.put("/stories/{pid}")
def apply(pid: int, body: Apply, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Give the story a kit (a fresh snapshot of it), or take it off. The kit itself is never changed."""
    return service.apply(db, workflow.project(db, pid), body.kit_id, user)


@router.put("/stories/{pid}/overrides")
def overrides(pid: int, body: Overrides, db: Session = Depends(get_db), user: str = Depends(current_user)):
    """Settings for this story only. An empty object clears them."""
    return service.set_overrides(db, workflow.project(db, pid), body.overrides, user)
