"""Media acquisition: verify, hash, thumbnail and store a file, always together with its rights record."""
from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from . import media
from .errors import StudioError
from .models import Asset, RightsRecord
from .storage import sha256_file, storage

STILLS = ("png_pipe", "jpeg_pipe", "webp_pipe", "image2")
STILL_SECONDS = 15
FORMATS = ("mov,mp4", "matroska", "webm", "ogg", "avi", "mp3", "wav", "flac", "aac")


def store(db: Session, path: Path, *, kind: str, title: str, record: RightsRecord, metadata: dict, staged: str | None = None) -> Asset:
    """`staged`: the file is already in the bucket under this key (it came straight from the browser), so it is moved to its
    final name there instead of being uploaded again. Whatever happens, that first name is gone afterwards."""
    info = media.probe(path)
    if kind == "footage" and any(f in info["format"] for f in STILLS):      # a picture becomes a still clip
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "still.mp4"
            media.ffmpeg("-loop", "1", "-framerate", "30", *media.SAFE, "-i", str(path), "-t", str(STILL_SECONDS), "-vf",
                         "scale=trunc(min(iw\\,1920)/2)*2:-2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                         "-crf", "18", str(clip))
            made = store(db, clip, kind=kind, title=title, record=record, metadata={**metadata, "still": True})
            if staged:
                storage().delete(staged)
            return made
    if not any(f in info["format"] for f in FORMATS):
        raise StudioError(f"unsupported file type ({info['format'] or 'unknown'})")
    if kind == "footage" and not (info["has_video"] and info["duration"]):
        raise StudioError("that file is not a playable video")
    if kind != "footage" and not info["has_audio"]:
        raise StudioError("that file has no audio")
    digest = sha256_file(path)
    existing = db.query(Asset).filter_by(sha256=digest, kind=kind).first()
    if existing:                  # the same file again: keep one copy, add the newer rights decision
        if staged:
            storage().delete(staged)
        record.asset_id = existing.id
        db.add(record)
        db.commit()
        return existing
    main = info["format"].split(",")[0]
    ext = {"mov": "mp4", "matroska": "webm"}.get(main, main)
    token = uuid.uuid4().hex
    asset = Asset(kind=kind, title=title[:500], storage_key=f"rf/media/{token}.{ext}", sha256=digest,
                  size_bytes=path.stat().st_size, duration=info["duration"], width=info["width"], height=info["height"],
                  has_audio=info["has_audio"], source_metadata=metadata, analysis={})
    if staged:
        storage().adopt(staged, asset.storage_key)
    else:
        storage().put_file(asset.storage_key, path)
    if kind == "footage":
        with tempfile.TemporaryDirectory() as tmp:
            thumb = media.frame(path, info["duration"] * 0.3, Path(tmp) / "t.jpg", 480)
            asset.thumbnail_key = f"rf/thumbs/{token}.jpg"
            storage().put_file(asset.thumbnail_key, thumb, "image/jpeg")
    db.add(asset)
    db.flush()
    record.asset_id = asset.id
    db.add(record)
    db.commit()
    return asset
