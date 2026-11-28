"""Test 1 (two builders, Path A): build every request from PLAN.md, print the cost table, and run paid steps ONLY with
--approve. Without --approve nothing is sent anywhere: the video step is checked as a DRY RUN through the engine layer
(capabilities, enabled flag, ceilings) and the image steps are priced from their declared rates.

  Plan and costs (free):   python run_test1.py --versions A,B
  Run (paid, owner's go):  python run_test1.py --versions A --approve [--engine wavespeed-seedance-2.0-reference]

Paid steps need the studio's runtime (database for the shared experimental budget, credentials store), so run them
inside the API container on the server, e.g.:
  docker cp <repo>/studio-work/stick-man/explainer-shorts/test1-builders oddstudio-api-1:/tmp/test1
  docker cp <cast pngs> oddstudio-api-1:/tmp/test1/cast/
  docker exec -it oddstudio-api-1 /venv/bin/python /tmp/test1/run_test1.py --cast /tmp/test1/cast --approve ...
Keys are never read or printed here; the clients read them from the credential store / environment at call time.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "studio-app" / "api"))

# Image-step prices (the engine layer covers video only so far). Source and date with each.
SHEET_MODEL, SHEET_USD = "google/nano-banana-2.1/edit", 0.042     # $0.04 + $0.002 per reference, wavespeed.ai/pricing, 2026-11-28
GRID_MODEL, GRID_USD = "gpt-image-2", 0.30                         # upper estimate; our 1536x864 high edit cost $0.256 (2026-11-24)
CAST = {"FLATCAP": "MASTER-flat-cap-man.png", "YELLOWCAP": "candidate-1751_fa0bbd.png"}


def read_plan(path: Path) -> dict:
    t = path.read_text()
    quote = lambda label: re.search(label + r': "(.+?)"', t, re.S).group(1)   # noqa: E731
    flat = lambda s: re.sub(r"\s*\n\s*", " ", s).strip()                     # noqa: E731
    style_a = flat(quote(r"A \(shaded\)"))
    b_sentence = flat(re.search(r'second sentence becomes: "(.+?)"', t, re.S).group(1))
    shading = re.search(r"Characters keep the soft grey shading.+?\.\s", style_a).group(0)   # the shading sentence
    style_b = style_a.replace(shading, b_sentence + " ")
    panels = [(float(s), flat(d)) for s, d in re.findall(r"^\d \((\d\.\d)\) (.+)$", t, re.M)]
    if len(panels) != 8 or abs(sum(s for s, _ in panels) - 15) > 1e-6:
        raise SystemExit(f"PLAN.md: expected 8 panels totalling 15 s, found {len(panels)}")
    return {"FLATCAP": flat(quote("FLATCAP")), "YELLOWCAP": flat(quote("YELLOWCAP")), "A": style_a, "B": style_b,
            "panels": panels}


def prompts(plan: dict, version: str) -> dict:
    style = plan[version]
    sheet = {k: (f"{plan[k]}. Character model sheet on a plain white background, five views in one row, evenly spaced, "
                 f"same size: front view neutral, side view facing right neutral, front view happy, front view "
                 f"frustrated, front view surprised. Keep the character exactly as in the reference image. {style}")
             for k in CAST}
    panel_text = " ".join(f"Panel {i}: {d}" for i, (_, d) in enumerate(plan["panels"], 1))
    grid = (f"A storyboard grid of 8 equal panels, 4 columns x 2 rows, thin white gutters, panels numbered only by order "
            f"(no text). The two characters are exactly the characters on the reference model sheets. {plan['FLATCAP']}. "
            f"{plan['YELLOWCAP']}. {panel_text} {style}")
    video = (f"@Image 1 and @Image 2 are the model sheets of the two characters; @Image 3 is the storyboard grid. Animate "
             f"the story shown in the storyboard grid, panel by panel in reading order (left to right, top row then "
             f"bottom row), about 2 seconds per panel, hard cuts between panels, one static flat set. The characters "
             f"must match the model sheets exactly in every frame: {plan['FLATCAP']}. {plan['YELLOWCAP']}. Simple, "
             f"snappy 2D cartoon motion. No dialogue, no lip movement, no music, no text. {style}")
    return {"sheet": sheet, "grid": grid, "video": video}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--versions", default="A,B", help="A (shaded), B (flat) or A,B")
    ap.add_argument("--engine", default="wavespeed-seedance-2.0-reference")
    ap.add_argument("--resolution", default="480p")
    ap.add_argument("--cast", default=str(REPO / "studio-work" / "_shared" / "cast" / "new-style"))
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--show-prompts", action="store_true")
    ap.add_argument("--approve", action="store_true", help="the owner's go: run the paid steps")
    a = ap.parse_args(argv)

    from oddstudio import engines as E
    plan = read_plan(HERE / "PLAN.md")
    versions = [v.strip().upper() for v in a.versions.split(",") if v.strip()]
    cast = {k: Path(a.cast) / f for k, f in CAST.items()}
    for k, p in cast.items():
        if not p.is_file():
            raise SystemExit(f"missing cast image for {k}: {p}")
    out = Path(a.out)
    rows, total = [], 0.0
    for v in versions:
        P = prompts(plan, v)
        rows.append((v, "1 character sheets", f"WaveSpeed {SHEET_MODEL}", f"${SHEET_USD:.3f}", 2, 2 * SHEET_USD))
        rows.append((v, "3 storyboard grid", f"OpenAI {GRID_MODEL}", f"<=${GRID_USD:.2f}", 1, GRID_USD))
        # the video request is checked through the engine layer with placeholder files standing in for the not-yet-made
        # sheets and grid (same count), so the capability check and the estimate are the real ones
        ph = out / v / "placeholders"
        ph.mkdir(parents=True, exist_ok=True)
        refs = []
        for n in ("sheet-FLATCAP.png", "sheet-YELLOWCAP.png", "grid.png"):
            (ph / n).write_bytes(b"placeholder")
            refs.append(str(ph / n))
        req = E.Request(engine=a.engine, mode="reference", prompt=P["video"], duration_s=15, resolution=a.resolution,
                        aspect_ratio="16:9", references=refs, audio=False, note=f"test1 {v}")
        est = E.estimate_cost(req)
        on, why = E.enabled(E.get(a.engine))
        rows.append((v, "4 video 15 s", a.engine, f"${est.rate:.3f}/s", 1, est.usd))
        for r in rows[-3:]:
            total += r[5]
        if a.show_prompts:
            print(f"\n--- version {v} prompts ---\n" + json.dumps(P, indent=2))
        print(f"\nversion {v}: video engine {'ON' if on else 'OFF'} ({why}); {est.text()}")
    print("\n| version | step | model | price | calls | usd |\n|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | ${r[5]:.2f} |")
    print(f"| | **total** | | | | **${total:.2f}** |  (ceiling: the owner's $10 for this test)")
    if not a.approve:
        print("\nNo paid call made. Re-run with --approve (the owner's explicit go) to run the paid steps.")
        return 0
    if total > 10.0 + 1e-9:
        raise SystemExit(f"refused: total ${total:.2f} is above the $10 test ceiling")
    return run_paid(a, plan, versions, cast, out)


def run_paid(a, plan, versions, cast, out) -> int:
    """The paid steps, in order, per version. Each stops the run on the first error (nothing is retried)."""
    from oddstudio import engines as E
    from oddstudio import wavespeed
    from oddstudio.db import new_session
    db = new_session()
    log = print
    for v in versions:
        P, d = prompts(plan, v), out / v
        d.mkdir(parents=True, exist_ok=True)
        sheets = []
        for k, ref in cast.items():
            url = wavespeed.upload(ref)
            dest = d / f"sheet-{k}.png"
            wavespeed.run(db, SHEET_MODEL, {"prompt": P["sheet"][k], "images": [url], "aspect_ratio": "16:9", "resolution": "1k"}, SHEET_USD, f"test1 {v} sheet {k}", dest, log)
            sheets.append(dest)
        grid = d / "grid.png"
        openai_grid(P["grid"], sheets, grid)
        rec = E.generate(E.Request(engine=a.engine, mode="reference", prompt=P["video"], duration_s=15,
                                   resolution=a.resolution, aspect_ratio="16:9", references=[str(s) for s in sheets] + [str(grid)],
                                   audio=False, approve=True, note=f"test1 {v} video"),
                         ctx={"db": db, "out": d / "video.mp4", "log": log})
        log(f"version {v}: video {rec['output']} (job {rec['job_id']}, estimated ${rec['estimated_usd']:.2f})")
    return 0


def openai_grid(prompt: str, refs: list, dest: Path) -> None:
    """One OpenAI images/edits call (1536x1024, quality high) with the sheets as references."""
    import base64
    import httpx
    from oddstudio.secrets_store import secret
    key = secret("openai_api_key")
    files = [("image[]", (p.name, p.read_bytes(), "image/png")) for p in refs]
    r = httpx.post("https://api.openai.com/v1/images/edits", headers={"Authorization": f"Bearer {key}"}, timeout=300,
                   data={"model": GRID_MODEL, "prompt": prompt, "size": "1536x1024", "quality": "high", "n": "1"}, files=files)
    if r.status_code >= 400:
        raise SystemExit(f"OpenAI grid: HTTP {r.status_code}: {r.text[:300].replace(key, '***')}")
    dest.write_bytes(base64.b64decode(r.json()["data"][0]["b64_json"]))


if __name__ == "__main__":
    sys.exit(main())
