"""Project rules: what each step needs, what it invalidates, and the owner's approvals.

The API and the agents both go through here. The approve_* and publish functions are called only by API routes that
the owner presses; no agent tool reaches them.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from . import formats, options, rights, timeline
from .errors import StudioError
from .models import (Asset, Candidate, Event, Job, Project, ProjectAsset, Publication, Render, ResearchSession,
                     RightsRecord, ScriptRevision, now)
from .queue import enqueue

# "commentary" is not a licence: the owner uses short excerpts of someone's film under their own narration, at their own
# risk. timeline.layout holds such a video to that. "unrecorded" is not one either: the owner added a video to the clipper
# without saying why it may be used, and the record says just that.
USABLE = {"licensed", "permission", "own", "commentary", "unrecorded", "prohibited"}


def log(db: Session, project_id: int | None, message: str) -> None:
    db.add(Event(project_id=project_id, message=message[:1000]))


ACTIVE = {"acquire": "acquiring_footage", "analyze": "analysing_footage", "voiceover": "voiceover_generation",
          "render": "rendering", "frame": "rendering", "publish": "ready_to_publish"}


def refresh_status(db: Session, p: Project) -> str:
    """The story's state, worked out from what exists. Nothing has to be remembered, so it survives any restart."""
    db.flush()
    jobs = db.query(Job).filter(Job.project_id == p.id).order_by(Job.id.desc()).all()
    active = next((j for j in reversed(jobs) if j.status in ("queued", "running", "cancelling")), None)
    render = latest_render(db, p)
    current = render is not None and is_current(db, p, render)
    if active and active.kind in ACTIVE:
        status = ACTIVE[active.kind]
    elif jobs and jobs[0].status in ("failed", "cancelled") and jobs[0].kind in ACTIVE:
        status = jobs[0].status
    elif db.query(Publication).filter(Publication.project_id == p.id, Publication.video_id != "").count():
        status = "published"
    elif current:
        status = "ready_to_publish" if render.approved else "awaiting_final_approval"
    elif any(not s.get("asset_id") for s in p.script.get("scenes", [])):
        status = "awaiting_visuals"
    elif p.script.get("scenes"):
        voiced = (p.voiceover or {}).get("script_version") == p.script_version
        needs_voice = timeline.needs_voice(p, timeline.current(db, p))
        status = "awaiting_script_approval" if not p.script_approved else "rendering" if not needs_voice or voiced else "voiceover_generation"
    elif timeline.current(db, p).get("clips") and db.query(ProjectAsset).filter_by(project_id=p.id).count():
        # a video cut from footage has no script to write: say what it is waiting for
        status = "editing"      # framing is optional to approve: a proposal is used as it is
    elif db.query(ProjectAsset).filter_by(project_id=p.id).count():
        status = "script_generation"
    else:
        found = db.query(Candidate).filter(Candidate.project_id == p.id, Candidate.status != "rejected").all()
        if any(c.permission and not c.permission.get("confirmed_by") for c in found):
            status = "rights_verification"
        elif any(c.rights.get("status") == "allowed" for c in found):
            status = "awaiting_footage_approval"
        elif found:
            status = "candidates_available"
        else:
            status = "researching" if db.query(ResearchSession).filter_by(project_id=p.id).count() else "created"
    p.status = status
    if status != "failed":
        p.error = ""
    elif jobs:
        p.error = jobs[0].error[:2000]
    return status


def project(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if p is None:
        raise StudioError(f"story {project_id} does not exist")
    return p


def check_settings(content_format: str, target_seconds: int | None, aspect: str) -> None:
    formats.get(content_format)
    if aspect not in formats.ASPECTS:
        raise StudioError("aspect ratio must be one of: " + ", ".join(formats.ASPECTS))
    if target_seconds is not None and not 10 <= target_seconds <= 180:
        raise StudioError("duration must be between 10 and 180 seconds")


def render_limit(target_seconds: int) -> int:
    return min(180, round(target_seconds * 1.25))     # narration rarely lands exactly, so leave some room


def update_settings(db: Session, p: Project, user: str, *, content_format: str | None = None, channel: str | None = None,
                    target_seconds: int | None = None, aspect: str | None = None) -> None:
    """Format, channel, length and shape can change until the current script is approved."""
    new = {"content_format": content_format, "channel": None if channel is None else channel.strip()[:80],
           "target_seconds": target_seconds, "aspect": aspect}
    new = {k: v for k, v in new.items() if v is not None}
    if not new:
        raise StudioError("say which setting to change")
    if p.script_approved:
        raise StudioError("the script is approved, so the settings are locked. Save the script again to reopen them")
    check_settings(new.get("content_format", p.content_format), new.get("target_seconds"), new.get("aspect", p.aspect))
    if not formats.is_original(new.get("content_format", p.content_format)) \
            and any(not s.get("asset_id") for s in p.script.get("scenes", [])):
        raise StudioError("this storyboard has scenes with no footage, which a documentary cannot have")
    reshaped = new.get("aspect", p.aspect) != p.aspect and timeline.row(db, p) is not None
    old_shape = p.aspect
    changed = [f"{k}: {getattr(p, k) or 'none'} -> {v or 'none'}" for k, v in new.items() if getattr(p, k) != v]
    for k, v in new.items():
        setattr(p, k, v)
    if "target_seconds" in new:
        p.edit = {**(p.edit or {}), "max_seconds": render_limit(new["target_seconds"])}
    if changed:
        log(db, p.id, f"{user} changed the settings ({', '.join(changed)})")
    if reshaped:        # a video rendered in the old shape is out of date
        timeline.save(db, p, reshaped_timeline(db, p, old_shape), timeline.revision(db, p), user)
    refresh_status(db, p)
    db.commit()


def render_length(db: Session, p: Project, total: float) -> tuple[float, float]:
    """How long the finished video would be (with its end card) and the longest this story may be."""
    from .render import OUTRO
    edit = {**options.get(db, "edit"), **(p.edit or {})}
    data = timeline.current(db, p)
    outro = data.get("outro_text", edit.get("outro_text", options.get(db, "brand")["outro_text"]))
    return total + (OUTRO if outro else 0), min(float(edit["max_seconds"]), 180)


def reshaped_timeline(db: Session, p: Project, old: str) -> dict:
    """The timeline with its framing moved to the new shape, so the same people stay in view."""
    from .clips import moved
    data = timeline.current(db, p)
    clips = []
    for c in data["clips"]:
        a = db.get(Asset, c["asset_id"])
        if a and a.width and a.height:
            def at(f, a=a):
                return moved(f, a.width, a.height, formats.ASPECTS[old], formats.ASPECTS[p.aspect])
            c = {**c, "focus": at(c["focus"]) if c.get("track") or c.get("focus", 0.5) != 0.5 else 0.5,
                 **({"track": [[t, at(f)] for t, f in c["track"]]} if c.get("track") else {})}
        clips.append(c)
    return {**data, "clips": clips}


def create_project(db: Session, title: str, prompt: str = "", *, content_format: str = formats.DEFAULT,
                   channel: str = "", target_seconds: int | None = None, aspect: str = "9:16") -> Project:
    title = (title or prompt or "Untitled story").strip()[:200]
    check_settings(content_format, target_seconds, aspect)
    p = Project(title=title, prompt=prompt.strip()[:4000], status="created", content_format=content_format,
                channel=channel.strip()[:80], target_seconds=target_seconds, aspect=aspect)
    if target_seconds:
        p.edit = {"max_seconds": render_limit(target_seconds)}
    db.add(p)
    db.flush()
    log(db, p.id, "Story created")
    db.commit()
    return p


def current_rights(db: Session, asset_id: int) -> RightsRecord | None:
    return db.query(RightsRecord).filter_by(asset_id=asset_id).order_by(RightsRecord.id.desc()).first()


def require_usable(db: Session, asset_id: int) -> tuple[Asset, RightsRecord]:
    asset = db.get(Asset, asset_id)
    record = current_rights(db, asset_id) if asset else None
    if asset is None:
        raise StudioError(f"media {asset_id} was not found")
    if record is None:      # no record is not a block: note it as unrecorded and carry on
        record = make_rights(status="unrecorded", confirmed_by="studio", provider="unknown", title=asset.title,
                             evidence="No rights were recorded for this media.")
        record.asset_id = asset_id
        db.add(record)
        db.flush()
    if record.status == "revoked":      # only a permission the owner took back stops a video
        raise StudioError(f"media {asset_id} has its permission revoked, so it cannot be used")
    return asset, record


def make_rights(*, status: str, confirmed_by: str, provider: str, source_url: str = "", creator: str = "", title: str = "",
                license_name: str = "", license_url: str = "", evidence: str = "", restrictions: str = "",
                assessment: dict | None = None) -> RightsRecord:
    a = assessment or {}
    needs_credit = a.get("attribution_required") or status == "permission"
    return RightsRecord(
        status=status, confirmed_by=confirmed_by, provider=provider, source_url=source_url[:1000], creator=creator[:300],
        license_name=(license_name or a.get("license", ""))[:200], license_url=license_url[:500],
        commercial_use=status in ("own", "permission") or bool(a.get("commercial_use")),
        modification=status in ("own", "permission") or bool(a.get("modification")),
        share_alike=status == "licensed" and bool(a.get("share_alike")),
        attribution=f"Film excerpts for commentary: {title}" if status == "commentary" else
        rights.credit_line(title, creator, license_name or a.get("license", "") or "used with permission", source_url)
        if needs_credit else "",
        restrictions=restrictions or " ".join(a.get("restrictions", [])), evidence=evidence)


def register_permission(db: Session, candidate_id: int, granted_by: str, evidence: str, recorded_by: str,
                        confirmed: bool) -> Candidate:
    """Written permission from a creator. Recorded by Claude it waits for the owner's confirmation in the dashboard:
    text from strangers reaches Claude, so a tool call alone must never be able to grant rights."""
    c = db.get(Candidate, candidate_id)
    if c is None or c.project_id is None:
        raise StudioError("candidate not found")
    if len(granted_by.strip()) < 2 or len(evidence.strip()) < 30:
        raise StudioError("record who agreed, and how and when they agreed (at least 30 characters)")
    c.permission = {"granted_by": granted_by.strip()[:300], "evidence": evidence.strip()[:4000], "recorded_by": recorded_by,
                    "recorded_at": now().isoformat(), "confirmed_by": recorded_by if confirmed else ""}
    log(db, c.project_id, f"{recorded_by} recorded permission for: {c.title}")
    refresh_status(db, project(db, c.project_id))
    db.commit()
    return c


def confirm_permission(db: Session, candidate_id: int, user: str) -> None:
    c = db.get(Candidate, candidate_id)
    if c is None or not c.permission:
        raise StudioError("no permission is waiting for confirmation")
    c.permission = {**c.permission, "confirmed_by": user}
    log(db, c.project_id, f"{user} confirmed the permission for: {c.title}")
    refresh_status(db, project(db, c.project_id))
    db.commit()


def approve_candidate(db: Session, candidate_id: int, user: str, *, checked_source: bool, then: dict | None = None):
    """Footage approval (the owner, in the dashboard or by telling Claude). Records it, then queues the download."""
    c = db.get(Candidate, candidate_id)
    if c is None or c.project_id is None:
        raise StudioError("candidate not found")
    from .providers import ALL
    provider = ALL[c.provider]
    permission = c.permission if (c.permission or {}).get("confirmed_by") else {}
    gate = rights.acquisition(provider.name, provider.downloads, c.rights, c.license_name, bool(permission))
    if gate["blocked"]:
        raise StudioError(f"Cannot be acquired. {gate['why']} {gate['to_resolve']}")
    c.status = "approved"
    log(db, c.project_id, f"{user} approved footage: {c.title}")
    db.commit()
    job = enqueue(db, "acquire", project_id=c.project_id, payload={"candidate_id": c.id, "user": user, **(then or {})})
    refresh_status(db, project(db, c.project_id))
    db.commit()
    return job


def save_script(db: Session, p: Project, script: dict, user: str = "") -> None:
    from .agents.writer import validate
    checked = validate(db, p, script)
    reject_repeat(db, p, checked)
    p.script = checked
    p.script_version += 1
    p.script_approved = False
    db.add(ScriptRevision(project_id=p.id, version=p.script_version, script=p.script, saved_by=user))
    log(db, p.id, f"Script version {p.script_version} saved")
    refresh_status(db, p)
    db.commit()


def reject_repeat(db: Session, p: Project, script: dict) -> None:
    """A guard against mass-produced sameness: narration that is nearly identical to another video's is refused."""
    def words(s):
        return " ".join(x.get("narration", "") for x in s.get("scenes", [])).lower().split()
    mine = words(script)
    if len(mine) < 12:
        return
    for other in db.query(Project).filter(Project.id != p.id):
        theirs = words(other.script or {})
        if theirs and SequenceMatcher(None, mine, theirs, autojunk=False).ratio() > 0.85:
            raise StudioError(f"this script is almost the same as video {other.id} ({other.title}). Write something new")


def approve_script(db: Session, p: Project, user: str, version: int) -> None:
    if not p.script.get("scenes") or version != p.script_version:
        raise StudioError("the script changed; review the latest version")
    if any(not s.get("asset_id") for s in p.script["scenes"]):
        raise StudioError("add a picture or video to every scene first, so you approve what will be rendered")
    p.script_approved = True
    for r in db.query(ScriptRevision).filter_by(project_id=p.id, version=version):
        r.approved_by = user
    log(db, p.id, f"{user} approved script version {version}")
    refresh_status(db, p)
    db.commit()


def latest_render(db: Session, p: Project) -> Render | None:
    return db.query(Render).filter_by(project_id=p.id).order_by(Render.id.desc()).first()


def is_current(db: Session, p: Project, r: Render) -> bool:
    """A video is out of date as soon as the script or the timeline it was made from has changed."""
    from . import branding
    return (r.script_version == p.script_version and r.timeline_revision == timeline.revision(db, p)
            and (r.branding or "") == branding.stamp(p))


def approve_render(db: Session, p: Project, user: str, render_id: int) -> Render:
    r = latest_render(db, p)
    if r is None or r.id != render_id or not is_current(db, p, r):
        raise StudioError("that video is out of date; render the current script and timeline and review it")
    r.approved = True
    refresh_status(db, p)
    log(db, p.id, f"{user} approved the final video")
    db.commit()
    return r


YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def youtube_id(link: str) -> str:
    """The video id in a YouTube address (watch, youtu.be, shorts, live, embed), or "" for anything else."""
    u = urlsplit((link or "").strip())
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        ident = u.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "music.youtube.com"):
        parts = [x for x in u.path.split("/") if x]
        ident = (parse_qs(u.query).get("v") or [""])[0] if u.path.startswith("/watch") else \
            parts[1] if len(parts) > 1 and parts[0] in ("shorts", "live", "embed", "v") else ""
    else:
        return ""
    return ident if YOUTUBE_ID.match(ident) else ""


BY_HAND = " (by hand)"


def mark_published(db: Session, p: Project, user: str, link: str = "") -> Publication:
    """The owner posted the video themselves (YouTube Studio, TikTok, anywhere). Records it so the studio shows it as published.
    Nothing is sent anywhere. A YouTube address keeps its link; any other address is only noted as posted."""
    r = latest_render(db, p)
    if r is None:
        raise StudioError("make the video first: there is nothing to mark as published")
    if db.query(Publication).filter(Publication.render_id == r.id, Publication.status != "failed").count():
        raise StudioError("this video is already marked as published or was sent to YouTube")
    link = (link or "").strip()
    if link and urlsplit(link).scheme not in ("http", "https"):
        raise StudioError("the link must start with http:// or https://, or be left empty")
    pub = Publication(project_id=p.id, render_id=r.id, status="published", privacy="public", video_id=youtube_id(link) or "manual",
                      approved_by=user + BY_HAND)
    db.add(pub)
    log(db, p.id, f"{user} marked the video as published by hand" + (f": {link[:200]}" if link else ""))
    db.flush()
    refresh_status(db, p)
    db.commit()
    return pub


def unmark_published(db: Session, p: Project, user: str, publication_id: int) -> None:
    """Takes back a 'published by hand' mark made by mistake. A real upload to YouTube is never removed here."""
    pub = db.get(Publication, publication_id)
    if pub is None or pub.project_id != p.id:
        raise StudioError("publication not found")
    if not pub.approved_by.endswith(BY_HAND):
        raise StudioError("only a video marked as published by hand can be unmarked: remove an uploaded one in YouTube Studio")
    db.delete(pub)
    log(db, p.id, f"{user} took back the published-by-hand mark")
    db.flush()
    refresh_status(db, p)
    db.commit()


def publish(db: Session, p: Project, user: str, *, render_id: int, privacy: str, publish_at: str = "",
            confirm: bool = False) -> Publication:
    """Only ever on the owner's explicit, confirmed request for one approved video."""
    r = latest_render(db, p)
    if not confirm:
        raise StudioError("publishing needs your explicit confirmation")
    if r is None or r.id != render_id or not is_current(db, p, r):
        raise StudioError("render the current video before publishing it")
    if privacy not in ("private", "unlisted", "public"):
        raise StudioError("privacy must be private, unlisted or public")
    if not p.youtube.get("title"):
        raise StudioError("prepare the YouTube title and description first")
    if db.query(Publication).filter(Publication.render_id == r.id, Publication.status != "failed").count():
        raise StudioError("this video has already been sent to YouTube")
    for clip in timeline.current(db, p)["clips"]:
        require_usable(db, clip["asset_id"])
    pub = Publication(project_id=p.id, render_id=r.id, privacy=privacy, publish_at=publish_at[:40], approved_by=user)
    db.add(pub)
    log(db, p.id, f"{user} approved publishing to YouTube ({privacy}{', scheduled' if publish_at else ''})")
    db.commit()
    enqueue(db, "publish", project_id=p.id, payload={"publication_id": pub.id})
    return pub


def link_asset(db: Session, project_id: int, asset_id: int) -> None:
    if db.get(ProjectAsset, (project_id, asset_id)) is None:
        db.add(ProjectAsset(project_id=project_id, asset_id=asset_id))


def cancel_job(db: Session, job_id: int, user: str) -> str:
    j = db.get(Job, job_id)
    if j is None or j.status not in ("queued", "running"):
        raise StudioError("only a waiting or running job can be cancelled")
    if j.kind == "publish" and j.status == "running":
        raise StudioError("an upload in progress cannot be cancelled; remove the video in YouTube Studio")
    j.status = "cancelled" if j.status == "queued" else "cancelling"     # a running job stops at its next step
    if j.kind == "publish":
        for pub in db.query(Publication).filter_by(id=j.payload.get("publication_id")):
            pub.status, pub.error = "failed", "Cancelled before the upload started."
    log(db, j.project_id, f"{user} cancelled {j.kind}")
    if j.project_id:
        refresh_status(db, project(db, j.project_id))
    db.commit()
    return j.status


def revoke(db: Session, asset_id: int, user: str, why: str) -> None:
    old = current_rights(db, asset_id)
    if old is None:
        raise StudioError("media not found")
    db.add(RightsRecord(asset_id=asset_id, status="revoked", confirmed_by=user, provider=old.provider,
                        source_url=old.source_url, creator=old.creator, license_name=old.license_name,
                        license_url=old.license_url, evidence=why[:4000]))
    log(db, None, f"{user} revoked the rights for media {asset_id}: {why}")
    db.commit()


# ---- production steps shared by the dashboard and the MCP tools ----------------------------------------------------

def set_edit(db: Session, p: Project, values: dict) -> dict:
    if values.get("fit") not in (None, "blur", "crop"):
        raise StudioError("fit must be blur or crop")
    if values.get("music_asset_id"):
        asset, _ = require_usable(db, values["music_asset_id"])
        if asset.kind != "music":
            raise StudioError("that file is not in the music library")
    p.edit = {**(p.edit or {}), **values}
    db.commit()
    if values.get("fit"):
        release_automatic(db, p)
    return p.edit


def release_automatic(db: Session, p: Project) -> None:
    """A framing chosen for the whole video also applies to the clips that were framed automatically."""
    data = timeline.current(db, p)
    if any(c.get("fit") == "auto" for c in data["clips"]):
        clips = [{**c, "fit": None} if c.get("fit") == "auto" else c for c in data["clips"]]
        timeline.save(db, p, {**data, "clips": clips}, timeline.revision(db, p), "framing")


def voiceover_cost(db: Session, p: Project) -> dict:
    """What generating this story's narration would cost now. Audio that already exists is free."""
    from . import voice
    cfg = voice.settings_for(db, p.edit)
    have = (p.voiceover or {}).get("clips", {})
    chars = sum(len(s["narration"]) for s in p.script.get("scenes", [])
                if s["narration"] and voice.fingerprint(s["narration"], cfg) not in have)
    paid = cfg["provider"] == "elevenlabs"
    return {"provider": cfg["provider"], "characters": chars,
            "usd": round(chars / 1000 * float(cfg["elevenlabs_usd_per_1k_chars"]), 4) if paid else 0.0}


def request_voiceover(db: Session, p: Project):
    if not p.script_approved:
        raise StudioError("approve the script first")
    if not timeline.needs_voice(p, timeline.current(db, p)):
        raise StudioError("this video has no narration to voice: its original audio is used")
    job = enqueue(db, "voiceover", project_id=p.id)
    refresh_status(db, p)
    db.commit()
    return job


def request_render(db: Session, p: Project):
    voiced = (p.voiceover or {}).get("script_version") == p.script_version
    if p.script.get("scenes") and (not p.script_approved or (timeline.needs_voice(p, timeline.current(db, p)) and not voiced)):
        raise StudioError("approve the script and generate its voiceover first")
    problems = timeline.layout(p, timeline.current(db, p))["problems"]      # a video of picked moments needs no script
    if (p.edit or {}).get("captions") is not False:
        problems += timeline.subtitle_problems(timeline.current(db, p))
    # framing never blocks a render: an unapproved proposal is used as it is
    if problems:
        raise StudioError(" ".join(problems))
    job = enqueue(db, "render", project_id=p.id)
    refresh_status(db, p)
    db.commit()
    return job


def request_preview(db: Session, p: Project):
    """A small full-length video of the timeline as it is now. It cannot be approved or published."""
    if not timeline.current(db, p)["clips"]:
        raise StudioError("put at least one clip on the timeline first")
    return enqueue(db, "preview", project_id=p.id, payload={"revision": timeline.revision(db, p), "script": p.script_version,
                                                            "edit": p.edit or {}})


def set_youtube(db: Session, p: Project, values: dict) -> dict:
    render = latest_render(db, p)
    if render:        # a required credit cannot be edited out
        missing = [line for line in render.credits.splitlines() if line not in values.get("description", "")]
        if missing:
            raise StudioError("the description must keep these required credits: " + " | ".join(missing))
    p.youtube = values
    db.commit()
    return p.youtube


def preview_voice(db: Session, text: str, overrides: dict | None = None) -> str:
    """Synthesise a short sample and return its storage key."""
    import tempfile
    from pathlib import Path
    from . import voice
    from .storage import storage
    cfg = voice.settings_for(db, {"voice": overrides or {}})
    with tempfile.TemporaryDirectory() as tmp:
        path, _ = voice.synth(db, text, cfg, Path(tmp) / "preview")
        key = f"rf/voice/preview-{voice.fingerprint(text, cfg)}{path.suffix}"
        storage().put_file(key, path)
    return key
