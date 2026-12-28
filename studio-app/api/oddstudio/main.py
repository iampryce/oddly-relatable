"""Studio API (FastAPI). Run: uvicorn oddstudio.main:app

Every /api route except health, sign-in and signed media needs the owner's session. The schema is managed by Alembic."""
from __future__ import annotations

import logging
import mimetypes
import re
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel

from . import routes, routes_branding, routes_clipper, routes_reframe, routes_speech, routes_storage
from .auth import COOKIE, check_rate, current_user, make_token, record_failure, verify_password
from .config import get_settings
from .errors import StudioError
from .storage import LocalStorage, storage, verify_local

log = logging.getLogger("oddstudio")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    s = get_settings()
    if s.env == "production":
        problems = s.check()
        if problems:
            raise RuntimeError("Configuration incomplete: " + "; ".join(problems))
    yield


app = FastAPI(title="Real Footage Studio", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(StudioError)
def studio_error(_request: Request, exc: StudioError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


@app.get("/api/health")
def health():
    return {"ok": True}


class Login(BaseModel):
    email: str
    password: str


@app.post("/api/auth/login")
def login(body: Login, request: Request, response: Response):
    s = get_settings()
    client = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "?")).split(",")[0].strip()
    check_rate(client)
    if body.email.strip().lower() != s.owner_email or not verify_password(body.password, s.owner_password_hash):
        record_failure(client)
        raise HTTPException(401, "Wrong email or password")
    response.set_cookie(COOKIE, make_token(s.owner_email), httponly=True, samesite="lax", secure=s.cookie_secure,
                        max_age=s.session_hours * 3600, path="/")
    return {"email": s.owner_email}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {}


@app.get("/api/auth/me")
def me(user: str = Depends(current_user)):
    return {"email": user, "auth_disabled": get_settings().auth_disabled}


@app.get("/api/media/{key:path}")
def media_file(key: str, exp: int, sig: str, range_header: str | None = Header(None, alias="range")):
    """Every media link of the dashboard. A file on the server volume is sent from disk; anything else is streamed from
    the bucket, so browsers only ever see the studio's own address (see S3Storage.url). Ranges are honoured both ways,
    which Safari needs to play a video."""
    store = storage()
    local = store if isinstance(store, LocalStorage) else store.local
    try:
        if not verify_local(key, exp, sig):
            raise HTTPException(403, "Link expired")
        path = local.local_path(key)
    except ValueError:
        raise HTTPException(404, "Not found")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if path.is_file():
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=3600"})
    if isinstance(store, LocalStorage):
        raise HTTPException(404, "Not found")
    return _stream_from_bucket(store, key, media_type, range_header)


SINGLE_RANGE = re.compile(r"bytes=\d*-\d*")


def _stream_from_bucket(store, key: str, media_type: str, range_header: str | None):
    from botocore.exceptions import ClientError
    wanted = range_header.strip() if range_header and SINGLE_RANGE.fullmatch(range_header.strip()) else None
    if wanted == "bytes=-":
        wanted = None
    try:
        obj = store.open_range(key, wanted)
    except ClientError as e:
        code = str(e.response.get("Error", {}).get("Code", ""))
        if code in ("NoSuchKey", "404", "NotFound"):
            raise HTTPException(404, "Not found")
        if code == "InvalidRange":
            raise HTTPException(416, "Range not satisfiable")
        raise
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600",
               "Content-Length": str(obj["ContentLength"])}
    status = 200
    if obj.get("ContentRange"):
        headers["Content-Range"] = obj["ContentRange"]
        status = 206
    body = obj["Body"]
    return StreamingResponse(body.iter_chunks(1 << 20), status_code=status, headers=headers,
                             media_type=obj.get("ContentType") if obj.get("ContentType") not in (None, "", "binary/octet-stream")
                             else media_type, background=BackgroundTask(body.close))


app.include_router(routes.router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(routes_clipper.router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(routes_speech.router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(routes_branding.router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(routes_storage.router, prefix="/api", dependencies=[Depends(current_user)])
app.include_router(routes_reframe.router, prefix="/api", dependencies=[Depends(current_user)])
