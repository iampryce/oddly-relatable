from urllib.parse import quote

from ..net import get_json
from .base import Hit, Provider, number, plain


class InternetArchive(Provider):
    key, name = "internet_archive", "Internet Archive"
    note = "Public-domain and Creative Commons items. Licence labels are set by uploaders: check them."

    def search(self, http, query, limit):
        words = " ".join(w for w in query.replace('"', " ").replace(":", " ").split() if w)
        data = get_json(http, "https://archive.org/advancedsearch.php", params={
            "q": f"(title:({words}) OR subject:({words})) AND mediatype:movies AND (licenseurl:*publicdomain* OR licenseurl:*licenses\\/by\\/* "
                 "OR licenseurl:*licenses\\/by-sa\\/*)",
            "fl[]": ["identifier", "title", "description", "creator", "licenseurl"], "rows": limit, "output": "json"})
        hits = []
        for d in data.get("response", {}).get("docs", []):
            ident = d["identifier"]
            creator = d.get("creator")
            hits.append(Hit(
                provider=self.key, external_id=ident, title=plain(d.get("title") or ident, 500),
                source_url=f"https://archive.org/details/{quote(ident)}", description=plain(d.get("description")),
                creator=plain(creator, 300), license_url=d.get("licenseurl", ""),
                thumbnail_url=f"https://archive.org/services/img/{quote(ident)}", raw=d))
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
