import time

from ..errors import StudioError
from ..net import get_json
from .base import Hit, Provider, plain

API = "https://commons.wikimedia.org/w/api.php"
RETRY_SECONDS = 2.0


def ask(http, params: dict) -> dict:
    """Commons reports "search is too busy" as an error inside an HTTP 200 reply: retry, then say so."""
    for attempt in range(4):
        data = get_json(http, API, params=params)
        if "error" not in data:
            return data
        if attempt < 3:
            time.sleep(RETRY_SECONDS * (attempt + 1))
    raise StudioError(f"Wikimedia Commons: {data['error'].get('info', 'search failed')}"[:200])


class Wikimedia(Provider):
    key, name = "wikimedia", "Wikimedia Commons"
    note = "Freely licensed files. No key needed."
    min_interval = 1.5
    kind = "Public archive"

    def search(self, http, query, limit):
        data = ask(http, {
            "action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:video {query}",
            "gsrnamespace": 6, "gsrlimit": limit, "prop": "videoinfo", "viprop": "url|size|extmetadata|mime|derivatives",
            "viurlwidth": 640})
        pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
        hits = []
        for p in pages:
            v = (p.get("videoinfo") or [{}])[0]
            if not v.get("url"):
                continue
            meta = {k: x.get("value") for k, x in (v.get("extmetadata") or {}).items()}
            # Prefer a transcode of at most 1080p: originals can be several GB.
            small = [d for d in v.get("derivatives", []) if d.get("src") and 360 <= (d.get("height") or 0) <= 1080]
            best = max(small, key=lambda d: d["height"], default=None)
            hits.append(Hit(
                provider=self.key, external_id=str(p.get("pageid")), title=p["title"].removeprefix("File:"),
                source_url=v.get("descriptionurl", ""), description=plain(meta.get("ImageDescription")),
                creator=plain(meta.get("Artist"), 300), download_url=best["src"] if best else v["url"],
                preview_url=best["src"] if best else v["url"], thumbnail_url=v.get("thumburl", ""),
                duration=v.get("duration"), width=v.get("width"), height=v.get("height"),
                license_name=plain(meta.get("LicenseShortName"), 200), license_url=meta.get("LicenseUrl", ""), tags=plain(meta.get("Categories"), 500).replace("|", " "),
                raw=meta))
        return hits
