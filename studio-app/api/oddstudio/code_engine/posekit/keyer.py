"""Key a pose image (a character on a plain white background) to a transparent PNG and find its anchors. numpy + PIL only.
The background is the white connected to the image border (flood fill), so the white body and the white head stay opaque."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

BG_LUM = 236                    # a pixel lighter than this and connected to the border is background


def key(path, bg_lum: int = BG_LUM, extra_seeds=()) -> Image.Image:
    im = Image.open(path).convert("RGB")
    lum = im.convert("L")
    mark = lum.point(lambda v: 255 if v >= bg_lum else 0)             # candidate background
    # flood from the four corners and the edge midpoints over the candidates
    m = mark.copy()
    W, H = im.size
    for seed in ((1, 1), (W - 2, 1), (1, H - 2), (W - 2, H - 2), (W // 2, 1), (W // 2, H - 2), (1, H // 2), (W - 2, H // 2), *map(tuple, extra_seeds)):
        if m.getpixel(seed) == 255:
            ImageDraw.floodfill(m, seed, 128)
    a = np.array(m)
    bg = a == 128
    # edge anti-aliasing: pixels next to the background keep a partial alpha from how dark they are
    lumA = np.array(lum).astype(np.float32)
    near = bg.copy()
    for ax in (0, 1):
        near |= np.roll(bg, 1, ax) | np.roll(bg, -1, ax)
    alpha = np.where(bg, 0.0, 1.0)
    edge = near & ~bg
    alpha[edge] = np.clip((bg_lum + 6 - lumA[edge]) / 90.0, 0, 1)
    out = np.dstack([np.array(im), (alpha * 255).astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def _erode(m):
    o = m.copy()
    for ax in (0, 1):
        o &= np.roll(m, 1, ax) & np.roll(m, -1, ax)
    return o


def head_circle(rgba: Image.Image) -> dict:
    """The head: the largest disc inside the opaque shape (the torso and limbs are thin). Found on a 1/4 size copy. cx, cy, d (outer,
    pixels of the image)."""
    a = np.array(rgba)[..., 3] > 127
    s = 4
    small = a[::s, ::s].copy()
    n, prev, m = 0, small, small
    while m.any():
        prev, m = m, _erode(m)
        n += 1
    ys, xs = np.nonzero(prev)
    cx, cy = xs.mean() * s + s / 2, ys.mean() * s + s / 2
    # the outer diameter: the opaque width of the head's middle row
    row = np.nonzero(a[int(cy)])[0]
    runs = np.split(row, np.where(np.diff(row) > 1)[0] + 1)
    run = min(runs, key=lambda r: abs((r[0] + r[-1]) / 2 - cx))
    return {"cx": round(float(cx), 1), "cy": round(float(cy), 1), "d": float(run[-1] - run[0] + 1)}


def info(rgba: Image.Image) -> dict:
    a = np.array(rgba)
    op = a[..., 3] > 127
    ys, xs = np.nonzero(op)
    dark = (a[..., :3].sum(2) < 90) & op
    floor = int(ys.max())
    band = dark[floor - 30:floor + 1]
    fx = np.nonzero(band.any(0))[0]
    h = head_circle(rgba)
    return {"head": h, "foot_centres": [round(c, 1) for c in foot_centres(rgba, floor)], "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())], "floor_y": floor,
            "feet_x": [int(fx.min()), int(fx.max())], "size": list(rgba.size)}


def foot_centres(rgba: Image.Image, floor_y: int, band: int = 60) -> list:
    """The x centres of the (up to two) black foot blobs on the floor line: the stride of a contact pose is their distance."""
    a = np.array(rgba)
    dark = ((a[..., :3].sum(2) < 90) & (a[..., 3] > 127))[floor_y - band:floor_y + 1]
    cols = np.nonzero(dark.any(0))[0]
    if not len(cols):
        return []
    runs = np.split(cols, np.where(np.diff(cols) > 14)[0] + 1)
    out = [float(np.mean(r)) for r in runs if len(r) > 6]
    return out[:2] if len(out) > 2 else out


def _fit_outline(a: np.ndarray, cx: float, cy: float, R: float):
    """Fit a circle (centre, centre-line radius) and the stroke thickness to the head outline pixels of the clean top-right quadrant."""
    H, W = a.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.hypot(xx - cx, yy - cy)
    ang = np.degrees(np.arctan2(yy - cy, xx - cx))
    dark = (a[..., :3].sum(2) < 200) & (a[..., 3] > 127)
    m = dark & (dist > R - 30) & (dist < R + 6) & (((ang > -85) & (ang < -15)) | ((ang > 120) & (ang < 195)) | (ang > 25) & (ang < 100) & False)
    x, y = xx[m].astype(float), yy[m].astype(float)
    A = np.c_[2 * x, 2 * y, np.ones(len(x))]
    sol = np.linalg.lstsq(A, x ** 2 + y ** 2, rcond=None)[0]
    fx, fy = sol[0], sol[1]
    d = np.hypot(x - fx, y - fy)
    lo, hi = np.percentile(d, 1), np.percentile(d, 99)
    col = tuple(int(v) for v in np.median(a[m][:, :3], axis=0))
    return fx, fy, (lo + hi) / 2, hi - lo + 1.0, col


def strip_bun(rgba: Image.Image, head: dict) -> Image.Image:
    """Remove the baked hair bun (and its outline) so the KIT can draw it by head angle: erase what lies outside the head circle in the bun's
    window above the head, whiten the brown that overlaps the head, then redraw the head outline across the window as an anti-aliased arc
    of the circle FITTED to the clean outline (centre, radius, thickness measured), drawn at 4x and shrunk: it joins the original without a step."""
    a = np.array(rgba).copy()
    H, W = a.shape[:2]
    cx, cy, R = head["cx"], head["cy"], head["d"] / 2
    fx, fy, rc, t, col = _fit_outline(a, cx, cy, R)
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.hypot(xx - fx, yy - fy)
    win = (xx > cx - 1.25 * R) & (xx < cx + 0.15 * R) & (yy > cy - 1.6 * R) & (yy < cy - 0.45 * R)
    brown = (a[..., 0].astype(int) - a[..., 2].astype(int) > 35)
    a[win & (dist > rc + t / 2 + 1.5)] = [0, 0, 0, 0]
    a[win & (dist <= rc + t / 2 + 1.5) & brown] = [255, 255, 255, 255]
    img = Image.fromarray(a, "RGBA")
    S = 4
    box = (int(fx - rc - 24), int(fy - rc - 24), int(fx + rc + 24), int(fy + 0.1 * rc))
    lay = Image.new("RGBA", ((box[2] - box[0]) * S, (box[3] - box[1]) * S), (0, 0, 0, 0))
    ro = (rc + t / 2) * S
    ccx, ccy = (fx - box[0]) * S, (fy - box[1]) * S
    ImageDraw.Draw(lay).arc((ccx - ro, ccy - ro, ccx + ro, ccy + ro), 200, 292, fill=col + (255,), width=int(round(t * S)))
    lay = lay.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    img.alpha_composite(lay, (box[0], box[1]))
    return img
