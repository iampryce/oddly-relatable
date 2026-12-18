"""Job handlers. Each reads its state from the database, so a failed job can simply be retried."""
from __future__ import annotations

import logging
import tempfile
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.orm import Session

from . import assets, formats, media, net, options, render, voice, workflow, youtube
from .agents import analyst
from .config import get_settings
from .errors import StudioError
from .models import Asset, Candidate, Job, Publication, Render, now
from .providers import ALL, Hit
from .queue import claim
from .storage import storage

log = logging.getLogger("oddstudio.jobs")


class Cancelled(Exception):
    pass


class Ctx:
    def __init__(self, db: Session, job: Job):
        self.db, self.job = db, job

    def say(self, message: str, progress: int | None = None) -> None:
        self.job.log = (self.job.log + message + "\n")[-4000:]
        if progress is not None:
            self.job.progress = progress
        self.db.commit()
        self.db.refresh(self.job, ["status"])
        if self.job.status == "cancelling":
            raise Cancelled()


def acquire(ctx: Ctx) -> dict:
    db, payload = ctx.db, ctx.job.payload
    c = db.get(Candidate, payload["candidate_id"])
    if c is None:
        raise StudioError("the candidate was removed")
    provider = ALL[c.provider]
    hit = Hit(provider=c.provider, external_id=c.external_id, title=c.title, source_url=c.source_url,
              description=c.description, creator=c.creator, download_url=c.download_url, license_name=c.license_name,
              license_url=c.license_url, duration=c.duration, width=c.width, height=c.height)
    ctx.say("Downloading from the source", 5)
    last = [0]

    def progress(done, total):
        pct = 5 + int(75 * done / total) if total else 40
        if pct - last[0] >= 5:
            last[0] = pct
            ctx.say(f"{done >> 20} MB", pct)

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "download"
        with net.client() as http:
            hit = provider.acquire(http, hit, path, get_settings().max_upload_bytes, progress)
        ctx.say("Verifying the file", 85)
        permission = (c.permission or {}).get("evidence", "")
        licensed = c.rights["status"] == "allowed"
        record = workflow.make_rights(
            status="licensed" if licensed else "permission", confirmed_by=payload["user"], provider=c.provider,
            source_url=c.source_url, creator=c.creator, title=c.title, assessment=c.rights if licensed else None,
            license_name=c.license_name, license_url=c.license_url, evidence=permission)
        asset = assets.store(db, path, kind="footage", title=c.title, record=record, metadata={
            **asdict(hit), "approved_candidate": c.id})
    workflow.link_asset(db, c.project_id, asset.id)
    p = workflow.project(db, c.project_id)
    workflow.log(db, p.id, f"Retrieved footage: {asset.title}")
    db.commit()
    return {"asset_id": asset.id}


def analyze(ctx: Ctx) -> dict:
    asset = ctx.db.get(Asset, ctx.job.payload["asset_id"])
    if asset is None:
        raise StudioError("media not found")
    analyst.analyze(ctx.db, asset, ctx.say)
    return {"asset_id": asset.id}


def voiceover(ctx: Ctx) -> dict:
    db = ctx.db
    p = workflow.project(db, ctx.job.project_id)
    if not p.script_approved:
        raise StudioError("approve the script before generating the voiceover")
    version, scenes = p.script_version, p.script["scenes"]
    cfg = voice.settings_for(db, p.edit)
    clips = dict((p.voiceover or {}).get("clips", {}))
    order = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, scene in enumerate(scenes):
            text = scene["narration"]
            if not text:
                order.append(None)
                continue
            mark = voice.fingerprint(text, cfg)
            if mark not in clips:
                ctx.say(f"Voicing scene {i + 1}", int(90 * i / len(scenes)))
                path, words = voice.synth(db, text, cfg, Path(tmp) / mark, p.id)
                key = f"rf/voice/{p.id}-{mark}{path.suffix}"
                storage().put_file(key, path)
                clips[mark] = {"key": key, "words": words, "seconds": media.probe(path)["duration"], "text": text}
                p.voiceover = {**(p.voiceover or {}), "clips": dict(clips)}   # a new object, so it is saved now: a retry never pays twice
                db.commit()
            order.append(mark)
    p.voiceover = {"clips": clips, "scenes": order, "script_version": version, "provider": cfg["provider"]}
    workflow.log(db, p.id, "Voiceover ready")
    db.commit()
    return {"scenes": len(order)}


def render_video(ctx: Ctx) -> dict:
    db = ctx.db
    p = workflow.project(db, ctx.job.project_id)
    vo = p.voiceover or {}
    if not p.script_approved:
        raise StudioError("approve the script before rendering")
    if vo.get("script_version") != p.script_version:
        raise StudioError("generate the voiceover for the current script first")
    edit = {**options.get(db, "edit"), **(p.edit or {})}
    brand = options.get(db, "brand")
    version = p.script_version
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        records, files = {}, {}

        def fetch(asset_id: int) -> tuple[Asset, Path]:
            asset, record = workflow.require_usable(db, asset_id)
            records[asset.id] = record
            if asset.id not in files:
                files[asset.id] = storage().get_to_file(asset.storage_key, work / f"asset{asset.id}{Path(asset.storage_key).suffix}")
            return asset, files[asset.id]

        scenes = []
        for i, s in enumerate(p.script["scenes"]):
            asset, path = fetch(s["asset_id"])
            scene = render.Scene(source=path, start=s["start"], end=s["end"], has_audio=asset.has_audio,
                                 focus=s.get("focus", 0.5), transition=s.get("transition", "cut"))
            mark = vo["scenes"][i]
            if mark:
                clip = vo["clips"][mark]
                scene.voice = storage().get_to_file(clip["key"], work / f"voice{i}{Path(clip['key']).suffix}")
                scene.words, scene.voice_seconds = clip["words"], clip["seconds"]
            if s.get("sfx_asset_id"):
                scene.sfx = fetch(s["sfx_asset_id"])[1]
            scenes.append(scene)
        length = sum(s.seconds for s in scenes) + (render.OUTRO if brand["outro_text"] else 0)
        limit = min(float(edit["max_seconds"]), 180)
        if length > limit:
            raise StudioError(f"the video would be {length:.0f}s; the limit is {limit:.0f}s. Shorten the narration or remove a scene.")
        music = fetch(edit["music_asset_id"])[1] if edit.get("music_asset_id") else None
        credits = "\n".join(dict.fromkeys(r.attribution for r in records.values() if r.attribution))
        names = ", ".join(dict.fromkeys(r.creator for r in records.values() if r.attribution and r.creator))
        size = formats.ASPECTS[p.aspect]
        video, seconds = render.assemble(
            scenes, work, fit=edit["fit"], original_volume=edit["original_audio_volume"], music=music,
            music_volume=edit["music_volume"], show_captions=edit["captions"], caption_words=edit["caption_words"],
            intro_text=edit.get("intro_text", brand["intro_text"]), outro_text=brand["outro_text"],
            credit_text=f"Credit: {names}"[:90] if names and brand["show_credits"] else "", size=size, progress=lambda pct, m: ctx.say(m, pct))
        thumb = render.thumbnail(video, min(1.0, seconds / 2), p.youtube.get("thumbnail_text") or p.script["title"], work, size)
        base = f"rf/renders/{p.id}-{ctx.job.id}-{ctx.job.attempts}"
        storage().put_file(base + ".mp4", video, "video/mp4")
        storage().put_file(base + ".jpg", thumb, "image/jpeg")
    r = Render(project_id=p.id, script_version=version, video_key=base + ".mp4", thumbnail_key=base + ".jpg", duration=seconds,
               credits=credits, share_alike=any(x.share_alike for x in records.values()))
    db.add(r)
    workflow.log(db, p.id, f"Video rendered ({seconds:.0f}s), waiting for your approval")
    db.commit()
    return {"render_id": r.id}


def publish(ctx: Ctx) -> dict:
    db = ctx.db
    pub = db.get(Publication, ctx.job.payload["publication_id"])
    if pub.video_id:
        return {"video_id": pub.video_id}
    if pub.status == "uploading":
        raise StudioError("an earlier upload was interrupted. Check YouTube Studio before trying again, to avoid a duplicate.")
    p = workflow.project(db, pub.project_id)
    r = db.get(Render, pub.render_id)
    cfg = options.get(db, "youtube")
    pub.status = "uploading"
    db.commit()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            video = storage().get_to_file(r.video_key, Path(tmp) / "video.mp4")
            thumb = storage().get_to_file(r.thumbnail_key, Path(tmp) / "thumb.jpg")
            vid = youtube.upload_video(video, title=p.youtube["title"], description=p.youtube["description"],
                                       tags=[t.lstrip("#") for t in p.youtube.get("hashtags", [])],
                                       category_id=cfg["category_id"], privacy=pub.privacy, made_for_kids=cfg["made_for_kids"],
                                       thumbnail=thumb, publish_at=pub.publish_at or None, log=ctx.say)
    except Exception as e:
        pub.status, pub.error = "failed", str(e)[:1000]
        db.commit()
        raise
    pub.video_id, pub.status = vid, "scheduled" if pub.publish_at else "published"
    workflow.log(db, p.id, f"Uploaded to YouTube: {vid} ({pub.status}, {pub.privacy})")
    db.commit()
    return {"video_id": vid}


HANDLERS = {"acquire": acquire, "analyze": analyze, "voiceover": voiceover, "render": render_video, "publish": publish}


def run_job(db: Session, job_id: int) -> Job | None:
    job = claim(db, job_id)
    if job is None:
        return None
    try:
        job.result = HANDLERS[job.kind](Ctx(db, job)) or {}
        job.status, job.progress = "done", 100
    except Cancelled:
        db.rollback()
        job = db.get(Job, job_id)
        job.status = "cancelled"
    except Exception as e:
        db.rollback()
        job = db.get(Job, job_id)
        job.status = "failed"
        job.error = str(e) if isinstance(e, StudioError) else f"{type(e).__name__}: {e}"
        if not isinstance(e, StudioError):
            log.exception("job %s crashed", job_id)
        workflow.log(db, job.project_id, f"{job.kind} failed: {job.error}")
    job.finished_at = now()
    if job.project_id:
        workflow.refresh_status(db, workflow.project(db, job.project_id))
    db.commit()
    return job
