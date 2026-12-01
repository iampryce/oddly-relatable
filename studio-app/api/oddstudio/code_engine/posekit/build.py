"""Build a character's pose set: key every raw pose (cast/<id>/raw/<file>.png) to cast/<id>/<name>.png and write cast/<id>/manifest.json
with the anchors found in the image (head circle, feet, bbox) plus the hand-set ones (the hip point of a seated pose, the hand points of
the typing pose: DATA, stored here). Run: python -m oddstudio.code_engine.posekit.build stick-v3"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

from . import keyer

CAST = Path(__file__).resolve().parent.parent / "cast"

# pose name -> raw file stem
POSES = {"stand": "p1-standing", "sit": "p2-sitting", "type": "p3-typing", "frustrated": "p4-frustrated", "celebrate": "p5-celebrating",
         "walk_contact_a": "w1-contact-R", "walk_pass": "w2-down-R", "walk_contact_b": "w4-contact-L",
         "stand_side": "q01-standing-side", "point": "q02-pointing", "wave": "q03-waving", "think": "q04-thinking", "shrug": "q05-shrug",
         "sigh": "q06-sigh", "lie": "q07-lying", "sit_edge": "q08-sitting-edge", "jump": "q09-jump", "hold": "q16-holding", "carry": "q17-carrying"}
# anchors read off the images (pixels of the raw image): where the body rests on a seat, where the hands rest on keys
# background pockets enclosed by the limbs (not reachable from the border): extra flood seeds
BG_SEEDS = {"frustrated": [[280, 460], [640, 470]]}
# which way the pose's body faces in the image (the kit mirrors it for the other side)
NATIVE = {n: "right" for n in ("sit", "type", "walk_contact_a", "walk_pass", "walk_contact_b", "stand_side", "sit_edge")}
HAND_SET = {"sit": {"hip": [440, 812]}, "type": {"hip": [395, 820], "hands": [[650, 662], [585, 712]]}, "sit_edge": {"hip": [455, 905]}}


def patch_w1_hand(raw: Path):
    """w1's forward hand is a pointed mitten: swap in w4's rounded one (the two forward arms sit at the same place)."""
    a, b = Image.open(raw / "w1-contact-R.png").convert("RGB"), Image.open(raw / "w4-contact-L.png").convert("RGB")
    box = (640, 640, 820, 780)
    a.paste(b.crop(box), box[:2])
    return a


def build(cid: str):
    folder = CAST / cid
    raw = folder / "raw"
    man = {"id": cid, "poses": {}}
    stand_fit = None
    for name, stem in POSES.items():
        src = raw / f"{stem}.png"
        if name == "walk_contact_a":
            patch_w1_hand(raw).save(raw / "w1-contact-R-patched.png")
            src = raw / "w1-contact-R-patched.png"
        rgba = keyer.key(src, extra_seeds=BG_SEEDS.get(name, ()))
        inf = keyer.info(rgba)
        if name in ("frustrated", "celebrate"):
            inf["head"] = {"cx": 446.0, "cy": 366.0, "d": 357.0}      # hands/arms touch the head: take the character's one head circle
        fit = None
        if name != "lie":
            rgba, fit = keyer.strip_bun(rgba, inf["head"], stand_fit)  # the kit draws the bun by head angle
            if name == "stand":
                stand_fit = fit
        rgba.save(folder / f"{name}.png")
        man["poses"][name] = {"file": f"{name}.png", "native_facing": NATIVE.get(name, "front"), **inf, **HAND_SET.get(name, {})}
        if fit:
            man["poses"][name]["outline"] = [round(v, 2) for v in fit]
        print(name, man["poses"][name]["head"], man["poses"][name]["floor_y"], man["poses"][name]["foot_centres"], flush=True)
    (folder / "manifest.json").write_text(json.dumps(man, indent=1))


if __name__ == "__main__":
    build(sys.argv[1])
