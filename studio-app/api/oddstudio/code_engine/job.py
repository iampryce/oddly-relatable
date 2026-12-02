"""The code_render worker job: renders a code-engine scene through the engine layer (provider `code`, $0, recorded like
every generation), optionally puts a music track under it, and stores the video.

payload: a render source plus options
  {"story": "video1_perfectionist", "set": "construction_sunset"}   hand-keyframed story (Video 1's v6 port)
  {"story_json": {...}}                                              a story JSON (compiled by compiler.py)
  "seconds": optional cut, "music_key": storage key of a licensed track (optional), "fade_s": 1.0,
  "short_id": the Explainer Short this render belongs to (optional; the short's record gets the asset)
Progress: job.progress = {"frames_done", "frames"} while rendering.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..tasks import Ctx, store_asset, task


@task
def code_render(ctx: Ctx) -> dict:
    from .. import engines as E
    from ..storage import storage
    from .render import load_scene
    p = dict(ctx.job.payload or {})
    source = {k: p[k] for k in ("story", "set", "story_json") if p.get(k) is not None}
    if not source:
        source = {"story": "video1_perfectionist"}
    scene = load_scene(source)       # fails fast (before the engine record) when a story JSON does not compile
    seconds = float(p.get("seconds") or scene["seconds"])
    name = scene.get("id") or "story"
    work = ctx.folder("code-engine", f"job{ctx.job.id}")
    music = None
    if p.get("music_key"):
        music = storage().get_to_file(p["music_key"], work / ("music" + Path(p["music_key"]).suffix))

    def progress(i, n):
        ctx.job.progress = {"frames_done": i, "frames": n}
        ctx.db.commit()

    req = E.Request(engine="code-engine", mode="code", duration_s=max(1, int(round(seconds))), resolution="1080p",
                    aspect_ratio="9:16", prompt=json.dumps(source, sort_keys=True), note=f"code_render job {ctx.job.id}")
    rec = E.generate(req, ctx={"out": work / "render.mp4", "log": ctx.log, "music": music, "seconds": seconds,
                               "fade_s": p.get("fade_s", 1.0), "progress": progress})
    out = Path(rec["output"])
    a = store_asset(ctx.db, ep_id=ctx.job.episode_id, src=out, key=f"code-engine/job{ctx.job.id}/{name}.mp4",
                    kind="video", label=f"Code engine: {name}", content_type="video/mp4", job_id=ctx.job.id)
    ctx.job.progress = {"frames_done": 1, "frames": 1}
    if p.get("short_id"):
        from ..models import ExplainerShort
        short = ctx.db.get(ExplainerShort, int(p["short_id"]))
        if short and short.render_job_id == ctx.job.id:
            short.render_key = a.storage_key
            short.status = "rendered"
    ctx.db.commit()
    ctx.log(f"Code engine: {name} rendered, {seconds:g} s, $0 (record {rec['id']})")
    return {"asset_id": a.id, "storage_key": a.storage_key, "record": rec["id"], "seconds": seconds,
            "music": bool(music), "short_id": p.get("short_id")}


@task
def explainer_export(ctx: Ctx) -> dict:
    """The approved short's export: the final mix (track from its auto offset, about -15 LUFS, 1 s fade-out; or the
    silent render), the 1080x1920 thumbnail (the last story frame with the hook line) and the caption with hashtags.
    Records the track's use (the no-repeat rule and the licence record read it)."""
    from ..models import ExplainerShort, MusicTrack, MusicUsage, now
    from ..storage import storage
    from . import music as M
    from .compiler import compile_story
    from .scene import thumbnail
    s = ctx.db.get(ExplainerShort, int(ctx.job.payload["short_id"]))
    if not s or not s.approved_at or not s.render_key:
        raise RuntimeError("the short is not approved or has no render")
    work = ctx.folder("code-engine", f"job{ctx.job.id}")
    st = storage()
    video = st.get_to_file(s.render_key, work / "render.mp4")
    res = compile_story(s.story)
    if res["flags"]:
        raise RuntimeError("the story no longer compiles: " + res["flags"][0]["message"])
    sc = res["scene"]
    story = res["story"]
    from . import channels as CH
    name = CH.file_prefix(CH.channel_of(ctx.db, s)) + sc["id"]                    # export files start with the channel slug
    out = work / f"{name}.mp4"
    track = ctx.db.get(MusicTrack, s.music_track_id) if s.music_track_id else None
    if track:
        if track.claimed:
            raise RuntimeError("the chosen track was marked claimed: choose another")
        audio = st.get_to_file(track.storage_key, work / ("track" + Path(track.storage_key).suffix))
        M.mix(video, out, audio, s.music_offset, final=True)
        ctx.log(f"Export: {track.title} from {s.music_offset:.1f} s, -15 LUFS, 1 s fade")
    else:
        out = video
        ctx.log("Export: no music (silent)")
    t_thumb = (sc["end_card"]["start"] - 0.05) if sc["end_card"] else max(0.0, sc["seconds"] - 0.05)
    hook = ((story.get("thumbnail") or {}).get("hook") or story.get("title") or "").strip()
    thumb = work / f"{name}-thumbnail.png"
    thumbnail(sc, t_thumb, hook).write_to_png(str(thumb))
    cap = story.get("caption") or {}
    tags = " ".join(t if t.startswith("#") else "#" + t for t in (cap.get("hashtags") or []))
    caption = "\n\n".join(x for x in [(cap.get("text") or story.get("title") or "").strip(), tags] if x)
    base = f"code-engine/short{s.id}/job{ctx.job.id}"
    st.put_file(f"{base}/{name}.mp4", out, "video/mp4")
    st.put_file(f"{base}/{name}-thumbnail.png", thumb, "image/png")
    s.final_key, s.thumbnail_key, s.caption, s.status = f"{base}/{name}.mp4", f"{base}/{name}-thumbnail.png", caption, "exported"
    if track:
        ctx.db.add(MusicUsage(track_id=track.id, short_id=s.id, offset=s.music_offset, used_at=now(), platform_ids={}))
    ctx.db.commit()
    return {"final_key": s.final_key, "thumbnail_key": s.thumbnail_key, "music": track.id if track else None}


@task
def character_heads(ctx: Ctx) -> dict:
    """Make the expression heads of a saved character (the studio's WaveSpeed provider, under the per-character $1 guard and the
    shared budget). payload: {"saved_id"}. The price was shown and confirmed in the dashboard before this job was queued."""
    from ..models import SavedCharacter
    from . import heads as H, style_lock
    sc = ctx.db.get(SavedCharacter, int(ctx.job.payload["saved_id"]))
    if not sc:
        raise RuntimeError("the saved character no longer exists")
    lock = style_lock.load("stickman")
    cast_id = f"sc{sc.id}"
    folder = H.work_cast_dir() / cast_id

    def progress(p):
        ctx.job.progress = p
        ctx.db.commit()

    pl = H.make_heads(ctx.db, dict(sc.spec), sc.name, cast_id, folder, lock, ctx.log, progress)
    order = style_lock.expressions(lock)
    if len(H.have_heads(folder, order)) == len(order):
        sc.spec = {**sc.spec, "heads": cast_id}                    # complete: stories that use this character draw these heads
    ctx.db.commit()
    return {"made": [m["expression"] for m in pl["missing"]], "usd": pl["usd"], "cast_id": cast_id}


@task
def posekit_sheet(ctx: Ctx) -> dict:
    """Make (or redo) the pose sheet of a saved character: the studio's WaveSpeed provider under the per-character cap ($1.50, every retry
    counted). payload: {"saved_id", "only": [pose names] | null}. The price was shown and confirmed in the dashboard before queueing."""
    from ..models import SavedCharacter
    from . import heads as H, style_lock
    from .posekit import sheet
    sc = ctx.db.get(SavedCharacter, int(ctx.job.payload["saved_id"]))
    if not sc:
        raise RuntimeError("the saved character no longer exists")
    lock = style_lock.load("stickman")
    folder = H.work_cast_dir() / f"sc{sc.id}" / "poses"

    def progress(p):
        ctx.job.progress = p
        ctx.db.commit()

    pl = sheet.make(ctx.db, dict(sc.spec), sc.name, folder, lock, ctx.log, progress, only=ctx.job.payload.get("only"), custom=ctx.job.payload.get("custom"))
    return {"made": [m["pose"] for m in pl["missing"]], "usd": pl["usd"]}


@task
def posekit_render(ctx: Ctx) -> dict:
    """Render an Explainer story with the pose-sheet kit: the character's APPROVED pose sheet, the kit-drawn set, the v3 face, then the music.
    payload: {"saved_id", "story", "music_key"?}. $0: nothing is sent to a provider."""
    from ..models import SavedCharacter
    from ..storage import storage
    from ..tasks import store_asset
    from . import heads as H, music
    from .posekit import compile as C, render as R, sets, sheet
    p = dict(ctx.job.payload or {})
    sc = ctx.db.get(SavedCharacter, int(p["saved_id"]))
    if not sc:
        raise RuntimeError("the saved character no longer exists")
    from .posekit import cast
    try:
        mans, folders = cast.resolve(ctx.db, sc.id, p["story"])
    except LookupError as e:
        raise RuntimeError(str(e))
    comp = C.compile_story(p["story"], mans, 24, p.get("choices"))
    if comp["flags"]:
        raise RuntimeError("the story needs changes: " + "; ".join(f["message"] for f in comp["flags"]))
    work = ctx.folder("posekit", f"job{ctx.job.id}")
    layers = sets.draw(comp["set"])
    actors = comp["kit_story"].get("actors") or []
    if len(actors) > 1:
        kit = {n: R.Kit(str(folders[n]), layers) for n in actors}                        # several actors share one set
    else:
        kit = R.Kit(str(next(iter(folders.values()))), layers)

    def progress(i, n):
        ctx.job.progress = {"frames_done": i, "frames": n}
        ctx.db.commit()

    n, notes = R.render_frames(comp["kit_story"], work / "frames", kit, progress)
    from ..models import ExplainerShort
    from . import channels as CH
    short = ctx.db.get(ExplainerShort, int(p["short_id"])) if p.get("short_id") else None
    channel = CH.channel_of(ctx.db, short) if short else CH.ensure_default(ctx.db)   # the channel comes from the short, never from the request
    card = CH.end_card_lines(channel)
    n = R.append_end_card(work / "frames", n, card, comp["kit_story"]["fps"])        # the end card: this channel's text and handles only
    silent = R.encode(work / "frames", work / "silent.mp4", comp["kit_story"]["fps"], music._ff("ffmpeg"))
    out = silent
    mus = None
    if p.get("music_key"):
        mus = storage().get_to_file(p["music_key"], work / ("music" + Path(p["music_key"]).suffix))
        out = work / "render.mp4"
        music.add_music(silent, out, mus)
    events = notes.get("sfx") or []
    if events:                                                  # the beats' sound effects (synthesised by ffmpeg, free) go on top of the music
        from .posekit import sfx as SFX
        ff = music._ff("ffmpeg")
        eff = SFX.track(events, n / comp["kit_story"]["fps"], work / "effects.wav", work / "sfx", ff)
        withfx = work / "with-sfx.mp4"
        SFX.overlay(out, eff, withfx, ff)
        out = withfx
    vname = f"{channel.slug}-short{short.id if short else ctx.job.id}.mp4"
    a = store_asset(ctx.db, ep_id=ctx.job.episode_id, src=out, key=f"posekit/job{ctx.job.id}/{vname}", kind="video",
                    label=f"Pose-sheet kit: {comp['kit_story']['title'] or 'story'}", content_type="video/mp4", job_id=ctx.job.id)
    ctx.job.progress = {"frames_done": n, "frames": n}
    poster = None
    try:                                                    # the preview's poster is its first frame
        from PIL import Image
        pj = work / "poster.jpg"
        Image.open(work / "frames" / "0001.png").convert("RGB").save(pj, "JPEG", quality=85)
        poster = store_asset(ctx.db, ep_id=ctx.job.episode_id, src=pj, key=f"posekit/job{ctx.job.id}/poster.jpg", kind="image",
                             label="Pose-sheet kit: first frame", content_type="image/jpeg", job_id=ctx.job.id)
    except Exception:
        poster = None
    if p.get("short_id"):                                   # the Explainer Short follows its video: it shows as rendered, waiting for the owner's approval
        from ..models import ExplainerShort
        short = ctx.db.get(ExplainerShort, int(p["short_id"]))
        if short:
            short.render_job_id, short.render_key, short.status = ctx.job.id, a.storage_key, "rendered"
            short.approved_at = None                        # a new preview needs a new approval
            short.caption = CH.caption_text(channel, comp["kit_story"].get("title") or short.title or "")
            if p.get("music_track_id"):
                short.music_track_id = int(p["music_track_id"])
            if comp["kit_story"].get("title") and short.title in ("", "Untitled"):
                short.title = comp["kit_story"]["title"][:200]
    ctx.db.commit()
    ctx.log(f"Pose-sheet kit: {n} frames, set {comp['set']} ({comp['set_why']}), music {'yes' if mus else 'no'}, $0")
    return {"asset_id": a.id, "storage_key": a.storage_key, "frames": n, "seconds": round(n / comp["kit_story"]["fps"], 2), "set": comp["set"],
            "notes": comp["notes"] + notes.get("head_turns", []) and comp["notes"], "music": bool(mus), "walk": notes.get("walk"),
            "poster_key": poster.storage_key if poster else None, "channel_id": channel.id, "channel": channel.name, "end_card": card, "file_name": vname,
            "sfx": [e["name"] for e in events], "reactions": [{k: r[k] for k in ("beat", "listener", "bit", "start_frame", "delay")} for r in (notes.get("reactions") or [])]}
