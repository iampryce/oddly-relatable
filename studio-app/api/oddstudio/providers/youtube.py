"""YouTube Data API search. Discovery only: YouTube's terms do not allow downloading, even for Creative Commons
videos, so a chosen video must be obtained as a file from its creator and imported with their permission."""
import re

from ..net import get_json
from ..secrets_store import secret
from .base import Hit, Provider, plain

API = "https://www.googleapis.com/youtube/v3/"


def iso_seconds(value: str) -> float | None:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s or None


class YouTube(Provider):
    key, name, needs, downloads = "youtube", "YouTube (discovery only)", "youtube_api_key", False
    kind = "Web video"
    note = "Finds videos; ask the creator for the file and permission. Nothing is downloaded from YouTube."

    def search_long(self, http, query, limit, *, field="title", text="", full_length=True):
        return self.search(http, query, limit, **({"videoDuration": "long"} if full_length else {}))

    def search(self, http, query, limit, **extra):
        key = secret(self.needs)
        found = get_json(http, API + "search", params={"key": key, "part": "snippet", "type": "video", "q": query,
                                                       "maxResults": limit,
                                                       "safeSearch": "strict", **extra})
        ids = [i["id"]["videoId"] for i in found.get("items", [])]
        if not ids:
            return []
        data = get_json(http, API + "videos", params={"key": key, "part": "snippet,contentDetails,status", "id": ",".join(ids)})
        hits = []
        for v in data.get("items", []):
            sn = v["snippet"]
            hits.append(Hit(provider=self.key, external_id=v["id"], title=sn["title"], description=plain(sn.get("description")),
                            creator=sn.get("channelTitle", ""), source_url=f"https://www.youtube.com/watch?v={v['id']}",
                            preview_url=f"https://www.youtube-nocookie.com/embed/{v['id']}",
                            thumbnail_url=sn.get("thumbnails", {}).get("high", {}).get("url", ""),
                            duration=iso_seconds(v.get("contentDetails", {}).get("duration", "")),
                            license_name=v.get("status", {}).get("license", ""),
                            license_url="https://support.google.com/youtube/answer/2797468"))
        return hits
