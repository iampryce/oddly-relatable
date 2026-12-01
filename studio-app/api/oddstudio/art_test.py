"""Character-head art on WaveSpeed: the 8 expression heads of one character, in the style of the master (the cap stickman). The
code engine draws the whole body, so this makes heads only. Run from studio-app/api:

  python oddstudio/art_test.py       # DRY RUN: prints every call and its price, spends nothing, needs no key
  python oddstudio/art_test.py --go  # makes the calls through the studio's WaveSpeed provider (key from Settings), price shown
                                     before each, $1 cap per character (run it inside the api container, PYTHONPATH=/app/studio-app/api)

Everything is saved under ~/Downloads/art-library/cap-character/ with the prompts and a ledger.json of what was spent."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import importlib.util


def _load(name: str, path: Path):
    """Load a standalone module by path (the oddstudio folder must never go on sys.path: it holds a queue.py that would shadow
    the standard library's)."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


HERE = Path(__file__).resolve().parent
G = _load("art_guard", HERE / "art_guard.py")

MASTER = Path(__file__).resolve().parents[3] / "studio-work/_shared/cast/new-style/MASTER-cap-stickman.png" \
    if len(Path(__file__).resolve().parents) > 3 else Path("master.png")
OUT = Path.home() / "Downloads/art-library/cap-character"

# Everything about the look comes from the style lock (code_engine/style_locks/stickman.json); the code engine draws the whole
# body, so WaveSpeed makes only the HEADS: 8 expressions per character. Only the character's identity details are written here.
SL = _load("style_lock_standalone", HERE / "code_engine" / "style_lock.py")

LOCK = SL.load("stickman")
EXPRESSIONS = SL.expressions(LOCK)
CHARACTER = ("IDENTITY DETAIL (keep exactly as in the reference): a mustard-yellow BASEBALL CAP exactly like the reference: a rounded "
             "crown with a few seam lines and a small round button on top, and ONE brim (a visor) sticking out to the viewer's right "
             "side only (not a brim all the way round, not a sun hat or helmet), worn slightly tilted.")


def head_prompt(expr: str, character: str = CHARACTER) -> str:
    return SL.prompt(LOCK, "head", character=character, expression=expr)


def plan(resolution: str, character: str = CHARACTER) -> list[dict]:
    """The calm head first (reference: the master), then the other seven (references: the calm head, then the master, so every
    expression keeps the same face, angle and size). 8 images."""
    calls = []
    for i, e in enumerate(EXPRESSIONS):
        calls.append({"kind": f"head-{e}", "file": f"heads/{e}.png", "refs": 1 if i == 0 else 2,
                      "prompt": head_prompt(e, character)})
    for c in calls:
        c["usd"] = G.estimate(resolution, c["refs"])
    return calls


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true", help="make the paid calls (default: dry run)")
    ap.add_argument("--only", default="", help="only this expression, e.g. calm")
    ap.add_argument("--resolution", default="1k")
    ap.add_argument("--master", default=str(MASTER))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    out = Path(a.out)
    calls = [c for c in plan(a.resolution) if not a.only or c["kind"] == f"head-{a.only}"]
    ledger = G.Ledger.load(out / "ledger.json")
    total = round(sum(c["usd"] for c in calls), 4)
    print(f"{len(calls)} heads, {a.resolution}, model {G.MODEL}: planned ${total:.4f} (reference images included); "
          f"cap ${ledger.cap:.2f}, already spent ${ledger.spent:.4f}")
    if total + ledger.spent > ledger.cap:
        print("the plan would pass the cap: the guard stops at the cap anyway")
    if not a.go:
        for c in calls:
            print(f"  would generate {c['file']}  ${c['usd']:.4f}")
        print("dry run: nothing was sent and nothing was spent. Add --go to generate.")
        return 0
    from oddstudio import wavespeed as WS                    # the studio's own provider: key from Settings, shared budget
    from oddstudio.db import new_session
    db = new_session()
    try:
        print(f"WaveSpeed balance before: ${WS.balance():.2f}")
    except Exception as e:                                    # a restricted key may not read the balance; not needed
        print(f"(balance not readable: {type(e).__name__})")
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompts.json").write_text(json.dumps(calls, indent=1))
    master_url = WS.upload(Path(a.master))
    calm_url = None
    for c in calls:
        dst = out / c["file"]
        if dst.is_file():
            print(f"  have {c['file']}, skipping")
            continue
        refs = [master_url] if c["refs"] == 1 or calm_url is None else [calm_url, master_url]
        usd = G.estimate(a.resolution, len(refs))
        print(f"{c['file']}: price ${usd:.4f}; spent so far ${ledger.spent:.4f} of ${ledger.cap:.2f}", flush=True)
        try:
            ledger.check(usd)
        except G.SpendRefused as e:
            print(" ", e)
            return 2
        body = {"prompt": c["prompt"], "images": refs, "resolution": a.resolution, "output_format": "png", "aspect_ratio": "1:1"}
        dst.parent.mkdir(parents=True, exist_ok=True)
        res, timing = WS.run(db, G.MODEL, body, usd, f"art-test {c['file']}", dst, print,
                             accepted=lambda tid, c=c, usd=usd: ledger.record(usd, prediction=tid, file=c["file"]))
        if c["kind"] == "head-calm":
            calm_url = timing["output_url"]                   # hosted result: the reference for the other seven
    try:
        print(f"WaveSpeed balance after: ${WS.balance():.2f}")
    except Exception:
        pass
    print(f"done: spent ${ledger.spent:.4f} of ${ledger.cap:.2f}; saved in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
