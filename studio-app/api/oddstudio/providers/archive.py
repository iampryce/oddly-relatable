import re
from urllib.parse import quote

from ..net import get_json
from .base import LONG, Hit, Provider, number, plain


# Curated film collections (ephemeral, government and agency film). Open uploads are not searched: anyone can post
# anything there, with any licence label.
COLLECTIONS = ("prelinger", "FedFlix", "nasa", "usnationalarchives")


def runtime_seconds(value) -> float | None:
    """The uploader writes a length any way they like: "1:32:10", "92 min", "5520"."""
    text = str(value or "").strip().lower()
    if m := re.fullmatch(r"(?:about |approx\.? )?(\d+(?:\.\d+)?) ?(?:m|min|mins|minutes)\.?", text):
        return float(m.group(1)) * 60
    return number(text)


class InternetArchive(Provider):
    key, name = "internet_archive", "Internet Archive"
    kind = "Archive and documentary film"
    note = "Historical film from curated collections. Check each item's licence."

    def search(self, http, query, limit):
        words = " AND ".join(re.findall(r"[A-Za-z0-9]+", query)[:5])
        if not words:
            return []
        data = get_json(http, "https://archive.org/advancedsearch.php", params={
            "q": f"(title:({words}) OR subject:({words}) OR description:({words})) AND mediatype:movies "
                 f"AND collection:({' OR '.join(COLLECTIONS)})",
            "fl[]": ["identifier", "title", "description", "creator", "licenseurl", "subject", "collection"], "rows": limit, "output": "json"})
        hits = []
        for d in data.get("response", {}).get("docs", []):
            ident = d["identifier"]
            creator = d.get("creator")
            hits.append(Hit(
                provider=self.key, external_id=ident, title=plain(d.get("title") or ident, 500),
                source_url=f"https://archive.org/details/{quote(ident)}", description=plain(d.get("description")),
                creator=plain(creator, 300), license_url=d.get("licenseurl", ""),
                thumbnail_url=f"https://archive.org/services/img/{quote(ident)}", raw=d,
                tags=plain(d.get("subject"), 500)))
        return hits

    def search_long(self, http, query, limit, *, field="title", text="", full_length=True):
        """Feature films and television as well as the curated collections; a name is matched against its own field."""
        words = " AND ".join(re.findall(r"[A-Za-z0-9]+", text)[:5])
        extra = re.findall(r"[A-Za-z0-9]+", query.replace(text, "", 1))[:4]
        where = {"title": "title", "person": "creator", "genre": "subject"}[field]
        clauses = []
        if words:
            clauses.append(f"({where}:({words}) OR description:({words}))" if field == "person" else
                           f"({where}:({words}) OR title:({words}))")
        if extra:
            anywhere = " OR ".join(extra)
            clauses.append(f"(title:({anywhere}) OR subject:({anywhere}) OR description:({anywhere}))")
        if not clauses:
            return []
        data = get_json(http, "https://archive.org/advancedsearch.php", params={
            "q": " AND ".join(clauses) + f" AND mediatype:movies AND collection:({' OR '.join(('feature_films', 'classic_tv', *COLLECTIONS))})",
            "fl[]": ["identifier", "title", "description", "creator", "licenseurl", "subject", "runtime"], "rows": limit,
            "sort[]": "downloads desc", "output": "json"})
        hits = []
        for d in data.get("response", {}).get("docs", []):
            ident = d["identifier"]
            runtime = d.get("runtime")
            seconds = runtime_seconds(runtime[0] if isinstance(runtime, list) else runtime)
            if full_length and seconds and seconds < LONG:
                continue
            hits.append(Hit(provider=self.key, external_id=ident, title=plain(d.get("title") or ident, 500),
                            source_url=f"https://archive.org/details/{quote(ident)}", description=plain(d.get("description")),
                            creator=plain(d.get("creator"), 300), license_url=d.get("licenseurl", ""), duration=seconds,
                            thumbnail_url=f"https://archive.org/services/img/{quote(ident)}",
                            preview_url=f"https://archive.org/embed/{quote(ident)}", tags=plain(d.get("subject"), 500)))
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

        from ..config import get_settings
        limit = get_settings().max_upload_bytes
        best = max([f for f in videos if int(f.get("size") or 0) <= limit] or videos, key=rank)
        hit.download_url = f"https://archive.org/download/{quote(hit.external_id)}/{quote(best['name'])}"
        hit.preview_url = hit.download_url
        hit.duration = number(best.get("length")) or hit.duration
        hit.width = int(number(best.get("width")) or 0) or None
        hit.height = int(number(best.get("height")) or 0) or None
        return hit
