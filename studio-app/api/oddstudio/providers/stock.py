"""Licensed stock libraries with official APIs (free keys). Note: stock clips are often staged scenes, not records
of real events, and must not be narrated as if they were."""
from .. import recency
from ..net import get_json
from ..secrets_store import secret
from .base import Hit, Provider

STAGED = "Stock footage: may be staged. Narrate it as illustration, never as a real event."


class Pexels(Provider):
    key, name, needs, note = "pexels", "Pexels", "pexels_api_key", STAGED
    min_interval = 0.5        # the plan allows 200 requests an hour
    gives_date = False

    def search(self, http, query, limit, since=None):
        data = get_json(http, "https://api.pexels.com/v1/videos/search", params={"query": query, "per_page": limit},
                        headers={"Authorization": secret(self.needs)})
        hits = []
        for v in data.get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and (f.get("height") or 0) <= 1920]
            if not files:
                continue
            best = max(files, key=lambda f: f.get("height") or 0)
            slug = v.get("url", "").rstrip("/").split("/")[-1].rsplit("-", 1)[0].replace("-", " ")
            hits.append(Hit(provider=self.key, external_id=str(v["id"]), title=slug or f"Pexels video {v['id']}",
                            source_url=v.get("url", ""), creator=v.get("user", {}).get("name", ""),
                            download_url=best["link"], preview_url=best["link"], thumbnail_url=v.get("image", ""),
                            duration=v.get("duration"), width=best.get("width"), height=best.get("height"),
                            license_name="Pexels License", license_url="https://www.pexels.com/license/"))
        return hits


class Pixabay(Provider):
    key, name, needs, note = "pixabay", "Pixabay", "pixabay_api_key", STAGED
    gives_date = False
    popularity = "views, downloads, likes and comments"

    def search(self, http, query, limit, since=None):
        data = get_json(http, "https://pixabay.com/api/videos/",
                        params={"key": secret(self.needs), "q": query[:100], "per_page": max(3, limit),
                                "safesearch": "true", "video_type": "film", "order": "popular"})
        hits = []
        for v in data.get("hits", [])[:limit]:
            f = v.get("videos", {}).get("medium") or v.get("videos", {}).get("small")
            if not f or not f.get("url"):
                continue
            hits.append(Hit(provider=self.key, external_id=str(v["id"]), title=v.get("tags", "") or f"Pixabay {v['id']}", tags=v.get("tags", ""),
                            source_url=v.get("pageURL", ""), creator=v.get("user", ""), download_url=f["url"],
                            preview_url=f["url"], thumbnail_url=f.get("thumbnail", ""), duration=v.get("duration"),
                            width=f.get("width"), height=f.get("height"), license_name="Pixabay Content License",
                            license_url="https://pixabay.com/service/license-summary/",
                            stats=recency.counts(views=v.get("views"), downloads=v.get("downloads"), likes=v.get("likes"),
                                                 comments=v.get("comments"))))
        return hits
