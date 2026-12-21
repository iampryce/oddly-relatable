"""Job handlers. Each reads its state from the database, so a failed job can simply be retried."""
from __future__ import annotations

import logging
import tempfile
from dataclasses import asdict
from pathlib import Path

from sqlalchemy.orm import Session

from . import assets, captions, clipper, clips, formats, media, moments, net, options, render, timeline, voice, workflow, youtube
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
    if payload.get("analyse"):
        try:
            clipper.request_analysis(db, p)
        except StudioError as e:        # the download stands; a video without speech just cannot be analysed
            workflow.log(db, p.id, f"Not analysed: {e}")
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


def build_video(ctx: Ctx, p, *, preview: bool) -> dict:
    """Renders the story's timeline: the final video, or a small preview made by the same engine."""
    db = ctx.db
    edit = {**options.get(db, "edit"), **(p.edit or {})}
    brand = options.get(db, "brand")
    data = timeline.current(db, p)
    plan = timeline.layout(p, data)
    if not plan["clips"]:
        raise StudioError("put at least one clip on the timeline first")
    if not preview and plan["problems"]:
        raise StudioError(" ".join(plan["problems"]))
    spoken = [x for x in plan["lines"] if not x["muted"] and x["start"] is not None]
    voiceover = p.voiceover or {}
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
        for c in plan["clips"]:
            asset, path = fetch(c["asset_id"])
            said = clips.read(asset) if c.get("sound") else None
            if c.get("sound") and c.get("subs") is not None:       # the owner's own wording and timing
                said = [w for line in c["subs"] for w in captions.edited_words(line, said or [])]
            scene = render.Scene(source=path, start=c["in"], end=c["out"], has_audio=asset.has_audio,
                                 words=clips.between(said, c["in"], c["out"]) if said else None,
                                 track=[[max(at - c["in"], 0), f] for at, f in c["track"]] if c.get("track") else None,
                                 focus=c["focus"], transition=c["transition"], fit=c.get("fit"),
                                 text=c.get("text", ""), sound=c.get("sound", False))
            if c.get("sfx_asset_id"):
                scene.sfx = fetch(c["sfx_asset_id"])[1]
            scenes.append(scene)
        lines = []
        for x in spoken:
            if x["mark"]:
                clip = voiceover["clips"][x["mark"]]
                audio = storage().get_to_file(clip["key"], work / f"voice{x['scene']}{Path(clip['key']).suffix}")
                lines.append(render.Line(audio=audio, at=x["start"], words=clip["words"]))
        outro = edit.get("outro_text", brand["outro_text"])
        length = plan["total"] + (render.OUTRO if outro else 0)
        limit = min(float(edit["max_seconds"]), 180)
        if length > limit:
            raise StudioError(f"the video would be {length:.0f}s; the limit is {limit:.0f}s. Shorten or remove a clip.")
        music = fetch(edit["music_asset_id"])[1] if edit.get("music_asset_id") else None
        credits = "\n".join(dict.fromkeys(r.attribution for r in records.values() if r.attribution))
        names = ", ".join(dict.fromkeys(r.creator for r in records.values() if r.attribution and r.creator))
        full = formats.ASPECTS[p.aspect]
        size = (full[0] // 2, full[1] // 2) if preview else full
        # a square clip is shown on a reel-sized black screen, with its top caption on the black above the picture
        canvas = None
        if edit.get("framed") and p.aspect == "1:1":
            full = formats.ASPECTS["9:16"]
            canvas = (full[0] // 2, full[1] // 2) if preview else full
        video, seconds = render.assemble(
            scenes, work, lines=lines, fit=data.get("fit") or edit["fit"], original_volume=edit["original_audio_volume"], music=music,
            music_volume=edit["music_volume"], show_captions=edit["captions"] if data.get("captions") is None else data["captions"], caption_words=edit["caption_words"],
            intro_text=edit.get("intro_text", brand["intro_text"]), outro_text=outro,
            credit_text=f"Credit: {names}"[:90] if names and brand["show_credits"] else "", size=size, text_size=full, canvas=canvas,
            looks=data.get("look"), hook=data.get("hook", ""), progress=lambda pct, m: ctx.say(m, pct))
        base = f"rf/{'previews' if preview else 'renders'}/{p.id}-{ctx.job.id}-{ctx.job.attempts}"
        storage().put_file(base + ".mp4", video, "video/mp4")
        if not preview:
            title = p.youtube.get("thumbnail_text") or (p.script.get("title") or p.title if edit.get("thumbnail_title", True) else "")
            storage().put_file(base + ".jpg", render.thumbnail(video, min(1.0, seconds / 2), title, work, canvas or size), "image/jpeg")
    silent = [x["scene"] + 1 for x in spoken if not x["mark"]]
    notes = plan["problems"] + ([f"No voiceover yet for line(s) {', '.join(map(str, silent))}."] if silent else [])
    return {"key": base, "seconds": seconds, "credits": credits, "notes": notes,
            "share_alike": any(x.share_alike for x in records.values())}


def preview_video(ctx: Ctx) -> dict:
    p = workflow.project(ctx.db, ctx.job.project_id)
    revision = timeline.revision(ctx.db, p)
    made = build_video(ctx, p, preview=True)
    # one preview per story: the one before is only a working copy and can always be made again
    for old in ctx.db.query(Job).filter(Job.project_id == p.id, Job.kind == "preview", Job.id != ctx.job.id, Job.status == "done"):
        if old.result.get("video_key"):
            storage().delete(old.result["video_key"])
            old.result = {**old.result, "video_key": ""}
    return {"video_key": made["key"] + ".mp4", "seconds": made["seconds"], "revision": revision, "notes": made["notes"]}


def render_video(ctx: Ctx) -> dict:
    db = ctx.db
    p = workflow.project(db, ctx.job.project_id)
    if p.script.get("scenes") and not p.script_approved:
        raise StudioError("approve the script before rendering")
    if timeline.needs_voice(p, timeline.current(db, p)) and (p.voiceover or {}).get("script_version") != p.script_version:
        raise StudioError("generate the voiceover for the current script first")
    version, revision = p.script_version, timeline.revision(db, p)
    made = build_video(ctx, p, preview=False)
    r = Render(project_id=p.id, script_version=version, timeline_revision=revision, video_key=made["key"] + ".mp4",
               thumbnail_key=made["key"] + ".jpg", duration=made["seconds"], credits=made["credits"],
               share_alike=made["share_alike"])
    db.add(r)
    workflow.log(db, p.id, f"Video rendered ({made['seconds']:.0f}s), waiting for your approval")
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


def film(ctx: Ctx) -> dict:
    p = workflow.project(ctx.db, ctx.job.project_id)
    asset = moments.fetch_film(ctx.db, p, ctx.job.payload["identifier"], ctx.job.payload["user"], ctx.say)
    return {"asset_id": asset.id, "shots": moments.cut(ctx.db, asset, ctx.say)}


def shots(ctx: Ctx) -> dict:
    asset = ctx.db.get(Asset, ctx.job.payload["asset_id"])
    if asset is None:
        raise StudioError("media not found")
    return {"asset_id": asset.id, "shots": moments.cut(ctx.db, asset, ctx.say)}


def transcribe_speech(ctx: Ctx) -> dict:
    asset = clips.source(ctx.db, ctx.job.payload["asset_id"])
    return {"asset_id": asset.id, "words": clips.transcribe(ctx.db, asset, ctx.say)}


def find_moments(ctx: Ctx) -> dict:
    asset = clips.source(ctx.db, ctx.job.payload["asset_id"])
    return {"asset_id": asset.id, "suggestions": clipper.analyse(ctx.db, asset, ctx.say)}


def frame(ctx: Ctx) -> dict:
    return clips.frame(ctx.db, workflow.project(ctx.db, ctx.job.project_id), ctx.job.payload["user"], ctx.say,
                       then_render=ctx.job.payload.get("render", True))


HANDLERS = {"moments": find_moments, "transcribe": transcribe_speech, "frame": frame, "film": film, "shots": shots, "acquire": acquire, "analyze": analyze, "voiceover": voiceover, "render": render_video, "preview": preview_video, "publish": publish}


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
