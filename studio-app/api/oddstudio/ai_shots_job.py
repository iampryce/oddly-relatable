"""AI shots worker jobs (see ai_shots.py for the shot list and the money gate).

ai_shots_render  payload {"run_id", "phase": "keyframes" | "clips"}
  keyframes: every keyframe step (made, or a reused picture downloaded for $0); then the run WAITS at
             "keyframes_ready" until the owner presses Continue (never pressed by code).
  clips:     every clip step from its keyframe, then the free ffmpeg assembly -> the preview ("ready").
ai_shots_export  payload {"run_id"}: after the owner's final approval: the music mix (-15 LUFS, music.mix), the
             thumbnail (the hook box of the code engine's thumbnail) and the caption text (the channel's own).

Paid steps: the task id is stored and committed the moment WaveSpeed accepts it. On a restart or a retry of the job a
stored id is POLLED (wavespeed.resume), never submitted again. A step that failed after it was sent is never retried by
itself: the owner sees its price and approves a retry (ai_shots_routes). Every generation goes through the engine
layer's spend guard (engines.generate: enabled, per-run and daily ceilings, approval) and its JSONL records.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import ai_shots as A
from . import engines as E
from .ai_shots_ffmpeg import (FPS, H, PANEL_H, W, _cover, _encode_args, _ff, _ffrun, animation_segment,  # noqa: F401
                              duration)
from .tasks import Ctx, task

MAX_IMAGE_BYTES = 30 * 1024 * 1024
MAX_VIDEO_BYTES = 300 * 1024 * 1024
END_CARD_S = 2.0
CAPTION_BOTTOM = 0.80        # the caption pill sits above the bottom fifth (kept clear of the Shorts buttons)

_test_fetch = None           # tests only: fn(url, dst) writes the file (no network)


class Stop(RuntimeError):
    """The run stops here with a plain message for the owner (nothing more is sent)."""


def set_test_fetch(fn) -> None:
    global _test_fetch
    _test_fetch = fn


# ---------------------------------------------------------------- files
def looks_like(path: Path, kind: str) -> bool:
    head = Path(path).read_bytes()[:16]
    if kind == "image":
        return head.startswith(b"\x89PNG\r\n\x1a\n") or head.startswith(b"\xff\xd8\xff") or \
            (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    return head[4:8] == b"ftyp"


def fetch(url: str, dst: Path, kind: str) -> Path:
    """Download a reference / reused picture (free GET) with a size limit and a content check."""
    if not A._url_ok(url):
        raise Stop(f"{url[:80]} is not an https link")
    limit = MAX_IMAGE_BYTES if kind == "image" else MAX_VIDEO_BYTES
    dst.parent.mkdir(parents=True, exist_ok=True)
    if _test_fetch is not None:
        _test_fetch(url, dst)
    else:
        from .config import get_settings
        if get_settings().env == "test":
            raise Stop("no network calls in tests (set a test fetch)")
        import httpx
        size = 0
        try:
            with httpx.stream("GET", url, timeout=120, follow_redirects=True) as r:
                if r.status_code >= 400:
                    raise Stop(f"could not download {url[:80]} (HTTP {r.status_code}): check the link")
                with open(dst, "wb") as f:
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > limit:
                            raise Stop(f"{url[:80]} is larger than {limit // (1024 * 1024)} MB")
                        f.write(chunk)
        except httpx.HTTPError as e:
            raise Stop(f"could not download {url[:80]} ({type(e).__name__}): check the link")
    if not looks_like(dst, kind):
        raise Stop(f"{url[:80]} is not a {'PNG, JPEG or WEBP picture' if kind == 'image' else 'video'}")
    return dst


# ---------------------------------------------------------------- run state
def steps_of(db, run, kind: str | None = None) -> list:
    from .models import AiShotStep
    q = db.query(AiShotStep).filter(AiShotStep.run_id == run.id)
    if kind:
        q = q.filter(AiShotStep.kind == kind)
    return q.order_by(AiShotStep.id).all()


def ensure_steps(db, run) -> list:
    """Create the run's step rows from its approved list (once)."""
    from .models import AiShotStep, now
    have = steps_of(db, run)
    if have:
        return have
    for s in A.plan(run.shot_list):
        db.add(AiShotStep(run_id=run.id, shot_id=s["shot_id"], panel=s["panel"], kind=s["kind"], engine=s["engine"],
                          prompt=s["prompt"], request=s["request"], estimated_usd=s["estimated_usd"], status="pending",
                          history=[], created_at=now(), updated_at=now()))
    db.commit()
    return steps_of(db, run)


def approval_problem(run) -> str | None:
    """Why the run may not spend (None = approved for exactly this list and this price)."""
    if run.approved_at is None or run.approved_usd is None:
        return "approve the price first"
    if run.approved_hash != A.fingerprint(run.shot_list) or run.approved_hash != run.list_hash:
        return "the shot list changed after the approval: approve the new price first"
    if run.estimate_usd is None or abs(run.approved_usd - run.estimate_usd) > 1e-6:
        return "the approved total is not the shown total: approve the shown price again"
    if (run.estimate or {}).get("over_ceiling"):
        return f"the total is above the per-run ceiling (${run.estimate.get('ceiling_usd', 0):.2f})"
    return None


def _file_name(step) -> str:
    where = "stacked" if step.panel < 0 else f"p{step.panel}"
    if step.kind == "variant":                       # the variant's id is part of the name: one file per variant
        return f"{step.shot_id}-{where}-variant-{(step.request or {}).get('variant_id', step.id)}.png"
    return f"{step.shot_id}-{where}-{step.kind}{'.png' if step.kind == 'keyframe' else '.mp4'}"


def local_copy(step, folder: Path) -> Path:
    """The step's result on this worker's disk (fetched back from storage when the folder is new)."""
    from .storage import storage
    p = folder / _file_name(step)
    if not p.is_file():
        storage().get_to_file(step.storage_key, p)
    return p


def _keyframe_for(db, run, clip) -> object:
    for s in steps_of(db, run, "keyframe"):
        if s.shot_id == clip.shot_id and s.panel == clip.panel:
            return s
    raise Stop(f"shot {clip.shot_id}: its keyframe is missing")


def _keep(ctx: Ctx, run, step, out: Path, folder: Path) -> None:
    from .storage import storage
    kind = "video" if step.kind == "clip" else "image"
    if not looks_like(out, kind):
        step.status, step.error = "failed", f"WaveSpeed's result is not a {kind}"
        ctx.db.commit()
        raise Stop(f"shot {step.shot_id}: WaveSpeed's result is not a {kind}; retry the shot or edit it")
    key = f"ai-shots/run{run.id}/{_file_name(step)}"
    storage().put_file(key, out, "image/png" if kind == "image" else "video/mp4")
    step.storage_key, step.status, step.error = key, "done", ""
    ctx.db.commit()


def do_step(ctx: Ctx, run, step, folder: Path) -> None:
    """One paid step: resume a stored task, reuse a picture, or send it once (spend guard first)."""
    from . import wavespeed
    if step.status in ("done", "reused"):
        return
    label = f"shot {step.shot_id}" + ("" if step.panel < 0 else f" panel {step.panel + 1}") + \
        (f" variant {(step.request or {}).get('variant_id')}" if step.kind == "variant" else "")
    if step.status == "failed":
        raise Stop(f"{label} {step.kind} failed: {step.error[:200]}. Retry it (${step.estimated_usd:.2f}) or edit it")
    out = folder / _file_name(step)
    limit = MAX_VIDEO_BYTES if step.kind == "clip" else MAX_IMAGE_BYTES
    if step.status == "submitted" and step.prediction_id:                      # sent before: poll it, never resubmit
        try:
            data, tm = wavespeed.resume(step.prediction_id, out, ctx.log, max_bytes=limit)
        except Exception as e:
            step.status, step.error = "failed", f"{type(e).__name__}: {str(e)[:300]}"
            ctx.db.commit()
            raise Stop(f"{label} {step.kind} failed while waiting for WaveSpeed: {str(e)[:200]}")
        step.result_url = tm.get("output_url") or step.result_url
        ctx.db.commit()
        _keep(ctx, run, step, out, folder)
        return
    req_data = step.request or {}
    if step.kind == "keyframe" and req_data.get("reuse_url"):                  # an accepted picture: $0
        fetch(req_data["reuse_url"], out, "image")
        _keep(ctx, run, step, out, folder)
        step.status = "reused"
        ctx.db.commit()
        return
    if step.history and step.retry_approved_usd is None:
        raise Stop(f"{label} {step.kind} was tried before: approve its retry price first")
    refs: list[Path] = []
    if step.kind == "keyframe":
        for i, u in enumerate(req_data.get("reference_urls") or []):
            refs.append(fetch(u, folder / "refs" / f"{step.shot_id}-{step.panel}-{i}{Path(u.split('?')[0]).suffix or '.png'}",
                              "image"))
        req = E.Request(engine=step.engine, mode="reference", prompt=step.prompt, duration_s=1,
                        resolution=req_data.get("resolution", "1k"), aspect_ratio=req_data["aspect_ratio"],
                        references=[str(p) for p in refs], approve=True, note=f"ai shots run {run.id} {label} keyframe")
    elif step.kind == "variant":                                               # an edit of this panel's base picture
        kf = _keyframe_for(ctx.db, run, step)
        if kf.status not in ("done", "reused"):
            raise Stop(f"{label}: its base picture is not ready")
        refs.append(local_copy(kf, folder))
        for i, u in enumerate(req_data.get("reference_urls") or []):
            refs.append(fetch(u, folder / "refs" / f"{step.shot_id}-{step.panel}-{req_data['variant_id']}-{i}"
                                         f"{Path(u.split('?')[0]).suffix or '.png'}", "image"))
        req = E.Request(engine=step.engine, mode="reference", prompt=step.prompt, duration_s=1,
                        resolution=req_data.get("resolution", "1k"), aspect_ratio=req_data["aspect_ratio"],
                        references=[str(p) for p in refs], approve=True,
                        note=f"ai shots run {run.id} {label} face variant {req_data['variant_id']}")
    else:
        kf = _keyframe_for(ctx.db, run, step)
        if kf.status not in ("done", "reused"):
            raise Stop(f"{label}: its keyframe is not ready")
        refs.append(local_copy(kf, folder))
        if req_data.get("last_image_url"):
            refs.append(fetch(req_data["last_image_url"], folder / "refs" / f"{step.shot_id}-{step.panel}-last.png", "image"))
        req = E.Request(engine=step.engine, mode="first_last" if len(refs) == 2 else "image", prompt=step.prompt,
                        duration_s=int(req_data["seconds"]), resolution=req_data["resolution"],
                        aspect_ratio=req_data["aspect_ratio"], references=[str(p) for p in refs], approve=True,
                        seed=req_data.get("seed"), note=f"ai shots run {run.id} {label} clip")

    def accepted(task_id: str) -> None:                                       # stored BEFORE anything else happens
        step.prediction_id, step.status = str(task_id), "submitted"
        ctx.db.commit()

    ctx.db.refresh(run)                                                        # a fresh read: the approval may have changed while this job ran
    why = approval_problem(run)
    if why:                                                                    # also covers every retry send (same path)
        raise Stop(f"{label}: not sent, {why}")
    try:
        rec = E.generate(req, ctx={"db": ctx.db, "out": out, "log": ctx.log, "accepted": accepted, "max_bytes": limit})
    except E.EngineRefused as e:                                               # nothing was sent
        raise Stop(A.OFF_MESSAGE if " is off" in str(e) else f"{label}: refused before sending: {str(e)[:300]}")
    except Exception as e:
        step.status, step.error = "failed", f"{type(e).__name__}: {str(e)[:300]}"
        ctx.db.commit()
        raise Stop(f"{label} {step.kind} failed: {str(e)[:200]}. Retry it (${step.estimated_usd:.2f}) or edit it")
    step.record_id = rec.get("id") or ""
    step.result_url = (rec.get("provider_data") or {}).get("output_url") or ""
    ctx.db.commit()
    _keep(ctx, run, step, out, folder)


def _picture_steps(db, run) -> list:
    """Every picture of the run in plan order: a panel's base first, then its face variants."""
    return [s for s in steps_of(db, run) if s.kind in ("keyframe", "variant")]


def _phase(ctx: Ctx, run, kind: str, folder: Path) -> None:
    steps = _picture_steps(ctx.db, run) if kind == "keyframe" else steps_of(ctx.db, run, kind)
    off = A.engines_off([{"engine": s.engine, "kind": s.kind, "request": s.request} for s in steps
                         if s.status not in ("done", "reused")])
    if off:
        raise Stop(A.OFF_MESSAGE)
    for i, s in enumerate(steps):
        ctx.job.progress = {"phase": kind, "done": i, "total": len(steps)}
        ctx.db.commit()
        do_step(ctx, run, s, folder)
    ctx.job.progress = {"phase": kind, "done": len(steps), "total": len(steps)}
    ctx.db.commit()


# ---------------------------------------------------------------- assembly (free)
def caption_png(text: str, out: Path) -> Path:
    """The caption pill (the code engine's label style, Poppins Bold) on a transparent 1080x1920 picture."""
    import cairo
    from .code_engine.scene import draw_label
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    c = cairo.Context(s)
    draw_label(c, text, W, int(H * CAPTION_BOTTOM), "bottom")
    s.write_to_png(str(out))
    return out


def caption_fits(text: str) -> bool:
    """Whether a caption fits on one line of the pill."""
    try:
        import cairo
        from .code_engine.scene import label_box
    except Exception:
        return True
    c = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8))
    return label_box(c, text, W, H, "bottom")[2] <= W - 40


def shot_segment(clips: list[Path], seconds: float, caption: Path | None, out: Path) -> Path:
    """One shot: a single 9:16 clip (or a stacked keyframe's clip) covering 1080x1920, or two panel clips covering
    1080x960 each and stacked; held on the last frame if a clip is short, cut to the shot's length, caption on top."""
    hold = f"tpad=stop_mode=clone:stop_duration={seconds:.3f},trim=0:{seconds:.3f},setpts=PTS-STARTPTS"
    ins, parts = [], []
    for i, c in enumerate(clips):
        ins += ["-i", str(c)]
    if len(clips) == 2:
        parts.append(f"[0:v]{hold},{_cover(W, PANEL_H)}[a];[1:v]{hold},{_cover(W, PANEL_H)}[b];[a][b]vstack=inputs=2[v]")
    else:
        parts.append(f"[0:v]{hold},{_cover(W, H)}[v]")
    last = "[v]"
    if caption is not None:
        ins += ["-i", str(caption)]
        parts.append(f"{last}[{len(clips)}:v]overlay=0:0:format=auto,format=yuv420p[vc]")
        last = "[vc]"
    _ffrun([*ins, "-filter_complex", ";".join(parts), "-map", last, *_encode_args(out, seconds)])
    return out


def end_card_segment(lines: list, out: Path, folder: Path) -> Path:
    from .code_engine.posekit.render import end_card_image
    png = folder / "end-card.png"
    end_card_image(lines, (W, H)).save(png)
    _ffrun(["-loop", "1", "-i", str(png), "-vf", _cover(W, H), *_encode_args(out, END_CARD_S)])
    return out


def panel_video(ctx: Ctx, run, shot: dict, j: int, folder: Path, size: tuple[int, int]) -> tuple[Path, float]:
    """One panel's video and its length: the clip's file, or (limited animation) the base held with the variant cuts."""
    p = shot["panels"][j]
    key = -1 if shot.get("stacked_keyframe") else j
    if p.get("animation") is None:
        clip = next(c for c in steps_of(ctx.db, run, "clip") if c.shot_id == shot["id"] and c.panel == key)
        return local_copy(clip, folder), float(p["clip"].get("seconds", 5))
    an = p["animation"]
    seconds = float(an.get("seconds", A.STILL_SECONDS))
    base = next(s for s in steps_of(ctx.db, run, "keyframe") if s.shot_id == shot["id"] and s.panel == key)
    pics = {(v.request or {}).get("variant_id"): local_copy(v, folder)
            for v in steps_of(ctx.db, run, "variant") if v.shot_id == shot["id"] and v.panel == key}
    out = folder / f"{shot['id']}-p{key}-animation.mp4"
    animation_segment(local_copy(base, folder), pics, an.get("timeline") or [], seconds, size,
                      bool(an.get("push_in")), out)
    return out, seconds


def assemble(ctx: Ctx, run, folder: Path) -> dict:
    """The silent preview: every shot in order, captions burned in, the channel's end card last."""
    from .code_engine import channels as CH
    from .models import Channel
    sl = run.shot_list
    segs, starts, t = [], [], 0.0
    for shot in sl["shots"]:
        n = len(shot["panels"])
        size = (W, PANEL_H) if (n == 2) else (W, H)
        made = [panel_video(ctx, run, shot, j, folder, size) for j in range(n)]
        files, seconds = [m[0] for m in made], made[0][1]
        cap = None
        if (shot.get("caption") or "").strip():
            cap = caption_png(shot["caption"].strip(), folder / f"{shot['id']}-caption.png")
        segs.append(shot_segment(files, seconds, cap, folder / f"seg-{len(segs):03d}.mp4"))
        starts.append(t)
        t += seconds
    story_s = t
    if (sl.get("end_card") or {}).get("style", "channel") == "channel":
        ch = ctx.db.get(Channel, run.channel_id) if run.channel_id else None
        ch = ch or CH.ensure_default(ctx.db)
        segs.append(end_card_segment(CH.end_card_lines(ch), folder / f"seg-{len(segs):03d}.mp4", folder))
    lst = folder / "concat.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in segs))
    out = folder / "preview.mp4"
    _ffrun(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)])
    return {"out": out, "shot_starts": starts, "story_seconds": story_s, "seconds": duration(out)}


# ---------------------------------------------------------------- jobs
def _run(ctx: Ctx):
    from .models import AiShotRun
    run = ctx.db.get(AiShotRun, int(ctx.job.payload["run_id"]))
    if run is None or run.deleted_at is not None:
        raise RuntimeError("the run no longer exists")
    return run


def _fail(ctx: Ctx, run, message: str):
    run.status, run.error = "failed", message
    ctx.db.commit()
    ctx.log(f"AI shots run {run.id}: stopped: {message}")
    raise RuntimeError(message)


@task
def ai_shots_render(ctx: Ctx) -> dict:
    from .storage import storage
    run = _run(ctx)
    phase = ctx.job.payload.get("phase", "keyframes")
    folder = ctx.folder("ai-shots", f"run{run.id}")
    why = approval_problem(run)
    if why:
        _fail(ctx, run, why)
    ensure_steps(ctx.db, run)
    try:
        if phase == "keyframes":
            run.status, run.error = "keyframes", ""
            ctx.db.commit()
            _phase(ctx, run, "keyframe", folder)
            run.status = "keyframes_ready"                    # waits for the owner's Continue
            ctx.db.commit()
            return {"run_id": run.id, "status": run.status}
        if phase != "clips":
            raise Stop(f"unknown phase {phase!r}")
        if run.continued_at is None:
            raise Stop("the pictures are waiting for your Continue")
        if any(s.status not in ("done", "reused") for s in _picture_steps(ctx.db, run)):
            raise Stop("not every picture is ready: finish the pictures first")
        run.status, run.error = "clips", ""
        ctx.db.commit()
        _phase(ctx, run, "clip", folder)
        run.status = "assembling"
        ctx.db.commit()
        res = assemble(ctx, run, folder)
    except Stop as e:
        _fail(ctx, run, str(e))
    except Exception as e:                                    # unexpected: the run shows it, the owner decides
        _fail(ctx, run, f"{type(e).__name__}: {str(e)[:300]}")
    key = f"ai-shots/run{run.id}/preview-job{ctx.job.id}.mp4"
    storage().put_file(key, res["out"], "video/mp4")
    run.preview_key, run.status, run.final_approved_at = key, "ready", None
    run.estimate = {**(run.estimate or {}), "shot_starts": res["shot_starts"], "story_seconds": res["story_seconds"]}
    ctx.db.commit()
    ctx.log(f"AI shots run {run.id}: preview {res['seconds']:.1f} s")
    return {"run_id": run.id, "status": run.status, "preview_key": key, "seconds": res["seconds"]}


@task
def ai_shots_export(ctx: Ctx) -> dict:
    """The final export after the owner's final approval: music (-15 LUFS), thumbnail, caption text."""
    import cairo
    from .code_engine import channels as CH
    from .code_engine import music as M
    from .code_engine.scene import draw_hook
    from .models import Channel, MusicTrack, MusicUsage, now
    from .storage import storage
    run = _run(ctx)
    if run.final_approved_at is None or not run.preview_key:
        _fail(ctx, run, "approve the preview first")
    folder = ctx.folder("ai-shots", f"run{run.id}", f"export{ctx.job.id}")
    st = storage()
    video = st.get_to_file(run.preview_key, folder / "preview.mp4")
    total = duration(video)
    starts = (run.estimate or {}).get("shot_starts") or [0.0]
    story_s = float((run.estimate or {}).get("story_seconds") or total)
    ch = ctx.db.get(Channel, run.channel_id) if run.channel_id else None
    ch = ch or CH.ensure_default(ctx.db)
    name = CH.file_prefix(ch) + f"ai-shots-{run.id}"
    out = folder / f"{name}.mp4"
    track = ctx.db.get(MusicTrack, run.music_track_id) if run.music_track_id else None
    if run.music_track_id and (track is None or track.deleted_at is not None):
        _fail(ctx, run, "the chosen track is no longer in the Music library: choose another")
    if track:
        if track.claimed:
            _fail(ctx, run, "the chosen track was marked claimed: choose another")
        problems = M.check_track_meta(track.source, track.licence_url, track.platforms, track.moods)
        if problems:
            _fail(ctx, run, "the chosen track's licence details are incomplete: " + problems[0])
        audio = st.get_to_file(track.storage_key, folder / ("track" + Path(track.storage_key).suffix))
        run.music_offset = M.choose_offset((track.loudness or {}).get("short_term", []), track.duration, total,
                                           float(starts[-1]), story_s)
        M.mix(video, out, audio, run.music_offset, final=True)
        ctx.log(f"Export: {track.title} from {run.music_offset:.1f} s, -15 LUFS, 1 s fade")
    else:
        out = video
        ctx.log("Export: no music (silent)")
    still = folder / "still.png"
    _ffrun(["-ss", f"{max(0.0, story_s - 0.05):.3f}", "-i", str(video), "-frames:v", "1", str(still)])
    thumb = folder / f"{name}-thumbnail.png"
    draw_hook(cairo.ImageSurface.create_from_png(str(still)), (run.title or "").strip()).write_to_png(str(thumb))
    base = f"ai-shots/run{run.id}/export{ctx.job.id}"
    st.put_file(f"{base}/{name}.mp4", out, "video/mp4")
    st.put_file(f"{base}/{name}-thumbnail.png", thumb, "image/png")
    run.final_key, run.thumbnail_key = f"{base}/{name}.mp4", f"{base}/{name}-thumbnail.png"
    run.caption, run.status = CH.caption_text(ch, run.title or ""), "exported"
    if track:
        # music_usage.short_id holds Explainer Short ids; an AI shots run is stored as its NEGATIVE id so the two never
        # collide, and the no-repeat rule (last 5 uses) still sees the track
        # short_id below 0 is an AI shots run id (the negative run id), not an Explainer Short: anything that looks up
        # short_id in explainer_shorts must skip negative ids.
        ctx.db.add(MusicUsage(track_id=track.id, short_id=-run.id, offset=run.music_offset, used_at=now(), platform_ids={}))
    ctx.db.commit()
    return {"run_id": run.id, "final_key": run.final_key, "thumbnail_key": run.thumbnail_key,
            "music": track.id if track else None}


def view_steps(db, run) -> list[dict]:
    return [{"id": s.id, "shot_id": s.shot_id, "panel": s.panel, "kind": s.kind, "status": s.status,
             "estimated_usd": s.estimated_usd, "error": s.error, "has_file": bool(s.storage_key),
             "task_id": s.prediction_id, "retry_approved_usd": s.retry_approved_usd, "tries": len(s.history or []) + 1}
            for s in steps_of(db, run)]
