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
  face_features(h, expr)     where the eyes and the mouth are in one head image (found once from its pixels, cached)
  draw_face_overlays(c, P, f)  the face moments no head image shows, drawn in code over the head (owner 2026-12-10, no paid art):
                             closed eyes (channel eye, blinks too), tears (tear) and an open talking or chewing mouth (mo)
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


_features: dict = {}
OUTLINE_BAND = 9.0        # head units cut away along the head outline and the headwear before looking for the eyes and mouth
FEATURE_DEFAULT = {"eyes": [{"x": -26.0, "y": 6.0, "rx": 21.0, "ry": 20.0, "fill": (1.0, 1.0, 1.0)},
                            {"x": 26.0, "y": 6.0, "rx": 21.0, "ry": 20.0, "fill": (1.0, 1.0, 1.0)}],
                   "mouth": {"x": 0.0, "y": 42.0, "rx": 16.0, "ry": 6.0, "fill": (1.0, 1.0, 1.0)}, "found": False}


def _parts(mask, outside):
    """Connected pieces of a boolean mask (4-neighbour), each as (ys, xs); pieces that touch `outside` (the background: the head's own
    outline and the headwear) are left out."""
    import numpy as np
    from collections import deque
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        q, ys, xs, touches = deque([(y0, x0)]), [], [], False
        seen[y0, x0] = True
        while q:
            y, x = q.popleft()
            ys.append(y)
            xs.append(x)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w:
                    if outside[ny, nx]:
                        touches = True
                    elif mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))
                else:
                    touches = True
        if not touches:
            out.append((np.array(ys), np.array(xs)))
    return out


def face_features(h: dict, expr: str) -> dict:
    """The eyes and the mouth of one head image, in head units (origin = the head centre, head radius R), found from its pixels: the
    dark shapes that lie INSIDE the face (not joined to the head outline or the headwear). eyes: the shapes around the head's middle,
    grouped left and right (the eye outline with its pupil and lids); mouth: the shapes in the lower face. Each comes with the face
    colour next to it (what an overlay paints over the drawn feature). The code face's layout is used when an image has no clear
    features."""
    key = (h["dir"], h["files"][expr])
    if key in _features:
        return _features[key]
    out = FEATURE_DEFAULT
    try:
        import numpy as np
        from PIL import Image
        img = Image.open(Path(h["dir"]) / h["files"][expr]).convert("RGBA")
        step = 2 if max(img.size) > 300 else 1                      # half resolution is plenty to find features
        im = np.asarray(img).astype(float)[::step, ::step]
        a = h["anchors"][expr]
        k = 2 * R / a["diam"] * step
        yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]
        u, v = (xx - a["cx"] / step) * k, (yy - a["cy"] / step) * k
        lum = 0.299 * im[..., 0] + 0.587 * im[..., 1] + 0.114 * im[..., 2]
        opaque = im[..., 3] > 128
        dark = opaque & (lum < 110)
        light = opaque & (lum > 170)
        sat = (im[..., :3].max(axis=2) - im[..., :3].min(axis=2)) > 40   # coloured headwear or hair counts as outside the face
        # the head outline and the headwear: everything within OUTLINE_BAND of the background or of a coloured area (a far eye's lid
        # line in a three-quarter view runs into the outline, so the band is cut away rather than the shapes that touch it)
        band = ~opaque | sat
        for _ in range(max(1, round(OUTLINE_BAND / k))):
            grown = band.copy()
            grown[1:] |= band[:-1]
            grown[:-1] |= band[1:]
            grown[:, 1:] |= band[:, :-1]
            grown[:, :-1] |= band[:, 1:]
            band = grown
        parts = _parts(dark & ~band & (v > -0.45 * R), np.zeros_like(band))

        def feat(ps, grow=1.0):
            ys = np.concatenate([p[0] for p in ps])
            xs = np.concatenate([p[1] for p in ps])
            uu, vv = u[ys, xs], v[ys, xs]
            x0, x1, y0, y1 = float(uu.min()), float(uu.max()), float(vv.min()), float(vv.max())
            pad = 0.3 * max(x1 - x0, y1 - y0)
            near = light & (u > x0 - pad) & (u < x1 + pad) & (v > y0 - pad) & (v < y1 + pad)
            fill = tuple(float(np.median(im[..., i][near])) / 255 for i in range(3)) if near.sum() >= 8 else (1.0, 1.0, 1.0)
            return {"x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "rx": max(6.0, (x1 - x0) / 2 * grow),
                    "ry": max(4.0, (y1 - y0) / 2 * grow), "fill": fill}

        def centre(p):
            return float(u[p].mean()), float(v[p].mean()), float(v[p].max() - v[p].min())

        big = [p for p in parts if len(p[0]) >= 6]
        eye_parts = [p for p in big if -0.2 * R < centre(p)[1] < 0.3 * R and centre(p)[2] > 0.1 * R]
        mouth_parts = [p for p in big if centre(p)[1] > 0.33 * R]
        if eye_parts and mouth_parts:
            xs = sorted(centre(p)[0] for p in eye_parts)
            gaps = [(xs[i + 1] - xs[i], (xs[i + 1] + xs[i]) / 2) for i in range(len(xs) - 1)]
            split = max(gaps)[1] if gaps else 0.0
            left = [p for p in eye_parts if centre(p)[0] < split]
            right = [p for p in eye_parts if centre(p)[0] >= split]
            if left and right:
                out = {"eyes": [feat(left), feat(right)], "mouth": feat(mouth_parts), "found": True}
    except Exception:
        out = FEATURE_DEFAULT
    _features[key] = out
    return out


def draw_face_overlays(c, P: dict, f: dict) -> None:
    """Closed eyes, tears and an open mouth over a head image, in the code face's style, only when the pose asks for them."""
    import math
    c.save()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    if P.get("eye", 1.0) < 0.14:                                    # closed: lids over the drawn eyes (a smile curve when happy)
        for e in f["eyes"]:
            c.save()
            c.translate(e["x"], e["y"])
            c.scale(e["rx"] + 5, e["ry"] + 5)
            c.arc(0, 0, 1, 0, 2 * math.pi)
            c.restore()
            c.set_source_rgb(*e["fill"])
            c.fill()
            w = e["rx"] * 0.85
            c.move_to(e["x"] - w, e["y"] + 2)
            if P.get("happy", 0.0) > 0.5:
                c.curve_to(e["x"] - w / 2, e["y"] - 14, e["x"] + w / 2, e["y"] - 14, e["x"] + w, e["y"] + 2)
            else:
                c.curve_to(e["x"] - w / 2, e["y"] + 9, e["x"] + w / 2, e["y"] + 9, e["x"] + w, e["y"] + 2)
            c.set_source_rgb(0, 0, 0)
            c.set_line_width(6)
            c.stroke()
    tear = P.get("tear", 0.0)
    if tear > 0.02:                                                 # two streams running down from the eyes
        for e in f["eyes"]:
            x0, y0 = e["x"], e["y"] + e["ry"] * 0.9
            y1 = y0 + 62 * tear
            c.set_source_rgba(0.486, 0.796, 1.0, 0.95)
            c.set_line_width(9)
            c.move_to(x0, y0)
            c.line_to(x0, y1)
            c.stroke()
            c.arc(x0, y1 + 3, 7.5, 0, 2 * math.pi)
            c.fill()
    mo = P.get("mo", 0.0)
    if mo >= 0.05:                                                  # an open mouth over the drawn one (talking, chewing, a yawn)
        m = f["mouth"]
        c.save()
        c.translate(m["x"], m["y"])
        c.scale(max(m["rx"] * 1.15, 14.0), max(m["ry"] * 1.6, 9.0))
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(*m["fill"])
        c.fill()
        w = min(max(m["rx"] * 0.8, 11.0), 22.0)
        top = m["y"] - 6 + P.get("mc", 0.4) * 5
        bot = top + 6 + mo * 30
        c.move_to(m["x"] - w, top)
        c.curve_to(m["x"] - w / 2, top - 3, m["x"] + w / 2, top - 3, m["x"] + w, top)
        c.curve_to(m["x"] + w * 0.8, bot, m["x"] - w * 0.8, bot, m["x"] - w, top)
        c.close_path()
        c.set_source_rgb(0.29, 0.14, 0.14)
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(4.5)
        c.stroke()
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
    draw_face_overlays(c, P, face_features(h, h["order"][b]))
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
