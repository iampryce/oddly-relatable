"""Playing the owner's own long video in the browser: behind the sign-in, in byte ranges, so seeking does not download the
whole file. The page is given no storage address and no signed link."""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse

from . import media
from .errors import StudioError
from .models import Asset
from .storage import storage

CONTAINERS = {".mp4", ".mov", ".m4v", ".webm"}
VIDEO = {"h264", "vp8", "vp9", "av1"}
AUDIO = {"aac", "mp3", "opus", "vorbis", "flac"}
HEADERS = {"Cache-Control": "private, no-cache", "Accept-Ranges": "bytes"}


def _local(key: str) -> Path | None:
    path = storage().local_path(key)
    return path if path is not None and path.is_file() else None


def _remote(key: str) -> bool:
    store = storage()
    if store.kind != "s3":
        return False
    try:
        store.client.head_object(Bucket=store.bucket, Key=store._k(key))
        return True
    except Exception:       # absent, or storage cannot be reached: either way it cannot be served now
        return False


def check(asset: Asset) -> dict:
    """Whether the video can be served, and anything that may stop a browser from playing it."""
    path = _local(asset.storage_key)
    if path is None and not _remote(asset.storage_key):
        return {"available": False, "reason": "The video file is missing from the server, so it cannot be played.", "warnings": []}
    warnings = []
    if not asset.has_audio:
        warnings.append("This video has no sound.")
    if Path(asset.storage_key).suffix.lower() not in CONTAINERS:
        warnings.append("This kind of file may not play in a browser.")
    if path is not None:
        try:
            streams = media.codecs(path)
        except StudioError:
            return {"available": False, "reason": "The video file cannot be read. It may be damaged.", "warnings": []}
        if (v := streams.get("video")) and v not in VIDEO:
            warnings.append(f"The picture is {v.upper()}, which some browsers cannot show.")
        if (a := streams.get("audio")) and a not in AUDIO:
            warnings.append(f"The sound is {a.upper()}, which most browsers cannot play: you may hear nothing here. "
                            "The exported clip will still have sound.")
    return {"available": True, "reason": "", "warnings": warnings}


def stream(asset: Asset, byte_range: str | None) -> Response:
    kind = mimetypes.guess_type(asset.storage_key)[0] or "application/octet-stream"
    if path := _local(asset.storage_key):
        return FileResponse(path, media_type=kind, headers=HEADERS)      # answers Range requests itself
    if not _remote(asset.storage_key):
        raise HTTPException(404, "The video file is missing")
    store = storage()
    wanted = {"Range": byte_range} if byte_range else {}
    try:
        got = store.client.get_object(Bucket=store.bucket, Key=store._k(asset.storage_key), **wanted)
    except Exception:
        raise HTTPException(416 if byte_range else 502, "That part of the video cannot be read")
    headers = {**HEADERS, "Content-Length": str(got["ContentLength"])}
    if got.get("ContentRange"):
        headers["Content-Range"] = got["ContentRange"]
    return StreamingResponse(got["Body"].iter_chunks(1 << 20), status_code=206 if got.get("ContentRange") else 200,
                             media_type=kind, headers=headers)
