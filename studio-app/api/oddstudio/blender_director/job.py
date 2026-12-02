"""The `blender_director` job: a story JSON -> for each actor in each panel a driving video, track.json and plan.json, stored with the job.

payload: {"story": {...story JSON...}, "render": true|false, "only": [[panel, actor], ...] (optional)}
  render false: compile only (plan.json per actor, no bpy): a fast check that the story's acting compiles and what events the kit will get.
  render true : the Blender render (needs bpy: this kind is routed to the `blender` queue, served by its own container).
result: {"runs": [{panel, actor, duration, steps, events, rendered, assets: {driving, track, plan}}...]}
No paid provider is called. Storage keys: blender-director/job<id>/<panel>/<actor>/{driving.mp4, track.json, plan.json}.
"""
from __future__ import annotations

import json

from ..tasks import Ctx, task


@task
def blender_director(ctx: Ctx) -> dict:
    from ..storage import storage
    from . import pipeline
    p = dict(ctx.job.payload or {})
    story = p.get("story")
    if not isinstance(story, dict) or not story.get("panels") or not story.get("beats"):
        raise RuntimeError("the job needs a story JSON with panels and beats")
    render = bool(p.get("render", True))
    work = ctx.folder("blender-director", f"job{ctx.job.id}")
    story_path = work / "story.json"
    story_path.write_text(json.dumps(story))
    todo = pipeline.jobs_for(story)
    if not todo:
        raise RuntimeError("no actor has a step in this story")
    ctx.job.progress = {"runs_done": 0, "runs": len(todo)}
    ctx.db.commit()
    runs = pipeline.run_story(story, work / "out", render=render, story_path=story_path, only=p.get("only"), log=ctx.log)
    st = storage()
    base = f"blender-director/job{ctx.job.id}"
    for i, r in enumerate(runs):
        from pathlib import Path
        d = Path(r["dir"])
        r["assets"] = {}
        for name, ctype in (("driving.mp4", "video/mp4"), ("track.json", "application/json"), ("plan.json", "application/json")):
            f = d / name
            if f.is_file():
                key = f"{base}/{r['panel']}/{r['actor']}/{name}"
                st.put_file(key, f, ctype)
                r["assets"][name.split(".")[0]] = key
        r.pop("dir", None)
        ctx.job.progress = {"runs_done": i + 1, "runs": len(todo)}
        ctx.db.commit()
    ctx.log(f"Blender director: {len(runs)} run(s), render={render}, $0")
    return {"runs": runs, "render": render, "cost_usd": 0.0}
