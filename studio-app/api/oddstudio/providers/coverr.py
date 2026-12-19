"""Coverr stock video (free key: 50 searches an hour). AI-made clips are left out (not real footage). Premium clips are listed, marked as
needing a paid licence; they cannot be downloaded here.

The key goes in a header, never in the address. Coverr's docs say file addresses may be signed and expire, so they
are fetched again when a clip is approved. https://api.coverr.co/docs/
"""
from .. import recency
from ..errors import StudioError
from ..net import get_json
from ..secrets_store import secret
from .base import Hit, Provider, number
from .stock import STAGED

API = "https://api.coverr.co/videos"
LICENCE, PREMIUM = "Coverr License", "Coverr Premium"


class Coverr(Provider):
    key, name, needs, note = "coverr", "Coverr", "coverr_api_key", STAGED
    per_hour = 50
    popularity = "views and downloads"
    cache_seconds = 6 * 3600      # previews stop working when their signed address expires

    def _get(self, http, url: str, **params) -> dict:
        try:
            return get_json(http, url, params=params, headers={"x-api-key": secret(self.needs)})
        except StudioError as e:
            if "HTTP 403" in str(e):    # Coverr answers 403 "Exceeded query limit", not 429
                raise StudioError("Coverr refused the search: its hourly limit is used up (demo keys: 50 an hour) "
                                  "or the key is not accepted. Try again later.") from None
            raise

    def _hit(self, v: dict) -> Hit | None:
        urls = v.get("urls") or {}
        file = urls.get("mp4_download") or urls.get("mp4")
        premium = bool(v.get("is_premium"))
        if v.get("is_ai_generated") or not (file or premium):
            return None
        tags = v.get("tags") or []
        return Hit(provider=self.key, external_id=str(v["id"]), title=v.get("title") or f"Coverr {v['id']}",
                   description=v.get("description") or "", tags=" ".join(map(str, tags)), creator="Coverr",
                   source_url=f"https://coverr.co/videos/{v.get('slug') or v['id']}", download_url="" if premium else file,
                   preview_url=urls.get("mp4_preview") or file or "", thumbnail_url=v.get("thumbnail") or v.get("poster", ""),
                   duration=number(v.get("duration")), width=v.get("max_width"), height=v.get("max_height"),
                   license_name=PREMIUM if premium else LICENCE, license_url="https://coverr.co/license",
                   published_at=recency.stamp(v.get("published_at")),
                   stats=recency.counts(views=v.get("views"), downloads=v.get("downloads")))

    def search(self, http, query, limit, since=None):
        data = self._get(http, API, query=query, page_size=limit, urls="true",
                         filter="is_ai_generated:false")
        return [h for v in data.get("hits", []) if (h := self._hit(v))]

    def resolve(self, http, hit):
        fresh = self._hit(self._get(http, f"{API}/{hit.external_id}"))
        if fresh is None or fresh.license_name == PREMIUM:
            raise StudioError("Coverr no longer offers this clip for download")
        hit.download_url, hit.preview_url = fresh.download_url, fresh.preview_url
        return hit
