"""Search answers and request times, kept in the work volume that the dashboard, worker and Claude connector share.

So an answer is reused for 24 hours even after a restart (Pixabay requires it), and all three services together keep to
one source's pace. Only what a source returned is stored: no keys, no request addresses.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import time
from contextlib import contextmanager
from dataclasses import asdict

from .config import get_settings
from .errors import StudioError
from .providers.base import Hit

SECONDS = 24 * 3600


def _dir():
    d = get_settings().work_dir / "search-cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(provider, query: str, limit: int, period: str, ranking: str):
    name = hashlib.sha256(f"{provider.key}|{query.lower()}|{limit}|{period}|{ranking}".encode()).hexdigest()
    return _dir() / f"{name}.json"


def get(provider, query: str, limit: int, period: str, ranking: str) -> list[Hit] | None:
    path = _path(provider, query, limit, period, ranking)
    try:
        if time.time() - path.stat().st_mtime > min(SECONDS, provider.cache_seconds):
            return None
        return [Hit(**h) for h in json.loads(path.read_text())]
    except (OSError, ValueError, TypeError):
        return None


def put(provider, query: str, limit: int, period: str, ranking: str, hits: list[Hit]) -> None:
    path = _path(provider, query, limit, period, ranking)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([{**asdict(h), "raw": {}} for h in hits]))
    tmp.replace(path)
    for old in _dir().glob("*.json"):
        if time.time() - old.stat().st_mtime > SECONDS:
            old.unlink(missing_ok=True)


@contextmanager
def turn(provider):
    """Wait for this source's turn, whichever service is asking; refuse when its hourly allowance is used up."""
    with open(_dir() / f"{provider.key}.pace", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        times = [float(t) for t in f.read().split() if time.time() - float(t) < 3600]
        if provider.per_hour and len(times) >= provider.per_hour:
            wait = int((3600 - (time.time() - times[0])) // 60) + 1
            raise StudioError(f"{provider.name}: the limit of {provider.per_hour} searches an hour is used up; try in {wait} min")
        pause = provider.min_interval - (time.time() - times[-1]) if times else 0
        if pause > 0:
            time.sleep(pause)
        try:
            yield
        finally:
            f.seek(0)
            f.truncate()
            f.write(" ".join(f"{t:.3f}" for t in [*times, time.time()][-200:]))
