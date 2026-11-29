"""Thin CLI over video1_core (the same functions the dashboard will call). Free unless --approve.

  python run_video1.py --stage A                      cost table (+ --show-prompts), nothing sent
  python run_video1.py --stage A --builder <png> --builder-tag "<text>" --approve    paid, after the owner's go
Paid runs need the studio runtime (credential store, database ledger): run inside the API container on the server.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import video1_core as core


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="A", choices=["A", "B"])
    ap.add_argument("--builder", help="the consistency builder's approved master image")
    ap.add_argument("--builder-tag", help="the consistency builder's character description")
    ap.add_argument("--show-prompts", action="store_true")
    ap.add_argument("--approve", action="store_true", help="the owner's explicit go for the paid calls")
    a = ap.parse_args(argv)
    items = core.stage_requests(a.stage, Path(a.builder) if a.builder else None, a.builder_tag)
    t = core.cost_table(items)
    print(f"Stage {a.stage}: engine {core.ENGINE} is {'ON' if t['engine_on'] else 'OFF'} ({t['engine_why']})\n")
    print("| panel | clip | seconds | refs | estimate | blocked |\n|---|---|---|---|---|---|")
    for r in t["rows"]:
        q = r["request"]
        print(f"| {r['label']} | {r['clip']} | {q.duration_s} | {len(q.references)} | ${r['usd']:.2f} | {r['blocked'] or '-'} |")
    print(f"\nbase ${t['base']:.2f}; with the {core.RETRY}x retry allowance ${t['with_retries']:.2f}")
    if a.show_prompts:
        for r in t["rows"]:
            print(f"\n--- {r['label']} clip {r['clip']} ---\n{r['request'].prompt}\nreferences: {r['request'].references}")
    if not a.approve:
        print("\nNo paid call made (no --approve).")
        return 0
    for rec in core.run(items, approve=True, ctx={"log": print}):
        print(f"done: {rec['engine']} job {rec['job_id']} -> {rec['output']} (estimated ${rec['estimated_usd']:.2f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
