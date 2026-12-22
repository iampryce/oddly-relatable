"""Downloads, limited to the media hosts of the providers we integrate (no arbitrary URLs, no SSRF)."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx

from .errors import StudioError

USER_AGENT = "RealFootageStudio/1.0 (media research tool)"
MEDIA_HOSTS = ("upload.wikimedia.org", "archive.org", "videos.pexels.com", "cdn.pixabay.com", "cdn.coverr.co", "storage.coverr.co")


# httpx logs every address it calls, and some sources take the key in the address: keep those lines out of the logs.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)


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
            wait = r.headers.get("retry-after", "")
            if wait.isdigit() and attempt < 2:      # the source says how long to leave it
                time.sleep(min(int(wait), 20))
        except httpx.HTTPError as e:
            why = type(e).__name__
        except ValueError:
            why = "a reply that was not JSON"
        if attempt < 2:
            time.sleep(1.5 * (attempt + 1))
    raise StudioError(f"{urlsplit(url).hostname} did not answer usefully ({why})")


THUMB_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org", "commons.wikimedia.org", "archive.org", "images.pexels.com",
               "cdn.pixabay.com", "cdn.coverr.co", "storage.coverr.co", "i.ytimg.com", "dmcdn.net")


def allowed(url: str, hosts: tuple = MEDIA_HOSTS) -> bool:
    p = urlsplit(url)
    host = (p.hostname or "").lower()
    return p.scheme == "https" and any(host == h or host.endswith("." + h) for h in hosts)


def thumbnail(url: str, max_bytes: int = 3 << 20, http: httpx.Client | None = None) -> bytes:
    """One preview picture, from a source's own picture host only. Never the video itself."""
    own = http is None
    http = http or client(timeout=20)
    try:
        for _ in range(4):
            if not allowed(url, THUMB_HOSTS):
                raise StudioError("that preview is not on a supported picture host")
            with http.stream("GET", url, follow_redirects=False) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code >= 400 or not r.headers.get("content-type", "").startswith("image/"):
                    raise StudioError(f"no preview picture (HTTP {r.status_code})")
                data = bytearray()
                for chunk in r.iter_bytes(1 << 16):
                    data += chunk
                    if len(data) > max_bytes:
                        raise StudioError("the preview picture is too large")
                return bytes(data)
        raise StudioError("too many redirects")
    except httpx.HTTPError as e:
        raise StudioError(f"the preview did not load ({type(e).__name__})")
    finally:
        if own:
            http.close()


def download(url: str, dst: Path, max_bytes: int, progress=lambda done, total: None, http: httpx.Client | None = None,
             stalls: int = 8) -> None:
    """A connection that stalls or drops is picked up where it stopped, when the source allows that."""
    own = http is None
    http = http or client(timeout=httpx.Timeout(60, read=120))
    done = 0
    try:
        for _ in range(5 + stalls):     # redirects are followed by hand so that every hop is checked
            if not allowed(url):
                raise StudioError(f"refusing to download from {urlsplit(url).hostname}: not a supported media host")
            try:
                with http.stream("GET", url, follow_redirects=False,
                                 headers={"Range": f"bytes={done}-"} if done else {}) as r:
                    if r.status_code in (301, 302, 303, 307, 308):
                        url = urljoin(url, r.headers["location"])
                        continue
                    if r.status_code >= 400:
                        raise StudioError(f"download failed: HTTP {r.status_code} (access restrictions are respected, not bypassed)")
                    if r.status_code != 206:       # the whole file from the start
                        done = 0
                    length = int(r.headers.get("content-length") or 0)
                    total = done + length if length else 0
                    if total > max_bytes:
                        raise StudioError(f"file is {total >> 20} MB; the limit is {max_bytes >> 20} MB")
                    with open(dst, "ab" if done else "wb") as f:
                        for chunk in r.iter_bytes(1 << 16):
                            done += len(chunk)
                            if done > max_bytes:
                                raise StudioError(f"file is larger than the {max_bytes >> 20} MB limit")
                            f.write(chunk)
                            progress(done, total)
                    return
            except httpx.TransportError as e:
                if not stalls:
                    raise StudioError(f"download kept stopping ({type(e).__name__}); try again later")
                stalls -= 1
                time.sleep(2)
        raise StudioError("too many redirects")
    finally:
        if own:
            http.close()


def public_picture(url: str, max_bytes: int = 5 << 20) -> bytes:
    """A picture from any public https address the owner or Claude names (a logo to put in a branding kit). Addresses that point
    inside the server's own network (loopback, private, link-local, metadata) are refused, on every redirect too, and the size is capped."""
    import ipaddress
    import socket

    def check(u: str) -> None:
        p = urlsplit(u)
        if p.scheme != "https" or not p.hostname or p.port not in (None, 443) or p.username:
            raise StudioError("use a plain https address of a picture")
        try:
            found = {ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(p.hostname, 443, proto=socket.IPPROTO_TCP)}
        except OSError:
            raise StudioError("that address could not be found")
        if not found or any(not ip.is_global for ip in found):
            raise StudioError("that address is not a public website")
    http = client(timeout=20)
    try:
        for _ in range(4):
            check(url)
            with http.stream("GET", url, follow_redirects=False) as r:
                if r.status_code in (301, 302, 303, 307, 308):
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code >= 400 or not r.headers.get("content-type", "").startswith("image/"):
                    raise StudioError(f"that address did not give a picture (HTTP {r.status_code})")
                data = bytearray()
                for chunk in r.iter_bytes(1 << 16):
                    data += chunk
                    if len(data) > max_bytes:
                        raise StudioError("the picture is larger than 5 MB")
                return bytes(data)
        raise StudioError("too many redirects")
    except httpx.HTTPError as e:
        raise StudioError(f"the picture did not load ({type(e).__name__})")
    finally:
        http.close()
