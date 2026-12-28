"""Media storage behind one interface.

- S3Storage: objects in S3 under S3_PREFIX (credentials stay on the server: an IAM role or AWS_* environment variables read
  by boto3). The browser gets the same signed /api/media link as for local files; the API streams the object from the bucket.
- LocalStorage: files under <work_dir>/storage; the browser gets an HMAC-signed, expiring URL served by the API.
Keys are always relative ("episodes/12/r1/video.mp4"); paths are never exposed.
"""
from __future__ import annotations

import hashlib
import hmac
import mimetypes
import os
import shutil
import time
import uuid
from pathlib import Path

from .config import get_settings

SAFE_KEY_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./")


def check_key(key: str) -> str:
    if not key or key.startswith("/") or ".." in key.split("/") or not set(key) <= SAFE_KEY_CHARS:
        raise ValueError(f"invalid storage key {key!r}")
    return key


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class LocalStorage:
    kind = "local"

    def __init__(self):
        self.root = get_settings().work_dir / "storage"
        self.root.mkdir(parents=True, exist_ok=True)

    def put_file(self, key: str, src: Path, content_type: str | None = None) -> None:
        dst = self.root / check_key(key)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)

    def get_to_file(self, key: str, dst: Path) -> Path:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.root / check_key(key), dst)
        return dst

    def local_path(self, key: str) -> Path:
        return self.root / check_key(key)

    def delete(self, key: str) -> None:
        """Remove one stored file (only ever inside the storage folder)."""
        p = (self.root / check_key(key)).resolve()
        if not p.is_relative_to(self.root.resolve()):
            raise ValueError(f"refusing to delete outside storage: {key!r}")
        p.unlink(missing_ok=True)

    def url(self, key: str, seconds: int | None = None) -> str:
        s = get_settings()
        exp = int(time.time()) + (seconds or s.presign_seconds)
        sig = sign_local(key, exp)
        return f"/api/media/{check_key(key)}?exp={exp}&sig={sig}"


def sign_local(key: str, exp: int) -> str:
    secret = (get_settings().session_secret or "dev-only-secret").encode()
    return hmac.new(secret, f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()


def verify_local(key: str, exp: int, sig: str) -> bool:
    return exp >= time.time() and hmac.compare_digest(sign_local(key, exp), sig)


class S3Storage:
    """New media goes to S3. Media saved on the server volume before the switch to S3 is still read and served from
    there (a key that exists locally wins), so switching backends never breaks existing episodes."""
    kind = "s3"
    endpoint = ""
    sse = {"ServerSideEncryption": "AES256"}       # replaced in __init__ for a service that is not AWS

    def __init__(self, cfg: dict):
        import boto3  # imported lazily: only needed when S3 is configured
        from .secrets_store import secret
        self.bucket, self.prefix = cfg["bucket"], cfg["prefix"]
        kid, sec = secret("aws_access_key_id"), secret("aws_secret_access_key")
        creds = {"aws_access_key_id": kid, "aws_secret_access_key": sec} if kid and sec else {}  # else IAM role / env
        from botocore.config import Config
        self.endpoint = cfg.get("endpoint") or ""
        # AWS encrypts at rest when asked; other S3 services may refuse the header (they encrypt, or not, their own way)
        self.sse = {} if self.endpoint else {"ServerSideEncryption": "AES256"}
        options = {"retries": {"max_attempts": 5, "mode": "standard"}, "connect_timeout": 10, "read_timeout": 120}
        extra = {}
        if self.endpoint:
            # Other services mostly want the bucket in the path, and do not know the checksum headers newer clients add by default
            options.update(signature_version="s3v4", request_checksum_calculation="when_required",
                           response_checksum_validation="when_required",
                           s3={"addressing_style": "path" if cfg.get("path_style", True) else "virtual"})
            extra["endpoint_url"] = self.endpoint
        self.client = boto3.client("s3", region_name=cfg["region"] or ("us-east-1" if self.endpoint else None),
                                   config=Config(**options), **extra, **creds)
        self.local = LocalStorage()

    def _k(self, key: str) -> str:
        return self.prefix + check_key(key)

    def put_file(self, key: str, src: Path, content_type: str | None = None) -> None:
        ct = content_type or mimetypes.guess_type(str(src))[0] or "application/octet-stream"
        self.client.upload_file(str(src), self.bucket, self._k(key), ExtraArgs={"ContentType": ct, **self.sse})

    def get_to_file(self, key: str, dst: Path) -> Path:
        if self.local.local_path(key).exists():
            return self.local.get_to_file(key, dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if self._from_cache(key, dst):
            return dst
        self.client.download_file(self.bucket, self._k(key), str(dst))
        return dst

    # -- films kept on the worker's disk
    CACHE_FROM = 32 << 20       # smaller files are quicker to fetch than to look after
    CACHE_SAFE = 1800           # seconds a file counts as in use after it was last asked for: never trimmed before that

    def _from_cache(self, key: str, dst: Path) -> bool:
        """Make `dst` the cached copy of a stored film (a link to it), fetching it once. False: not cached, fetch it normally."""
        limit = get_settings().source_cache_bytes
        if limit <= 0 or not key.startswith("rf/media/"):
            return False
        head = self.client.head_object(Bucket=self.bucket, Key=self._k(key))
        size = head["ContentLength"]
        if size < self.CACHE_FROM:
            return False
        folder = self.local.root.parent / "cache"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (hashlib.sha256(f"{key}|{head.get('ETag', '')}".encode()).hexdigest()[:32] + Path(key).suffix)
        if not (path.exists() and path.stat().st_size == size):
            part = folder / f"{path.name}.{uuid.uuid4().hex[:8]}.part"
            try:
                self.client.download_file(self.bucket, self._k(key), str(part))
                part.replace(path)
            finally:
                part.unlink(missing_ok=True)
        os.utime(path)
        self.trim_cache(folder, limit, keep=path)
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(path)
        return True

    @classmethod
    def trim_cache(cls, folder: Path, limit: int, keep: Path | None = None) -> None:
        """Oldest first until the cache fits. A file asked for in the last half hour stays, whatever the limit says."""
        now, files = time.time(), []
        for f in folder.iterdir():
            if f.name.endswith(".part"):
                if now - f.stat().st_mtime > 6 * 3600:      # an interrupted fetch
                    f.unlink(missing_ok=True)
                continue
            files.append((f.stat().st_mtime, f.stat().st_size, f))
        total = sum(size for _, size, _ in files)
        for mtime, size, f in sorted(files):
            if total <= limit:
                break
            if f != keep and now - mtime > cls.CACHE_SAFE:
                f.unlink(missing_ok=True)
                total -= size

    # -- uploads that go from the browser straight to the bucket, in parts
    def start_multipart(self, key: str, content_type: str) -> str:
        return self.client.create_multipart_upload(Bucket=self.bucket, Key=self._k(key), ContentType=content_type or "application/octet-stream",
                                                   **self.sse)["UploadId"]

    def part_url(self, key: str, upload_id: str, number: int, seconds: int) -> str:
        return self.client.generate_presigned_url("upload_part", Params={"Bucket": self.bucket, "Key": self._k(key), "UploadId": upload_id,
                                                                         "PartNumber": number}, ExpiresIn=seconds)

    def finish_multipart(self, key: str, upload_id: str, parts: list[tuple[int, str]]) -> None:
        self.client.complete_multipart_upload(Bucket=self.bucket, Key=self._k(key), UploadId=upload_id, MultipartUpload={
            "Parts": [{"PartNumber": n, "ETag": etag} for n, etag in sorted(parts)]})

    def abort_multipart(self, key: str, upload_id: str) -> None:
        self.client.abort_multipart_upload(Bucket=self.bucket, Key=self._k(key), UploadId=upload_id)

    def size(self, key: str) -> int:
        return self.client.head_object(Bucket=self.bucket, Key=self._k(key))["ContentLength"]

    def adopt(self, src: str, dst: str) -> None:
        """Move an object to its final name inside the bucket: a copy made by S3 itself, then the first name goes."""
        self.client.copy({"Bucket": self.bucket, "Key": self._k(src)}, self.bucket, self._k(dst), ExtraArgs=dict(self.sse))
        self.client.delete_object(Bucket=self.bucket, Key=self._k(src))

    def local_path(self, key: str) -> Path | None:
        p = self.local.local_path(key)
        return p if p.exists() else None

    def delete(self, key: str) -> None:
        self.local.delete(key)
        self.client.delete_object(Bucket=self.bucket, Key=self._k(key))

    def url(self, key: str, seconds: int | None = None) -> str:
        """A signed link on the studio's own address; /api/media streams the object from the bucket. Browsers never get
        the bucket's host: a shared S3 host (Contabo's eu2.contabostorage.com) can sit on Safe Browsing lists because of
        other customers' files, and Safari then blocks every download from it with a malware warning."""
        return self.local.url(key, seconds)

    def bucket_url(self, key: str, seconds: int | None = None) -> str:
        """A presigned link straight to the bucket, for a service that must fetch the file itself (not for browsers)."""
        return self.client.generate_presigned_url("get_object", Params={"Bucket": self.bucket, "Key": self._k(key)},
                                                  ExpiresIn=seconds or get_settings().presign_seconds)

    def open_range(self, key: str, byte_range: str | None = None) -> dict:
        """The object's body for streaming, with S3's own answer to a single "bytes=a-b" range (passed on as is)."""
        extra = {"Range": byte_range} if byte_range else {}
        return self.client.get_object(Bucket=self.bucket, Key=self._k(check_key(key)), **extra)

    def check(self) -> dict:
        """Real round trip: upload, read back and delete a small object."""
        import uuid
        k = self._k(f"_connection-test/{uuid.uuid4().hex}.txt")
        body = b"oddly relatable connection test"
        self.client.put_object(Bucket=self.bucket, Key=k, Body=body, **self.sse)
        got = self.client.get_object(Bucket=self.bucket, Key=k)["Body"].read()
        self.client.delete_object(Bucket=self.bucket, Key=k)
        if got != body:
            raise RuntimeError("S3 returned different bytes than were written")
        return {"bucket": self.bucket, "prefix": self.prefix, "round_trip_bytes": len(body)}


_storage = None
_storage_cfg: tuple | None = None
_cfg_cache: tuple[float, dict] | None = None


def storage_config() -> dict:
    """Storage settings: the Settings page's "storage" section when saved there, otherwise the environment."""
    global _cfg_cache
    if _cfg_cache and time.time() - _cfg_cache[0] < 5:
        return _cfg_cache[1]
    s = get_settings()
    cfg = {"backend": s.storage_backend, "bucket": s.s3_bucket, "region": s.s3_region, "prefix": s.s3_prefix,
           "endpoint": s.s3_endpoint, "path_style": s.s3_path_style}
    try:
        from .db import new_session
        from .models import Setting
        with new_session() as db:
            row = db.get(Setting, "storage")
            saved = dict(row.value) if row else {}
        cfg.update({k: v for k, v in saved.items() if v or isinstance(v, bool)})
    except Exception:  # database not ready: environment only
        pass
    if cfg["prefix"] and not cfg["prefix"].endswith("/"):
        cfg["prefix"] += "/"
    _cfg_cache = (time.time(), cfg)
    return cfg


def storage():
    global _storage, _storage_cfg
    cfg = storage_config()
    key = tuple(sorted(cfg.items()))
    if _storage is None or key != _storage_cfg:
        _storage = S3Storage(cfg) if cfg["backend"] == "s3" else LocalStorage()
        _storage_cfg = key
    return _storage


def reset_storage() -> None:
    global _storage, _storage_cfg, _cfg_cache
    _storage = _storage_cfg = _cfg_cache = None
