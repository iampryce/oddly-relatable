"""Lit sets: a lighting pass any code-drawn set can get from its registry entry (sets.py "lighting"), with no story-specific code.

A lit set is a base set plus a lighting spec (plain data):
  {"mood": "night",
   "grade": ["#2B3566", "#3B4677"],          # the whole stage is multiplied by this gradient (top, floor): a dark navy base
   "window": [x, y, w, h],                   # the base set's window (stage units)
   "sky": [x, y, w, h],                      # the part of it repainted as night sky (inside any curtains)
   "view": "city" | "moon",                  # what the night sky shows
   "lamps": [{"x": 640, "y": 250}],          # pendant lamps: the shade's bottom centre (stage units); each casts a warm cone
   "palette": {"sky": [top, bottom], "lamp": "#FFB45A", "window_light": "#7FB2FF", "city_lights": "#FFC86B",
               "moon": "#EEF2FF", "actor_tint": "#AEB6DE", "rim_lamp": "#FFC46B", "rim_window": "#8CD3FF"}}

Two halves:
  night_draw(base_draw, spec)   the set's background: base drawing, navy grade, night sky in the window, lamp fixtures and
                                 cones, window glow and light spill (stage units; cached like any set)
  light_foreground(...)          the panel's foreground (furniture, props, actors), drawn into a group by scene.draw_panel: tinted
                                 by the set's light (warm near the lamps, cool near the window), a soft rim of each light along
                                 the edge that faces it, and a fading reflection on the floor
A set without "lighting" never comes here, so every existing set and Video 1 draw exactly as before."""
from __future__ import annotations

import math
import random

import cairo

from .draw import FS, PH, W, rgb

DEFAULT_PALETTE = {
    "sky": ["#0B1733", "#22386A"],
    "lamp": "#FFB45A",
    "window_light": "#7FB2FF",
    "city_lights": "#FFC86B",
    "moon": "#EEF2FF",
    "actor_tint": "#AEB6DE",
    "rim_lamp": "#FFC46B",
    "rim_window": "#8CD3FF",
}
REFLECTION_ALPHA = 0.26        # the foreground's reflection on the floor, at the floor line (fades to 0)
REFLECTION_DEPTH = 0.55        # ...over this share of the floor's depth below the floor line
RIM_WIDTH = 3.2                # stage units: the lit edge band on the side facing each light
RIM_ALPHA = (0.85, 0.7)        # lamp rim, window rim


def palette(spec: dict) -> dict:
    return {**DEFAULT_PALETTE, **(spec.get("palette") or {})}


def check(spec: dict) -> list[str]:
    """Problems with a lighting spec (empty = fine). Registry data, so checked once at import and by the tests."""
    bad = []
    if spec.get("mood") != "night":
        bad.append("mood must be 'night' (the only lit mood so far)")
    for key in ("window", "sky"):
        r = spec.get(key)
        if not (isinstance(r, (list, tuple)) and len(r) == 4 and r[2] > 0 and r[3] > 0):
            bad.append(f"{key} must be [x, y, w, h]")
    if spec.get("view") not in ("city", "moon"):
        bad.append("view must be 'city' or 'moon'")
    for lp in spec.get("lamps") or []:
        if not (0 <= lp.get("x", -1) <= W and 0 < lp.get("y", -1) < FS):
            bad.append(f"lamp {lp} must sit on the stage above the floor line")
    if len(spec.get("grade") or []) != 2:
        bad.append("grade must be [top colour, floor colour]")
    return bad


def _grad(x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for o, col, a in stops:
        g.add_color_stop_rgba(o, *rgb(col), a)
    return g


def _radial(x, y, r, col, a):
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *rgb(col), a)
    g.add_color_stop_rgba(1, *rgb(col), 0)
    return g


# ------------------------------------------------------------------ the background (stage units)
def _night_sky(c, spec, pal):
    sx, sy, sw, sh = spec["sky"]
    wx, wy, ww, wh = spec["window"]
    c.save()
    c.rectangle(sx, sy, sw, sh)
    c.clip()
    c.set_source(_grad(0, sy, 0, sy + sh, [(0, pal["sky"][0], 1), (1, pal["sky"][1], 1)]))
    c.paint()
    rnd = random.Random(7)
    if spec["view"] == "moon":
        for _ in range(int(sw * sh / 3800)):
            c.arc(sx + rnd.random() * sw, sy + rnd.random() * sh * 0.8, 1.6 + rnd.random() * 1.4, 0, 2 * math.pi)
            c.set_source_rgba(1, 1, 1, 0.55 + rnd.random() * 0.4)
            c.fill()
        mx, my = sx + sw * 0.62, sy + sh * 0.3
        c.set_source(_radial(mx, my, 90, pal["moon"], 0.35))
        c.paint()
        c.arc(mx, my, 34, 0, 2 * math.pi)
        c.set_source_rgb(*rgb(pal["moon"]))
        c.fill()
        c.arc(mx + 15, my - 8, 30, 0, 2 * math.pi)                    # crescent
        c.set_source_rgb(*rgb(pal["sky"][0]))
        c.fill()
    else:
        c.set_source(_radial(sx + sw * 0.75, sy + sh * 0.18, 60, pal["moon"], 0.3))
        c.paint()
        c.arc(sx + sw * 0.75, sy + sh * 0.18, 20, 0, 2 * math.pi)
        c.set_source_rgb(*rgb(pal["moon"]))
        c.fill()
        x = sx - 10
        while x < sx + sw:                                             # skyline silhouettes with lit windows
            bw, bh = rnd.randint(50, 95), rnd.randint(int(sh * 0.3), int(sh * 0.7))
            c.rectangle(x, sy + sh - bh, bw, bh)
            c.set_source_rgb(*rgb("#0A1530"))
            c.fill()
            for row in range(int(bh / 30) - 1):
                for col in range(int((bw - 10) / 20)):
                    if rnd.random() < 0.45:
                        c.rectangle(x + 8 + col * 20, sy + sh - bh + 12 + row * 30, 9, 13)
                        c.set_source_rgba(*rgb(pal["city_lights"] if rnd.random() < 0.8 else pal["window_light"]), 0.9)
                        c.fill()
            x += bw + 5
    c.set_source_rgb(0, 0, 0)                                           # the window's cross bars, back on top of the sky
    c.set_line_width(5)
    c.move_to(wx + ww / 2, wy)
    c.line_to(wx + ww / 2, wy + wh)
    c.move_to(wx, wy + wh / 2)
    c.line_to(wx + ww, wy + wh / 2)
    c.stroke()
    c.restore()


def _lamp(c, lp, pal):
    x, y = lp["x"], lp["y"]
    c.set_source_rgb(0, 0, 0)                                           # cord
    c.set_line_width(3)
    c.move_to(x, 0)
    c.line_to(x, y - 44)
    c.stroke()
    c.move_to(x - 18, y - 46)                                           # shade
    c.line_to(x + 18, y - 46)
    c.line_to(x + 50, y)
    c.line_to(x - 50, y)
    c.close_path()
    c.set_source_rgb(*rgb("#2A2F45"))
    c.fill_preserve()
    c.set_source_rgb(0, 0, 0)
    c.set_line_width(4)
    c.stroke()
    c.save()
    c.scale(1, 0.25)
    c.arc(x, y * 4, 40, 0, 2 * math.pi)                                 # the bulb's opening
    c.restore()
    c.set_source_rgb(*rgb("#FFF1C9"))
    c.fill()


def night_draw(base_draw, spec: dict):
    """The draw function of a lit night set: the base set graded to night and lit."""
    pal = palette(spec)

    def draw(c):
        base_draw(c)
        c.save()
        c.rectangle(0, 0, W, PH)
        c.set_operator(cairo.OPERATOR_MULTIPLY)                         # dark navy base
        c.set_source(_grad(0, 0, 0, PH, [(0, spec["grade"][0], 1), (1, spec["grade"][1], 1)]))
        c.fill()
        c.restore()
        _night_sky(c, spec, pal)
        wx, wy, ww, wh = spec["window"]
        c.save()
        c.set_operator(cairo.OPERATOR_ADD)
        c.rectangle(0, 0, W, PH)
        c.set_source(_radial(wx + ww / 2, wy + wh / 2, max(ww, wh) * 0.95, pal["window_light"], 0.16))
        c.fill()
        c.move_to(wx + 20, FS)                                          # window light falling on the floor
        c.line_to(wx + ww - 20, FS)
        c.line_to(wx + ww + 140, PH)
        c.line_to(wx + 100, PH)
        c.close_path()
        c.set_source(_grad(0, FS, 0, PH, [(0, pal["window_light"], 0.16), (1, pal["window_light"], 0.0)]))
        c.fill()
        for lp in spec.get("lamps") or []:
            x, y = lp["x"], lp["y"]
            spread = (FS - y) * 0.55
            c.move_to(x - 44, y)
            c.line_to(x + 44, y)
            c.line_to(x + spread, FS)
            c.line_to(x - spread, FS)
            c.close_path()
            c.set_source(_grad(0, y, 0, FS, [(0, pal["lamp"], 0.42), (1, pal["lamp"], 0.07)]))
            c.fill()
            c.save()                                                    # warm pool on the floor
            c.translate(x, FS + 10)
            c.scale(1, 0.18)
            c.set_source(_radial(0, 0, spread * 1.1, pal["lamp"], 0.3))
            c.arc(0, 0, spread * 1.1, 0, 2 * math.pi)
            c.fill()
            c.restore()
            c.rectangle(0, 0, W, PH)
            c.set_source(_radial(x, y + 40, 260, pal["lamp"], 0.12))
            c.fill()
        c.restore()
        for lp in spec.get("lamps") or []:
            _lamp(c, lp, pal)
    return draw


# ------------------------------------------------------------------ the foreground (device pixels)
def lights_on_stage(spec: dict) -> list[tuple]:
    """(x, y, rim colour, rim alpha, kind) of each light in stage units: every lamp, then the window."""
    pal = palette(spec)
    out = [(lp["x"], lp["y"] + 30, pal["rim_lamp"], RIM_ALPHA[0], "lamp") for lp in spec.get("lamps") or []]
    wx, wy, ww, wh = spec["window"]
    out.append((wx + ww / 2, wy + wh / 2, pal["rim_window"], RIM_ALPHA[1], "window"))
    return out


def light_foreground(c, fg, spec: dict, stage_m: cairo.Matrix, focus: tuple, rect: tuple) -> None:
    """Composite the panel's foreground group `fg` (popped while the scene transform was active) lit by the set's lights.
    stage_m maps stage units to device pixels; focus = the device point the rim directions are taken from (the actors' mean
    head, or the panel centre); rect = the panel (device pixels)."""
    pal = palette(spec)
    k = math.hypot(stage_m.xx, stage_m.yx)                               # device pixels per stage unit
    lights = [(*stage_m.transform_point(x, y), col, a, kind) for (x, y, col, a, kind) in lights_on_stage(spec)]
    floor_dev = stage_m.transform_point(0, FS)[1]
    bottom_dev = stage_m.transform_point(0, PH)[1]
    c.save()
    c.identity_matrix()
    fg.set_matrix(cairo.Matrix())
    # the light colour at each pixel: a cool night base, warm near the lamps, a cool lift near the window
    c.push_group()
    c.set_source_rgb(*rgb(pal["actor_tint"]))
    c.paint()
    for (lx, ly, _col, _a, kind) in lights:
        if kind == "lamp":
            c.set_source(_radial(lx, ly + 140 * k, 420 * k, "#FFE2B4", 0.95))
        else:
            c.set_source(_radial(lx, ly, 380 * k, "#DCE6FF", 0.6))
        c.paint()
    tint = c.pop_group()
    c.push_group()
    c.set_source(fg)
    c.paint()
    c.set_operator(cairo.OPERATOR_MULTIPLY)
    c.set_source(tint)
    c.paint()
    tinted = c.pop_group()
    c.push_group()                                                      # the lit foreground: tinted + rims
    c.set_source(tinted)
    c.mask(fg)
    fx, fy = focus
    for (lx, ly, col, a, _kind) in lights:
        d = math.hypot(lx - fx, ly - fy) or 1.0
        ux, uy = (lx - fx) / d, (ly - fy) / d
        wpx = RIM_WIDTH * k
        c.push_group()
        c.set_source(fg)
        c.paint()
        c.set_operator(cairo.OPERATOR_DEST_OUT)
        fg.set_matrix(cairo.Matrix(x0=ux * wpx, y0=uy * wpx))          # the foreground moved away from the light
        c.set_source(fg)
        c.paint()
        fg.set_matrix(cairo.Matrix())
        band = c.pop_group()
        c.set_source_rgba(*rgb(col), a)
        c.mask(band)
    lit = c.pop_group()
    # reflection on the floor: the lit foreground flipped about the floor line, fading out
    rx, ry, rw, rh = rect
    c.save()
    c.rectangle(rx, floor_dev, rw, max(0.0, ry + rh - floor_dev))
    c.clip()
    c.push_group()
    c.translate(0, 2 * floor_dev)
    c.scale(1, -1)
    c.set_source(lit)
    c.paint()
    refl = c.pop_group()
    c.identity_matrix()
    depth = max(1.0, (bottom_dev - floor_dev) * REFLECTION_DEPTH)
    c.set_source(refl)
    c.mask(_grad(0, floor_dev, 0, floor_dev + depth, [(0, "#000000", REFLECTION_ALPHA), (1, "#000000", 0.0)]))
    c.restore()
    c.set_source(lit)
    c.paint()
    c.restore()
