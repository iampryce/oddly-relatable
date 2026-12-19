"""Dailymotion public search (no key). Web video: discovery only, watched on Dailymotion (its player refuses to be
embedded without a player account: 403). Nothing is downloaded from it, and a chosen
video must be obtained as a file from its creator and imported with their permission."""
from .. import recency
from ..net import get_json
from .base import Hit, Provider, plain

API = "https://api.dailymotion.com/videos"


class Dailymotion(Provider):
    key, name, downloads = "dailymotion", "Dailymotion", False
    kind = "Web video"
    filters_date = True
    popularity = "views, likes and comments"
    note = "Finds videos across the web; watch them on Dailymotion and ask the creator for the file and permission. Nothing is downloaded."

    def search(self, http, query, limit, since=None):
        # Asked by relevance: its "visited" order returns popular videos that have nothing to do with the words.
        data = get_json(http, API, params={"search": query, "limit": min(limit, 30), "family_filter": "true",
                                           "fields": "id,title,description,duration,owner.screenname,url,thumbnail_480_url,"
                                                     "width,height,tags,created_time,views_total,likes_total,comments_total",
                                           **({"created_after": int(since.timestamp())} if since else {})})
        return [Hit(provider=self.key, external_id=v["id"], title=plain(v.get("title"), 500), source_url=v["url"],
                    description=plain(v.get("description")), creator=v.get("owner.screenname", ""),
                    tags=" ".join(map(str, v.get("tags") or []))[:500],
                    thumbnail_url=v.get("thumbnail_480_url", ""), duration=v.get("duration"),
                    width=v.get("width"), height=v.get("height"), published_at=recency.stamp(v.get("created_time")),
                    stats=recency.counts(views=v.get("views_total"), likes=v.get("likes_total"),
                                         comments=v.get("comments_total")))
                for v in data.get("list", [])]
