"""Downloads, limited to the media hosts of the providers we integrate (no arbitrary URLs, no SSRF)."""
from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from .errors import StudioError

USER_AGENT = "RealFootageStudio/1.0 (media research tool)"
MEDIA_HOSTS = ("upload.wikimedia.org", "archive.org", "videos.pexels.com", "cdn.pixabay.com")


def client(**kw) -> httpx.Client:
    kw.setdefault("timeout", 30)
    return httpx.Client(headers={"User-Agent": USER_AGENT}, **kw)


def get_json(http: httpx.Client, url: str, **kw) -> dict:
    """GET with a short retry for rate limits and server errors."""
    for attempt in range(3):
        try:
            r = http.get(url, **kw)
            if r.status_code not in (429, 500, 502, 503, 504):
                if r.status_code >= 400:
                    raise StudioError(f"{urlsplit(url).hostname} answered HTTP {r.status_code}")
                return r.json()
            why = f"HTTP {r.status_code}"
        except httpx.HTTPError as e:
            why = type(e).__name__
        except ValueError:
            why = "a reply that was not JSON"
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    raise StudioError(f"{urlsplit(url).hostname} did not answer usefully ({why})")


def allowed(url: str) -> bool:
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in MEDIA_HOSTS)


def download(url: str, dst: Path, max_bytes: int, progress=lambda done, total: None, http: httpx.Client | None = None) -> None:
    own = http is None
    http = http or client(timeout=httpx.Timeout(60, read=120))
    try:
        for _ in range(5):            # redirects are followed by hand so that every hop is checked
            if not allowed(url):
                raise StudioError(f"refusing to download from {urlsplit(url).hostname}: not a supported media host")
            with http.stream("GET", url, follow_redirects=False) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise StudioError(f"download failed: HTTP {r.status_code} (access restrictions are respected, not bypassed)")
                total = int(r.headers.get("content-length") or 0)
                if total > max_bytes:
                    raise StudioError(f"file is {total >> 20} MB; the limit is {max_bytes >> 20} MB")
                done = 0
                with open(dst, "wb") as f:
                    for chunk in r.iter_bytes(1 << 20):
                        done += len(chunk)
                        if done > max_bytes:
                            raise StudioError(f"file is larger than the {max_bytes >> 20} MB limit")
                        f.write(chunk)
                        progress(done, total)
                return
        raise StudioError("too many redirects")
    finally:
        if own:
            http.close()
