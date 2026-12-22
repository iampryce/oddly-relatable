"""The speech workflow of one clip: transcribe (a background job), review and edit, cut cues, check, approve.

The transcript belongs to a part of the source file (`src_start`..`src_end`) and every time in it is in seconds of that
file. Approving copies the cues into the clip's subtitle lines with a time for each word; nothing is shown on a video
until then, and the owner is the one who approves."""
from __future__ import annotations

import logging
import math
import tempfile
import time
from pathlib import Path

from sqlalchemy.orm import Session

from .. import media, timeline, workflow
from ..config import get_settings
from ..errors import StudioError
from ..models import Asset, ClipTranscript, Job, Project, now
from ..queue import enqueue
from ..storage import storage
from . import cues as cue_rules, providers, qc, timing

log = logging.getLogger("oddstudio.speech")

CHUNK = 300.0        # seconds of sound heard at once: a long clip is heard in pieces, so memory stays flat
OVERLAP = 3.0        # each piece starts this much earlier, so a word on a boundary is whole in one of them
MIN_SOUND = 0.3
MAX_WORDS = 1500


# ---- reading ------------------------------------------------------------------------------------------------------

def clip_of(db: Session, p: Project, clip_id: str) -> dict:
    c = next((c for c in timeline.current(db, p)["clips"] if c["id"] == clip_id), None)
    if c is None:
        raise StudioError("that clip is not on the timeline")
    return c


def transcript(db: Session, tid: int) -> ClipTranscript:
    tr = db.get(ClipTranscript, tid)
    if tr is None:
        raise StudioError("there is no such transcript")
    return tr


def latest(db: Session, p: Project, clip_id: str) -> ClipTranscript | None:
    return db.query(ClipTranscript).filter_by(project_id=p.id, clip_id=clip_id).order_by(ClipTranscript.id.desc()).first()


def view(tr: ClipTranscript, *, full: bool = True) -> dict:
    """What the API and the review page see. Words are listed with their cue so the page can show both."""
    out = {"id": tr.id, "story_id": tr.project_id, "clip_id": tr.clip_id, "asset_id": tr.asset_id, "status": tr.status,
           "window": [tr.src_start, tr.src_end], "provider": tr.provider, "model": tr.model, "language": tr.language,
           "revision": tr.revision, "job_id": tr.job_id, "error": tr.error, "settings": cue_rules.settings(tr.settings),
           "qc": tr.qc, "approved_by": tr.approved_by, "approved_at": tr.approved_at}
    if full:
        out.update(words=tr.words, unaligned=tr.unaligned, cues=tr.cues)
    return out


def summary(db: Session, p: Project, clip_id: str) -> dict:
    """The state of a clip's subtitles, in the words the renderer uses:
    disabled | unverified (heard words nobody has checked) | pending | review | approved | failed | stale."""
    c = clip_of(db, p, clip_id)
    data = timeline.current(db, p)
    tr = latest(db, p, clip_id)
    mine = c.get("subtitles") or {}
    if data.get("captions") is False or (p.edit or {}).get("captions") is False or not c.get("sound"):
        state = "disabled"
    elif mine.get("state") == "off":
        state = "disabled"
    elif mine.get("state") == "approved" and timeline.subtitle_problems({"clips": [c]}):
        state = "stale"
    elif mine.get("state") in ("approved", "pending", "review"):
        state = mine["state"]
        if state == "pending" and tr and tr.status == "failed":
            state = "failed"
    else:
        state = "unverified"
    return {"clip_id": clip_id, "state": state, "transcript": view(tr, full=False) if tr else None,
            "timeline_version": timeline.version(db, p)}


# ---- changing the clip -------------------------------------------------------------------------------------------

def mark(db: Session, p: Project, clip_id: str, user: str, *, state: dict | None, subs: list | None = None,
         expected: str | None = None) -> None:
    """Save the clip's subtitle state (and lines) without touching anything else on the timeline."""
    if expected and expected != timeline.version(db, p):
        raise StudioError("the timeline has changed since it was read: read it again before approving")
    data, base = timeline.current(db, p), timeline.revision(db, p)
    changed = []
    for c in data["clips"]:
        if c["id"] == clip_id:
            c = {**c, "subtitles": state} if state else {k: v for k, v in c.items() if k != "subtitles"}
            if subs is not None:
                c["subs"] = subs
        changed.append(c)
    timeline.save(db, p, {**data, "clips": changed}, base, user)


# ---- starting ----------------------------------------------------------------------------------------------------

def start(db: Session, p: Project, clip_id: str, user: str, *, language: str | None = None, retry: bool = False) -> ClipTranscript:
    c = clip_of(db, p, clip_id)
    asset, _ = workflow.require_usable(db, c["asset_id"])
    if asset.kind != "footage" or not asset.has_audio:
        raise StudioError("that clip has no sound to transcribe")
    if language is not None and not (isinstance(language, str) and 2 <= len(language) <= 8 and language.isalpha()):
        raise StudioError("the language must be a code such as en, fr or yo, or left out to detect it")
    window = (round(c["in"], 3), round(c["out"], 3))
    old = latest(db, p, clip_id)
    if old and old.status in ("queued", "running"):
        return old                              # already on its way: one job per clip
    if old and not retry and old.status in ("review", "approved") and (old.src_start, old.src_end) == window:
        return old                              # heard already; ask for a retry to hear it again
    tr = ClipTranscript(project_id=p.id, clip_id=clip_id, asset_id=asset.id, src_start=window[0], src_end=window[1],
                        status="queued", provider=get_settings().speech_provider, model=get_settings().speech_model,
                        language=language or "", settings=cue_rules.settings(None))
    db.add(tr)
    db.commit()
    job = enqueue(db, "speech", project_id=p.id, payload={"transcript_id": tr.id, "language": language, "user": user})
    tr.job_id = job.id
    db.commit()
    prior = c.get("subtitles") or {}
    if prior.get("state") != "approved":        # an approved transcript keeps showing until a new one is approved
        mark(db, p, clip_id, user, state={"state": "pending", "transcript_id": tr.id, "window": list(window)})
    return tr


def disable(db: Session, p: Project, clip_id: str, user: str) -> dict:
    """The owner chooses no subtitles on this clip: it is rendered with its own sound only."""
    clip_of(db, p, clip_id)
    mark(db, p, clip_id, user, state={"state": "off"}, subs=[])
    return summary(db, p, clip_id)


# ---- the job -----------------------------------------------------------------------------------------------------

def pieces(duration: float) -> list[tuple[float, float]]:
    """(start, length) of each piece of sound heard at once, each beginning OVERLAP early except the first."""
    if duration <= CHUNK + OVERLAP:
        return [(0.0, duration)]
    out, at = [], 0.0
    while at < duration:
        begin = max(at - OVERLAP, 0.0)
        out.append((begin, min(at + CHUNK, duration) - begin))
        at += CHUNK
    return out


def hear(provider: providers.Provider, audio: Path, duration: float, language: str | None, work: Path, say) -> providers.Heard:
    """Heard clip-relative: one piece at a time. A word belongs to the piece in which its middle falls inside that
    piece's own span, so the overlap never doubles a word."""
    cfg = get_settings()
    deadline = time.monotonic() + cfg.speech_timeout
    merged: providers.Heard | None = None
    spans = pieces(duration)
    for n, (begin, length) in enumerate(spans):
        sound = work / f"piece{n}.wav"
        media.ffmpeg("-ss", f"{begin:.3f}", "-t", f"{length:.3f}", *media.SAFE, "-i", str(audio), "-vn", "-ac", "1", "-ar",
                     "16000", str(sound))
        keep_from = 0.0 if n == 0 else begin + OVERLAP
        keep_to = duration if n == len(spans) - 1 else begin + length
        heard = None
        for attempt in range(cfg.speech_retries + 1):
            try:
                heard = provider.transcribe(sound, language, lambda t, n=n: say(f"Heard {t + begin:.0f} of {duration:.0f} s",
                                            10 + int(80 * (begin + t) / max(duration, 1))), deadline)
                break
            except providers.Timeout:
                raise
            except StudioError as e:                 # the provider is missing or unusable: trying again will not help
                raise
            except Exception as e:                   # a crash in the engine: try again, then say what happened
                log.warning("speech piece %d attempt %d failed: %s", n, attempt + 1, type(e).__name__)
                if attempt == cfg.speech_retries:
                    raise StudioError(f"speech recognition failed after {attempt + 1} tries: {type(e).__name__}: {str(e)[:200]}")
                time.sleep(min(2 ** attempt, 5))
        language = language or heard.language or None      # the first piece decides the language of the rest
        if merged is None:
            merged = providers.Heard(language=heard.language, provider=heard.provider, model=heard.model)
        for s in heard.segments:
            shift = lambda t: t + begin
            if s.words is None:
                if keep_from <= shift((s.start + s.end) / 2) < keep_to:
                    merged.segments.append(providers.Segment(shift(s.start), shift(s.end), s.text, None))
                continue
            kept = [providers.Word(w.text, shift(w.start), shift(w.end), w.confidence, w.speaker) for w in s.words
                    if keep_from <= shift((w.start + w.end) / 2) < keep_to]
            if kept:
                merged.segments.append(providers.Segment(kept[0].start, kept[-1].end, " ".join(w.text for w in kept), kept))
    return merged or providers.Heard(language=language or "")


def run(db: Session, job: Job, say) -> dict:
    """Hear the clip's own sound and keep the words. Fails the job, with a reason, rather than inventing anything."""
    tr = transcript(db, job.payload["transcript_id"])
    tr.status, tr.error = "running", ""
    db.commit()
    p = workflow.project(db, tr.project_id)
    asset = db.get(Asset, tr.asset_id)
    if asset is None:
        raise StudioError("the video was removed")
    cfg = get_settings()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            say("Getting the sound of the clip", 3)
            src = storage().get_to_file(asset.storage_key, work / f"source{Path(asset.storage_key).suffix}")
            length = tr.src_end - tr.src_start
            audio = work / "clip.wav"           # only the clip's own seconds are cut out and heard, never the whole film
            media.ffmpeg("-ss", f"{tr.src_start:.3f}", "-t", f"{length:.3f}", *media.SAFE, "-i", str(src), "-vn", "-ac", "1",
                         "-ar", "16000", str(audio))
            if length < MIN_SOUND:
                raise StudioError("the clip is too short to hold speech")
            provider = providers.get(cfg.speech_provider)
            heard = hear(provider, audio, length, job.payload.get("language"), work, say)
        say("Building the subtitles", 92)
        words, unaligned = [], []
        for s in heard.segments:
            if s.words is None:
                unaligned.append({"start": timing.clip_to_source(s.start, tr.src_start),
                                  "end": timing.clip_to_source(max(s.end, s.start + 0.1), tr.src_start), "text": s.text})
                continue
            for w in s.words:
                words.append({"id": f"w{len(words) + 1}", "text": w.text,
                              "start": timing.clip_to_source(w.start, tr.src_start),
                              "end": timing.clip_to_source(w.end, tr.src_start),
                              "confidence": None if w.confidence is None else round(w.confidence, 3),
                              "speaker": w.speaker, "edited": False})
        if len(words) > MAX_WORDS:
            raise StudioError("that clip has more words than a short clip should hold")
        tr.provider, tr.model, tr.language = heard.provider or cfg.speech_provider, heard.model or cfg.speech_model, heard.language
        tr.words, tr.unaligned = words, unaligned
        rebuild(tr)
        tr.status, tr.revision = "review", tr.revision + 1
        db.commit()
        # structured and free of the words themselves: transcripts can be private
        log.info("speech done transcript=%s clip=%s provider=%s words=%d unaligned=%d qc=%s seconds=%.0f", tr.id, tr.clip_id,
                 tr.provider, len(words), len(unaligned), tr.qc["status"], length)
    except Exception as e:
        db.rollback()
        tr = transcript(db, tr.id)
        stopped = type(e).__name__ == "Cancelled"       # the owner cancelled the job
        tr.status = "cancelled" if stopped else "failed"
        tr.error = "" if stopped else (str(e) if isinstance(e, StudioError) else f"{type(e).__name__}: {e}")[:600]
        db.commit()
        log.warning("speech failed transcript=%s clip=%s reason=%s", tr.id, tr.clip_id, type(e).__name__)
        raise
    c = next((c for c in timeline.current(db, p)["clips"] if c["id"] == tr.clip_id), None)
    if c and (c.get("subtitles") or {}).get("state") != "approved":
        mark(db, p, tr.clip_id, job.payload.get("user", "worker"),
             state={"state": "review", "transcript_id": tr.id, "window": [tr.src_start, tr.src_end]})
    return {"transcript_id": tr.id, "words": len(words), "unaligned": len(unaligned), "qc": tr.qc["status"]}


def rebuild(tr: ClipTranscript) -> None:
    tr.cues = cue_rules.make(tr.words, tr.unaligned, tr.settings)
    check(tr)


def check(tr: ClipTranscript) -> None:
    tr.qc = qc.check(tr.words, tr.unaligned, tr.cues, (tr.src_start, tr.src_end), tr.settings)


# ---- reviewing ---------------------------------------------------------------------------------------------------

def editable(tr: ClipTranscript, revision: int) -> None:
    if tr.status != "review" and tr.status != "approved":
        raise StudioError(f"this transcript is {tr.status}: it can be edited once it has been heard")
    if revision != tr.revision:
        raise StudioError("the transcript was changed elsewhere: reload it and make your edit again")


def reopen(db: Session, tr: ClipTranscript) -> None:
    """Editing an approved transcript sends it back to review: what is on the timeline stays until it is approved again."""
    if tr.status == "approved":
        tr.status, tr.approved_by, tr.approved_at = "review", "", None
        p = workflow.project(db, tr.project_id)
        mark(db, p, tr.clip_id, "speech", state={"state": "review", "transcript_id": tr.id, "window": [tr.src_start, tr.src_end]})


def _number(v, name: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise StudioError(f"{name} must be a number of seconds")
    if not math.isfinite(x):
        raise StudioError(f"{name} must be a number of seconds")
    return round(x, 3)


def edit_words(db: Session, tr: ClipTranscript, revision: int, edits: list[dict]) -> ClipTranscript:
    """Each edit: {id, text?, start?, end?, delete?} changes a word; {after, text, start, end} adds one (after: a word id, or
    null for the beginning); {dismiss_unaligned: index} drops text that could not be timed. Times are seconds of the file."""
    editable(tr, revision)
    if not isinstance(edits, list) or not 1 <= len(edits) <= 500:
        raise StudioError("send between 1 and 500 edits")
    words = [dict(w) for w in tr.words]
    unaligned = list(tr.unaligned)
    drop: list[int] = []
    for e in edits:
        if not isinstance(e, dict):
            raise StudioError("each edit must be an object")
        if "dismiss_unaligned" in e:
            i = e["dismiss_unaligned"]
            if not isinstance(i, int) or not 0 <= i < len(tr.unaligned):
                raise StudioError("there is no such untimed text")
            drop.append(i)
        elif "after" in e or "id" not in e:
            if "after" not in e:
                raise StudioError("an edit names a word with id, or adds one with after")
            text = " ".join(str(e.get("text", "")).split())[:40]
            if not text:
                raise StudioError("a new word needs text")
            start, end = _number(e.get("start"), "start"), _number(e.get("end"), "end")      # never guessed: the owner gives them
            if after := e["after"]:
                if not any(w["id"] == after for w in words):
                    raise StudioError("the word to add after does not exist")
            words.append({"id": f"w{max([int(w['id'][1:]) for w in words] + [0]) + 1}", "text": text, "start": start, "end": end,
                          "confidence": None, "speaker": None, "edited": True})
        else:
            w = next((w for w in words if w["id"] == e["id"]), None)
            if w is None:
                raise StudioError(f"there is no word {str(e['id'])[:20]!r}")
            if e.get("delete"):
                words.remove(w)
                continue
            if "text" in e:
                text = " ".join(str(e["text"]).split())[:40]
                if not text:
                    raise StudioError("a word cannot be empty: delete it instead")
                w["text"] = text
            for k in ("start", "end"):
                if k in e:
                    w[k] = _number(e[k], k)
            w.update(edited=True, speaker=e.get("speaker", w.get("speaker")))
    for i in sorted(set(drop), reverse=True):
        unaligned.pop(i)
    for w in words:
        if w["end"] <= w["start"]:
            raise StudioError(f"\"{w['text']}\" must end after it starts")
    reopen(db, tr)
    tr.words, tr.unaligned = sorted(words, key=lambda w: (w["start"], w["end"])), unaligned
    rebuild(tr)
    tr.revision += 1
    db.commit()
    return tr


def regenerate(db: Session, tr: ClipTranscript, revision: int, chosen: dict | None) -> ClipTranscript:
    """Cut the cues again from the words as they now are, with new limits if given. The sound is not heard again."""
    editable(tr, revision)
    reopen(db, tr)
    tr.settings = cue_rules.settings({**cue_rules.settings(tr.settings), **(chosen or {})})
    rebuild(tr)
    tr.revision += 1
    db.commit()
    return tr


def edit_cues(db: Session, tr: ClipTranscript, revision: int, op: str, cue: str, word: str | None = None) -> ClipTranscript:
    editable(tr, revision)
    by_id = {w["id"]: w for w in tr.words}
    try:
        if op == "merge":
            cues = cue_rules.merge(tr.cues, cue, by_id, tr.settings)
        elif op == "split":
            cues = cue_rules.split(tr.cues, cue, word or "", by_id, tr.settings)
        else:
            raise StudioError("the operation must be merge or split")
    except ValueError as e:
        raise StudioError(str(e))
    reopen(db, tr)
    tr.cues = cues
    check(tr)
    tr.revision += 1
    db.commit()
    return tr


# ---- approving ---------------------------------------------------------------------------------------------------

def lines(tr: ClipTranscript) -> list[dict]:
    """The cues as the timeline stores subtitle lines: the words with the times the owner saw, in seconds of the file."""
    by_id = {w["id"]: w for w in tr.words}
    out = []
    for c in tr.cues:
        if c["unaligned"]:
            continue
        ws = [by_id[x] for x in c["words"]]
        out.append({"id": f"s{c['id'][1:]}", "start": c["start"], "end": c["end"], "text": " ".join(w["text"] for w in ws),
                    "words": [{"word": w["text"], "start": w["start"], "end": w["end"]} for w in ws]})
    return out


def approve(db: Session, p: Project, tr: ClipTranscript, revision: int, user: str, *, reviewed: bool,
            expected: str | None = None) -> ClipTranscript:
    """Only the owner's request gets here (never a job). The owner says they have looked: `reviewed` must be true."""
    if tr.status != "review":
        raise StudioError("only a transcript that has been heard and is waiting for review can be approved")
    if revision != tr.revision:
        raise StudioError("the transcript was changed elsewhere: reload it and approve what you see")
    if not reviewed:
        raise StudioError("confirm that you have read the subtitles against the video")
    check(tr)
    if tr.qc["status"] == "failed" or tr.unaligned:
        raise StudioError("these subtitles cannot be approved yet: " + "; ".join(e["message"] for e in tr.qc["errors"][:3]))
    clip = clip_of(db, p, tr.clip_id)
    if not (tr.src_start - 0.05 <= clip["in"] and clip["out"] <= tr.src_end + 0.05):
        raise StudioError("the clip now reaches outside the part that was transcribed: make its subtitles again")
    mark(db, p, tr.clip_id, user, state={"state": "approved", "transcript_id": tr.id, "window": [tr.src_start, tr.src_end]},
         subs=lines(tr), expected=expected)
    tr.status, tr.approved_by, tr.approved_at = "approved", user, now()
    db.commit()
    return tr
