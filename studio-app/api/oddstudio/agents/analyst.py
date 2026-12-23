"""Footage analysis without any paid model: measurements, speech, and sampled frames for Claude (or the owner) to look
at. What someone reports seeing is stored separately from what was measured."""
from __future__ import annotations

import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from .. import media
from ..errors import StudioError
from ..models import Asset
from ..storage import storage

MAX_FRAMES = 12


def quality(width: int | None, height: int | None) -> dict:
    w, h = width or 0, height or 0
    short = min(w, h)
    return {"orientation": "vertical" if h > w else "square" if h == w else "horizontal",
            "resolution_class": "high" if short >= 1080 else "good" if short >= 720 else "low" if short >= 360 else "very low"}


def analyze(db: Session, asset: Asset, say=lambda m, p=None: None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        say("Finding shot changes")
        src = storage().get_to_file(asset.storage_key, Path(tmp) / "source")
        out = {**(asset.analysis or {}), **quality(asset.width, asset.height), "cuts": media.cuts(src)}
        say("Transcribing speech (on this server)")
        out["transcript"] = (media.transcribe_long(src, asset.duration, lambda t: say(f"Heard {int(t // 60)} of {int((asset.duration or 0) // 60)} minutes",
                                                                           10 + int(85 * min(t / (asset.duration or t or 1), 1))))
                             if asset.has_audio else {"available": True, "segments": []})
    edges = [0.0] + out["cuts"] + [asset.duration or 0]
    out["scenes"] = [{"start": round(a, 2), "end": round(b, 2)} for a, b in zip(edges, edges[1:]) if b - a >= 0.5][:60]
    asset.analysis = out
    db.commit()
    return out


def sample_times(start: float, end: float, cuts: list[float], n: int) -> list[float]:
    """Evenly spread frames, nudged onto the start of new shots where one is near."""
    step = (end - start) / n
    times = [start + step * (i + 0.5) for i in range(n)]
    for i, t in enumerate(times):
        near = [c + 0.2 for c in cuts if abs(c - t) < step / 2 and c + 0.2 < end]
        if near:
            times[i] = near[0]
    return sorted({round(t, 2) for t in times})


def frames(asset: Asset, start: float = 0, end: float | None = None, count: int = 8) -> list[tuple[float, bytes]]:
    duration = asset.duration or 1.0
    end = min(end or duration, duration)
    if not 0 <= start < end:
        raise StudioError("choose a time range inside the video")
    count = max(1, min(count, MAX_FRAMES))
    with tempfile.TemporaryDirectory() as tmp:
        src = storage().get_to_file(asset.storage_key, Path(tmp) / "source")
        return [(t, media.frame(src, t, Path(tmp) / f"f{i}.jpg", 512).read_bytes())
                for i, t in enumerate(sample_times(start, end, (asset.analysis or {}).get("cuts", []), count))]


def record(db: Session, asset: Asset, *, summary: str, moments: list[dict], established: list[str],
           not_established: list[str], concerns: list[str]) -> dict:
    """Store what was seen in the frames. Kept apart from the measurements: it is an observation, not a fact."""
    duration = asset.duration or 0
    good = [{"start": float(m["start"]), "end": float(m["end"]), "visible": str(m["visible"])[:400]}
            for m in moments if 0 <= float(m["start"]) < float(m["end"]) <= duration + 1]
    observed = {"summary": summary.strip()[:2000], "moments": good[:40], "established": [s[:300] for s in established][:30],
                "not_established": [s[:300] for s in not_established][:30], "concerns": [s[:300] for s in concerns][:30]}
    if not observed["summary"]:
        raise StudioError("give a summary of what is visible")
    asset.analysis = {**(asset.analysis or {}), "vision": observed}
    db.commit()
    return observed
