"""Expression heads for cut-out characters (style `cutout_ai`, owner 2026-12-01). The code engine draws the whole body; a
character's HEAD is a set of images, one per expression of the style lock (calm, happy, sad, angry, surprised, tired, unsure,
proud), made by WaveSpeed and keyed to a transparent background. Everything about one character is DATA in a manifest, so a new
character is new images plus a manifest and no code:

  cast/<id>/manifest.json   {"id", "name", "heads": {"calm": "calm.png", ...}, "anchors": {"calm": {"cx", "cy", "diam"}, ...},
                             "spec": {<the character spec: identity details, accent colour>}}
  cast/<id>/<expression>.png  transparent heads (made by `process_head` from a generated image)

anchors say where the head CIRCLE is in each image (centre and diameter in pixels), so every expression is scaled to the body's head
(radius R) and centred on it: heads from the image model may drift a little in size or position, the anchors cancel that.

  load(id)                   the manifest (cached) -> raises KeyError when there is none
  attach(spec, lock)         the spec with spec["heads"] filled (image paths, anchors, emotion -> expression index) for the renderer
  draw_head_image(c, P, spec)  draws the head for the pose's expression channel `ex` (a blend between two expressions); False when the spec has no heads
  process_head(src, dst)     key a generated image (plain background) to a transparent PNG and find its head circle (needs PIL)"""
from __future__ import annotations

import json
from pathlib import Path

import cairo

from .rig import R

CAST_DIR = Path(__file__).resolve().parent / "cast"          # characters shipped with the code (the cap master character)
_manifests: dict = {}
_surfaces: dict = {}
_extra_dirs: list = []


def add_dir(path) -> None:
    """Another folder of character manifests (the dashboard's: <work>/code-engine/cast)."""
    p = Path(path)
    if p not in _extra_dirs:
        _extra_dirs.append(p)


def work_cast_dir() -> Path | None:
    """<work dir>/code-engine/cast when the studio settings are available (the dashboard makes characters there)."""
    try:
        from ..config import get_settings
        p = get_settings().work_dir / "code-engine" / "cast"
        p.mkdir(parents=True, exist_ok=True)
        return p
    except Exception:
        return None


def search_dirs(folder: Path | None = None) -> list:
    if folder:
        return [Path(folder)]
    w = work_cast_dir()
    return [CAST_DIR] + ([w] if w else []) + [d for d in _extra_dirs if d != w]


def load(char_id: str, folder: Path | None = None) -> dict:
    for d in search_dirs(folder):
        path = d / char_id / "manifest.json"
        if path.is_file():
            key = (str(path), path.stat().st_mtime_ns)
            if key not in _manifests:
                m = json.loads(path.read_text())
                m["_dir"] = str(path.parent)
                _manifests[key] = m
            return _manifests[key]
    raise KeyError(f"no head manifest for {char_id!r}")


def save_manifest(folder: Path, manifest: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items() if not k.startswith("_")}, indent=1))


_HEADGEAR_TEXT = {"cap": "a baseball cap with a rounded crown, a small round button on top and ONE brim (visor) sticking out to the viewer's right side only",
                  "hard_hat": "a hard hat", "beanie": "a knitted beanie"}
_HAIR_TEXT = {"short": "short hair", "neat": "neat side-parted hair", "messy": "messy tufty hair", "long": "long hair",
              "curly": "curly hair", "bun": "hair in a bun on top"}


def _colour_word(hexv: str) -> str:
    """The nearest named colour of the character colour table (for the prompt: 'mustard-yellow cap' reads better than a hex)."""
    from .characters import COLOURS
    from .draw import rgb
    r, g, b = rgb(hexv)
    best = min(COLOURS.items(), key=lambda kv: sum((x - y) ** 2 for x, y in zip(rgb(kv[1]), (r, g, b))))
    return best[0]


def describe(spec: dict) -> str:
    """The identity details of a character spec as one prompt sentence: the ONLY things that tell this character apart."""
    parts = []
    hg = (spec.get("headgear") or {}).get("type")
    if hg in _HEADGEAR_TEXT:
        parts.append(f"{_colour_word(spec['headgear'].get('colour', '#F5C518'))} {_HEADGEAR_TEXT[hg]}")
    hair = spec.get("hair") or {}
    if hg in (None, "none") and hair.get("type") in _HAIR_TEXT:
        parts.append(f"{_colour_word(hair.get('colour', '#222222'))} {_HAIR_TEXT[hair['type']]}")
    acc = spec.get("accessories") or []
    if "glasses" in acc:
        parts.append("round glasses")
    if "pencil" in acc:
        parts.append("a pencil behind the ear")
    if not parts:
        parts.append("no extra details at all: a plain bald round head")
    return "IDENTITY DETAILS (the only things that make this character different from other stickmen; draw exactly these): " + "; ".join(parts) + "."


def attach(spec: dict, lock: dict, folder: Path | None = None) -> dict:
    """spec with `heads` (a manifest id, in the story) resolved to what the renderer needs. The expression index of an emotion is
    the position of the lock's expression that serves it in the lock's expression order."""
    from . import style_lock
    ref = spec.get("heads")
    if not ref:
        return spec
    m = load(ref if isinstance(ref, str) else ref.get("manifest"), folder)
    order = style_lock.expressions(lock)
    have = [e for e in order if e in m["heads"]]
    index = {}
    from .actions import EMOTIONS
    for emo in EMOTIONS:
        e = style_lock.emotion_for(lock, emo)
        if e in have:
            index[emo] = have.index(e)
    out = dict(spec)
    out["heads"] = {"id": m["id"], "dir": m["_dir"], "order": have, "files": {e: m["heads"][e] for e in have},
                    "anchors": {e: m["anchors"][e] for e in have}, "emotion_index": index, "expr_index": {e: i for i, e in enumerate(have)}}
    return out


def _surface(path: str):
    if path not in _surfaces:
        _surfaces[path] = cairo.ImageSurface.create_from_png(path)
    return _surfaces[path]


def _paint(c, h: dict, expr: str, alpha: float):
    s = _surface(str(Path(h["dir"]) / h["files"][expr]))
    a = h["anchors"][expr]
    k = 2 * R / a["diam"]                      # the image's head circle -> the body's head circle
    c.save()
    c.scale(k, k)
    c.set_source_surface(s, -a["cx"], -a["cy"])
    c.paint_with_alpha(alpha)
    c.restore()


def draw_head_image(c, P: dict, spec: dict) -> bool:
    """The head image for the pose: head ex_a fading into head ex_b as exmix goes 0 -> 1 (a direct blend of two expressions)."""
    h = spec.get("heads")
    if not isinstance(h, dict) or "files" not in h:
        return False
    n = len(h["order"])
    a, b = int(round(min(max(P.get("ex_a", 0.0), 0), n - 1))), int(round(min(max(P.get("ex_b", 0.0), 0), n - 1)))
    m = min(max(P.get("exmix", 1.0), 0.0), 1.0)
    if a == b or m >= 0.999:
        _paint(c, h, h["order"][b], 1.0)
    else:
        _paint(c, h, h["order"][a], 1.0)
        _paint(c, h, h["order"][b], m)           # the new head over the old one (both opaque: the old shows through the blend)
    return True


HEADS_RESOLUTION = "1k"
FIRST_EXPRESSION = "calm"


def have_heads(folder: Path, order: list) -> list:
    return [e for e in order if (folder / f"{e}.png").is_file() and (folder / "raw" / f"{e}.png").is_file()]


def plan(spec: dict, folder: Path, lock: dict, resolution: str = HEADS_RESOLUTION) -> dict:
    """What making this character's expression heads costs, BEFORE anything is spent: the heads still missing with their prices
    (the calm head first: the style master is its only reference; the others use the calm head and the master), what this
    character has spent so far and the $1 per-character cap."""
    from .. import art_guard as G
    from . import style_lock
    order = style_lock.expressions(lock)
    have = have_heads(folder, order)
    ledger = G.Ledger.load(folder / "ledger.json")
    missing = []
    for e in order:
        if e in have:
            continue
        refs = 1 if (e == FIRST_EXPRESSION or FIRST_EXPRESSION not in have and not missing) else 2
        missing.append({"expression": e, "refs": refs, "usd": G.estimate(resolution, refs)})
    total = round(sum(m["usd"] for m in missing), 4)
    return {"expressions": order, "have": have, "missing": missing, "usd": total, "spent": ledger.spent, "cap": ledger.cap,
            "over_cap": ledger.spent + total > ledger.cap + 1e-9, "resolution": resolution, "model": G.MODEL}


def make_heads(db, spec: dict, name: str, cast_id: str, folder: Path, lock: dict, log, progress=None, resolution: str = HEADS_RESOLUTION) -> dict:
    """Generate the missing heads of one character through the studio's WaveSpeed provider: the price of each call is checked against
    the per-character cap (art_guard) and the shared experimental budget before it is sent; each image is keyed to a transparent PNG
    and the manifest is written after every head. Returns the plan that was run."""
    from .. import art_guard as G
    from .. import wavespeed as WS
    from . import style_lock
    pl = plan(spec, folder, lock, resolution)
    if pl["over_cap"]:
        raise RuntimeError(f"this would pass the ${pl['cap']:.2f} per-character cap (${pl['spent']:.2f} already spent): nothing was sent")
    ledger = G.Ledger.load(folder / "ledger.json")
    manifest = {"id": cast_id, "name": name, "heads": {}, "anchors": {}, "spec": {}}
    mpath = folder / "manifest.json"
    if mpath.is_file():
        manifest = {**manifest, **{k: v for k, v in json.loads(mpath.read_text()).items() if k in ("heads", "anchors")}}
    master_url = WS.upload(style_lock.master_path(lock))
    calm_url = None
    if FIRST_EXPRESSION in pl["have"]:
        calm_url = WS.upload(folder / "raw" / f"{FIRST_EXPRESSION}.png")
    character = describe(spec)
    done = 0
    for m in pl["missing"]:
        e = m["expression"]
        first = calm_url is None
        refs = [master_url] if first else [calm_url, master_url]
        usd = G.estimate(resolution, len(refs))
        ledger.check(usd)                                          # refuses (nothing sent) when it would pass the cap
        prompt = style_lock.prompt(lock, "head_first" if first else "head", character=character, expression=e)
        body = {"prompt": prompt, "images": refs, "resolution": resolution, "output_format": "png", "aspect_ratio": "1:1"}
        raw = folder / "raw" / f"{e}.png"
        raw.parent.mkdir(parents=True, exist_ok=True)
        log(f"Head {e}: ${usd:.4f} (spent so far ${ledger.spent:.4f} of ${ledger.cap:.2f})")
        res, timing = WS.run(db, G.MODEL, body, usd, f"head {cast_id} {e}", raw, log,
                             accepted=lambda tid, e=e, usd=usd: ledger.record(usd, prediction=tid, file=f"{e}.png"))
        url = timing.get("output_url") or ((res.get("outputs") or [None])[0] if isinstance(res, dict) else None)
        if first:
            calm_url = url
        manifest["anchors"][e] = process_head(raw, folder / f"{e}.png")
        manifest["heads"][e] = f"{e}.png"
        save_manifest(folder, manifest)
        done += 1
        if progress:
            progress({"done": done, "total": len(pl["missing"]), "spent": ledger.spent, "cap": ledger.cap, "expression": e})
    return pl


def process_head(src: Path, dst: Path, max_side: int = 512, bg_tolerance: int = 40, line_grow: int = 3) -> dict:
    """Key a generated head (plain light background, with faint texture) to a transparent PNG, crop it, and find the head circle.
    Returns {"cx", "cy", "diam"} in pixels of the saved image. Needs PIL (the studio image has it)."""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.open(src).convert("RGB")
    # the generated heads have thinner outlines than the body's lines: grow the dark strokes (a minimum filter spreads dark
    # pixels) so head and body share one line weight; the keying below then runs on the grown image
    im = im.filter(ImageFilter.MinFilter(line_grow)) if line_grow > 1 else im
    lum = im.convert("L")
    mark = lum.copy()
    for seed in ((2, 2), (im.width - 3, 2), (2, im.height - 3), (im.width - 3, im.height - 3)):
        ImageDraw.floodfill(mark, seed, 7, thresh=bg_tolerance)          # the connected background becomes 7 (no pixel is that dark)
    alpha = mark.point(lambda v: 0 if v == 7 else 255)
    alpha = alpha.filter(ImageFilter.GaussianBlur(0.7))                    # soften the edge
    rgba = im.copy()
    rgba.putalpha(alpha)
    # the head circle: the face is the light, low-saturation area inside the outline; its width is the head's diameter
    px = im.load()
    al = alpha.load()
    xs, ys = [], []
    step = 2
    for y in range(0, im.height, step):
        for x in range(0, im.width, step):
            if al[x, y] > 200:
                r, g, b = px[x, y]
                if min(r, g, b) > 200 and max(r, g, b) - min(r, g, b) < 14:
                    xs.append(x)
                    ys.append(y)
    x0, x1, y1 = min(xs), max(xs), max(ys)
    diam = (x1 - x0) * 1.035
    cx = (x0 + x1) / 2
    cy = y1 - diam / 2 + 5                                                 # the chin is the bottom of the circle
    box = alpha.getbbox()
    rgba = rgba.crop(box)
    cx, cy = cx - box[0], cy - box[1]
    k = min(1.0, max_side / max(rgba.size))
    if k < 1.0:
        rgba = rgba.resize((round(rgba.width * k), round(rgba.height * k)), Image.LANCZOS)
        cx, cy, diam = cx * k, cy * k, diam * k
    dst.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(dst)
    return {"cx": round(cx, 1), "cy": round(cy, 1), "diam": round(diam, 1)}
