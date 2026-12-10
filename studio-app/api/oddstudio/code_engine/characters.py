"""Characters as data (M1). Every short gets its own cast, designed by ChatGPT from the idea as character specs; there
is no built-in cast. A character the owner likes can be saved for reuse (cast.py), but that is optional, never the
default.

Character spec, version 1 (what the ChatGPT story prompt asks for; every field optional, missing ones take DEFAULT):
  {"spec_version": 1, "name": "Sam the saver",
   "body":   {"width": 1.0, "height": 1.0},          # 0.6-1.6 and 0.85-1.15 (1 = average); or "slim|average|broad",
                                                     #   "short|average|tall"
   "skin_tone": "#F1C9A5",                           # head colour: a human tone (SKIN_TONES names or any hex in the human
                                                     #   range); the house look "#FFFFFF" and non-human colours are only
                                                     #   accepted in explainer stories with "non_human": true
   "hair":     {"type": "none|short|neat|messy|long|curly|bun", "colour": "#3A2A20"},
   "headgear": {"type": "none|hard_hat|cap|beanie", "colour": "#F5C518"},   # hair shows as tufts under headgear
   "top":      {"colour": "#6FA8DC", "neckline": "none|v"},
   "bottom":   {"type": "none|trousers|shorts|skirt", "colour": "#2B3A67"},
   "shoes":    {"colour": "#4A3B30", "size": 1.0},   # size 0.7-1.4
   "hands":    {"colour": "#111111"},                # gloves
   "accessories": ["glasses", "tie", "tool_belt", "pencil"], "tie_colour": "#2B3A67",
   "signature_prop": "tape_measure",                 # a props.py id (what the character is known for), or null
   "face": {"mc": 0.4, "brow": 0.0, ...}}            # resting face (rig.FACE0 channels)
Colours are #RRGGBB or a COLOURS name. check(spec) returns the full spec and FLAGS for anything the renderer does not
support (unknown type, colour, accessory, prop or version): nothing is guessed, the story is held until it is fixed.

Drawing (draw_face / draw_char) is anim.py v6's with its 'perf' / 'cons' branches turned into spec fields, so Video 1's
two builders (written as specs in stories/video1_perfectionist.py) draw pixel-identically to v6."""
from __future__ import annotations

import copy
import math
import re

import cairo

from .draw import FLOOR, fs, line, quad, rgb
from .props import PROPS, get_prop, hand_tool_by_code
from .rig import ARM, HAND_POSES, LEG, R, ik

SPEC_VERSION = 1
HAIR = ("none", "short", "neat", "messy", "long", "curly", "bun")
HEADGEAR = ("none", "hard_hat", "cap", "beanie")
BOTTOMS = ("none", "trousers", "shorts", "skirt")
NECKLINES = ("none", "v")
ACCESSORIES = ("glasses", "tie", "tool_belt", "pencil")
WIDTH_WORDS = {"slim": 0.8, "thin": 0.8, "average": 1.0, "medium": 1.0, "broad": 1.2, "wide": 1.2, "stocky": 1.25}
HEIGHT_WORDS = {"short": 0.9, "average": 1.0, "medium": 1.0, "tall": 1.1}
COLOURS = {
    "white": "#F4F4F2", "yellow": "#F5C518", "orange": "#F08A3C", "blue": "#6FA8DC", "light blue": "#CFE0EE",
    "navy": "#2B3A67", "red": "#D9534F", "green": "#7C9A6B", "dark green": "#3D6B4F", "black": "#222222",
    "grey": "#9AA3AD", "gray": "#9AA3AD", "brown": "#6B4226", "dark brown": "#3A2A20", "tan": "#D9A066",
    "pink": "#E8899A", "purple": "#8E6CB0", "teal": "#2A9D8F", "beige": "#E6D3B3", "blonde": "#E8C872",
}
# Human skin tones (light to deep): the default palette for every explainer character. A non-human colour (green, blue,
# purple ...) is only accepted when the character says "non_human": true, which the story prompt allows only when the
# idea asks for it (an alien, a monster, a robot ...).
SKIN_TONES = {
    "fair": "#FBE0CC", "light": "#F1C9A5", "light medium": "#E8B58C", "medium": "#D9A066", "olive": "#C8956B",
    "tan": "#C68642", "brown": "#A86B3C", "medium brown": "#8D5524", "dark": "#82502E",
}
# Readability (owner 2026-12-01): the eyes, brows and mouth are drawn in black, so a face must keep a minimum contrast with
# black, and a near-black or saturated-blue face is refused unless the story explicitly asks for it ("explicit_face_colour").
MIN_FACE_CONTRAST = 3.0
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
TORSO_PX, SHOE_PX = 28, 19          # body width 1.0 / shoe size 1.0 in drawing units

DEFAULT = {
    "spec_version": SPEC_VERSION, "name": "Character",
    "body": {"width": 1.0, "height": 1.0}, "skin_tone": "#FFFFFF",
    "hair": {"type": "short", "colour": "#2E2A29"}, "headgear": {"type": "none", "colour": "#F5C518"},
    "top": {"colour": "#8FB8DE", "neckline": "none"}, "bottom": {"type": "none", "colour": "#2B3A67"},
    "shoes": {"colour": "#4A3B30", "size": 1.0}, "hands": {"colour": "#111111"},
    "accessories": [], "tie_colour": "#2B3A67", "signature_prop": None, "face": {},
    # the drawing style of the body: "classic" (Video 1's: torso blob, mitten hands) or "line" (the stickman style lock: a single
    # line torso, thin limbs, open hook hands, line feet) and whether the cheeks blush
    "body_style": "classic", "blush": True,
}
_RIDGE = {"#F5C518": "#E0AC00", "#F4F4F2": "#D6D6D2"}   # hard-hat ridge colours used by Video 1


def merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _flag(flags, field, value, message):
    flags.append({"field": field, "value": value, "message": message})


def _colour(flags, field, v):
    if isinstance(v, str) and HEX.match(v):
        return v.upper()
    if isinstance(v, str) and v.strip().lower() in COLOURS:
        return COLOURS[v.strip().lower()]
    _flag(flags, field, v, f"{field}: colour {v!r} not supported (use #RRGGBB or one of: {', '.join(COLOURS)})")
    return None


def contrast_with_black(hex_colour: str) -> float:
    """WCAG contrast ratio of a colour against black (1 = none, 21 = white)."""
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(hex_colour)
    return (0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b) + 0.05) / 0.05


def is_saturated_blue(hex_colour: str) -> bool:
    import colorsys
    h, sat, v = colorsys.rgb_to_hsv(*rgb(hex_colour))
    return 190 <= h * 360 <= 265 and sat >= 0.45 and v >= 0.2


def is_human_skin(hex_colour: str) -> bool:
    """True when the colour is within the human skin range: a warm hue (red to yellow-orange), moderate saturation, and
    neither white nor near black. (White is the stick-man house look, not a human tone.)"""
    import colorsys
    r, g, b = rgb(hex_colour)
    h, sat, v = colorsys.rgb_to_hsv(r, g, b)
    return (h * 360 <= 45 or h * 360 >= 350) and 0.10 <= sat <= 0.75 and 0.15 <= v <= 1.0 and r >= g >= b - 0.02


def _skin(flags, field, v, strict: bool, explicit: bool = False):
    """A skin tone: a SKIN_TONES name or hex; in strict mode (explainer stories) the hex must be a human tone. Every face keeps
    MIN_FACE_CONTRAST with black (readable eyes and mouth); near-black and saturated-blue faces need explicit_face_colour."""
    if isinstance(v, str) and v.strip().lower() in SKIN_TONES:
        return SKIN_TONES[v.strip().lower()]
    col = _colour(flags, field, v)
    if col is not None and not explicit:
        c = contrast_with_black(col)
        if c < MIN_FACE_CONTRAST:
            _flag(flags, field, v, f"{field}: {v!r} is too dark for the eyes and mouth to read (contrast {c:.1f}:1 with black, "
                  f"minimum {MIN_FACE_CONTRAST:g}:1); use a lighter tone, or set \"explicit_face_colour\": true when the story "
                  f"really asks for it")
            return None
        if is_saturated_blue(col):
            _flag(flags, field, v, f"{field}: {v!r} is a saturated blue face; use another colour, or set "
                  f"\"explicit_face_colour\": true when the story really asks for it")
            return None
    if col is not None and strict and col != "#FFFFFF" and not is_human_skin(col):
        _flag(flags, field, v, f"{field}: {v!r} is not a human skin tone; use one of: {', '.join(SKIN_TONES)} (or a hex in "
              f"that range). Non-human colours are only allowed when the story asks for it (set \"non_human\": true)")
        return None
    return col


def _number(flags, field, v, words, lo, hi):
    if isinstance(v, str) and v.strip().lower() in words:
        return words[v.strip().lower()]
    try:
        f = float(v)
    except (TypeError, ValueError):
        _flag(flags, field, v, f"{field}: {v!r} not supported (a number {lo}-{hi} or one of: {', '.join(words)})")
        return None
    if not lo <= f <= hi:
        _flag(flags, field, v, f"{field}: {f:g} outside {lo}-{hi}")
        return None
    return f


def _choice(flags, field, v, allowed):
    if v in allowed:
        return v
    _flag(flags, field, v, f"{field}: {v!r} not supported (supported: {', '.join(allowed)}); new drawing needed")
    return None


def _SIGNATURE_PROPS() -> list:
    """What a character can be known for: objects and hand tools (furniture is part of a scene, not carried)."""
    return [k for k, p in PROPS.items() if p.kind != "furniture"]


def check(spec: dict, where: str = "character", strict_skin: bool = False) -> tuple[dict | None, list[dict]]:
    """A character spec (v1) -> (full spec, flags). Flags name every unsupported feature; nothing is guessed. The
    full spec is None when there are flags."""
    flags: list[dict] = []
    if not isinstance(spec, dict):
        _flag(flags, where, spec, f"{where}: a character must be a spec object")
        return None, flags
    v = spec.get("spec_version", SPEC_VERSION)
    if v != SPEC_VERSION:
        _flag(flags, f"{where}.spec_version", v, f"{where}: spec_version {v!r} not supported (this renderer reads {SPEC_VERSION})")
    known = set(DEFAULT) | {"id", "notes", "description", "non_human", "explicit_face_colour", "heads"}
    for k in spec:
        if k not in known:
            _flag(flags, f"{where}.{k}", spec[k], f"{where}: field {k!r} not supported (fields: {', '.join(sorted(DEFAULT))})")
    full = merge(DEFAULT, {k: spec[k] for k in spec if k in DEFAULT})
    p = f"{where}."
    full["body"]["width"] = _number(flags, p + "body.width", full["body"].get("width"), WIDTH_WORDS, 0.6, 1.6)
    full["body"]["height"] = _number(flags, p + "body.height", full["body"].get("height"), HEIGHT_WORDS, 0.85, 1.15)
    full["skin_tone"] = _skin(flags, p + "skin_tone", full["skin_tone"], strict_skin and not spec.get("non_human"),
                             bool(spec.get("explicit_face_colour")))
    full["non_human"] = bool(spec.get("non_human"))
    if spec.get("heads"):
        full["heads"] = spec["heads"]                 # a head-image manifest id (cut-out characters): heads.attach resolves it
    if full.get("body_style") not in ("classic", "line"):
        _flag(flags, p + "body_style", full.get("body_style"), f"{p}body_style: {full.get('body_style')!r} not supported (classic, line)")
    full["blush"] = bool(full.get("blush"))
    full["hair"]["type"] = _choice(flags, p + "hair.type", full["hair"].get("type"), HAIR)
    full["hair"]["colour"] = _colour(flags, p + "hair.colour", full["hair"].get("colour"))
    full["headgear"]["type"] = _choice(flags, p + "headgear.type", full["headgear"].get("type"), HEADGEAR)
    full["headgear"]["colour"] = _colour(flags, p + "headgear.colour", full["headgear"].get("colour"))
    full["top"]["colour"] = _colour(flags, p + "top.colour", full["top"].get("colour"))
    full["top"]["neckline"] = _choice(flags, p + "top.neckline", full["top"].get("neckline", "none"), NECKLINES)
    full["bottom"]["type"] = _choice(flags, p + "bottom.type", full["bottom"].get("type"), BOTTOMS)
    full["bottom"]["colour"] = _colour(flags, p + "bottom.colour", full["bottom"].get("colour"))
    full["shoes"]["colour"] = _colour(flags, p + "shoes.colour", full["shoes"].get("colour"))
    full["shoes"]["size"] = _number(flags, p + "shoes.size", full["shoes"].get("size"), {}, 0.7, 1.4)
    full["hands"]["colour"] = _colour(flags, p + "hands.colour", full["hands"].get("colour"))
    full["tie_colour"] = _colour(flags, p + "tie_colour", full["tie_colour"])
    acc = full.get("accessories") or []
    if not isinstance(acc, list):
        _flag(flags, p + "accessories", acc, f"{where}: accessories must be a list")
        acc = []
    for a in acc:
        _choice(flags, p + "accessories", a, ACCESSORIES)
    full["accessories"] = [a for a in acc if a in ACCESSORIES]
    sp = full.get("signature_prop")
    if sp not in (None, "", "none") and sp not in _SIGNATURE_PROPS():
        _flag(flags, p + "signature_prop", sp, f"{where}: prop {sp!r} cannot be a signature prop ({', '.join(_SIGNATURE_PROPS())}); "
              f"new prop needed")
    full["signature_prop"] = sp if sp in _SIGNATURE_PROPS() else None
    if not isinstance(full.get("face"), dict):
        full["face"] = {}
    return (None if flags else full), flags


def resolve(spec: dict) -> dict:
    """check() that raises ValueError with every flag (for code that builds scenes directly)."""
    full, flags = check(spec)
    if flags:
        raise ValueError("; ".join(f["message"] for f in flags))
    return full


def schema() -> dict:
    """What a character spec may contain (shown to ChatGPT in the story prompt and in the cast editor)."""
    return {"spec_version": SPEC_VERSION, "body.width": "0.6-1.6 or " + "|".join(WIDTH_WORDS),
            "body.height": "0.85-1.15 or " + "|".join(HEIGHT_WORDS), "skin_tone": "|".join(SKIN_TONES) + " or a human-range #RRGGBB",
            "non_human": "true only when the idea asks for a non-human character (then any readable skin colour)",
            "explicit_face_colour": "true only when the story explicitly asks for a near-black or saturated-blue face",
            "hair.type": list(HAIR), "headgear.type": list(HEADGEAR), "top.neckline": list(NECKLINES),
            "bottom.type": list(BOTTOMS), "shoes.size": "0.7-1.4", "accessories": list(ACCESSORIES),
            "signature_prop": sorted(_SIGNATURE_PROPS()), "colours": "#RRGGBB or " + ", ".join(COLOURS)}


# ---------- drawing (anim.py v6, spec-driven) ----------
def _shade(col: str, k: float) -> str:
    r, g, b = rgb(col)
    return "#%02X%02X%02X" % (int(r * 255 * k), int(g * 255 * k), int(b * 255 * k))


def _ridge(col: str) -> str:
    return _RIDGE.get(col, _shade(col, 0.88))


def _head_gradient(skin: str):
    g = cairo.RadialGradient(-24, -30, 8, 0, 0, R * 1.08)
    if skin.upper() == "#FFFFFF":   # the house look (anim.py's exact stops)
        g.add_color_stop_rgb(0, 1, 1, 1)
        g.add_color_stop_rgb(0.58, 1, 1, 1)
        g.add_color_stop_rgb(1, 0.80, 0.80, 0.81)
    else:
        r, gg, b = rgb(skin)
        g.add_color_stop_rgb(0, min(1, r * 1.04), min(1, gg * 1.04), min(1, b * 1.04))
        g.add_color_stop_rgb(0.58, r, gg, b)
        g.add_color_stop_rgb(1, r * 0.8, gg * 0.8, b * 0.8)
    return g


def draw_face(c, P, spec):
    eye, brow, mc, mo = P['eye'], P['brow'], P['mc'], P['mo']
    hair, hg = spec["hair"], spec["headgear"]["type"]
    acc = spec["accessories"]
    if hair["type"] == "long":
        draw_long_hair_back(c, hair["colour"])
    # head
    c.arc(0, 0, R, 0, 2 * math.pi)
    c.set_source(_head_gradient(spec["skin_tone"]))
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(5)
    c.stroke()
    # blush (the stickman style lock draws none)
    for sx in ((-1, 1) if spec.get("blush", True) else ()):
        c.save()
        c.translate(sx * 46, 24)
        c.scale(15, 8)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(0.96, 0.58, 0.60, 0.75)
        c.fill()
    if "pencil" in acc:
        draw_pencil(c)
    if hg == "none":
        HAIR_TOP.get(hair["type"], lambda c, col: None)(c, hair["colour"])
    # eyes
    for sx in (-1, 1):
        ex, ey = sx * 26, 6
        if eye < 0.14:
            c.set_source_rgb(0, 0, 0)
            c.set_line_width(4.5)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(ex - 15, ey + 4)
            if P['happy'] > 0.5:
                quad(c, (ex - 15, ey + 4), (ex, ey - 14), (ex + 15, ey + 4))
            else:
                quad(c, (ex - 15, ey + 2), (ex, ey + 9), (ex + 15, ey + 2))
            c.stroke()
            continue
        c.save()
        c.translate(ex, ey)
        c.scale(1, eye)
        c.arc(0, 0, 20, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.save()
        c.clip_preserve()
        c.new_path()
        px, py = ex + P['px'] * 7, ey + P['py'] * 7 + 2
        c.arc(px, py, 11.5, 0, 2 * math.pi)
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.fill()
        c.arc(px + 3.5, py - 4, 3.6, 0, 2 * math.pi)
        c.set_source_rgb(1, 1, 1)
        c.fill()
        c.restore()
        c.save()
        c.translate(ex, ey)
        c.scale(1, eye)
        c.arc(0, 0, 20, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3.5)
        c.stroke()
        if eye < 0.85:  # upper lid line when squinting
            c.set_line_width(4)
            c.move_to(ex - 21, ey - 20 * eye + 1)
            c.line_to(ex + 21, ey - 20 * eye + 1)
            c.stroke()
    # brows
    base = -26 + P['brow_y']
    for sx in (-1, 1):
        outer = (sx * 42, base + brow * 4)
        inner = (sx * 12, base - brow * 9)
        line(c, [outer, inner], 6)
    # tears (channel `tear`, 0..1): two streams running down from the eyes
    tear = P.get('tear', 0.0)
    if tear > 0.02:
        for sx in (-1, 1):
            x0, y0 = sx * 28, 30 + 6 * (1 - eye)
            y1 = y0 + 62 * tear
            c.set_source_rgba(*rgb('#7CCBFF'), 0.95)
            c.set_line_width(9)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(x0, y0)
            c.line_to(x0 + sx * 3, y1)
            c.stroke()
            c.arc(x0 + sx * 3, y1 + 3, 7.5, 0, 2 * math.pi)
            c.fill()
    # mouth
    w = 16 if mo < 0.05 else 13 + mo * 4
    my = 42
    if mo < 0.05:
        c.move_to(-w, my)
        quad(c, (-w, my), (0, my + mc * 14), (w, my))
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(4.5)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.stroke()
    else:
        top = my + mc * 6
        c.move_to(-w, my)
        quad(c, (-w, my), (0, top), (w, my))
        quad(c, (w, my), (0, top + mo * 34), (-w, my))
        c.close_path()
        c.set_source_rgb(*rgb('#4a2323'))
        c.fill_preserve()
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3.5)
        c.stroke()
    if "glasses" in acc:
        draw_glasses(c)
    tufts = hair["colour"] if hair["type"] != "none" else None
    col = spec["headgear"]["colour"]
    if hg == "hard_hat":
        draw_hardhat(c, col, _ridge(col), tufts)
    elif hg == "cap":
        draw_cap(c, col, tufts)
    elif hg == "beanie":
        draw_beanie(c, col, tufts)


def draw_pencil(c):
    """Pencil tucked behind the right ear (drawn before the hair line)."""
    c.save()
    c.translate(R - 4, -26)
    c.rotate(-0.9)
    c.rectangle(-6, -34, 12, 50)
    fs(c, '#F4C542', 3)
    c.move_to(-6, 16)
    c.line_to(0, 30)
    c.line_to(6, 16)
    c.close_path()
    fs(c, '#F2D3A8', 3)
    c.rectangle(-6, -42, 12, 9)
    fs(c, '#E8899A', 3)
    c.restore()


def draw_neat_hair(c, col='#4A3426'):
    c.move_to(-R - 1, -4)
    c.curve_to(-R - 10, -R - 8, R * 0.25, -R - 30, R + 3, -20)
    c.line_to(R - 2, -6)
    c.curve_to(R - 8, -24, R - 18, -32, R - 26, -34)
    c.curve_to(R * 0.1, -44, -R * 0.5, -30, -R + 14, -30)
    c.line_to(-R + 8, -4)
    c.close_path()
    fs(c, col, 4)
    c.set_source_rgba(1, 1, 1, 0.35)
    c.set_line_width(3)
    c.move_to(-R * 0.42, -R - 2)
    c.curve_to(-R * 0.30, -R + 20, -R * 0.20, -56, -R * 0.18, -44)
    c.stroke()


def draw_short_hair(c, col):
    """A close crop over the top of the head."""
    c.move_to(-R + 2, -18)
    c.curve_to(-R - 4, -R - 6, R + 4, -R - 6, R - 2, -18)
    c.curve_to(R - 10, -30, R - 26, -38, R - 34, -36)
    c.curve_to(R * 0.2, -46, -R * 0.4, -46, -R + 30, -36)
    c.curve_to(-R + 20, -36, -R + 10, -30, -R + 2, -18)
    c.close_path()
    fs(c, col, 4)


def draw_messy_hair(c, col='#3A2A20'):
    """Spiky tufts over the top of the head."""
    c.move_to(-R - 2, -6)
    pts = [(-R - 8, -40), (-R + 10, -52), (-R + 4, -78), (-R + 34, -72), (-28, -R - 22), (-6, -R - 6),
           (12, -R - 26), (26, -R - 4), (R - 22, -R - 12), (R - 20, -60), (R + 12, -58), (R - 2, -30),
           (R + 6, -6)]
    for p in pts:
        c.line_to(*p)
    c.line_to(R - 6, -10)
    c.curve_to(R - 20, -36, -R + 22, -40, -R + 8, -8)
    c.close_path()
    fs(c, col, 4)


def draw_curly_hair(c, col):
    """A crown of curls."""
    for i in range(9):
        a = math.pi * (1.02 + 0.96 * i / 8)
        c.new_sub_path()
        c.arc(math.cos(a) * (R - 4), math.sin(a) * (R - 4) - 6, 22, 0, 2 * math.pi)
    fs(c, col, 3.5)


def draw_bun_hair(c, col):
    c.new_sub_path()
    c.arc(0, -R - 14, 24, 0, 2 * math.pi)
    fs(c, col, 4)
    draw_short_hair(c, col)


def draw_long_hair_back(c, col):
    """Long hair falling behind the head to the shoulders (drawn before the head)."""
    c.move_to(-R - 6, -10)
    c.curve_to(-R - 16, 40, -R - 6, 90, -R + 14, 104)
    c.line_to(R - 14, 104)
    c.curve_to(R + 6, 90, R + 16, 40, R + 6, -10)
    c.close_path()
    fs(c, col, 4)


def draw_long_hair_top(c, col):
    draw_neat_hair(c, col)


HAIR_TOP = {"short": draw_short_hair, "neat": draw_neat_hair, "messy": draw_messy_hair, "curly": draw_curly_hair,
            "bun": draw_bun_hair, "long": draw_long_hair_top}


def draw_glasses(c):
    c.set_line_width(4)
    for sx in (-1, 1):
        c.arc(sx * 26, 6, 26, 0, 2 * math.pi)
        c.set_source_rgba(0.75, 0.88, 1.0, 0.18)
        c.fill_preserve()
        c.set_source_rgb(*rgb('#1d1d1d'))
        c.stroke()
    c.move_to(-4, 2)
    c.curve_to(-2, -4, 2, -4, 4, 2)
    c.stroke()
    for sx in (-1, 1):
        c.move_to(sx * 52, 2)
        c.line_to(sx * (R - 1), -6)
        c.stroke()


def _hair_tufts(c, hair):
    if not hair:
        return
    for sx in (-1, 1):
        for k in range(2):
            bx, by = sx * (R - 8), -38 + k * 11
            c.move_to(bx, by)
            c.line_to(bx + sx * (17 - k * 4), by + 2)
            c.line_to(bx + sx * 2, by + 9)
            c.close_path()
            fs(c, hair, 2.5)


def draw_hardhat(c, col='#F5C518', ridge='#E0AC00', hair='#2E2A29'):
    _hair_tufts(c, hair)
    c.move_to(-R - 4, -40)
    c.curve_to(-R + 2, -R - 46, R - 2, -R - 46, R + 4, -40)
    c.close_path()
    fs(c, col, 4.5)
    c.rectangle(-9, -R - 30, 18, R - 14)
    fs(c, ridge, 3)
    c.set_source_rgba(1, 1, 1, 0.45)
    c.set_line_width(5)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.arc(-14, -50, 40, math.pi * 1.15, math.pi * 1.45)
    c.stroke()
    c.new_sub_path()
    x0, y0, w, h, r = -R - 18, -50, 2 * R + 36, 13, 6
    c.arc(x0 + w - r, y0 + r, r, -math.pi / 2, 0)
    c.arc(x0 + w - r, y0 + h - r, r, 0, math.pi / 2)
    c.arc(x0 + r, y0 + h - r, r, math.pi / 2, math.pi)
    c.arc(x0 + r, y0 + r, r, math.pi, 1.5 * math.pi)
    c.close_path()
    fs(c, col, 4)


def draw_cap(c, col='#6B5B4B', hair='#2e2a29'):
    """A flat cap: a low rounded crown pulled forward, with a short peak on the facing side."""
    _hair_tufts(c, hair)
    c.move_to(-R - 2, -34)
    c.curve_to(-R + 4, -R - 30, R * 0.6, -R - 34, R + 8, -44)
    c.curve_to(R + 2, -34, R - 6, -30, R - 10, -30)
    c.line_to(-R + 4, -28)
    c.close_path()
    fs(c, col, 4.5)
    c.move_to(-R * 0.35, -R - 18)
    c.curve_to(-R * 0.1, -R - 6, R * 0.2, -R + 2, R * 0.45, -48)
    c.set_source_rgba(0, 0, 0, 0.35)
    c.set_line_width(3)
    c.stroke()
    c.move_to(R - 14, -34)
    c.curve_to(R + 10, -38, R + 30, -30, R + 34, -22)
    c.curve_to(R + 20, -20, R, -22, R - 16, -26)
    c.close_path()
    fs(c, _ridge(col), 4)


def draw_beanie(c, col='#D9534F', hair='#2e2a29'):
    """A knitted beanie: dome, ribbed band and a pompom."""
    _hair_tufts(c, hair)
    c.move_to(-R - 2, -34)
    c.curve_to(-R + 2, -R - 40, R - 2, -R - 40, R + 2, -34)
    c.close_path()
    fs(c, col, 4.5)
    c.rectangle(-R - 4, -46, 2 * R + 8, 18)
    fs(c, _shade(col, 0.85), 4)
    c.set_source_rgba(0, 0, 0, 0.3)
    c.set_line_width(2)
    for k in range(-5, 6):
        c.move_to(k * 13, -44)
        c.line_to(k * 13, -30)
    c.stroke()
    c.new_sub_path()
    c.arc(0, -R - 26, 13, 0, 2 * math.pi)
    fs(c, _shade(col, 1.1) if max(rgb(col)) < 0.9 else col, 3)


def draw_hand_tool(c, P, lh, rh):
    """The hand tool in P['tool'] (a registry code; 0 = none), drawn between the hands."""
    code = int(round(P.get('tool', 0)))
    if code:
        hand_tool_by_code(code).draw_held(c, P, lh, rh)


def _draw_bottom(c, spec, legs, hipy, x):
    b = spec["bottom"]
    if b["type"] == "none":
        return
    col = b["colour"]
    if b["type"] == "skirt":
        c.move_to(x - 22, hipy - 14)
        c.line_to(x + 22, hipy - 14)
        c.line_to(x + 36, hipy + 44)
        c.line_to(x - 36, hipy + 44)
        c.close_path()
        fs(c, col, 3.5)
        return
    for hip, knee, foot in legs:
        if b["type"] == "shorts":
            end = (hip[0] + (knee[0] - hip[0]) * 0.85, hip[1] + (knee[1] - hip[1]) * 0.85)
            pts = [hip, end]
        else:
            ank = (foot[0] + (knee[0] - foot[0]) * 0.12, foot[1] + (knee[1] - foot[1]) * 0.12)
            pts = [hip, knee, ank]
        for wdt, colr in ((19, (0, 0, 0)), (13, rgb(col))):
            c.set_source_rgb(*colr)
            c.set_line_width(wdt)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.set_line_join(cairo.LINE_JOIN_ROUND)
            c.move_to(*pts[0])
            for p in pts[1:]:
                c.line_to(*p)
            c.stroke()


def draw_char(c, P, spec, t, held=None):
    """One character at pose P. held: (prop_id, (x, y, r, f)) of the object in the hands, or None."""
    if spec.get("body_style") == "line":
        return draw_char_line(c, P, spec, t, held)
    acc = spec["accessories"]
    hs = spec["body"]["height"]
    torso_w = round(TORSO_PX * spec["body"]["width"], 6)
    shoe_rx = round(SHOE_PX * spec["shoes"]["size"], 6)
    x, cr, lean = P['x'], P['crouch'], P['lean']
    lift, run, lie = P.get('lift', 0.0), P.get('run', 0.0), P.get('lie', 0.0)   # extra channels (rig.BODY_EXTRA)
    sh = P['sh'] + math.sin(t * 1.9) * 1.2
    hipy = FLOOR - 132 * hs + cr * 60 * hs
    wk, ph = P['walk'], P['wph']
    lf = (x - 20 - cr * 14 + math.sin(ph) * 18 * (1 + 2.0 * run) * wk,      # running: a much longer stride, higher knees
          FLOOR - 8 - max(0, math.cos(ph)) * 10 * (1 + 2.4 * run) * wk)
    rf = (x + 20 + cr * 14 - math.sin(ph) * 18 * (1 + 2.0 * run) * wk,
          FLOOR - 8 - max(0, -math.cos(ph)) * 10 * (1 + 2.4 * run) * wk)
    # shadow (stays on the floor; fainter when the figure jumps, none while lying in a bed)
    if lie < 0.3:
        c.save()
        c.translate(x, FLOOR + 6)
        c.scale(78, 13)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(0, 0, 0, 0.14 * (1 - min(1.0, max(0.0, -lift) / 160) * 0.5))
        c.fill()
    # the figure itself: lifted (jump) and, when lying, turned about the hips onto its back
    c.save()
    if lift:
        c.translate(0, lift)
    if lie > 1e-3:
        c.translate(x, hipy)
        c.rotate(-lie * math.pi / 2)
        c.translate(-x, -hipy)
    # legs
    legs = []
    for side, hip, ft in ((-1, (x - 7, hipy), lf), (1, (x + 7, hipy), rf)):
        knee, f2 = ik(hip, ft, LEG * hs, LEG * hs, side, down=0.0)
        line(c, [hip, knee, f2], 7)
        legs.append((hip, knee, f2))
        c.save()
        c.translate(f2[0] + side * 7, f2[1] + 2)
        c.scale(shoe_rx, 9.5)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        fs(c, spec["shoes"]["colour"], 3)
    _draw_bottom(c, spec, legs, hipy, x)
    neck = (x + math.sin(lean) * 105 * hs, hipy - math.cos(lean) * 105 * hs + sh)
    ls, rs = (neck[0] - 14, neck[1] + 8), (neck[0] + 14, neck[1] + 8)
    # hands
    # walking keeps v6's swing exactly (Video 1 stays pixel-identical); running swings each arm OPPOSITE to its own-side leg
    swing = math.sin(P['wph']) * 14 * (1 + 3.0 * run) * wk * (1 - 2 * min(1.0, run))
    lrest = (ls[0] - 30 + swing, ls[1] + 148 * hs - 45 * run * hs)
    rrest = (rs[0] + 30 - swing, rs[1] + 148 * hs - 45 * run * hs)
    if held is not None:
        lh, rh = get_prop(held[0]).grips(*held[1])
    else:
        hw = P['hw']
        lh = (lrest[0] + (P['hlx'] - lrest[0]) * hw, lrest[1] + (P['hly'] - lrest[1]) * hw)
        rh = (rrest[0] + (P['hrx'] - rrest[0]) * hw, rrest[1] + (P['hry'] - rrest[1]) * hw)
    le, lh = ik(ls, lh, ARM * hs, ARM * hs, -1)
    re, rh = ik(rs, rh, ARM * hs, ARM * hs, 1)
    line(c, [ls, le, lh], 7)
    line(c, [rs, re, rh], 7)
    # torso (top)
    mid = ((x + neck[0]) / 2, (hipy + neck[1]) / 2)
    ln = math.hypot(neck[0] - x, neck[1] - hipy)
    tw, hl = torso_w, ln / 2 + 8
    c.save()
    c.translate(*mid)
    c.rotate(lean)
    c.save()
    c.scale(tw, hl)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*rgb(spec["top"]["colour"]))
    c.fill_preserve()
    c.save()
    c.clip()
    g = cairo.LinearGradient(-tw, 0, tw, 0)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(0.55, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.16)
    c.set_source(g)
    c.paint()
    if "tie" in acc:
        for sx in (-1, 1):  # collar
            c.move_to(0, -hl + 10)
            c.line_to(sx * 15, -hl + 2)
            c.line_to(sx * 10, -hl + 20)
            c.close_path()
            fs(c, '#FFFFFF', 2.5)
        c.move_to(-5, -hl + 12)
        c.line_to(5, -hl + 12)
        c.line_to(4, -hl + 22)
        c.line_to(-4, -hl + 22)
        c.close_path()
        fs(c, spec["tie_colour"], 2.5)
        c.move_to(-4, -hl + 22)
        c.line_to(4, -hl + 22)
        c.line_to(8, -hl + 66)
        c.line_to(0, -hl + 76)
        c.line_to(-8, -hl + 66)
        c.close_path()
        fs(c, spec["tie_colour"], 2.5)
    if spec["top"]["neckline"] == "v":
        c.move_to(-12, -hl + 4)
        c.line_to(0, -hl + 18)
        c.line_to(12, -hl + 4)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(3)
        c.stroke()
    if "tool_belt" in acc:
        c.rectangle(-tw, hl - 34, 2 * tw, 13)
        fs(c, '#7A4E2D', 2.5)
        c.rectangle(-6, hl - 34, 12, 13)
        fs(c, '#C9C9C9', 2.5)
        c.rectangle(12, hl - 22, 15, 17)
        fs(c, '#8B5A33', 2.5)
    c.restore()
    c.save()
    c.scale(tw, hl)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
    c.restore()
    # head
    ha = lean + P['htilt']
    hx = neck[0] + math.sin(ha) * 80 + P['shake'] * 3.5 * math.sin(t * 48)
    hy = neck[1] - math.cos(ha) * 80 + P['hdy']
    c.save()
    c.translate(hx, hy)
    c.rotate(ha * 0.6 + lie * 1.05)       # lying: the head turns back toward the viewer
    draw_face(c, P, spec)
    c.restore()
    if held is not None:
        get_prop(held[0]).draw(c, *held[1])
    draw_hand_tool(c, P, lh, rh)
    for hp in (lh, rh):
        c.save()
        c.translate(*hp)
        c.scale(13.5, 12.5)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        fs(c, spec["hands"]["colour"], 3)
    c.restore()                            # end of the lifted / rotated figure
    if P.get('zzz', 0.0) > 0.01:
        _draw_zzz(c, x, hipy, hx, hy, lie, lift, P['zzz'])


HEAD_SCALE = 1.06     # head drawing scale on the line body (head circle 157 of a 398 tall figure = 39%)
LINE_W = 7.5          # the stickman body's line weight: matches the AI heads' bold strokes at render size (owner 2026-12-01)
REST_DX = 58.0        # a standing figure's hands hang this far out from the neck: apart at the sides, never meeting at the groin


HAND_SCALE = 1.75     # hands are scaled to the head so they read at phone size (the master's hands are big next to its head)
HAND_W = 1.18         # the hand strokes are a little heavier than the limbs: thick and simple like the master's

# Body measurements per body style (scene units), read by the actions so a hand aimed at the chin, the mouth or the cheek lands
# where THIS body draws it. shoulder: offset from the neck point; rest: where a standing hand hangs (x +- rest_dx from the actor,
# y = hip + rest_hs * height + rest_c); head_scale: the drawn head's size (head-relative targets are scaled by it). The classic
# row is anim.py v6 / Video 1 and must never change (tests/test_video1_pixels.py).
BODY_GEOMETRY = {
    "classic": {"shoulder_dx": 14.0, "shoulder_dy": 8.0, "rest_dx": 58.0, "rest_hs": 51.0, "rest_c": 8.0, "head_scale": 1.0},
    "line": {"shoulder_dx": 5.0, "shoulder_dy": 12.0, "rest_dx": 5.0 + REST_DX, "rest_hs": 140.0 - 105.0, "rest_c": 12.0,
             "head_scale": HEAD_SCALE},
}


def geometry(spec: dict) -> dict:
    """The body measurements of a character spec (classic when the spec names no body style)."""
    return BODY_GEOMETRY["line" if spec.get("body_style") == "line" else "classic"]


def _hook(c, cx, cy, r, a0, sweep):
    """An arc from angle a0 sweeping `sweep` radians the way a hook curls (decreasing angle), as part of the current path."""
    c.new_sub_path()
    c.arc_negative(cx, cy, r, a0, a0 - sweep)


def _hand(c, wrist, fore, inward, pose="open"):
    """The master's open C-hook hand, thick and simple: one C-shaped palm line with a small thumb curl, stroked heavier than the
    limbs. Poses: open (relaxed C), point (one straight finger and a small solid fist), fist (a small SOLID shape), grip (a big C that
    wraps what is held), wave (the C with three fingers up), typing (three fingers resting on the keys).
    Drawn in hand coordinates (the forearm runs along +y from the wrist, the hand curls toward +x = `inward`)."""
    ang = math.atan2(fore[1], fore[0]) - math.pi / 2
    c.save()
    c.translate(*wrist)
    c.rotate(ang)
    c.scale(inward, 1.0)                          # mirror for the hand on the other side
    S = HAND_SCALE
    c.scale(S, S)
    c.set_source_rgb(0, 0, 0)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    w = LINE_W * HAND_W / S
    c.set_line_width(w)
    c.new_path()
    if pose == "fist":                            # a small solid shape: the closed hand and its thumb
        c.new_sub_path()
        c.arc(3.5, 8.5, 7.0, 0, 2 * math.pi)
        c.new_sub_path()
        c.arc(8.5, 4.0, 3.6, 0, 2 * math.pi)
        c.fill()
    else:
        if pose == "point":                       # the index finger straight along the arm, the other fingers a small solid fist
            c.move_to(0, 4)
            c.line_to(0, 27)
            c.stroke()
            c.new_sub_path()
            c.arc(4.5, 9.0, 5.0, 0, 2 * math.pi)
            c.fill()
        elif pose == "grip":                      # a big C that wraps the object, the thumb curling over
            c.move_to(0, 0)
            c.line_to(0, 6)
            _hook(c, 10.5, 6, 10.5, math.pi, 4.7)
            c.stroke()
            _hook(c, 8, -3.5, 3.0, math.pi * 1.2, 3.4)
            c.stroke()
        elif pose == "wave":                      # the C with three fingers up along the arm
            _hook(c, 6, 7, 7.0, math.pi, 3.9)
            c.stroke()
            for fx, fl in ((-4.5, 16.0), (0.5, 19.0), (5.5, 16.0)):
                c.move_to(fx, 13)
                c.line_to(fx, 13 + fl)
                c.stroke()
        elif pose == "typing":                    # three fingers resting on the keys
            for fx, fl in ((-5.5, 13.0), (0.0, 16.0), (5.5, 13.0)):
                c.move_to(fx, 3)
                c.line_to(fx, 3 + fl)
                c.stroke()
        else:                                     # open (relaxed): a C-hook and a small thumb curl
            c.move_to(0, 0)
            c.line_to(0, 6)
            _hook(c, 8.5, 6, 8.5, math.pi, 4.4)
            c.stroke()
            _hook(c, 7.5, -1.5, 2.8, math.pi * 1.15, 3.3)
            c.stroke()
    c.restore()


def draw_char_line(c, P, spec, t, held=None):
    """The stickman style lock's body (docs/STYLE-LOCK.md): a single thin black line for the torso, thin line limbs, small normal
    hands, simple line feet and a soft ground shadow; the head, hair, headwear and face are drawn as before (no blush when the
    spec says so). Same skeleton and rig channels as draw_char, so every action and pose works on it unchanged."""
    hs = spec["body"]["height"]
    foot_len = round(22 * spec["shoes"]["size"], 6)
    x, cr, lean = P['x'], P['crouch'], P['lean']
    lift, run, lie = P.get('lift', 0.0), P.get('run', 0.0), P.get('lie', 0.0)
    sh = P['sh'] + math.sin(t * 1.9) * 1.2
    hipy = FLOOR - 132 * hs + cr * 60 * hs
    wk, ph = P['walk'], P['wph']
    lf = (x - 20 - cr * 14 + math.sin(ph) * 18 * (1 + 2.0 * run) * wk,
          FLOOR - 4 - max(0, math.cos(ph)) * 10 * (1 + 2.4 * run) * wk)
    rf = (x + 20 + cr * 14 - math.sin(ph) * 18 * (1 + 2.0 * run) * wk,
          FLOOR - 4 - max(0, -math.cos(ph)) * 10 * (1 + 2.4 * run) * wk)
    if lie < 0.3:                                              # soft ground shadow (fainter when airborne, none in bed)
        c.save()
        c.translate(x, FLOOR + 6)
        c.scale(82, 12)
        c.arc(0, 0, 1, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(0, 0, 0, 0.12 * (1 - min(1.0, max(0.0, -lift) / 160) * 0.5))
        c.fill()
    c.save()
    if lift:
        c.translate(0, lift)
    if lie > 1e-3:
        c.translate(x, hipy)
        c.rotate(-lie * math.pi / 2)
        c.translate(-x, -hipy)
    c.set_source_rgb(0, 0, 0)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    # legs: from one hip point, with line feet pointing outward
    for side, ft in ((-1, lf), (1, rf)):
        knee, f2 = ik((x + side * 2, hipy), ft, LEG * hs, LEG * hs, side, down=0.0)
        line(c, [(x + side * 2, hipy), knee, f2], LINE_W)
        c.set_source_rgb(0, 0, 0)
        c.set_line_width(LINE_W)
        c.move_to(f2[0], f2[1])
        c.line_to(f2[0] + side * foot_len, f2[1] + 1)
        c.stroke()
    neck = (x + math.sin(lean) * 105 * hs, hipy - math.cos(lean) * 105 * hs + sh)
    line(c, [(x, hipy), neck], LINE_W)                        # the single-line torso
    g = BODY_GEOMETRY["line"]
    ls, rs = (neck[0] - g["shoulder_dx"], neck[1] + g["shoulder_dy"]), (neck[0] + g["shoulder_dx"], neck[1] + g["shoulder_dy"])
    swing = math.sin(P['wph']) * 14 * (1 + 3.0 * run) * wk * (1 - 2 * min(1.0, run))
    lrest = (ls[0] - REST_DX + swing, ls[1] + 140 * hs - 45 * run * hs)
    rrest = (rs[0] + REST_DX - swing, rs[1] + 140 * hs - 45 * run * hs)
    if held is not None:
        lh, rh = get_prop(held[0]).grips(*held[1])
    else:
        hw = P['hw']
        lh = (lrest[0] + (P['hlx'] - lrest[0]) * hw, lrest[1] + (P['hly'] - lrest[1]) * hw)
        rh = (rrest[0] + (P['hrx'] - rrest[0]) * hw, rrest[1] + (P['hry'] - rrest[1]) * hw)
    le, lh = ik(ls, lh, ARM * hs, ARM * hs, -1)
    re, rh = ik(rs, rh, ARM * hs, ARM * hs, 1)
    line(c, [ls, le, lh], LINE_W)
    line(c, [rs, re, rh], LINE_W)
    # head
    ha = lean + P['htilt']
    hx = neck[0] + math.sin(ha) * 80 + P['shake'] * 3.5 * math.sin(t * 48)
    hy = neck[1] - math.cos(ha) * 80 + P['hdy']
    c.save()
    c.translate(hx, hy)
    c.rotate(ha * 0.6 + lie * 1.05)
    c.scale(HEAD_SCALE, HEAD_SCALE)               # the master's head is 35-40% of the figure's height
    draw_head(c, P, spec, t)
    c.restore()
    if held is not None:
        get_prop(held[0]).draw(c, *held[1])
    draw_hand_tool(c, P, lh, rh)
    for wrist, elbow, inward, ch in ((lh, le, 1, 'hpl'), (rh, re, -1, 'hpr')):    # hook hands, posed by the action
        d = (wrist[0] - elbow[0], wrist[1] - elbow[1])
        n = math.hypot(*d) or 1.0
        pose = "grip" if held is not None else HAND_POSES[int(round(min(max(P.get(ch, 0.0), 0), len(HAND_POSES) - 1)))]
        _hand(c, wrist, (d[0] / n, d[1] / n), inward, pose)
    c.restore()
    if P.get('zzz', 0.0) > 0.01:
        _draw_zzz(c, x, hipy, hx, hy, lie, lift, P['zzz'])


def draw_head(c, P, spec, t):
    """The head at the origin: a code-drawn face (draw_face), or, for a character with expression head images (cutout_ai), the
    head image for the current expression (see heads.py). Both use the same head size and position."""
    from . import heads
    if spec.get("heads") and heads.draw_head_image(c, P, spec):
        return
    draw_face(c, P, spec)


def _draw_zzz(c, x, hipy, hx, hy, lie, lift, a):
    """Three rising Zs beside the head (the head's screen position follows the lying rotation)."""
    ang = -lie * math.pi / 2
    dx, dy = hx - x, hy - hipy
    sx = x + dx * math.cos(ang) - dy * math.sin(ang)
    sy = hipy + dx * math.sin(ang) + dy * math.cos(ang) + lift
    c.select_font_face('Poppins', cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    for i, size in enumerate((30, 40, 52)):
        c.set_font_size(size)
        zx, zy = sx + 64 + i * 30, sy - 56 - i * 40
        c.move_to(zx, zy)
        c.text_path("Z")
        c.set_source_rgba(1, 1, 1, min(1.0, a * 1.2))
        c.fill_preserve()
        c.set_source_rgba(0, 0, 0, min(1.0, a * 1.2))
        c.set_line_width(3)
        c.stroke()
