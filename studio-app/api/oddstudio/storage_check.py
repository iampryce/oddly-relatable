"""Check the configured bucket from the server: `docker compose exec api python -m oddstudio.storage_check`.

Prints what works and what does not, so a new S3-compatible service can be verified before anyone relies on it. It writes and
removes one small object (and one multipart upload it aborts); it never touches existing files."""
from __future__ import annotations

import sys

from .storage import S3Storage, storage, storage_config


def main() -> int:
    cfg = storage_config()
    if cfg["backend"] != "s3":
        print("STORAGE_BACKEND is not s3: files are kept on this server's disk.")
        return 1
    st = storage()
    assert isinstance(st, S3Storage)
    shown = {k: v for k, v in cfg.items()}
    print(f"bucket={shown['bucket']} endpoint={shown['endpoint'] or 'AWS'} region={shown['region'] or '(none)'} "
          f"path_style={shown['path_style']} prefix={shown['prefix']}")
    ok = True

    def step(name: str, fn):
        nonlocal ok
        try:
            out = fn()
            print(f"  ok      {name}" + (f": {out}" if out else ""))
        except Exception as e:      # each step reports on its own
            ok = False
            print(f"  FAILED  {name}: {type(e).__name__}: {str(e)[:300]}")
    step("write, read back and delete an object", lambda: st.check())

    def multipart():
        key = "_connection-test/multipart.bin"
        upload = st.start_multipart(key, "application/octet-stream")
        try:
            url = st.part_url(key, upload, 1, 60)
            return "upload started and a part address was signed (" + url.split("?")[0].split("/")[2] + ")"
        finally:
            st.abort_multipart(key, upload)
    step("multipart upload (needed for direct browser uploads)", multipart)

    def cors():
        rules = st.client.get_bucket_cors(Bucket=st.bucket)["CORSRules"]
        exposed = {h.lower() for r in rules for h in r.get("ExposeHeaders", [])}
        allowed = {m for r in rules for m in r.get("AllowedMethods", [])}
        if "etag" not in exposed or "PUT" not in allowed:
            raise RuntimeError("the CORS rule must allow PUT and expose ETag; direct browser uploads will not work until it does")
        return "allows PUT and exposes ETag"
    step("CORS rule (needed for direct browser uploads)", cors)
    print("All needed steps passed." if ok else "Some steps failed: uploads through the studio still work; direct browser uploads need CORS.")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
