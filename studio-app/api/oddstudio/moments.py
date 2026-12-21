"""Moments: a long video is cut into its shots, and the owner picks the ones worth watching.

Films come from the Internet Archive's feature films that are marked public domain. The mark is the uploader's word, so
the owner confirms having checked it, and the soundtrack is removed: the music on an online copy is often newer than the
film and not covered by the mark. A long video the owner imported can be cut the same way, with its sound kept.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from sqlalchemy.orm import Session

from . import assets, discovery, media, net, rights, timeline, workflow
from .agents import writer
from .config import get_settings
from .errors import StudioError
from .models import Asset, Project
from .storage import storage

SEARCH = "https://archive.org/advancedsearch.php"
FILMS = "collection:feature_films AND licenseurl:*publicdomain*"
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,150}$")
UNFIT = re.compile(r"\b(nudist\w*|nudie|sexploitation|concentration camps?|holocaust|atrocit\w+)\b|\bsex\b", re.I)
LONG = 60.0                     # a video at least this long is worth cutting up
FPS, W, H = 6, 48, 36           # the tiny grey copy the cuts are found in
MIN_SHOT, MAX_SHOTS = 2.0, 800


def films(http, query: str) -> list[dict]:
    words = " AND ".join(re.findall(r"[A-Za-z0-9]+", query)[:5])
    q = FILMS + (f" AND (title:({words}) OR subject:({words}))" if words else "")
    data = net.get_json(http, SEARCH, params={"q": q, "fl[]": ["identifier", "title", "year", "subject", "description", "downloads"], "rows": 32,
                                             "sort[]": "downloads desc", "output": "json"})
    return [{"identifier": d["identifier"], "title": str(d.get("title") or d["identifier"])[:200], "year": str(d.get("year") or "")[:4],
             "thumbnail_url": f"https://archive.org/services/img/{quote(d['identifier'])}",
             "page_url": f"https://archive.org/details/{quote(d['identifier'])}"}
            for d in data.get("response", {}).get("docs", []) if IDENTIFIER.match(str(d.get("identifier", "")))
            and not discovery.unsafe(*(str(d.get(k) or "") for k in ("title", "subject", "description")))
            and not UNFIT.search(f"{d.get('title', '')} {d.get('subject', '')}")][:24]


def film_file(meta: dict, limit: int) -> tuple[dict, dict]:
    """The item's description and the best MP4 that fits. Refuses anything that is not a public-domain feature film."""
    about = meta.get("metadata", {})
    collections = about.get("collection", [])
    if "feature_films" not in ([collections] if isinstance(collections, str) else collections) \
            or "publicdomain" not in str(about.get("licenseurl", "")) or about.get("access-restricted-item") in ("true", True):
        raise StudioError("that is not a freely available public-domain feature film")
    videos = [f for f in meta.get("files", []) if str(f.get("name", "")).lower().endswith(".mp4") and f.get("private") != "true"
              and int(f.get("size") or 0) <= limit]
    if not videos:
        raise StudioError(f"no copy of this film is under {limit >> 20} MB: choose another copy of it")
    return about, max(videos, key=lambda f: int(f.get("size") or 0))


def fetch_film(db: Session, project: Project, identifier: str, user: str, say) -> Asset:
    if not IDENTIFIER.match(identifier):
        raise StudioError("that is not a film identifier")
    limit = get_settings().max_upload_bytes
    with tempfile.TemporaryDirectory() as tmp, net.client(timeout=60) as http:
        about, video = film_file(net.get_json(http, f"https://archive.org/metadata/{quote(identifier)}"), limit)
        raw, silent = Path(tmp) / "film.mp4", Path(tmp) / "silent.mp4"
        last = [0]

        def progress(done, total):
            pct = 2 + int(58 * done / total) if total else 30
            if pct - last[0] >= 2:
                last[0] = pct
                say(f"Downloading the film: {done >> 20} MB", pct)

        say("Downloading the film", 2)
        net.download(f"https://archive.org/download/{quote(identifier)}/{quote(video['name'])}", raw, limit, progress)
        say("Removing the soundtrack", 62)
        media.ffmpeg(*media.SAFE, "-i", str(raw), "-map", "0:v:0", "-an", "-c", "copy", str(silent))
        title = str(about.get("title") or identifier)[:300]
        creator = about.get("creator") or about.get("director") or ""
        creator = ", ".join(creator) if isinstance(creator, list) else str(creator)
        page, licence = f"https://archive.org/details/{quote(identifier)}", str(about.get("licenseurl", ""))
        record = workflow.make_rights(
            status="licensed", confirmed_by=user, provider="internet_archive", source_url=page, creator=creator, title=title,
            license_name="Public domain (uploader's mark)", license_url=licence,
            assessment=rights.assess("manual", "Public domain", licence, creator),
            restrictions="Marked public domain by its uploader: check it for the countries you publish in. Soundtrack removed.")
        asset = assets.store(db, silent, kind="footage", title=title, record=record,
                             metadata={"film": identifier, "page": page})
    workflow.link_asset(db, project.id, asset.id)
    workflow.log(db, project.id, f"Added a film to cut: {asset.title}")
    db.commit()
    return asset


def changes(path: Path) -> tuple[list[float], list[int]]:
    """For each of FPS pictures a second: how much it differs from the one before, and how light it is. One streamed
    decode of a tiny grey copy."""
    args = [get_settings().ffmpeg, "-nostdin", "-v", "error", *media.SAFE, "-i", str(path), "-an", "-vf",
            f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "pipe:1"]
    diffs, light, prev = [], [], None
    with subprocess.Popen(args, stdout=subprocess.PIPE) as p:
        while len(picture := p.stdout.read(W * H)) == W * H:
            light.append(sum(picture) // len(picture))
            diffs.append(0 if prev is None else sum(abs(a - b) for a, b in zip(picture, prev)) / len(picture))
            prev = picture
    if p.returncode or not diffs:
        raise StudioError("the video could not be read")
    return diffs, light


def jumps(diffs: list[float]) -> list[int]:
    return [i for i in range(1, len(diffs)) if diffs[i] > 22 and diffs[i] > 2 * (diffs[i - 1] + 1)]


def shots_of(path: Path) -> list[dict]:
    """Where the picture jumps is a cut; how much it changes within a shot is its movement."""
    diffs, light = changes(path)
    cuts = [0] + jumps(diffs) + [len(diffs)]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if (b - a) / FPS < MIN_SHOT or sum(light[a:b]) / (b - a) < 20:      # too short to use, or a black title card
            continue
        inside = sorted(diffs[a + 1:b])
        inside = inside[:max(1, int(len(inside) * .95))] or [0]
        out.append({"start": round(a / FPS, 2), "end": round(b / FPS, 2), "move": round(sum(inside) / len(inside), 1)})
    if len(out) > MAX_SHOTS:            # the longest are kept, in film order
        out = sorted(sorted(out, key=lambda s: s["start"] - s["end"])[:MAX_SHOTS], key=lambda s: s["start"])
    return out


def index_key(asset_id: int) -> str:
    return f"rf/shots/{asset_id}/index.json"


def cut(db: Session, asset: Asset, say) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        say("Finding the shots", 65)
        src = storage().get_to_file(asset.storage_key, work / f"source{Path(asset.storage_key).suffix}")
        shots = shots_of(src)
        say(f"Making pictures of {len(shots)} shots", 80)
        token = uuid.uuid4().hex[:8]

        def picture(n_shot):
            n, shot = n_shot
            made = media.frame(src, shot["start"] + (shot["end"] - shot["start"]) * .5, work / f"{n}.jpg", 240)
            shot.update(n=n, picture=f"rf/shots/{asset.id}/{token}-{n}.jpg")
            storage().put_file(shot["picture"], made, "image/jpeg")

        with ThreadPoolExecutor(2) as pool:
            for done, _ in enumerate(pool.map(picture, enumerate(shots))):
                if done % 50 == 49:
                    say(f"{done + 1} pictures", 80 + 19 * done // len(shots))
        (work / "index.json").write_text(json.dumps(shots))
        storage().put_file(index_key(asset.id), work / "index.json", "application/json")
    asset.analysis = {**(asset.analysis or {}), "shot_count": len(shots)}
    db.commit()
    return len(shots)


def read(asset: Asset) -> list[dict] | None:
    if "shot_count" not in (asset.analysis or {}):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        return json.loads(storage().get_to_file(index_key(asset.id), Path(tmp) / "i.json").read_text())


def long_videos(db: Session, project: Project) -> list[Asset]:
    return [a for a in writer.footage(db, project) if (a.duration or 0) >= LONG]


def add(db: Session, project: Project, asset_id: int, numbers: list[int], user: str) -> int:
    """The picked shots go to the end of the timeline, in the order they were picked."""
    asset = next((a for a in long_videos(db, project) if a.id == asset_id), None)
    shots = asset and read(asset)
    if not shots:
        raise StudioError("cut that video into shots first")
    if not numbers or any(n < 0 or n >= len(shots) for n in numbers):
        raise StudioError("pick shots from the list")
    data = timeline.current(db, project)
    longest = timeline.EXCERPT_MAX if timeline.excerpts(db, {asset.id}) else 30
    new = [{"id": f"m{uuid.uuid4().hex[:10]}", "asset_id": asset.id, "in": shots[n]["start"],
            "out": min(shots[n]["end"], shots[n]["start"] + longest), "scene": None} for n in numbers]
    timeline.save(db, project, {**data, "clips": data["clips"] + new}, timeline.revision(db, project), user)
    workflow.refresh_status(db, project)
    db.commit()
    return len(new)
