"""The Blender director pipeline step: story JSON -> one run per ACTOR per PANEL -> driving video + track.json + plan.json (each).

`jobs_for(story)` and `plan_actor()` are pure Python (no bpy): they compile the story and are what the tests exercise. `render_actor()` runs the
director's render loop in a SUBPROCESS (bpy keeps global state, so each actor gets a clean process) and encodes the frames with ffmpeg. It needs bpy,
which only the Blender worker image has; anywhere else it stops with a plain message. No paid provider is ever called here.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import director

HERE = Path(__file__).resolve().parent
FPS = 24


def jobs_for(story: dict) -> list:
    """Every (panel, actor) with at least one step: [{panel, actor, steps, seconds}], panels in story order, actors in order of first appearance."""
    out = []
    for p in story.get("panels") or []:
        pid = p["id"]
        actors, steps = [], {}
        for b in story.get("beats") or []:
            for s in (b.get("steps") or {}).get(pid, []):
                if s["who"] not in steps:
                    actors.append(s["who"])
                steps[s["who"]] = steps.get(s["who"], 0) + 1
        seconds = round(sum(b["seconds"] for b in story.get("beats") or []), 3)
        out += [{"panel": pid, "actor": a, "steps": steps[a], "seconds": seconds} for a in actors]
    return out


def plan_actor(story: dict, panel: str, actor: str, outdir: Path) -> dict:
    """Compile one actor's steps (no bpy) and write plan.json: durations, grab / release / tool events, slots. Returns a summary."""
    tl, plan, T, tg = director.build(story, panel, actor)
    director.write_plan(str(outdir), tl, plan, T, tg)
    return {"panel": panel, "actor": actor, "duration": round(T, 3), "steps": len(plan), "events": len(tl.events), "rendered": False}


def have_bpy() -> bool:
    try:
        import bpy  # noqa: F401
        return True
    except Exception:
        return False


def render_actor(story_path: Path, panel: str, actor: str, outdir: Path, *, python: str = sys.executable, ffmpeg: str = "ffmpeg", timeout: int = 3600) -> dict:
    """Render one actor's driving video (frames -> driving.mp4) and track.json in a subprocess; plan.json is written first."""
    if not have_bpy():
        raise RuntimeError("this worker has no bpy (Blender as a Python module): render on the blender worker (python -m oddstudio.worker --queue blender)")
    outdir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([python, "-I", str(HERE / "director.py"), str(story_path), panel, actor, str(outdir)], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"the director failed for {actor} in {panel}: {(r.stderr or r.stdout)[-400:]}")
    frames = sorted(outdir.glob("f_*.png"))
    if not frames:
        raise RuntimeError("the director wrote no frames")
    mp4 = outdir / "driving.mp4"
    e = subprocess.run([ffmpeg, "-v", "error", "-y", "-framerate", str(FPS), "-i", str(outdir / "f_%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(mp4)],
                       capture_output=True, text=True)
    if e.returncode != 0 or not mp4.is_file():
        raise RuntimeError("ffmpeg could not encode the driving video: " + e.stderr[-300:])
    for f in frames:
        f.unlink()                                                 # only the mp4, the track and the plan are kept
    plan = json.loads((outdir / "plan.json").read_text())
    return {"panel": panel, "actor": actor, "duration": plan["duration"], "steps": len(plan["plan"]), "events": len(plan["events"]), "rendered": True}


def run_story(story: dict, outdir: Path, *, render: bool, story_path: Path | None = None, only: list | None = None, log=lambda s: None, **kw) -> list:
    """Run the director for every actor in every panel into <outdir>/<panel>/<actor>/. render=False compiles only (plan.json, no bpy)."""
    outdir = Path(outdir)
    results = []
    for j in jobs_for(story):
        if only and (j["panel"], j["actor"]) not in [tuple(x) for x in only]:
            continue
        d = outdir / j["panel"] / j["actor"]
        d.mkdir(parents=True, exist_ok=True)
        log(f"{'rendering' if render else 'planning'} {j['actor']} in {j['panel']} ({j['seconds']} s)")
        results.append(render_actor(story_path, j["panel"], j["actor"], d, **kw) if render else plan_actor(story, j["panel"], j["actor"], d))
        results[-1]["dir"] = str(d)
    return results
