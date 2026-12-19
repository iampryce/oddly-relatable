import re
from datetime import timedelta
from urllib.parse import quote

from .. import recency
from ..net import get_json
from .base import Hit, Provider, number, plain


# Curated film collections (ephemeral, government and agency film). Open uploads are not searched: anyone can post
# anything there, with any licence label.
COLLECTIONS = ("prelinger", "FedFlix", "nasa", "usnationalarchives")


class InternetArchive(Provider):
    key, name = "internet_archive", "Internet Archive"
    kind = "Archive and documentary film"
    filters_date = True
    popularity = "downloads and reviews"
    note = "Historical film from curated collections. Check each item's licence."

    def search(self, http, query, limit, since=None):
        words = " AND ".join(re.findall(r"[A-Za-z0-9]+", query)[:5])
        if not words:
            return []
        # added to the archive since then, and not dated as an older work (undated items stay)
        recent = (f" AND publicdate:[{since:%Y-%m-%d} TO 9999-12-31]"
                  f" AND -date:[0000-01-01 TO {since - timedelta(days=1):%Y-%m-%d}]") if since else ""
        data = get_json(http, "https://archive.org/advancedsearch.php", params={
            "q": f"(title:({words}) OR subject:({words}) OR description:({words})) AND mediatype:movies "
                 f"AND collection:({' OR '.join(COLLECTIONS)})" + recent,
            "fl[]": ["identifier", "title", "description", "creator", "licenseurl", "subject", "collection",
                     "date", "publicdate", "downloads", "num_reviews"], "rows": limit, "output": "json"})
        hits = []
        for d in data.get("response", {}).get("docs", []):
            ident = d["identifier"]
            creator = d.get("creator")
            hits.append(Hit(
                provider=self.key, external_id=ident, title=plain(d.get("title") or ident, 500),
                source_url=f"https://archive.org/details/{quote(ident)}", description=plain(d.get("description")),
                creator=plain(creator, 300), license_url=d.get("licenseurl", ""),
                thumbnail_url=f"https://archive.org/services/img/{quote(ident)}", raw=d,
                tags=plain(d.get("subject"), 500), published_at=recency.stamp(d.get("publicdate")),
                original_date=recency.stamp(d.get("date")),
                stats=recency.counts(downloads=d.get("downloads"), reviews=d.get("num_reviews"))))
        return hits

    def resolve(self, http, hit):
        """The item's file list: pick a playable MP4 (or other video) of at most ~1080p."""
        meta = get_json(http, f"https://archive.org/metadata/{quote(hit.external_id)}")
        if meta.get("metadata", {}).get("access-restricted-item") in ("true", True):
            return hit
        videos = [f for f in meta.get("files", [])
                  if f.get("name", "").lower().endswith((".mp4", ".webm", ".ogv", ".mov")) and f.get("private") != "true"]
        if not videos:
            return hit

        def rank(f):
            h = int(number(f.get("height")) or 0)
            return (f["name"].lower().endswith(".mp4"), h <= 1080, h)

        best = max(videos, key=rank)
        hit.download_url = f"https://archive.org/download/{quote(hit.external_id)}/{quote(best['name'])}"
        hit.preview_url = hit.download_url
        hit.duration = number(best.get("length")) or hit.duration
        hit.width = int(number(best.get("width")) or 0) or None
        hit.height = int(number(best.get("height")) or 0) or None
        return hit
