"""Settings -> Storage: choose where files are kept, and check that the bucket works.

The bucket's access keys are NOT handled here: the page saves them through PUT /api/secrets (encrypted), and this route
only ever reports whether they are set. Saving the settings never moves existing files (see oddstudio.storage_migrate)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from . import storage as storage_mod
from .db import get_db
from .errors import StudioError
from .models import Setting
from .secrets_store import secret
from .storage_check import run_checks

router = APIRouter()


def split_endpoint(endpoint: str) -> tuple[str, str]:
    """Contabo's dashboard shows the address with the bucket on the end (https://eu2.contabostorage.com/mybucket).
    The studio wants the host alone and the bucket in its own field, so accept either and split it."""
    from urllib.parse import urlparse
    endpoint = (endpoint or "").strip()
    if not endpoint:
        return "", ""
    u = urlparse(endpoint)
    if u.scheme != "https" or not u.netloc:
        raise StudioError("The endpoint must start with https://")
    return f"https://{u.netloc}", u.path.strip("/").split("/")[0]


FIELDS = ("backend", "bucket", "endpoint", "region", "prefix", "path_style")


def _view() -> dict:
    storage_mod.reset_storage()
    cfg = storage_mod.storage_config()
    return {**{k: cfg[k] for k in FIELDS}, "keys_set": bool(secret("aws_access_key_id") and secret("aws_secret_access_key")),
            "kind": storage_mod.storage().kind}


@router.get("/storage")
def get_storage():
    return _view()


@router.put("/storage")
def put_storage(values: dict, db: Session = Depends(get_db)):
    unknown = set(values) - set(FIELDS)
    if unknown:
        raise StudioError(f"unknown storage settings: {', '.join(sorted(unknown))}")
    clean: dict = {}
    for k, v in values.items():
        if k == "path_style":
            clean[k] = bool(v)
            continue
        v = str(v or "").strip()
        if k == "endpoint":
            v, from_path = split_endpoint(v)
            if from_path and not str(values.get("bucket") or "").strip():
                clean["bucket"] = from_path
        if k == "backend" and v not in ("local", "s3"):
            raise StudioError("Storage must be 'local' or 's3'")
        clean[k] = v
    row = db.get(Setting, "storage")
    merged = {**(dict(row.value) if row else {}), **clean}
    if merged.get("backend") == "s3":
        if not (merged.get("bucket") or storage_mod.storage_config().get("bucket")):
            raise StudioError("Enter the bucket name before switching to bucket storage.")
        if not (secret("aws_access_key_id") and secret("aws_secret_access_key")):
            raise StudioError("Save the access key and secret key first (Settings, Storage), then switch.")
    if row:
        row.value = merged
    else:
        db.add(Setting(key="storage", value=merged))
    db.commit()
    return _view()


@router.post("/storage/test")
def test_storage(values: dict | None = None):
    """Checks the bucket with the saved keys and the given settings (or the saved ones). Writes and deletes one small object;
    changes no setting and touches no existing file."""
    cfg = {**storage_mod.storage_config(), "backend": "s3", **{k: v for k, v in (values or {}).items() if k in FIELDS and k != "backend"}}
    if cfg.get("endpoint"):
        cfg["endpoint"], from_path = split_endpoint(cfg["endpoint"])
        if from_path and not (values or {}).get("bucket"):
            cfg["bucket"] = from_path
    if not cfg.get("bucket"):
        raise StudioError("Enter the bucket name first.")
    if not (secret("aws_access_key_id") and secret("aws_secret_access_key")):
        raise StudioError("Save the access key and secret key first.")
    if cfg.get("prefix") and not cfg["prefix"].endswith("/"):
        cfg["prefix"] += "/"
    try:
        st = storage_mod.S3Storage(cfg)
        steps = run_checks(st)
    except Exception as e:
        return {"ok": False, "steps": [{"name": "connect", "ok": False, "needed": True, "detail": f"{type(e).__name__}: {str(e)[:300]}"}]}
    return {"ok": all(s["ok"] for s in steps if s["needed"]), "steps": steps}
