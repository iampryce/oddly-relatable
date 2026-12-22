"""Move the files kept on the server's disk into the bucket: `docker compose exec api python -m oddstudio.storage_migrate`.

Safe by default: with no flags it only lists what it would do. Each file is copied, then its size in the bucket is checked,
and only then (with --delete-local) is the copy on the disk removed. A file that is already in the bucket at the same size is
not sent again, so the command can be stopped and run again. Files are served from the disk while a copy still exists there,
so nothing the studio shows breaks at any point; run it when no render is running, since a render reads files from the disk."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .storage import LocalStorage, S3Storage, check_key, storage, storage_config


def local_files(root: Path):
    """(key, path, bytes) of every stored file. Half-written files and names the studio never makes are left alone."""
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name.endswith(".part") or path.name.startswith("."):
            continue
        key = path.relative_to(root).as_posix()
        try:
            check_key(key)
        except ValueError:
            yield key, path, -1
            continue
        yield key, path, path.stat().st_size


def remote_size(st: S3Storage, key: str) -> int | None:
    try:
        return st.size(key)
    except Exception as e:      # not there (404), or the bucket is unreachable: only the first is fine
        code = getattr(e, "response", {}).get("Error", {}).get("Code", "")
        if code in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def migrate(st: S3Storage, root: Path, *, apply: bool, delete_local: bool, say=print) -> dict:
    done = {"files": 0, "bytes": 0, "sent": 0, "already": 0, "removed": 0, "skipped": 0, "failed": 0}
    for key, path, size in local_files(root):
        done["files"] += 1
        done["bytes"] += max(size, 0)
        if size < 0:
            done["skipped"] += 1
            say(f"skip    {key} (a name the studio does not use)")
            continue
        try:
            there = remote_size(st, key)
            if there == size:
                done["already"] += 1
            elif not apply:
                say(f"would send {key} ({size} bytes)")
                continue
            else:
                st.put_file(key, path)
                if remote_size(st, key) != size:
                    raise RuntimeError("the bucket's copy is not the same size")
                done["sent"] += 1
                say(f"sent    {key}")
            if apply and delete_local:
                path.unlink()
                done["removed"] += 1
        except Exception as e:      # one file failing never removes anything and does not stop the rest
            done["failed"] += 1
            say(f"FAILED  {key}: {type(e).__name__}: {str(e)[:200]}")
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="really copy the files (without it, only list what would be done)")
    ap.add_argument("--delete-local", action="store_true", help="after a file is checked in the bucket, remove it from the disk (needs --apply)")
    args = ap.parse_args(argv)
    if args.delete_local and not args.apply:
        print("--delete-local needs --apply")
        return 2
    if storage_config()["backend"] != "s3":
        print("STORAGE_BACKEND is not s3: nothing to move to.")
        return 2
    st = storage()
    result = migrate(st, LocalStorage().root, apply=args.apply, delete_local=args.delete_local)
    print(result, "" if args.apply else "(nothing was changed: add --apply to copy)")
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
