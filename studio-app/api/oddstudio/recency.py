"""How recent and how popular a search result is. The dashboard and the Claude connector both take their defaults here.

A publication date is when a source says the video was published. It is not necessarily when the footage was filmed, so
where a source also states the work's own date, that is kept and checked too. Nothing is guessed: a date or a number a
source does not report stays empty.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

PERIODS = {"1y": 1, "5y": 5, "10y": 10, "any": None}
PERIOD_NAMES = {"1y": "last 1 year", "5y": "last 5 years", "10y": "last 10 years", "any": "any time"}
RANKINGS = ("popularity", "relevance")
DEFAULT_PERIOD, DEFAULT_RANKING = "10y", "popularity"
POPULARITY_WEIGHT = 25      # how far popularity can move a result, and only among results that match as well


def settings(period: str | None = None, ranking: str | None = None) -> tuple[str, str]:
    from .errors import StudioError
    period, ranking = period or DEFAULT_PERIOD, ranking or DEFAULT_RANKING
    if period not in PERIODS:
        raise StudioError("publication period must be one of: " + ", ".join(PERIODS))
    if ranking not in RANKINGS:
        raise StudioError("ranking must be one of: " + ", ".join(RANKINGS))
    return period, ranking


def now() -> datetime:
    return datetime.now(timezone.utc)


def cutoff(period: str) -> datetime | None:
    """The oldest publication moment the period allows, or None for any time."""
    years = PERIODS[period]
    return None if years is None else now() - timedelta(days=round(years * 365.25))


def stamp(value) -> str:
    """A source's date as UTC "YYYY-MM-DDTHH:MM:SSZ", or "" when it cannot be read as one. A bare year or month
    counts as its end, so a result is only treated as old when it certainly is."""
    if isinstance(value, list):
        value = value[0] if value else ""
    if value in (None, ""):
        return ""
    try:
        if isinstance(value, (int, float)):
            when = datetime.fromtimestamp(value, timezone.utc)
        else:
            text = str(value).strip()
            partial = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", text)
            if partial:
                year, month = int(partial[1]), int(partial[2] or 12)
                when = datetime(year, month, 31 if month == 12 else 28, tzinfo=timezone.utc)
            else:
                start = re.match(r"\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?", text)
                if not start:
                    return ""
                when = datetime.fromisoformat(start[0].replace("Z", "+00:00"))
                when = when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)
        if not 1850 <= when.year <= now().year:
            return ""
    except (ValueError, OverflowError, OSError):
        return ""
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def within(period: str, published_at: str, original_date: str = "") -> bool:
    """False only when a known date is older than the period. Unknown dates stay, and are labelled as unknown."""
    oldest = cutoff(period)
    if oldest is None:
        return True
    limit = oldest.strftime("%Y-%m-%dT%H:%M:%SZ")
    return all(d >= limit for d in (published_at, original_date) if d)


def counts(**values) -> dict:
    """Only the numbers a source really gave."""
    out = {}
    for name, value in values.items():
        try:
            if value is not None:
                out[name] = max(int(value), 0)
        except (TypeError, ValueError):
            pass
    return out


def activity(stats: dict) -> int:
    return (sum(stats.get(k, 0) for k in ("views", "page_views_60d", "downloads"))
            + 20 * stats.get("likes", 0) + 40 * (stats.get("comments", 0) + stats.get("reviews", 0)))


def per_day(stats: dict, published_at: str) -> float | None:
    """Activity for each day it has been up."""
    if "page_views_60d" in stats:
        return activity(stats) / 60
    if not published_at:
        return None
    age = (now() - datetime.fromisoformat(published_at.replace("Z", "+00:00"))).days
    return activity(stats) / max(age, 30)


def _place(values: list[float], value: float) -> float:
    """Where a value stands among others, 0 to 1."""
    return (sum(v < value for v in values) + 0.5 * sum(v == value for v in values)) / len(values)


def popularity(hits: list) -> dict[tuple[str, str], float]:
    """0 to 1 for each hit, compared only with results of the same source: one source's downloads are not another's
    views. A result whose source reports no numbers takes its place in that source's own order."""
    by_source: dict[str, list] = {}
    for h in hits:
        by_source.setdefault(h.provider, []).append(h)
    out = {}
    for group in by_source.values():
        counted = [h for h in group if h.stats]
        totals = [math.log1p(activity(h.stats)) for h in counted]
        rates = [r for h in counted if (r := per_day(h.stats, h.published_at)) is not None]
        for h in group:
            if h.stats:
                value = _place(totals, math.log1p(activity(h.stats)))
                rate = per_day(h.stats, h.published_at)
                if rate is not None:
                    value = (value + _place(rates, rate)) / 2
            else:
                value = 1.0 - h.position
            key = (h.provider, h.external_id)
            out[key] = max(value, out.get(key, 0.0))
    return out
