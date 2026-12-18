"""Dailymotion public search (no key). Web video: discovery and preview only. Nothing is downloaded from it, and a chosen
video must be obtained as a file from its creator and imported with their permission."""
from ..net import get_json
from .base import Hit, Provider, plain

API = "https://api.dailymotion.com/videos"
PLAYER = "https://geo.dailymotion.com/player.html?video="


class Dailymotion(Provider):
    key, name, downloads = "dailymotion", "Dailymotion", False
    kind = "Web video"
    note = "Finds videos across the web; ask the creator for the file and permission. Nothing is downloaded."

    def search(self, http, query, limit):
        data = get_json(http, API, params={"search": query, "limit": min(limit, 30), "family_filter": "true",
                                           "fields": "id,title,description,duration,owner.screenname,url,thumbnail_480_url,"
                                                     "width,height,tags,allow_embed"})
        return [Hit(provider=self.key, external_id=v["id"], title=plain(v.get("title"), 500), source_url=v["url"],
                    description=plain(v.get("description")), creator=v.get("owner.screenname", ""),
                    tags=" ".join(map(str, v.get("tags") or []))[:500],
                    preview_url=PLAYER + v["id"] if v.get("allow_embed") else "",
                    thumbnail_url=v.get("thumbnail_480_url", ""), duration=v.get("duration"),
                    width=v.get("width"), height=v.get("height"))
                for v in data.get("list", [])]
