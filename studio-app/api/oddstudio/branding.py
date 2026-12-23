"""Branding kits: a reusable look (logo, colours, text styles, watermark, intro/outro, end card) for videos.

- A kit holds a versioned, validated config (`SCHEMA`). Each video shape (9:16, 16:9, 1:1) can override any part of it.
- A story keeps a SNAPSHOT of the kit it was given, plus its own overrides. The kit is never changed by a story, and a
  change to the kit never reaches a story until the owner applies it again.
- A render gets one frozen `Brand` built from the snapshot, the overrides and the story's shape. A story with no kit has no
  `Brand` and renders exactly as before.
"""
from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import captions, emoji, formats
from .errors import StudioError
from .storage import storage

SCHEMA = 1
SHAPES = tuple(formats.ASPECTS)
IMAGE_KEY = re.compile(r"rf/brand/[0-9a-f]{32}\.png")
MAX_IMAGE_BYTES, MAX_IMAGE_SIDE, KEEP_SIDE = 5 << 20, 4096, 1024

HEX = ("hex",)
NO_HEX = ("hex_or_none",)


def _f(lo, hi): return ("float", lo, hi)
def _i(lo, hi): return ("int", lo, hi)


TEXT = {"font": ("choice", tuple(captions.FONTS)), "size": _i(*captions.SIZES), "color": HEX, "outline": _i(*captions.OUTLINES),
        "outline_color": HEX, "position": _f(*captions.POSITIONS), "align": ("choice", captions.ALIGNS), "margin": _i(0, 400),
        "background": NO_HEX, "background_opacity": _f(0, 1)}
BOX = {"font": ("choice", tuple(captions.FONTS)), "size": _i(20, 200), "color": HEX, "outline": _i(0, 12), "outline_color": HEX,
       "x": _f(0, 1), "y": _f(0, 1), "box": ("bool",), "box_color": HEX, "box_opacity": _f(0, 1)}
SECTIONS = {
    "text": {"headline": TEXT, "subtitles": {**TEXT, "highlight": HEX}, "overlay": TEXT},
    "watermark": {"enabled": ("bool",), "x": _f(0, 1), "y": _f(0, 1), "size": _f(0.04, 0.6), "opacity": _f(0.1, 1)},
    "intro": {"mode": ("choice", ("inherit", "off", "custom")), "text": ("text", 80), "seconds": _f(0.5, 6), **BOX},
    "outro": {"mode": ("choice", ("inherit", "off", "custom")), "text": ("text", 80), "seconds": _f(1, 8), "background": HEX, **BOX},
    "cta": {"enabled": ("bool",), "text": ("text", 60), "seconds": _f(1, 10), **BOX},
    "end_screen": {"enabled": ("bool",), "seconds": _f(2, 10), "logo": ("bool",), "logo_x": _f(0, 1), "logo_y": _f(0, 1),
                   "logo_size": _f(0.1, 0.8)},
}
IDENTITY = {"logo": ("image",), "watermark_image": ("image",), "font": ("choice", tuple(captions.FONTS)),
            "colors": {"primary": HEX, "secondary": HEX, "accent": HEX, "background": HEX}}


def default() -> dict:
    """A kit that changes nothing visible but the watermark switched off: every text style is today's built-in one."""
    top = {"font": "sans", "size": 68, "color": "#FFFFFF", "outline": 6, "outline_color": "#101010", "position": 0.22,
           "align": "center", "margin": 70, "background": "none", "background_opacity": 0.6}
    box = {"font": "sans", "color": "#FFFFFF", "outline": 6, "outline_color": "#101010", "box": False, "box_color": "#000000",
           "box_opacity": 0.6}
    return {"schema": SCHEMA,
            "identity": {"logo": None, "watermark_image": None, "font": "sans",
                         "colors": {"primary": "#2F6BFF", "secondary": "#101010", "accent": "#FFE426", "background": "#0D1117"}},
            "text": {"headline": {**top, "position": 0.12}, "overlay": dict(top),
                     "subtitles": {**top, "size": 82, "outline": 7, "position": 0.66, "highlight": "#FFE426"}},
            "watermark": {"enabled": False, "x": 0.94, "y": 0.05, "size": 0.16, "opacity": 0.8},
            "intro": {"mode": "inherit", "text": "", "seconds": 2.0, **box, "size": 78, "x": 0.5, "y": 0.4},
            "outro": {"mode": "inherit", "text": "", "seconds": 2.0, "background": "#0D1117", **box, "size": 96, "x": 0.5, "y": 0.5},
            "cta": {"enabled": False, "text": "", "seconds": 3.0, **box, "size": 56, "x": 0.5, "y": 0.84},
            "end_screen": {"enabled": False, "seconds": 4.0, "logo": True, "logo_x": 0.5, "logo_y": 0.3, "logo_size": 0.4},
            "formats": {s: {} for s in SHAPES}}


# ---- validation ----------------------------------------------------------------------------------------------------

def _value(spec: tuple, v, path: str):
    kind = spec[0]
    try:
        if kind == "hex":
            if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
                return v.upper()
        elif kind == "hex_or_none":
            if v == "none":
                return v
            if isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v):
                return v.upper()
        elif kind in ("int", "float"):
            if not isinstance(v, bool) and isinstance(v, (int, float)) and v == v and abs(v) != float("inf"):
                if spec[1] <= v <= spec[2]:
                    return int(v) if kind == "int" else round(float(v), 4)
                raise StudioError(f"{path} must be between {spec[1]} and {spec[2]}")
        elif kind == "bool":
            if isinstance(v, bool):
                return v
        elif kind == "choice":
            if v in spec[1]:
                return v
        elif kind == "text":
            if isinstance(v, str):
                return " ".join(v.split())[:spec[1]]
        elif kind == "image":
            return _image(v, path)
    except StudioError:
        raise
    raise StudioError(f"{path} is not valid")


def _image(v, path: str):
    if v is None:
        return None
    if not (isinstance(v, dict) and isinstance(v.get("key"), str) and IMAGE_KEY.fullmatch(v["key"])):
        raise StudioError(f"{path} must be an image uploaded for branding")
    return {"key": v["key"], "name": str(v.get("name") or "")[:100], "width": int(v.get("width") or 0), "height": int(v.get("height") or 0)}


def _walk(spec: dict, given, path: str, partial: bool, base: dict | None):
    if not isinstance(given, dict):
        raise StudioError(f"{path or 'the kit'} must be an object")
    out = {} if partial else copy.deepcopy(base or {})
    for k, v in given.items():
        if k not in spec:
            raise StudioError(f"unknown branding setting {path}{k}")
        sub = spec[k]
        here = f"{path}{k}"
        out[k] = _walk(sub, v, here + ".", partial, (base or {}).get(k)) if isinstance(sub, dict) else _value(sub, v, here)
    return out


def clean(config, *, partial: bool = False) -> dict:
    """The validated config. A full one has every setting (missing ones take their default); a partial one (a story's
    overrides) has only what was given. Unknown settings are refused, not ignored."""
    if not isinstance(config, dict):
        raise StudioError("the branding settings must be an object")
    given = {k: v for k, v in config.items() if k not in ("schema", "formats")}
    if config.get("schema", SCHEMA) != SCHEMA:
        raise StudioError(f"this branding schema is version {config.get('schema')}; this studio understands {SCHEMA}")
    spec = {**SECTIONS, "identity": IDENTITY}
    out = _walk(spec, given, "", partial, None if partial else default())
    shapes = config.get("formats", {})
    if not isinstance(shapes, dict) or set(shapes) - set(SHAPES):
        raise StudioError(f"formats can only contain {', '.join(SHAPES)}")
    own = {s: _walk(SECTIONS, shapes.get(s, {}), f"formats.{s}.", True, None) for s in SHAPES if s in shapes}
    out["formats"] = {s: own.get(s, {}) for s in SHAPES} if not partial else own
    if not partial:
        out["schema"] = SCHEMA
    return out


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def for_shape(config: dict, aspect: str) -> dict:
    """What a video of this shape uses: the kit's settings with that shape's own changes laid over them."""
    base = {k: v for k, v in config.items() if k != "formats"}
    own = (config.get("formats") or {}).get(aspect, {})
    out = merge(base, own)
    mark, said = out.get("watermark") or {}, (own.get("watermark") or {})
    if aspect == "1:1" and mark.get("y", 1) < 0.5 and "y" not in said:
        # a square picture has its headline on the black above it: a mark in the top corner would sit on the headline
        out["watermark"] = {**mark, "x": said.get("x", 0.94), "y": 0.74}
    return out


# ---- images --------------------------------------------------------------------------------------------------------

def store_image(data: bytes) -> dict:
    """A logo or watermark picture, checked, stripped of metadata and kept as a PNG no larger than KEEP_SIDE."""
    from PIL import Image, UnidentifiedImageError
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise StudioError(f"send a picture of up to {MAX_IMAGE_BYTES >> 20} MB")
    try:
        img = Image.open(io.BytesIO(data))
        fmt, size = img.format, img.size
        if fmt not in ("PNG", "JPEG", "WEBP"):
            raise StudioError("use a PNG, JPEG or WebP picture")
        if max(size) > MAX_IMAGE_SIDE or min(size) < 16:
            raise StudioError(f"the picture must be between 16 and {MAX_IMAGE_SIDE} pixels on each side")
        img = img.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError):
        raise StudioError("that file is not a picture the studio can read")
    except Image.DecompressionBombError:
        raise StudioError("that picture is too large")
    if max(img.size) > KEEP_SIDE:
        img.thumbnail((KEEP_SIDE, KEEP_SIDE), Image.LANCZOS)
    key = f"rf/brand/{uuid.uuid4().hex}.png"
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "i.png"
        img.save(path, "PNG")
        storage().put_file(key, path, "image/png")
    return {"key": key, "name": "", "width": img.width, "height": img.height}


# ---- a story's branding --------------------------------------------------------------------------------------------

def snapshot_of(kit) -> dict:
    return {"kit_id": kit.id, "kit_name": kit.name, "kit_version": kit.version, "snapshot": clean(kit.config), "overrides": {}}


def raw(p) -> dict | None:
    """The story's whole branding config (snapshot with its overrides on top), or None for no kit."""
    b = p.branding or {}
    return merge(b["snapshot"], b.get("overrides") or {}) if b.get("snapshot") else None


def stamp(p) -> str:
    """Changes whenever what a render would look like changes through branding; empty for a story without a kit."""
    b = p.branding or {}
    if not b.get("snapshot"):
        return ""
    return hashlib.sha256(json.dumps([b["snapshot"], b.get("overrides") or {}], sort_keys=True).encode()).hexdigest()[:16]


def freeze(p) -> "Brand | None":
    """One immutable Brand for one render."""
    config = raw(p)
    return Brand(json.dumps(for_shape(config, p.aspect), sort_keys=True), p.aspect) if config else None


# ---- drawing -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Brand:
    """The branding of one render. Frozen: it is a JSON string, so nothing downstream can change it."""
    settings: str
    aspect: str

    @property
    def cfg(self) -> dict:
        return json.loads(self.settings)

    def looks(self, timeline_look: dict | None) -> dict:
        """Text looks for the renderer: the kit's, with what the owner set on the timeline laid over them. A value on the
        timeline that is just the built-in default is not a choice, so it does not hide the kit's."""
        text, look = self.cfg["text"], dict(timeline_look or {})
        out = dict(look)
        for kind, key in (("headline", "headline"), ("subtitles", "subtitles"), ("overlay", "top")):
            own = {k: v for k, v in (look.get(key) or {}).items() if v != captions.LOOKS.get(key, {}).get(k)}
            out[key] = {**text[kind], **own}
        return out

    def inheriting(self, *parts: str) -> "Brand":
        """The same brand, with these parts (intro, outro) left to the video's own setting."""
        c = self.cfg
        for part in parts:
            c[part]["mode"] = "inherit"
        return Brand(json.dumps(c, sort_keys=True), self.aspect)

    def intro_drawn(self) -> bool:
        return self.cfg["intro"]["mode"] == "custom"

    def outro_mode(self) -> str:
        return self.cfg["outro"]["mode"]

    def end(self, plain_outro: str) -> dict | None:
        """The end card, or None when the video has none. `plain_outro` is the video's own outro text."""
        c = self.cfg
        if c["end_screen"]["enabled"]:
            return {"seconds": c["end_screen"]["seconds"], "color": c["outro"]["background"] if c["outro"]["mode"] == "custom" else "#0D1117"}
        if c["outro"]["mode"] == "custom":
            return {"seconds": c["outro"]["seconds"], "color": c["outro"]["background"]}
        if c["outro"]["mode"] == "off":
            return None
        return {"seconds": 2.0, "color": "#0D1117"} if plain_outro else None

    def _row(self, name: str, e: dict) -> str:
        boxed = bool(e.get("box"))
        return captions.style_row(name, {"font": e["font"], "size": e["size"], "color": e["color"], "outline_color": e["outline_color"],
                                         "outline": e["outline"], "shadow": 2, "align": "center", "from": "top", "mv": 0, "margin": 40,
                                         "background": e["box_color"] if boxed else "none", "background_opacity": e["box_opacity"]})

    def ass(self, page: tuple[int, int], t: float, total: float, plain_outro: str = "") -> tuple[list[str], str]:
        """(style rows, dialogue lines) for the intro, outro and call to action, placed by their own x and y."""
        c, rows, out = self.cfg, [], []

        def put(style: str, e: dict, text: str, a: float, b: float):
            if text and b - a >= 0.01:
                rows.append(self._row(style, e))
                out.append(captions.event(a, b, style, "{\\an5\\pos(%d,%d)}" % (round(e["x"] * page[0]), round(e["y"] * page[1]))
                                          + captions.clean(text)))
        if c["intro"]["mode"] == "custom":
            put("BrandIntro", c["intro"], c["intro"]["text"], 0.0, min(c["intro"]["seconds"], t))
        if self.end(plain_outro) and c["outro"]["mode"] == "custom":
            put("BrandOutro", c["outro"], c["outro"]["text"], t, total)
        if c["cta"]["enabled"]:
            put("BrandCta", c["cta"], c["cta"]["text"], max(total - c["cta"]["seconds"], 0.0), total)
        return rows, "".join(out)

    def overlays(self, files: dict, work: Path, frame: tuple[int, int], t: float, total: float, has_end: bool) -> list:
        """Pictures laid over the video: the watermark all through, the logo on the end card. `files` maps an image key to a
        file; pictures are scaled and made see-through here, so FFmpeg only has to place them."""
        from PIL import Image
        c, out = self.cfg, []

        def lay(key: str, x: float, y: float, share: float, opacity: float, times: list, n: int):
            src = files.get(key)
            if not src:
                return
            img = Image.open(src).convert("RGBA")
            w = max(int(frame[0] * share), 8)
            img = img.resize((w, max(int(img.height * w / img.width), 2)), Image.LANCZOS)
            if opacity < 1:
                img.putalpha(img.getchannel("A").point(lambda a: int(a * opacity)))
            path = work / f"brand{n}.png"
            img.save(path)
            out.append(emoji.Overlay(str(path), round((frame[0] - img.width) * x), round((frame[1] - img.height) * y),
                                     img.width, img.height, [[0.0, round(total, 3)] if times is None else times]))
        ident = c["identity"]
        mark = ident["watermark_image"] or ident["logo"]
        if c["watermark"]["enabled"] and mark:
            w = c["watermark"]
            lay(mark["key"], w["x"], w["y"], w["size"], w["opacity"], None, 1)
        if has_end and c["end_screen"]["enabled"] and c["end_screen"]["logo"] and ident["logo"]:
            e = c["end_screen"]
            lay(ident["logo"]["key"], e["logo_x"], e["logo_y"], e["logo_size"], 1.0, [round(t, 3), round(total, 3)], 2)
        return out

    def image_keys(self) -> list[str]:
        i = self.cfg["identity"]
        return [x["key"] for x in (i["logo"], i["watermark_image"]) if x]

    def fetch(self, work: Path) -> dict:
        """Download the pictures the kit uses. A missing one stops the render with a clear message."""
        files = {}
        for n, key in enumerate(self.image_keys()):
            try:
                files[key] = storage().get_to_file(key, work / f"brandimg{n}.png")
            except Exception:
                raise StudioError("a picture used by this story's branding is missing: upload it again in the branding kit")
        return files
