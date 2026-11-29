"""The code_render worker job: renders a code-engine story through the engine layer (provider `code`, $0, recorded
like every generation), optionally puts a music track under it, and stores the video.

payload: {"story": "video1_perfectionist", "set": "sunset-site", "seconds": 32 (optional),
          "music_key": "<storage key of a licensed track>" (optional), "fade_s": 1.0 (optional)}
"""
from __future__ import annotations

import json
from pathlib import Path

from ..tasks import Ctx, store_asset, task


@task
def code_render(ctx: Ctx) -> dict:
    from .. import engines as E
    from ..storage import storage
    from .stories import load
    p = ctx.job.payload or {}
    story_name = p.get("story") or "video1_perfectionist"
    story = load(story_name)
    seconds = int(round(float(p.get("seconds") or story["seconds"])))
    work = ctx.folder("code-engine", f"job{ctx.job.id}")
    music = None
    if p.get("music_key"):
        music = storage().get_to_file(p["music_key"], work / ("music" + Path(p["music_key"]).suffix))
    req = E.Request(engine="code-engine", mode="code", duration_s=seconds, resolution="1080p", aspect_ratio="9:16",
                    prompt=json.dumps({"story": story_name, "set": p.get("set") or story["default_set"]}),
                    note=f"code_render job {ctx.job.id}")
    rec = E.generate(req, ctx={"out": work / "render.mp4", "log": ctx.log, "music": music, "fade_s": p.get("fade_s", 1.0)})
    out = rec["output"]
    a = store_asset(ctx.db, ep_id=ctx.job.episode_id, src=Path(out),
                    key=f"code-engine/job{ctx.job.id}/{story_name}.mp4", kind="video",
                    label=f"Code engine: {story_name} ({json.loads(req.prompt)['set']})", content_type="video/mp4",
                    job_id=ctx.job.id)
    ctx.db.commit()
    ctx.log(f"Code engine: {story_name} rendered, {seconds} s, $0 (record {rec['id']})")
    return {"asset_id": a.id, "record": rec["id"], "seconds": seconds, "music": bool(music)}
