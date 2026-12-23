"""Clipping: short captioned videos cut from one long video of the owner's.

The speech is transcribed on this server with a time for every word. Claude (or the owner) picks the passages. Each
passage becomes a story of its own with a one-clip timeline, so editing, rendering, approval and publishing are the same
as for any other video. The long file is shared, never copied or changed.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from . import branding_service, captions, formats, media, options, timeline, workflow
from .errors import StudioError
from .models import Asset, Project
from .queue import enqueue
from .storage import storage

MIN_SECONDS, MAX_SECONDS, MOST = 5.0, 90.0, 10
PAUSE = 0.7             # a silence this long ends a sentence
LINE = 14.0             # and a sentence is split if it runs longer than this
OUT_W, OUT_H = 1080, 1920
SHAPES = ("9:16", "1:1")     # a reel, or a square
PART = 600              # seconds of sound transcribed at a time, so memory stays flat and a retry keeps what is done
SPILL = 5               # each part hears a little past its end, so no word is cut in half
SAMPLE = 0.5            # seconds between the frames looked at for faces


# ---- the words -----------------------------------------------------------------------------------------------------

def words_key(asset_id: int) -> str:
    return f"rf/speech/{asset_id}.json"


def source(db: Session, asset_id: int) -> Asset:
    """A video that may be clipped: the owner's own, licensed, or used with the creator's permission."""
    asset, record = workflow.require_usable(db, asset_id)
    if asset.kind != "footage" or not asset.has_audio or not asset.duration:
        raise StudioError("clipping needs a video with speech in it")
    if record.status == "commentary":
        raise StudioError("that file was added for commentary excerpts. Clips keep its own sound, so they need your own video "
                          "or the creator's permission: import it again with that reason")
    return asset


def read(asset: Asset) -> list[dict] | None:
    """[{"word", "start", "end"}], or None when the speech has not been read yet."""
    if "speech_words" not in (asset.analysis or {}):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        return json.loads(storage().get_to_file(words_key(asset.id), Path(tmp) / "w.json").read_text())


def part_key(asset_id: int, part: int) -> str:
    return f"rf/speech/{asset_id}-part{part}.json"


def transcribe(db: Session, asset: Asset, say, *, allow_silent: bool = False) -> int:
    parts = max(1, math.ceil((asset.duration - SPILL) / PART))
    done = set((asset.analysis or {}).get("speech_parts", []))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        say("Getting the sound", 5)
        src = storage().get_to_file(asset.storage_key, work / f"source{Path(asset.storage_key).suffix}")
        words: list[dict] = []
        for n in range(parts):
            at, saved = n * PART, work / f"part{n}.json"
            if n in done:
                heard = json.loads(storage().get_to_file(part_key(asset.id, n), saved).read_text())
            else:
                sound = work / "part.wav"
                media.ffmpeg("-ss", str(at), "-t", str(PART + SPILL), *media.SAFE, "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(sound))

                def heard_up_to(t: float, at=at):
                    t = min(at + t, asset.duration)
                    say(f"Heard {int(t // 60)} of {int(asset.duration // 60)} minutes", 10 + int(60 * t / asset.duration))

                out = media.transcribe(sound, words=True, progress=heard_up_to)
                if not out["available"]:
                    raise StudioError("speech could not be transcribed on this server: " + out.get("error", "faster-whisper is missing"))
                heard = [{"word": w["word"], "start": round(w["start"] + at, 2), "end": round(w["end"] + at, 2)}
                         for s in out["segments"] for w in s.get("words", []) if n == parts - 1 or w["start"] < PART]
                saved.write_text(json.dumps(heard))
                storage().put_file(part_key(asset.id, n), saved, "application/json")
                done.add(n)
                asset.analysis = {**(asset.analysis or {}), "speech_parts": sorted(done)}
                db.commit()
            words += [w for w in heard if not words or w["start"] >= words[-1]["end"] - 0.1]
        if not words and not allow_silent:
            raise StudioError("no speech was heard in that video")
        (work / "w.json").write_text(json.dumps(words))
        storage().put_file(words_key(asset.id), work / "w.json", "application/json")
    asset.analysis = {**{k: v for k, v in (asset.analysis or {}).items() if k != "speech_parts"}, "speech_words": len(words)}
    db.commit()
    for n in range(parts):
        storage().delete(part_key(asset.id, n))
    return len(words)


def sentences(words: list[dict]) -> list[dict]:
    out, line = [], []
    for i, w in enumerate(words):
        line.append(w)
        following = words[i + 1] if i + 1 < len(words) else None
        if (following is None or re.search(r"[.?!]$", w["word"]) or following["start"] - w["end"] >= PAUSE
                or w["end"] - line[0]["start"] >= LINE):
            out.append({"start": line[0]["start"], "end": line[-1]["end"], "text": " ".join(x["word"] for x in line)})
            line = []
    return out


def between(words: list[dict], start: float, end: float) -> list[dict]:
    """The words of a clip, timed from its start. A word cut in half by a trim is left out."""
    return [{"word": w["word"], "start": round(max(w["start"] - start, 0), 2), "end": round(w["end"] - start, 2)}
            for w in words if (w["start"] + w["end"]) / 2 >= start and (w["start"] + w["end"]) / 2 < end]


def bounds(words: list[dict], start: float, end: float, duration: float) -> tuple[float, float]:
    """Widen a chosen passage to whole words, with a breath either side that stops short of the neighbouring words."""
    inside = [i for i, w in enumerate(words) if w["end"] > start and w["start"] < end]
    if not inside:
        raise StudioError(f"nothing is said between {start:.0f} s and {end:.0f} s")
    first, last = inside[0], inside[-1]
    before = words[first - 1]["end"] if first else 0.0
    after = words[last + 1]["start"] if last + 1 < len(words) else duration
    a = max(min(before, words[first]["start"]), words[first]["start"] - 0.2, 0.0)
    b = min(max(after, words[last]["end"]), words[last]["end"] + 0.35, duration)
    return round(a, 2), round(b, 2)


# ---- framing -------------------------------------------------------------------------------------------------------

def faces_in(picture: Path) -> list[tuple[float, float]]:
    """(centre left to right 0..1, width 0..1) of each face found, front on or from the side."""
    import cv2
    image = cv2.imread(str(picture), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return []
    width = image.shape[1]
    found = []
    for name, mirrored in (("haarcascade_frontalface_default", False), ("haarcascade_profileface", False),
                           ("haarcascade_profileface", True)):
        view = cv2.flip(image, 1) if mirrored else image
        finder = cv2.CascadeClassifier(f"{cv2.data.haarcascades}{name}.xml")
        for x, _, w, _ in finder.detectMultiScale(view, scaleFactor=1.1, minNeighbors=6, minSize=(width // 20, width // 20)):
            centre = (x + w / 2) / width
            found.append((1 - centre if mirrored else centre, w / width))
        if found:       # the front-on finder is the reliable one
            break
    return found


def focus_for(centre: float, source_width: int, source_height: int, out: tuple[int, int] = (OUT_W, OUT_H)) -> float:
    """The crop position (0 left, 1 right) that puts a point of the source in the middle of the finished picture."""
    width, height = out
    scaled = source_width * max(width / source_width, height / source_height)
    if scaled - width < 1:
        return 0.5
    return round(min(max((centre * scaled - width / 2) / (scaled - width), 0.0), 1.0), 3)


def moved(focus: float, source_width: int, source_height: int, old: tuple[int, int], new: tuple[int, int]) -> float:
    """The same point of the source kept in the middle when the shape of the video changes."""
    scaled = source_width * max(old[0] / source_width, old[1] / source_height)
    if focus < 0 or scaled - old[0] < 1:      # the whole picture, or nothing was cut off the sides
        return focus
    return focus_for((focus * (scaled - old[0]) + old[0] / 2) / scaled, source_width, source_height, new)


def with_faces_changes(samples: list[tuple[float, list]], least: int = 3) -> list[float]:
    """Times where faces appear or go for good (title cards, pictures), which a fade can hide from shot detection.
    A face missed for a frame or two does not count."""
    seen = [bool(f) for _, f in samples]
    i = 0
    while i < len(seen):
        j = i
        while j < len(seen) and seen[j] == seen[i]:
            j += 1
        if j - i < least and i:
            seen[i:j] = [seen[i - 1]] * (j - i)
        i = j
    return [samples[i][0] for i in range(1, len(seen)) if seen[i] != seen[i - 1]]


def framing(samples: list[tuple[float, list]], cuts: list[float], start: float, end: float,
            source_width: int, source_height: int, out: tuple[int, int] = (OUT_W, OUT_H)) -> dict:
    """How to fit a wide picture into a tall or square one: follow the biggest face shot by shot, and show the whole picture for
    shots without a face (titles, slides) or when the people in it are too far apart to fit. In the track, -1 means the
    whole picture, and only a clip framed "auto" shows it: "crop" stays cropped from start to end."""
    window = out[0] / (source_width * max(out[0] / source_width, out[1] / source_height))     # share of the width kept
    with_faces = [f for _, f in samples if f]
    if window >= 0.95:
        return {"fit": "crop", "focus": 0.5}
    if not with_faces:
        return {"fit": "blur", "focus": 0.5}
    apart = [f for f in with_faces if len(f) > 1 and max(c + w / 2 for c, w in f) - min(c - w / 2 for c, w in f) > window
             and sorted(w for _, w in f)[-2] > 0.6 * max(w for _, w in f)]
    if len(apart) > len(with_faces) / 2:
        return {"fit": "blur", "focus": 0.5}
    marks = sorted(c for c in cuts + with_faces_changes(samples) if start + 0.3 < c < end - 0.3)
    edges = [start]
    for c in marks:
        if c - edges[-1] > 0.3:
            edges.append(c)
    edges.append(end)
    track = []
    for a, b in zip(edges, edges[1:]):
        inside = [f for t, f in samples if a <= t < b]
        centres = [max(f, key=lambda x: x[1])[0] for f in inside if f]
        focus = focus_for(statistics.median(centres), source_width, source_height, out) \
            if centres and len(centres) * 3 >= len(inside) else -1
        if not track or (focus < 0) != (track[-1][1] < 0) or abs(track[-1][1] - focus) > 0.02:
            track.append([round(a, 2), focus])
    followed = next((f for _, f in track if f >= 0), None)
    if followed is None:
        return {"fit": "blur", "focus": 0.5}
    mixed = any(f < 0 for _, f in track)
    return {"fit": "auto" if mixed else "crop", "focus": followed, **({"track": track} if len(track) > 1 else {})}


def look(video: Path, start: float, end: float, work: Path) -> tuple[list, list[float]]:
    """(faces in frames spread through the passage, times where the shot changes)."""
    count = max(1, math.ceil((end - start) / SAMPLE))
    media.ffmpeg("-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", *media.SAFE, "-i", str(video), "-an", "-vf",
                 f"fps={1 / SAMPLE},scale=640:-2", "-frames:v", str(count), "-q:v", "4", str(work / "f%04d.jpg"))
    samples = [(start + i * SAMPLE, faces_in(p)) for i, p in enumerate(sorted(work.glob("f*.jpg")))]
    p = media.ffmpeg("-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", *media.SAFE, "-i", str(video), "-an", "-vf",
                     "scale=320:-2,select='gt(scene,0.3)',showinfo", "-f", "null", "-")
    cuts = [round(start + float(t), 2) for t in re.findall(r"pts_time:([0-9.]+)", p.stderr)]
    return samples, cuts


# ---- making the clips ----------------------------------------------------------------------------------------------

def overrides_of(look_, kind: str) -> dict:
    chosen = (look_ or {}).get(kind)
    return chosen if isinstance(chosen, dict) else {}


def make(db: Session, origin: Project, asset_id: int, wanted: list[dict], user: str) -> list[dict]:
    """One new story for each chosen passage, queued to be framed and rendered. The owner approves each before it can
    be published."""
    asset = source(db, asset_id)
    words = read(asset)
    if words is None:
        raise StudioError("read the speech of that video first")
    if not 1 <= len(wanted) <= MOST:
        raise StudioError(f"make 1 to {MOST} clips at a time")
    chosen = []
    for n, w in enumerate(wanted, 1):
        try:
            start, end = float(w["start"]), float(w["end"])
        except (KeyError, TypeError, ValueError):
            raise StudioError(f"clip {n} needs a start and an end in seconds")
        # exact: cut where the owner put it. silent: a passage chosen for what is seen, not said
        if w.get("exact") or (w.get("silent") and not between(words, start, end)):
            places = 3 if w.get("exact") else 2
            start, end = round(max(start, 0), places), round(min(end, asset.duration), places)
        else:
            start, end = bounds(words, start, end, asset.duration)
        if not MIN_SECONDS <= end - start <= MAX_SECONDS:
            raise StudioError(f"clip {n} is {end - start:.0f} s long: keep each clip between {MIN_SECONDS:.0f} and {MAX_SECONDS:.0f} s")
        title = str(w.get("title") or "").strip()
        if len(title.split()) < 2 or len(title) < 8:      # "OK" or "Sorry" says nothing: say what the clip opens with
            opening = " ".join(x["word"] for x in between(words, start, end)[:8])
            title = f"{title}: {opening}" if title and opening else (title or opening or f"Clip at {start:.0f}s")
        aspect = w.get("aspect") or "9:16"
        if aspect not in SHAPES:
            raise StudioError(f"clip {n}: choose a reel (9:16) or a square (1:1)")
        chosen.append((title[:200], str(w.get("headline") or "").strip()[:80], start, end, w.get("look"), w.get("hook"), aspect,
                       w.get("render", True), (float(w["start"]), float(w["end"]))))
    out = []
    for title, headline, start, end, look_, hook, aspect, then_render, asked in chosen:
        p = workflow.create_project(db, title, f"Clip of {asset.title} from {start:.0f}s to {end:.0f}s",
                                    content_format=origin.content_format, channel=origin.channel, aspect=aspect)
        # a clip ends on its own last line, with no end card, and its thumbnail needs no title over its own captions
        p.edit = {"max_seconds": 120, "outro_text": "", "thumbnail_title": False, "framed": True}
        workflow.link_asset(db, p.id, asset.id)
        db.commit()
        kit = branding_service.suggested(db, origin.channel)         # the channel's own branding kit, when it has one
        if kit:
            branding_service.apply(db, p, kit, user)
        # always a full look: without one, subtitles fall back to the much larger narration style
        saved = captions.default_style(options.get(db, "clip_style"))          # the owner's own starting look, then this clip's changes
        look_ = {kind: captions.look(kind, {**saved[kind], **overrides_of(look_, kind)}) for kind in captions.LOOKS}
        clip = {"id": "clip1", "asset_id": asset.id, "in": start, "out": end, "scene": None, "sound": True,
                "text": headline, "fit": "crop"}
        timeline.save(db, p, {"clips": [clip], "muted": [], "captions": True, "look": look_, "hook": hook}, 0, user)
        job = enqueue(db, "frame", project_id=p.id, payload={"user": user, "render": then_render})
        workflow.log(db, origin.id, f"Made a clip: {title}")
        origin.research = {**(origin.research or {}), "clips": (origin.research or {}).get("clips", []) + [p.id]}
        db.commit()
        moved = abs(asked[0] - start) > 0.05 or abs(asked[1] - end) > 0.05
        out.append({"story_id": p.id, "title": title, "start": start, "end": end, "job_id": job.id, "requested": list(asked),
                    **({"moved": True, "note": f"Asked for {asked[0]}-{asked[1]} s; cut at {start}-{end} s so it starts and ends on whole "
                        "sentences. Ask with exact true to cut exactly where you say."} if moved else {})})
    return out


def frame(db: Session, p: Project, user: str, say, *, then_render: bool = True) -> dict:
    """Find the faces and set the framing; then queue the ordinary render, unless it is for the owner to edit first."""
    data = timeline.current(db, p)
    before = {c["id"]: (c.get("fit"), c.get("focus")) for c in data["clips"]}
    found = {}
    for n, c in enumerate(data["clips"]):
        asset = db.get(Asset, c["asset_id"])
        say(f"Finding faces in clip {n + 1}", 20)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            src = storage().get_to_file(asset.storage_key, work / f"source{Path(asset.storage_key).suffix}")
            samples, cuts = look(src, c["in"], c["out"], work)
        found[c["id"], c["in"], c["out"]] = framing(samples, cuts, c["in"], c["out"], asset.width or OUT_W,
                                                    asset.height or OUT_H, formats.ASPECTS[p.aspect])
    db.expire_all()      # finding faces takes a while: keep whatever was edited in the meantime
    data = timeline.current(db, p)
    chosen = data.get("fit") or (p.edit or {}).get("fit")      # a framing the owner chose is never replaced
    clips = [c if chosen or (c.get("fit"), c.get("focus")) != before.get(c["id"])
             else {**c, **found.get((c["id"], c["in"], c["out"]), {})} for c in data["clips"]]
    timeline.save(db, p, {**data, "clips": clips},
                  timeline.revision(db, p), user)
    say("Framed", 90)
    return {"render_job_id": workflow.request_render(db, p).id} if then_render else {}
