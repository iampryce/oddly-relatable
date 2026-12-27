"""The Movie & Entertainment Clipper: find long videos, keep a library of the imported ones, and suggest moments.

It adds no second pipeline. An imported video is a media asset with a rights record like any other; it has a "source"
story to hang its jobs on; a chosen moment becomes a story with a one-clip timeline (clips.make), which the video editor
opens, renders and publishes as usual.
"""
from __future__ import annotations

import json
import logging
import re
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from sqlalchemy.orm import Session

from . import audio_events, clips, detect, discovery, media, moments, net, providers, rights, workflow
from .agents import research, writer
from .errors import StudioError
from .models import (Asset, Candidate, Job, Project, ProjectAsset, Publication, Render, ResearchSession, RightsRecord,
                     ScriptRevision, Timeline, TimelineRevision, now)
from .providers import Hit
from .providers.base import number, plain
from .queue import enqueue
from .storage import storage

log = logging.getLogger(__name__)

# Sources that hold long entertainment video. To add one: a Provider with a search_long method, and its key here.
SOURCES = ("internet_archive", "youtube", "dailymotion", "wikimedia")
CATEGORIES = {"any": "", "movie": "full movie", "sitcom": "sitcom episode", "comedy": "comedy show", "nollywood": "nollywood movie",
              "hollywood": "hollywood movie", "romance": "romance movie", "action": "action movie", "drama": "drama",
              "interview": "interview", "reality": "reality show episode"}
SCENES = {"": "", "funny_argument": "funny argument", "emotional": "emotional reaction", "romantic": "romantic moment",
          "dramatic": "dramatic dialogue", "comedy": "comedy", "fight": "fight scene"}
FIELDS = ("title", "person", "genre")


# ---- finding videos ------------------------------------------------------------------------------------------------

def query_for(text: str, category: str, scene: str) -> str:
    if category not in CATEGORIES or scene not in SCENES:
        raise StudioError("choose a type and a scene from the list")
    words = " ".join(x for x in (text.strip()[:100], CATEGORIES[category], SCENES[scene]) if x)
    if not words:
        raise StudioError("type a title, a name or a genre, or choose a type of video")
    return words


def search(db: Session, text: str, *, field: str = "title", category: str = "any", scene: str = "",
           full_length: bool = True, limit: int = 12) -> dict:
    """Long videos from every set-up source. Nothing is downloaded and nothing is ruled out by its licence."""
    if field not in FIELDS:
        raise StudioError("search by title, person or genre")
    query = query_for(text, category, scene)
    chosen = [providers.ALL[k] for k in SOURCES if providers.ALL[k].configured()]
    hits, errors = [], {}
    with net.client() as http:
        for provider in chosen:
            try:
                hits += provider.search_long(http, query, limit, field=field, text=text.strip(), full_length=full_length)
            except StudioError as e:
                errors[provider.key] = str(e)
            except Exception as e:      # one broken source must not lose the others' results
                errors[provider.key] = f"{type(e).__name__}: {e}"[:200]
    db.query(Candidate).filter(Candidate.project_id.is_(None), Candidate.status == "found").delete()
    found = []
    for h in hits:
        if not h.source_url or discovery.unsafe(h.title, h.description, h.tags, h.creator, h.external_id):
            continue
        found.append(remember(db, h, "found"))
    db.commit()
    return {"query": query, "results": [c.id for c in found], "errors": errors,
            "not_set_up": [providers.ALL[k].name for k in SOURCES if not providers.ALL[k].configured()]}


def remember(db: Session, h: Hit, status: str) -> Candidate:
    """A search result or pasted address, kept without a story until it is saved or imported."""
    c = db.query(Candidate).filter(Candidate.project_id.is_(None), Candidate.provider == h.provider,
                                   Candidate.external_id == h.external_id).first()
    if c is None:
        c = Candidate(provider=h.provider, external_id=h.external_id, status=status)
        db.add(c)
    for name in ("title", "description", "creator", "source_url", "download_url", "thumbnail_url", "preview_url", "duration",
                 "width", "height", "license_name", "license_url"):
        setattr(c, name, getattr(h, name))
    c.title, c.creator = (h.title or "")[:500], (h.creator or "")[:300]
    c.rights = rights.assess(h.provider, h.license_name, h.license_url, h.creator, h.title)
    if status == "saved":
        c.status = "saved"
    db.flush()
    return c


def loose(db: Session, cid: int) -> Candidate:
    c = db.get(Candidate, cid)
    if c is None or c.project_id is not None or c.status not in ("found", "saved"):
        raise StudioError("that video is no longer in the list: search again")
    return c


def save(db: Session, cid: int, keep: bool) -> None:
    c = loose(db, cid)
    c.status = "saved" if keep else "found"
    db.commit()


def saved(db: Session) -> list[Candidate]:
    return db.query(Candidate).filter(Candidate.project_id.is_(None), Candidate.status == "saved").order_by(Candidate.id.desc()).all()


def look_up(db: Session, address: str) -> Candidate:
    """The video behind a pasted address, from a source the studio knows."""
    u = urlsplit(address.strip())
    host, path = (u.hostname or "").lower().removeprefix("www.").removeprefix("m."), unquote(u.path)
    with net.client() as http:
        if host == "archive.org" and (m := re.match(r"/(?:details|embed)/([A-Za-z0-9_.\-]{1,150})", path)):
            hit = archive_item(http, m.group(1))
        elif host == "commons.wikimedia.org" and (m := re.match(r"/wiki/(File:.+)", path)):
            hit = commons_file(http, m.group(1))
        elif host in ("youtube.com", "youtu.be"):
            ident = path.strip("/") if host == "youtu.be" else (parse_qs(u.query).get("v") or [path.rsplit("/", 1)[-1]])[0]
            if not re.fullmatch(r"[A-Za-z0-9_\-]{6,20}", ident):
                raise StudioError("that is not the address of one YouTube video")
            hit = Hit(provider="youtube", external_id=ident, title=f"YouTube video {ident}",
                      source_url=f"https://www.youtube.com/watch?v={ident}", preview_url=f"https://www.youtube-nocookie.com/embed/{ident}",
                      thumbnail_url=f"https://i.ytimg.com/vi/{ident}/hqdefault.jpg")
        elif host in ("dailymotion.com", "dai.ly") and (m := re.match(r"/(?:video/)?([A-Za-z0-9]{4,20})", path)):
            d = net.get_json(http, f"https://api.dailymotion.com/video/{m.group(1)}",
                             params={"fields": "id,title,duration,owner.screenname,url,thumbnail_480_url"})
            hit = Hit(provider="dailymotion", external_id=d["id"], title=plain(d.get("title"), 500), source_url=d["url"],
                      creator=d.get("owner.screenname", ""), thumbnail_url=d.get("thumbnail_480_url", ""), duration=d.get("duration"))
        else:
            raise StudioError("that address is not one the studio can read. Paste a video page from archive.org, Wikimedia "
                              "Commons, YouTube or Dailymotion, or upload the video file")
    c = remember(db, hit, "saved")
    db.commit()
    return c


def archive_item(http, ident: str) -> Hit:
    meta = net.get_json(http, f"https://archive.org/metadata/{ident}")
    about = meta.get("metadata")
    if not about:
        raise StudioError("the Internet Archive has no item with that name")
    lengths = [n for f in meta.get("files", []) if (n := number(f.get("length")))]
    return Hit(provider="internet_archive", external_id=ident, title=plain(about.get("title") or ident, 500),
               source_url=f"https://archive.org/details/{ident}", description=plain(about.get("description")),
               creator=plain(about.get("creator"), 300), license_url=str(about.get("licenseurl", "")),
               thumbnail_url=f"https://archive.org/services/img/{ident}", preview_url=f"https://archive.org/embed/{ident}",
               duration=max(lengths, default=None), tags=plain(about.get("subject"), 500))


def commons_file(http, title: str) -> Hit:
    from .providers.wikimedia import ask, hit_from
    data = ask(http, {"action": "query", "format": "json", "titles": title, "prop": "videoinfo",
                      "viprop": "url|size|extmetadata|mime|derivatives", "viurlwidth": 640})
    for page in data.get("query", {}).get("pages", {}).values():
        if hit := hit_from(page):
            return hit
    raise StudioError("Wikimedia Commons has no video at that address")


# ---- importing and the library -------------------------------------------------------------------------------------

def new_source(db: Session, title: str, channel: str = "") -> Project:
    """The story an imported video lives in: it holds the upload, the jobs and the list of clips made from it."""
    p = workflow.create_project(db, title.strip() or "Entertainment video", content_format="storytelling", channel=channel)
    p.research = {"clipper": True}
    db.commit()
    return p


def is_source(p: Project) -> bool:
    return bool((p.research or {}).get("clipper"))


def source_project(db: Session, pid: int) -> Project:
    p = workflow.project(db, pid)
    if not is_source(p):
        raise StudioError("that is not a video in the clipper library")
    return p


def video_of(db: Session, p: Project) -> Asset | None:
    return next((a for a in writer.footage(db, p) if a.kind == "footage" and a.duration), None)


def import_found(db: Session, cid: int, user: str, *, checked_source: bool) -> dict:
    """Download a video whose licence allows it (the usual gate: workflow.approve_candidate), then analyse it."""
    c = loose(db, cid)
    provider = providers.ALL[c.provider]
    gate = rights.acquisition(provider.name, provider.downloads, c.rights, c.license_name, False)
    if gate["blocked"]:
        raise StudioError(f"Cannot be imported. {gate['why']} {gate['to_resolve']}")
    p = new_source(db, c.title)
    c.project_id = p.id
    job = workflow.approve_candidate(db, c.id, user, checked_source=True, then={"analyse": True})
    return {"story_id": p.id, "job_id": job.id}


def request_analysis(db: Session, p: Project) -> Job:
    asset = video_of(db, p)
    if asset is None:
        raise StudioError("import a video first")
    clips.source(db, asset.id)
    return enqueue(db, "moments", project_id=p.id, payload={"asset_id": asset.id})


def add_existing(db: Session, asset_id: int) -> Project:
    """A long video already in the footage library, brought into the clipper without copying it."""
    asset = clips.source(db, asset_id)
    for p in db.query(Project).join(ProjectAsset, ProjectAsset.project_id == Project.id).filter(ProjectAsset.asset_id == asset_id):
        if is_source(p):
            return p
    p = new_source(db, asset.title)
    workflow.link_asset(db, p.id, asset.id)
    db.commit()
    return p


def made_from(db: Session, p: Project) -> list[Project]:
    return [c for sid in reversed((p.research or {}).get("clips", [])) if (c := db.get(Project, sid)) is not None]


def status_of(db: Session, p: Project, asset: Asset | None) -> dict:
    job = db.query(Job).filter(Job.project_id == p.id, Job.kind.in_(["moments", "acquire"])).order_by(Job.id.desc()).first()
    info = (asset.analysis or {}) if asset else {}
    if job and job.status in ("queued", "running", "cancelling", "failed", "cancelled"):
        state = {"queued": "waiting", "running": "importing" if job.kind == "acquire" else "analysing"}.get(job.status, job.status)
    else:
        state = "ready" if info.get("clipper") else "imported" if asset else "waiting for a file"
    return {"state": state, "transcript": "ready" if "speech_words" in info else "partly read" if info.get("speech_parts") else "not yet",
            "suggestions": info.get("clipper", {}).get("suggestions", 0), "job": job}


# ---- analysis and suggestions --------------------------------------------------------------------------------------

def _key(asset_id: int, name: str) -> str:
    return f"rf/clipper/{asset_id}/{name}.json"


def _load(asset: Asset, name: str):
    with tempfile.TemporaryDirectory() as tmp:
        return json.loads(storage().get_to_file(_key(asset.id, name), Path(tmp) / "x.json").read_text())


def _store(asset: Asset, name: str, value) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "x.json"
        path.write_text(json.dumps(value))
        storage().put_file(_key(asset.id, name), path, "application/json")


def has_sound_events(asset: Asset) -> bool:
    """Whether laughter, applause and the like were looked for in this video's sound (videos analysed earlier lack it)."""
    try:
        return "audio" in _load(asset, "signals")
    except Exception:
        return False


def read_suggestions(asset: Asset) -> list[dict]:
    return _load(asset, "suggestions") if "clipper" in (asset.analysis or {}) else []


def state_of(s: dict) -> str:
    """new, reviewing, kept or rejected. Suggestions saved before the review stage said used or dismissed."""
    return {"used": "kept", "dismissed": "rejected"}.get(s["status"], s["status"])


@contextmanager
def writing(db: Session, asset: Asset):
    """The saved suggestions, held so that nobody else's change is lost, and saved on the way out."""
    db.refresh(asset, with_for_update=True)
    try:
        items = read_suggestions(asset)
        yield items
    except BaseException:
        db.rollback()
        raise
    _write_suggestions(db, asset, items)


def _write_suggestions(db: Session, asset: Asset, items: list[dict]) -> None:
    _store(asset, "suggestions", items)
    asset.analysis = {**(asset.analysis or {}), "clipper": {"suggestions": sum(state_of(s) != "rejected" for s in items),
                                                            "updated": now().isoformat()}}
    db.commit()


def analyse(db: Session, asset: Asset, say) -> int:
    """Words, loudness and picture changes for the whole video, then the first suggestions. What is already done is kept."""
    if clips.read(asset) is None:
        clips.transcribe(db, asset, say, allow_silent=True)
    if "signals" not in (asset.analysis or {}):
        with tempfile.TemporaryDirectory() as tmp:
            src = storage().get_to_file(asset.storage_key, Path(tmp) / f"source{Path(asset.storage_key).suffix}")
            say("Listening for loud moments", 72)
            loud = media.loudness(src) if asset.has_audio else []
            say("Looking for scene changes and action", 80)
            diffs, _ = moments.changes(src)
        cuts = moments.jumps(diffs)
        jumped = set(cuts)
        motion = []
        for a in range(0, len(diffs), moments.FPS):       # movement inside shots, second by second
            inside = [d for i, d in enumerate(diffs[a:a + moments.FPS], a) if i not in jumped]
            motion.append(round(sum(inside) / len(inside), 1) if inside else 0.0)
        _store(asset, "signals", {"loud": loud, "loud_step": 0.5, "motion": motion, "cuts": [round(i / moments.FPS, 2) for i in cuts]})
        asset.analysis = {**(asset.analysis or {}), "signals": True}
        db.commit()
    signals = _load(asset, "signals")
    if "audio" not in signals:       # videos analysed before this existed get it the next time they are analysed
        try:
            with tempfile.TemporaryDirectory() as tmp:
                src = storage().get_to_file(asset.storage_key, Path(tmp) / f"source{Path(asset.storage_key).suffix}")
                say("Listening for laughter and reactions", 88)
                signals["audio"] = audio_events.analyse(src) if asset.has_audio else {"step": audio_events.STEP}
            _store(asset, "signals", signals)
            db.commit()
        except Exception:       # a bonus signal: the moments are still found without it, and it is tried again next time
            log.exception("sound analysis failed for asset %s", asset.id)
    say("Choosing moments", 95)
    existing = read_suggestions(asset)
    if not existing:
        more(db, asset)
    return len(read_suggestions(asset))


def more(db: Session, asset: Asset, *, shortest: float | None = None, longest: float | None = None) -> list[dict]:
    """Further moments that are not already suggested (dismissed ones are not offered again)."""
    if "signals" not in (asset.analysis or {}):
        raise StudioError("analyse the video first")
    lengths = detect.LENGTHS
    if shortest is not None or longest is not None:
        a, b = shortest or clips.MIN_SECONDS, longest or clips.MAX_SECONDS
        if not clips.MIN_SECONDS <= a < b <= clips.MAX_SECONDS:
            raise StudioError(f"choose lengths between {clips.MIN_SECONDS:.0f} and {clips.MAX_SECONDS:.0f} s")
        lengths = ((a, b),)
    words = clips.read(asset) or []
    signals = _load(asset, "signals")
    with writing(db, asset) as items:
        found = detect.find(clips.sentences(words), signals, asset.duration, lengths=lengths,
                            taken=[(x["start"], x["end"]) for x in items], each=detect.EACH if len(lengths) > 1 else 8)
        new = [{**f, "id": uuid.uuid4().hex[:10], "source": "studio", "status": "new", "story_id": None} for f in found]
        items += new
    return new


def suggest(db: Session, asset: Asset, wanted: list[dict]) -> list[dict]:
    """Moments chosen by someone who read the transcript (Claude, or the owner), kept beside the studio's own."""
    words = clips.read(asset)
    if words is None:
        raise StudioError("analyse the video first")
    new = []
    kept = [s for s in read_suggestions(asset) if state_of(s) != "rejected"]
    for n, w in enumerate(wanted, 1):
        start, end = clips.bounds(words, float(w["start"]), float(w["end"]), asset.duration)
        if not clips.MIN_SECONDS <= end - start <= clips.MAX_SECONDS:
            raise StudioError(f"moment {n} is {end - start:.0f} s long: keep it between {clips.MIN_SECONDS:.0f} and {clips.MAX_SECONDS:.0f} s")
        if any(_overlap(start, end, s["start"], s["end"]) >= 0.6 for s in kept + new):
            continue        # the same moment is already listed
        said = " ".join(x["word"] for x in clips.between(words, start, end))
        new.append({"id": uuid.uuid4().hex[:10], "source": w.get("source", "claude"), "status": "new", "story_id": None,
                    "start": start, "end": end, "score": 0.0, "kind": w.get("kind") if w.get("kind") in detect.KINDS else "talk",
                    "title": str(w.get("title") or said[:80]).strip()[:100], "description": str(w.get("description") or "").strip()[:300],
                    "reason": str(w.get("reason") or "").strip()[:300], "transcript": said[:2000],
                    "caption": str(w.get("caption") or "").strip()[:80]})
    with writing(db, asset) as items:
        items += new
    return new


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    """How much of the shorter of two passages lies inside the other, 0 to 1."""
    both = min(a1, b1) - max(a0, b0)
    return max(both, 0.0) / (min(a1 - a0, b1 - b0) or 1.0)


def _published(db: Session, p: Project) -> bool:
    return bool(db.query(Publication).filter_by(project_id=p.id).count())


def _idle(db: Session, stories: list[Project]) -> None:
    if db.query(Job).filter(Job.project_id.in_([p.id for p in stories]), Job.status.in_(("running", "cancelling"))).count():
        raise StudioError("something is still being made from it: cancel that or wait for it to finish, then delete")


def _erase(db: Session, p: Project) -> list[str]:
    """Delete a story's rows and name the rendered files to remove once that is saved."""
    keys = [k for r in db.query(Render).filter_by(project_id=p.id) for k in (r.video_key, r.thumbnail_key) if k]
    db.query(ProjectAsset).filter_by(project_id=p.id).delete()
    for model in (Candidate, Render, Job, ResearchSession, ScriptRevision, Timeline, TimelineRevision):
        db.query(model).filter_by(project_id=p.id).delete()
    db.delete(p)
    db.flush()
    return keys


def delete_clip(db: Session, p: Project) -> None:
    """A clip and its rendered files, for good."""
    if _published(db, p):
        raise StudioError("a published clip is kept as a record and cannot be deleted")
    _idle(db, [p])
    keys = _erase(db, p)
    db.commit()
    for key in keys:
        storage().delete(key)


def delete_video(db: Session, p: Project) -> None:
    """A video and the clips made from it, with their files. A published clip stays, and so does the video file it or any
    other story still uses."""
    if not (p.research or {}).get("clipper"):
        raise StudioError("that is not a video in the clipper")
    clips_ = [c for c in made_from(db, p) if not _published(db, c)]
    _idle(db, [p, *clips_])
    asset = video_of(db, p)
    keys = [k for story in [*clips_, p] for k in _erase(db, story)]
    if asset is not None and not db.query(ProjectAsset).filter_by(asset_id=asset.id).count():
        keys += [k for k in (asset.storage_key, asset.thumbnail_key, _key(asset.id, "suggestions")) if k]
        db.query(RightsRecord).filter_by(asset_id=asset.id).delete()
        db.delete(asset)
    db.commit()
    for key in keys:
        storage().delete(key)
