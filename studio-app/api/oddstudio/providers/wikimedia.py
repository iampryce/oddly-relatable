import time

from .. import recency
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


def more_views(http, params: dict, data: dict, found: dict) -> None:
    """Page views arrive a few files at a time. They are an extra: a refusal must not lose the results."""
    cont = data.get("continue", {})
    for _ in range(4):
        if "pvipcontinue" not in cont:
            return
        try:
            data = ask(http, {**params, **cont})
        except StudioError:
            return
        for key, page in data.get("query", {}).get("pages", {}).items():
            if key in found and page.get("pageviews"):
                found[key]["pageviews"] = {**(found[key].get("pageviews") or {}), **page["pageviews"]}
        cont = data.get("continue", {})


def page_views(page: dict) -> dict:
    days = [v for v in (page.get("pageviews") or {}).values() if v is not None]
    return recency.counts(page_views_60d=sum(days)) if days else {}


class Wikimedia(Provider):
    key, name = "wikimedia", "Wikimedia Commons"
    note = "Freely licensed files. No key needed."
    min_interval = 1.5
    kind = "Public archive"
    filters_date = True
    popularity = "page views in the last 60 days"

    def search(self, http, query, limit, since=None):
        words = f"filetype:video {query}" + (f" creationdate:>={since:%Y-%m-%d}" if since else "")
        params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": words,
                  "gsrnamespace": 6, "gsrlimit": limit, "prop": "videoinfo|pageviews",
                  "viprop": "url|size|extmetadata|mime|derivatives|timestamp", "viurlwidth": 640}
        data = ask(http, params)
        found = data.get("query", {}).get("pages", {})
        more_views(http, params, data, found)
        pages = sorted(found.values(), key=lambda p: p.get("index", 0))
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
                raw=meta, published_at=recency.stamp(v.get("timestamp")),
                original_date=recency.stamp(plain(meta.get("DateTimeOriginal"), 100)), stats=page_views(p)))
        return hits
