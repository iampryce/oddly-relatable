"""Framing of the clips of a story: asking for a proposal, adjusting one shot, approving. The rules live in reframe.py."""
from __future__ import annotations

import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from . import formats, reframe, timeline, workflow
from .errors import StudioError
from .models import Asset, Job, Project
from .queue import enqueue
from .storage import LocalStorage, storage


_drawing = threading.BoundedSemaphore(3)      # at most three pictures are drawn at once


def clip_of(data: dict, clip_id: str) -> dict:
    found = next((c for c in data["clips"] if c["id"] == clip_id), None)
    if found is None:
        raise StudioError("that clip is not on the timeline")
    return found


def source_file(asset: Asset, work: Path) -> Path:
    """The film on disk. A film kept on this server is read where it lies, not copied."""
    st = storage()
    local = st.local_path(asset.storage_key) if isinstance(st, LocalStorage) else getattr(getattr(st, "local", None), "local_path", lambda k: None)(asset.storage_key)
    if local is not None and Path(local).is_file():
        return Path(local)
    return st.get_to_file(asset.storage_key, work / f"source{Path(asset.storage_key).suffix}")


def size_of(asset: Asset) -> tuple[int, int]:
    if not (asset.width and asset.height):
        raise StudioError("that footage has no picture to frame")
    return asset.width, asset.height


def view(db: Session, p: Project) -> dict:
    data = timeline.current(db, p)
    out = []
    for n, c in enumerate(data["clips"], 1):
        asset = db.get(Asset, c["asset_id"])
        r = c.get("reframe")
        out.append({"id": c["id"], "number": n, "in": c["in"], "out": c["out"], "asset_id": c["asset_id"],
                    "title": asset.title if asset else "", "status": reframe.status(c), "reframe": r,
                    "can_frame": bool(asset and asset.width and asset.height and asset.kind == "footage" and asset.duration)})
    return {"story_id": p.id, "aspect": p.aspect, "picture": list(formats.ASPECTS[p.aspect]), "revision": timeline.revision(db, p),
            "clips": out, "problems": reframe.problems(data)}


def start(db: Session, p: Project, user: str, clip: str | None, settings: dict | None, replace: bool = False) -> Job:
    """Work out the framing in the background. Nothing on the timeline changes until it is done, and then only as a proposal.
    A framing that is approved, or has been changed by hand, is only replaced when asked for; the one it replaces is kept."""
    data = timeline.current(db, p)
    if clip:
        clip_of(data, clip)
    if not replace:
        worth = [str(n) for n, c in enumerate(data["clips"], 1) if (not clip or c["id"] == clip) and (c.get("reframe") or {}).get("shots")
                 and (c["reframe"]["state"] == "approved" or any(s["manual"] for s in c["reframe"]["shots"]))]
        if worth:
            raise StudioError(f"Clip {', '.join(worth)} already has a framing that is approved or was changed by hand. Working it out again "
                              "replaces it and it must be approved again; the old one is kept and can be restored. Ask again with replace "
                              "set to confirm.")
    if not any(c["asset_id"] for c in data["clips"]):
        raise StudioError("put a clip on the timeline first")
    reframe.Settings.clean(settings)
    return enqueue(db, "reframe", project_id=p.id, payload={"user": user, "clip": clip, "settings": settings or {}})


def run(db: Session, p: Project, payload: dict, say) -> dict:
    settings = reframe.Settings.clean(payload.get("settings"))
    out = formats.ASPECTS[p.aspect]
    data = timeline.current(db, p)
    targets = [c for c in data["clips"] if not payload.get("clip") or c["id"] == payload["clip"]]
    found: dict[str, dict] = {}
    for n, c in enumerate(targets, 1):
        asset = db.get(Asset, c["asset_id"])
        if not (asset and asset.width and asset.height and asset.duration):
            continue
        say(f"Framing clip {n} of {len(targets)}", 5)
        with tempfile.TemporaryDirectory() as tmp:
            video = source_file(asset, Path(tmp))
            found[c["id"]] = reframe.analyse(video, size_of(asset), out, c["in"], c["out"], asset.id, settings,
                                             lambda m, pct=None: say(m, pct))
    if not found:
        raise StudioError("none of the clips has a picture that can be framed")
    def replaced(c):
        new = found.get(c["id"])
        if new is not None and c.get("reframe"):
            new = {**new, "previous": {k: v for k, v in c["reframe"].items() if k != "previous"}}
        return new
    save(db, p, payload.get("user", ""), replaced)
    return {"clips": {k: len(v["shots"]) for k, v in found.items()}}


def save(db: Session, p: Project, user: str, change) -> None:
    """Apply `change(clip) -> new framing | None` to the timeline as it is now, so work saved meanwhile is kept."""
    data = timeline.current(db, p)
    base = timeline.revision(db, p)
    clips = []
    for c in data["clips"]:
        new = change(c)
        clips.append({**c, "reframe": new} if new is not None else c)
    timeline.save(db, p, {**data, "clips": clips}, base, user)
    workflow.refresh_status(db, p)        # an earlier render is out of date from now
    db.commit()


def _checked(db: Session, p: Project, clip: str, revision: int) -> dict:
    if revision != timeline.revision(db, p):
        raise StudioError(timeline.STALE)
    c = clip_of(timeline.current(db, p), clip)
    if not c.get("reframe"):
        raise StudioError("this clip has no framing proposal yet")
    return c


def adjust(db: Session, p: Project, clip: str, shot: int, revision: int, user: str, *, centre: float | None = None,
           keys: list | None = None) -> dict:
    """Set where the crop sits in one shot (a fixed position, or points along the shot). The proposal needs approving again."""
    c = _checked(db, p, clip, revision)
    r = c["reframe"]
    if not 0 <= shot < len(r["shots"]):
        raise StudioError("no such shot")
    s = r["shots"][shot]
    if centre is not None:
        if isinstance(centre, bool) or not 0 <= float(centre) <= 1:
            raise StudioError("the position must be between 0 (left) and 1 (right)")
        keys = [[s["start"], float(centre)], [s["end"], float(centre)]]
    if not keys or not isinstance(keys, list) or len(keys) > reframe.MAX_KEYS:
        raise StudioError("give a position or a list of times and positions")
    try:
        keys = sorted([round(float(t), 3), round(float(x), 4)] for t, x in keys)
    except (TypeError, ValueError):
        raise StudioError("each point is a time and a position")
    if any(not (s["start"] - 1e-3 <= t <= s["end"] + 1e-3 and 0 <= x <= 1) for t, x in keys):
        raise StudioError("every point must lie inside the shot, with a position between 0 and 1")
    keys[0][0], keys[-1][0] = s["start"], s["end"]

    def change(item):
        if item["id"] != clip:
            return None
        shots = [dict(x) for x in item["reframe"]["shots"]]
        shots[shot] = {**shots[shot], "keys": keys, "manual": True, "note": "Set by hand."}
        moved = {k: v for k, v in item["reframe"].items() if k not in ("approved_by", "approved_at")}
        return {**moved, "state": "proposed", "shots": shots}
    save(db, p, user, change)
    return view(db, p)


def approve(db: Session, p: Project, clip: str, revision: int, user: str) -> dict:
    c = _checked(db, p, clip, revision)
    if reframe.status(c) == "stale":
        raise StudioError("the clip now reaches outside the part that was framed: work out its framing again")

    def change(item):
        if item["id"] != clip:
            return None
        return {**item["reframe"], "state": "approved", "approved_by": user[:60],
                "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    save(db, p, user, change)
    workflow.log(db, p.id, f"{user} approved the framing of clip {clip}")
    db.commit()
    return view(db, p)


def discard(db: Session, p: Project, clip: str, revision: int, user: str) -> dict:
    """Go back to the framing the clip had before (its own focus and track)."""
    c = _checked(db, p, clip, revision)
    data = timeline.current(db, p)
    clips = [{k: v for k, v in x.items() if k != "reframe"} if x["id"] == clip else x for x in data["clips"]]
    timeline.save(db, p, {**data, "clips": clips}, revision, user)
    workflow.refresh_status(db, p)
    db.commit()
    return view(db, p)


def restore(db: Session, p: Project, clip: str, revision: int, user: str) -> dict:
    """Bring back the framing this one replaced (it needs approving again; the current one is kept so this can be undone)."""
    c = _checked(db, p, clip, revision)
    before = c["reframe"].get("previous")
    if not before:
        raise StudioError("there is no earlier framing to bring back")

    def change(item):
        if item["id"] != clip:
            return None
        now = {k: v for k, v in item["reframe"].items() if k != "previous"}
        back = {k: v for k, v in before.items() if k not in ("approved_by", "approved_at", "previous")}
        return {**back, "state": "proposed", "previous": now}
    save(db, p, user, change)
    return view(db, p)


def adjust_all(db: Session, p: Project, clip: str, revision: int, user: str, centre: float) -> dict:
    """Hold the square at one position for every shot of the clip. The proposal needs approving again."""
    c = _checked(db, p, clip, revision)
    if isinstance(centre, bool) or not 0 <= float(centre) <= 1:
        raise StudioError("the position must be between 0 (left) and 1 (right)")

    def change(item):
        if item["id"] != clip:
            return None
        shots = [{**s, "keys": [[s["start"], float(centre)], [s["end"], float(centre)]], "manual": True, "note": "Set by hand."}
                 for s in item["reframe"]["shots"]]
        moved = {k: v for k, v in item["reframe"].items() if k not in ("approved_by", "approved_at")}
        return {**moved, "state": "proposed", "shots": shots}
    save(db, p, user, change)
    return view(db, p)


def picture(db: Session, p: Project, clip: str, shot: int, at: float | None, centre: float | None) -> bytes:
    """One picture of a shot's decision (or of a position being tried): the frame, the window, and what the window shows."""
    c = clip_of(timeline.current(db, p), clip)
    r = c.get("reframe")
    if not r or not 0 <= shot < len(r["shots"]):
        raise StudioError("no such shot")
    s = r["shots"][shot]
    t = min(max(at if at is not None else (s["start"] + s["end"]) / 2, s["start"]), s["end"] - 0.01)
    here = reframe.centre_at(s["keys"], t) if centre is None else min(max(centre, 0.0), 1.0)
    asset, window = db.get(Asset, c["asset_id"]), r["window"]
    db.close()          # a picture takes seconds: give the connection back first, or a page of them starves every other request
    with _drawing, tempfile.TemporaryDirectory() as tmp:
        return reframe.preview(source_file(asset, Path(tmp)), t, here, window)
