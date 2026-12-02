"""The pose sheet of a saved character (dashboard cast step, owner 2026-12-01): generate its ~18 blank-face body poses ONCE with the
WaveSpeed image model (price shown first, per-character cap $1.50 with every retry counted), key them, find their anchors, and keep the
APPROVED sheet for every later video with that character. A new character is data: its pose PNGs + manifest.json + approved.json.

  plan(folder)               what is made, what is missing, the price of the rest (shown before anything is spent), the ledger
  make(db, spec, name, ...)  generate the missing poses (or `only` = poses to redo), key them, write the manifest
  build_manifest(folder, spec)  key the raw poses and find the anchors (also used on a sheet that was made earlier)
  approve(folder) / is_approved(folder) / approved_manifest(folder)
  adopt(folder, source_dir)  start from an existing sheet (the stick-v3 sheet): no paid call, used in development and tests"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from PIL import Image

from . import keyer

SHEET_CAP_USD = 1.50
RESOLUTION = "1k"

# the standard clause (owner 2026-12-01): no props, plain mitten hands
CLAUSE = "No chair, no desk, no laptop, no props, nothing but the character. Plain white mitten hands without separate fingers."
FIRST = ("Reference image 1 is ONLY the art style and body construction of the studio's v3 stickman (its hair bun and face are NOT part of the new "
         "character). Draw a NEW character with the same scale, line weight and colours (white round head with soft grey shading, slim white torso "
         "with black outline, thin black line legs, white outlined mitten hands, solid black feet). {character} Full body, plain pure white background, "
         "no shadow, no text. " + CLAUSE + " BLANK face: head outline only, no eyes, no brows, no mouth. Pose: {pose}")
NEXT = ("Reference image 1 is the character and the art style. Draw the SAME character: same scale, line weight and colours (white round head with soft "
        "grey shading, slim white torso with black outline, thin black line legs, white outlined mitten hands, solid black feet). {character} Full body, "
        "plain pure white background, no shadow, no text. " + CLAUSE + " BLANK face: head outline only, no eyes, no brows, no mouth. Pose: {pose}")

W = "walking, side view facing right, "
# name -> (kind, prompt, native facing); the first is the base every other pose copies
POSES = [
    ("stand", "standing, front view, arms relaxed.", "front"),
    ("sit", "sitting side-on as if on an invisible chair, thighs horizontal and shins vertical.", "right"),
    ("type", "sitting typing: the same side-on seat, both hands forward at desk height.", "right"),
    ("frustrated", "frustrated: both hands on the head.", "front"),
    ("celebrate", "celebrating: both arms straight up.", "front"),
    ("walk_contact_a", W + "contact pose: right leg forward straight with the heel down, left leg behind with the toe on the ground, left arm swinging forward, right arm back.", "right"),
    ("walk_pass", W + "down pose: right knee slightly bent taking the weight, left leg lifting off the ground behind, arms close to the body.", "right"),
    ("walk_contact_b", W + "contact pose: left leg forward straight with the heel down, right leg behind with the toe on the ground, right arm swinging forward, left arm back.", "right"),
    ("stand_side", "standing, side view facing right, arms relaxed.", "right"),
    ("point", "standing, front view, one arm stretched out to the side pointing with a mitten hand.", "front"),
    ("wave", "standing, front view, one arm raised high waving with an open mitten hand.", "front"),
    ("think", "standing, front view, one mitten hand on the chin, the other arm across the body.", "front"),
    ("shrug", "standing, front view, both arms held out to the sides with palms up, shoulders raised, a shrug.", "front"),
    ("sigh", "standing, front view, shoulders dropped and arms hanging limp, slightly slumped, a sigh.", "front"),
    ("sit_edge", "sitting on an invisible bed edge, side view facing right, hands resting on the knees, feet flat.", "right"),
    ("jump", "jumping in the air, front view, knees bent and feet off the ground, arms up.", "front"),
    ("hold", "standing, front view, holding something in one hand in front at chest height, the hand closed around an invisible object.", "front"),
    ("carry", "standing, front view, carrying with both hands at waist height, hands cupped forward around an invisible object.", "front"),
]
NAMES = [p[0] for p in POSES]
POSE_COUNT = len(POSES)
NATIVE = {p[0]: p[2] for p in POSES}
# where a stick-v3 raw file of the existing sheet is called (for adopt)
V3_RAW = {"stand": "p1-standing", "sit": "p2-sitting", "type": "p3-typing", "frustrated": "p4-frustrated", "celebrate": "p5-celebrating",
          "walk_contact_a": "w1-contact-R-patched", "walk_pass": "w2-down-R", "walk_contact_b": "w4-contact-L", "stand_side": "q01-standing-side",
          "point": "q02-pointing", "wave": "q03-waving", "think": "q04-thinking", "shrug": "q05-shrug", "sigh": "q06-sigh",
          "sit_edge": "q08-sitting-edge", "jump": "q09-jump", "hold": "q16-holding", "carry": "q17-carrying"}
BG_SEEDS = {"frustrated": [[280, 460], [640, 470]]}


def ledger(folder: Path):
    from ... import art_guard as G
    return G.Ledger.load(Path(folder) / "ledger.json", cap=SHEET_CAP_USD)


def extra_names(folder: Path) -> list:
    """The extra poses drawn on request (x_<words>)."""
    return sorted(p.stem for p in (Path(folder) / "raw").glob("x_*.png") if not p.stem.endswith(".prev"))


def have_raw(folder: Path) -> list:
    return [n for n in NAMES if (Path(folder) / "raw" / f"{n}.png").is_file()] + extra_names(folder)


def pose_price(first: bool) -> float:
    from ... import art_guard as G
    return G.estimate(RESOLUTION, 1 if first else 2)


def plan(folder: Path, redo: list | None = None) -> dict:
    """What making the sheet costs BEFORE anything is spent: the poses still missing (or the ones to redo) with their prices, what this
    character has spent so far (retries included) and the cap."""
    from ... import art_guard as G
    folder = Path(folder)
    have = have_raw(folder)
    lg = ledger(folder)
    todo = [n for n in (redo or NAMES) if redo or n not in have]
    items = [{"pose": n, "refs": 1 if n == "stand" else 2, "usd": pose_price(n == "stand")} for n in todo]
    total = round(sum(i["usd"] for i in items), 4)
    attempts = {}
    for c in lg.calls:
        f = c.get("file", "")
        if f:
            attempts[f[:-4]] = attempts.get(f[:-4], 0) + 1
    return {"poses": NAMES + extra_names(folder), "have": have, "missing": items, "usd": total, "spent": lg.spent, "cap": lg.cap, "over_cap": lg.spent + total > lg.cap + 1e-9,
            "model": G.MODEL, "resolution": RESOLUTION, "attempts": attempts, "redo_usd": {n: pose_price(n == "stand") for n in NAMES}}


def character_text(spec: dict) -> str:
    """The character part of a pose prompt: the identity details the image model draws, the owner's ONE-LINE LOOK verbatim, and what it must NOT
    draw because the kit adds it (a bun, glasses). Two characters with different looks therefore get different poses."""
    import copy

    from .. import heads
    sp = copy.deepcopy(spec)
    extras = kit_extras(spec)
    if "bun" in extras:
        sp["hair"] = {"type": "none"}
    if "glasses" in extras:
        sp["accessories"] = [a for a in sp.get("accessories", []) if a != "glasses"]
    text = heads.describe(sp)
    look = (spec.get("description") or "").strip()
    if look:
        text += f" THE OWNER'S LOOK LINE for this character (follow it exactly): \"{look}\"."
    if extras:
        text += " Do NOT draw " + " or ".join({"bun": "a hair bun", "glasses": "glasses"}[e] for e in extras) + ": they are added afterwards."
    return text


def prompt(spec: dict, pose: str) -> str:
    text = next(p[1] for p in POSES if p[0] == pose)
    return (FIRST if pose == "stand" else NEXT).format(character=character_text(spec), pose=text)


def custom_slug(name: str) -> str:
    return "x_" + re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")[:30]


def make(db, spec: dict, name: str, folder: Path, lock: dict, log, progress=None, only: list | None = None, custom: dict | None = None) -> dict:
    """Generate the missing poses (or only the ones in `only`, a redo that replaces the file; the old one is kept as <pose>.prev.png), then
    key them and write the manifest. Every call is priced and checked against the cap BEFORE it is sent."""
    from ... import art_guard as G
    from ... import wavespeed as WS
    from .. import style_lock
    folder = Path(folder)
    if custom:                                              # ONE extra pose drawn on request (a plain-words action no standard pose covers)
        return make_custom(db, spec, name, folder, lock, log, progress, custom)
    pl = plan(folder, redo=only)
    if pl["over_cap"]:
        raise RuntimeError(f"this would pass the ${pl['cap']:.2f} cap for one character (${pl['spent']:.2f} spent): nothing was sent")
    lg = ledger(folder)
    master_url = WS.upload(style_lock.master_path(lock))
    stand_url = WS.upload(folder / "raw" / "stand.png") if "stand" in pl["have"] and not (only and "stand" in only) else None
    done = 0
    for m in pl["missing"]:
        n = m["pose"]
        refs = [master_url] if stand_url is None else [stand_url, master_url]
        usd = G.estimate(RESOLUTION, len(refs))
        lg.check(usd)
        raw = folder / "raw" / f"{n}.png"
        raw.parent.mkdir(parents=True, exist_ok=True)
        if raw.is_file():
            shutil.copyfile(raw, folder / "raw" / f"{n}.prev.png")
            raw.unlink()
        log(f"Pose {n}: ${usd:.4f} (spent so far ${lg.spent:.4f} of ${lg.cap:.2f})")
        body = {"prompt": prompt(spec, "stand" if stand_url is None else n), "images": refs, "resolution": RESOLUTION, "output_format": "png", "aspect_ratio": "2:3"}
        res, tm = WS.run(db, G.MODEL, body, usd, f"pose {name} {n}", raw, log,
                         accepted=lambda tid, n=n, usd=usd: lg.record(usd, prediction=tid, file=f"{n}.png"))
        if n == "stand":
            stand_url = tm.get("output_url") or ((res.get("outputs") or [None])[0] if isinstance(res, dict) else None)
        done += 1
        if progress:
            progress({"done": done, "total": len(pl["missing"]), "spent": lg.spent, "cap": lg.cap, "pose": n})
    build_manifest(folder, spec, name)
    unapprove(folder)                                       # a changed sheet has to be approved again
    return pl


def make_custom(db, spec, name, folder, lock, log, progress, custom: dict) -> dict:
    from ... import art_guard as G
    from ... import wavespeed as WS
    from .. import heads
    slug = custom_slug(custom["name"])
    lg = ledger(folder)
    usd = G.estimate(RESOLUTION, 2)
    lg.check(usd)
    if "stand" not in have_raw(folder):
        raise RuntimeError("make the character's standard pose sheet first")
    master_url = WS.upload(__import__("pathlib").Path(__import__("oddstudio.code_engine.style_lock", fromlist=["x"]).master_path(lock)))
    stand_url = WS.upload(folder / "raw" / "stand.png")
    raw = folder / "raw" / f"{slug}.png"
    raw.parent.mkdir(parents=True, exist_ok=True)
    body = {"prompt": NEXT.format(character=character_text(spec), pose=str(custom["description"]).rstrip(".") + ". Front view."), "images": [stand_url, master_url],
            "resolution": RESOLUTION, "output_format": "png", "aspect_ratio": "2:3"}
    log(f"Extra pose {slug}: ${usd:.4f} (spent so far ${lg.spent:.4f} of ${lg.cap:.2f})")
    WS.run(db, G.MODEL, body, usd, f"pose {name} {slug}", raw, log, accepted=lambda tid: lg.record(usd, prediction=tid, file=f"{slug}.png"))
    if progress:
        progress({"done": 1, "total": 1, "spent": lg.spent, "cap": lg.cap, "pose": slug})
    build_manifest(folder, spec, name)
    unapprove(folder)
    return {"missing": [{"pose": slug, "usd": usd}], "usd": usd}


def kit_extras(spec: dict) -> list:
    """The identity details the KIT draws (so they follow every head angle and every character looks like its look line): a hair bun and glasses.
    Everything else in the look (other hair, a cap ...) is drawn into the poses by the image model."""
    out = []
    if (spec.get("hair") or {}).get("type") == "bun" and (spec.get("headgear") or {}).get("type", "none") == "none":
        out.append("bun")
    if "glasses" in (spec.get("accessories") or []):
        out.append("glasses")
    return out


def _identity(spec: dict) -> str:
    return "bun" if ((spec.get("hair") or {}).get("type") == "bun" and (spec.get("headgear") or {}).get("type", "none") == "none") else "baked"


def build_manifest(folder: Path, spec: dict | None = None, name: str = "", baked_bun: bool = False) -> dict:
    """Key every raw pose to <pose>.png and write manifest.json: the head circle, feet, bbox and the anchors (hip of a seated pose, hands of the
    typing pose, found in the image). A bun is removed from the images when it is the character's identity (the kit draws it by head angle)."""
    folder = Path(folder)
    extras = kit_extras(spec or {})
    identity = "bun" if "bun" in extras else "baked"
    poses, stand_head, stand_fit = {}, None, None
    custom = extra_names(folder)                            # the extra poses drawn on request (x_*): NOT the kit's head extras above
    for n in NAMES + custom:
        src = folder / "raw" / f"{n}.png"
        if not src.is_file():
            continue
        rgba = keyer.key(src, extra_seeds=BG_SEEDS.get(n, ()))
        inf = keyer.info(rgba)
        if n == "stand":
            stand_head = inf["head"]
        if stand_head and n in ("frustrated", "celebrate", "jump"):
            inf["head"] = dict(stand_head)                     # arms touch the head: take the character's one head circle
        fit = None
        if identity == "bun" and baked_bun:                     # an existing sheet (stick-v3) has the bun drawn into the poses: take it out
            rgba, fit = keyer.strip_bun(rgba, inf["head"], stand_fit)
            if n == "stand":
                stand_fit = fit                                 # the character's own head radius and outline thickness
        rgba.save(folder / f"{n}.png")
        entry = {"file": f"{n}.png", "native_facing": NATIVE.get(n, "front"), **inf}
        if fit:
            entry["outline"] = [round(v, 2) for v in fit]
        if n in ("sit", "type", "sit_edge"):
            hip = keyer.hip_point(rgba, inf["head"])
            if hip:
                entry["hip"] = hip
            if n == "type" and hip:
                entry["hands"] = keyer.hand_points(rgba, inf["head"], hip)
        poses[n] = entry
    man = {"id": folder.parent.name if folder.name == "poses" else folder.name, "name": name, "identity": identity, "extras": extras,
           "look": (spec or {}).get("description", ""), "bun_colour": ((spec or {}).get("hair") or {}).get("colour", "#A0522D"), "poses": poses}
    shutil.rmtree(folder / "preview", ignore_errors=True)           # the kit previews are drawn again from the new cut-outs
    (folder / "manifest.json").write_text(json.dumps(man, indent=1))
    try:                                                            # draw the kit previews now, so the review thumbnails are ready the first time they load
        for n in poses:
            preview(folder, n)
    except Exception:                                               # a missing pycairo must not break making the sheet: previews are drawn on request
        pass
    return man


def load_manifest(folder: Path) -> dict | None:
    f = Path(folder) / "manifest.json"
    return json.loads(f.read_text()) if f.is_file() else None


def is_approved(folder: Path) -> bool:
    return (Path(folder) / "approved.json").is_file()


def approve(folder: Path) -> dict:
    man = load_manifest(folder)
    if not man or len(man["poses"]) < POSE_COUNT:
        raise ValueError("the sheet is not complete yet")
    rec = {"approved_at": time.strftime("%Y-%m-%d %H:%M:%S"), "poses": sorted(man["poses"]), "spent_usd": ledger(folder).spent}
    (Path(folder) / "approved.json").write_text(json.dumps(rec, indent=1))
    return rec


def unapprove(folder: Path) -> None:
    f = Path(folder) / "approved.json"
    if f.is_file():
        f.unlink()


def approved_manifest(folder: Path) -> dict | None:
    """The manifest of an APPROVED sheet (what a later video uses for this character), else None."""
    return load_manifest(folder) if is_approved(folder) else None


def adopt(folder: Path, source: Path, spec: dict | None = None, name: str = "") -> dict:
    """Start from an existing sheet's raw images (the stick-v3 sheet): copied into raw/, then keyed and anchored. No paid call."""
    folder, source = Path(folder), Path(source)
    (folder / "raw").mkdir(parents=True, exist_ok=True)
    for n, stem in V3_RAW.items():
        if n not in NAMES:
            continue
        shutil.copyfile(source / "raw" / f"{stem}.png", folder / "raw" / f"{n}.png")
    return build_manifest(folder, spec, name, baked_bun=True)


def preview(folder: Path, pose: str, expression: str = "calm"):
    """The pose AS THE KIT RENDERS IT: the keyed cut-out with the v3 face (calm), the kit-drawn bun and the default head angle for that pose
    (side view -> side, seated at a desk -> 3/4, front -> front), on a canvas of the cut-out's own size so the anchors still line up. This is
    what the owner approves: a blank head is not a review. Cached in <folder>/preview/<pose>.png; needs pycairo."""
    import io

    import cairo

    from .. import figure_v3
    from . import rules
    folder = Path(folder)
    cache = folder / "preview" / f"{pose}.png"
    if cache.is_file():
        return Image.open(cache).convert("RGBA")
    man = load_manifest(folder)
    p = man["poses"][pose]
    im = Image.open(folder / p["file"]).convert("RGBA")
    h = p["head"]
    nat = p.get("native_facing", "front")
    facing = nat if nat in ("left", "right") else "front"
    angle = rules.default_head(pose, facing, None)
    f = (h["d"] / 2) / 74.0
    size = int(h["d"] * 2.2)

    def sprite(draw):
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        c = cairo.Context(s)
        c.translate(size / 2, size / 2)
        c.scale(f, f)
        draw(c)
        buf = io.BytesIO()
        s.write_to_png(buf)
        return Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    pos = (round(h["cx"] - size / 2), round(h["cy"] - size / 2))
    extras = man.get("extras", ["bun"] if man.get("identity", "bun") == "bun" else [])
    bun_on = "bun" in extras and pose != "lie"
    behind = bun_on and figure_v3.bun_spec(angle)[3]
    if bun_on:
        bs = sprite(lambda c: figure_v3.draw_bun(c, angle, man.get("bun_colour", "#A0522D")))
        if behind:
            out.alpha_composite(bs, pos)
    out.alpha_composite(im)
    if bun_on and not behind:
        out.alpha_composite(bs, pos)
    out.alpha_composite(sprite(lambda c: figure_v3.draw_face_features(c, expression, 1.0, angle=angle, glasses="glasses" in extras)), pos)
    cache.parent.mkdir(parents=True, exist_ok=True)
    out.save(cache)
    return out
