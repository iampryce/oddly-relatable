"""Layered character art plan: build the prompts and price every call (free: no network, no key).

    python -m oddstudio.code_engine.layered.plan [planner]      prints each layer's size, references and estimate

The full prompt of a layer = style + identity (+ the same-as-reference line when it has references) + the piece text.
Generation itself (step 4) goes through oddstudio.image_guard and only runs with the owner's explicit go."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ... import image_guard as G

HERE = Path(__file__).resolve().parent


def load(character: str = "planner") -> dict:
    return json.loads((HERE / f"{character}.plan.json").read_text())


def prompt(plan: dict, layer: dict) -> str:
    parts = [plan["style"], plan["identity"]]
    if layer["refs"]:
        parts.append(plan["same_as_reference"])
    parts.append("Draw: " + layer["piece"])
    return "\n\n".join(parts)


def calls(plan: dict, art_dir: Path | str = "art") -> list[G.Call]:
    art_dir = Path(art_dir)
    return [G.Call(id=l["id"], prompt=prompt(plan, l), size=l["size"], quality=plan["quality"],
                   references=[str(art_dir / f"{r}.png") for r in l["refs"]], out=str(art_dir / f"{l['id']}.png"))
            for l in plan["layers"]]


def table(plan: dict) -> list[dict]:
    rows = []
    for c in calls(plan):
        e = G.estimate_call(c)
        rows.append({"layer": c.id, "size": c.size, "refs": len(c.references), "usd": e.usd, **e.tokens})
    return rows


if __name__ == "__main__":
    p = load(sys.argv[1] if len(sys.argv) > 1 else "planner")
    rows = table(p)
    for r in rows:
        print(f"{r['layer']:16} {r['size']:10} refs {r['refs']}  ${r['usd']:.4f}")
    print(f"{'total':16} {len(rows)} calls         ${sum(r['usd'] for r in rows):.4f}")
