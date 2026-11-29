"""Video 1 (Perfectionist vs Consistency) core: the functions the dashboard will call and run_video1.py wraps.

Everything paid goes through the studio's engine layer (studio-app/api/oddstudio/engines.py): capability check,
estimate before anything is sent, per-run and daily ceilings, the approve flag, and a generation record per call.
This module only builds requests from PLAN.md and hands them to that core; it holds no provider code of its own.

Stages
  A  pilot: clip 1 of each panel (6 s each), to judge drift and style before paying for the rest
  B  clips 2-5 of each panel (continuity: each clip also gets the previous clip's last frame)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
CAST = REPO / "studio-work" / "_shared" / "cast" / "new-style"
SET_PLATE = HERE / "set-plate.png"
ENGINE = "wavespeed-seedance-2.0-reference"
RETRY = 1.5

FLATCAP = ("Flat-cap man: a stickman with a large round white head, a brown herringbone flat cap, grey hair tufts "
           "sticking out at both sides, big round eyes with black pupils, pink blush on both cheeks, thin black stick "
           "arms and legs, rounded black mitten hands, rounded black shoes, a small white blob torso, a soft grey oval "
           "shadow under his feet.")
STYLE = ("Simple 2D cartoon, clean bold black outlines of even weight, flat solid colours, the character's soft grey "
         "head shading exactly as in @Image 1. Avoid: redesigning the character, changing the cap, adding fingers or "
         "clothes, 3D or photorealistic rendering, extra shading or lighting, any second character.")


def _engines():
    import sys
    p = str(REPO / "studio-app" / "api")
    if p not in sys.path:
        sys.path.insert(0, p)
    from oddstudio import engines
    return engines


@dataclass
class Panel:
    key: str            # "top" | "bottom"
    label: str          # on-screen label
    master: Path | None # the character's approved master (None = the owner has not picked it yet)
    tag: str            # character description pasted into every prompt


def panels(builder: Path | None = None, builder_tag: str | None = None) -> list[Panel]:
    return [Panel("top", "PERFECTIONIST", CAST / "MASTER-flat-cap-man.png", FLATCAP),
            Panel("bottom", "CONSISTENCY", builder, builder_tag or "<CONSISTENCY BUILDER TAG: written once the owner picks the file>")]


def shot_list(plan: Path = HERE / "PLAN.md") -> list[dict]:
    """The numbered clips from PLAN.md's shot-list table: [{n, start, end, top, bottom}]."""
    rows = re.findall(r"^\| (\d) \| (\d+)-(\d+) \| (.+?) \| (.+?) \|$", plan.read_text(), re.M)
    clips = [{"n": int(n), "start": int(a), "end": int(b), "top": t.strip(), "bottom": bo.strip()} for n, a, b, t, bo in rows]
    if len(clips) != 5:
        raise ValueError(f"PLAN.md: expected 5 clips in the shot list, found {len(clips)}")
    return clips


def prompt(panel: Panel, action: str, continuing: bool) -> str:
    cont = (" @Image 3 is where the previous shot ended: continue from that pose and wall." if continuing else "")
    return (f"@Image 1 is the only character: {panel.tag} @Image 2 is the set: keep it exactly (plain beige wall, floor "
            f"line, block pile).{cont} Action: {action.rstrip('.')}. One character only, static camera, simple snappy "
            f"2D cartoon motion. No dialogue, no lip movement, no music, no text. {STYLE}")


def stage_requests(stage: str, builder: Path | None = None, builder_tag: str | None = None,
                   last_frames: dict | None = None) -> list[dict]:
    """[{panel, clip, request (engines.Request or None), blocked (reason or '')}] for one stage."""
    E = _engines()
    clips = shot_list()
    pick = {"A": [c for c in clips if c["n"] == 1], "B": [c for c in clips if c["n"] > 1]}[stage.upper()]
    out = []
    for c in pick:
        for p in panels(builder, builder_tag):
            refs = [p.master, SET_PLATE]
            continuing = c["n"] > 1
            blocked = ""
            if p.master is None or not Path(p.master).is_file():
                blocked = "the owner has not picked (and approved) the consistency builder yet"
            elif not SET_PLATE.is_file():
                blocked = "set-plate.png missing (render set.html with the code kit first)"
            if continuing:
                prev = (last_frames or {}).get((p.key, c["n"] - 1))
                if prev:
                    refs.append(prev)
                elif not blocked:
                    blocked = f"needs the last frame of clip {c['n'] - 1}"
            req = E.Request(engine=ENGINE, mode="reference", prompt=prompt(p, c[p.key], continuing),
                            duration_s=c["end"] - c["start"], resolution="480p", aspect_ratio="1:1",
                            references=[str(r) for r in refs if r], audio=False, note=f"video1 {p.key} clip {c['n']}")
            out.append({"panel": p.key, "label": p.label, "clip": c["n"], "request": req, "blocked": blocked})
    return out


def cost_table(items: list[dict]) -> dict:
    """Per-request estimates from the engine layer (free), the retry allowance and the totals."""
    E = _engines()
    rows, base = [], 0.0
    for it in items:
        est = E.estimate_cost(it["request"]) if not it["blocked"] else None
        if est is None:   # still priced from the declared table, so the owner sees the full cost
            a = E.get(ENGINE)
            usd = round(a.price.per_second["480p"] * it["request"].duration_s, 4)
        else:
            usd = est.usd
        base += usd
        rows.append({**it, "usd": usd, "estimate": est.text() if est else f"${usd:.2f} (priced; request blocked)"})
    on, why = E.enabled(E.get(ENGINE))
    return {"rows": rows, "base": round(base, 4), "with_retries": round(base * RETRY, 4), "engine_on": on, "engine_why": why}


def run(items: list[dict], approve: bool, ctx: dict) -> list[dict]:
    """Send the stage through the engine layer's spend guard. Without approve, every paid call is refused there."""
    E = _engines()
    recs = []
    for it in items:
        if it["blocked"]:
            raise E.EngineRefused(f"{it['panel']} clip {it['clip']}: {it['blocked']}")
        it["request"].approve = bool(approve)
        recs.append(E.generate(it["request"], ctx={**ctx, "out": HERE / "out" / f"{it['panel']}-clip{it['clip']}.mp4"}))
    return recs
