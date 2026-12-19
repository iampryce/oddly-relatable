from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Hit:
    provider: str
    external_id: str
    title: str
    source_url: str
    description: str = ""
    creator: str = ""
    download_url: str = ""
    thumbnail_url: str = ""
    preview_url: str = ""
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    license_name: str = ""
    license_url: str = ""
    tags: str = ""          # categories, subjects or keywords the source gives
    raw: dict = field(default_factory=dict)
    published_at: str = ""   # when the source published it, UTC (recency.stamp); "" when the source does not say
    original_date: str = ""  # the work's own date, where the source states one
    stats: dict = field(default_factory=dict)    # recency.counts(): only what the source reports
    position: float = 0.0    # place in the source's own answer, 0 first to 1 last


def plain(text, limit: int = 2000) -> str:
    """Source descriptions often carry HTML; keep text only."""
    if isinstance(text, list):
        text = " ".join(map(str, text))
    return html.unescape(re.sub(r"<[^>]+>", " ", str(text or ""))).strip()[:limit]


def number(value) -> float | None:
    try:
        parts = [float(p) for p in str(value).split(":")]
    except (TypeError, ValueError):
        return None
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total or None


class Provider:
    key = ""
    name = ""
    needs = ""           # credential name when one is required
    min_interval = 1.0   # seconds between two requests to this source
    per_hour = 0         # searches allowed in an hour (0: no hourly limit)
    cache_seconds = 24 * 3600
    downloads = True     # False: discovery only; the file must come from the creator
    note = ""
    kind = "Stock footage"      # what sort of source it is, shown beside every result
    filters_date = False        # True: search(since=) asks the source itself for newer videos
    gives_date = True           # False: its search says nothing about when a video was published
    popularity = ""             # what it reports about popularity; "" when nothing

    def configured(self) -> bool:
        if not self.needs:
            return True
        from ..secrets_store import secret
        return bool(secret(self.needs))

    def search(self, http, query: str, limit: int, since: datetime | None = None) -> list[Hit]:
        raise NotImplementedError

    def resolve(self, http, hit: Hit) -> Hit:
        """Fill in anything that needs a second request (called once, when the owner approves)."""
        return hit

    # The rest of the provider interface. Sources with more to say override these.
    def get_metadata(self, http, hit: Hit) -> Hit:
        return self.resolve(http, hit)

    def get_source_information(self, hit: Hit) -> dict:
        return {"provider": self.key, "original_url": hit.source_url, "creator": hit.creator, "external_id": hit.external_id}

    def get_licence(self, hit: Hit) -> dict:
        from .. import rights
        return {"licence_name": hit.license_name, "licence_url": hit.license_url,
                **rights.assess(self.key, hit.license_name, hit.license_url, hit.creator, hit.title)}

    def check_download_availability(self, hit: Hit) -> dict:
        if not self.downloads:
            return {"available": False, "why": "This source does not allow downloading. Ask the creator for the file."}
        return {"available": bool(hit.download_url), "why": "" if hit.download_url else "Resolved when the footage is acquired."}

    def acquire(self, http, hit: Hit, dst, max_bytes: int, progress=lambda done, total: None) -> Hit:
        from .. import net
        from ..errors import StudioError
        if not self.downloads:
            raise StudioError(f"{self.name} does not allow downloading")
        hit = self.resolve(http, hit)
        if not hit.download_url:
            raise StudioError("the source offers no downloadable video file")
        net.download(hit.download_url, dst, max_bytes, progress)
        return hit
