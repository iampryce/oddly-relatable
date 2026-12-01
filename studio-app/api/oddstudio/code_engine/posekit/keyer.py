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


def _ring_points(a, cx, cy, R, a0, a1):
    H, W = a.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.hypot(xx - cx, yy - cy)
    ang = np.degrees(np.arctan2(yy - cy, xx - cx))
    dark = (a[..., :3].sum(2) < 200) & (a[..., 3] > 127)
    m = dark & (dist > R - 30) & (dist < R + 8) & (ang > a0) & (ang < a1)
    return xx[m].astype(float), yy[m].astype(float), m


def _run_thickness(a, fx, fy, rc, degs):
    """The outline's radial thickness (px) along rays from the fitted centre: the dark run that crosses the centre-line radius."""
    dark = (a[..., :3].sum(2) < 200) & (a[..., 3] > 127)
    ws = []
    for deg in degs:
        th = math.radians(deg)
        run, best = 0, 0
        for r in np.arange(rc - 24, rc + 24, 0.5):
            x, y = int(fx + r * math.cos(th)), int(fy + r * math.sin(th))
            if 0 <= y < dark.shape[0] and 0 <= x < dark.shape[1] and dark[y, x]:
                run += 1
            else:
                best = max(best, run) if run and abs(r - rc) < 12 else best
                run = 0
        ws.append(best * 0.5)
    return float(np.median([w for w in ws if w > 0] or [12.0]))


def fit_outline(a: np.ndarray, cx: float, cy: float, R: float, rc: float | None = None, hint: tuple | None = None):
    """Fit the head outline from the clean top sector (the arms never cross it): the circle (centre, centre-line radius) and the stroke
    thickness. With a known radius `rc` (the character's own, from its standing pose) only the centre is fitted, which survives arms and
    hands touching the head. Returns (fx, fy, rc, thickness, colour)."""
    if hint is not None:                                        # the character's stand-pose circle: a good start even when the detected head is off
        cx, cy = hint[0], hint[1]
    x, y, m = _ring_points(a, cx, cy, R, -118, -32)
    fx, fy = cx, cy
    r_c = rc if rc is not None else R - 6
    for _ in range(25):
        d = np.hypot(x - fx, y - fy)
        keep = np.abs(d - r_c) < 9
        if keep.sum() < 20:
            break
        xk, yk, dk = x[keep], y[keep], d[keep]
        if rc is None:                                          # free fit: algebraic circle on the kept points
            A = np.c_[2 * xk, 2 * yk, np.ones(len(xk))]
            sol = np.linalg.lstsq(A, xk ** 2 + yk ** 2, rcond=None)[0]
            fx, fy = sol[0], sol[1]
            r_c = float(np.mean(np.hypot(xk - fx, yk - fy)))
        else:                                                   # fixed radius: move the centre so the points sit on it
            g = ((dk - r_c)[:, None] * (np.c_[fx - xk, fy - yk] / dk[:, None])).mean(0)
            fx, fy = fx - g[0], fy - g[1]
    t = _run_thickness(a, fx, fy, r_c, range(-112, -38, 4))
    col = tuple(int(v) for v in np.median(a[m][:, :3], axis=0)) if m.any() else (0, 0, 0)
    return fx, fy, r_c, t, col


def strip_bun(rgba: Image.Image, head: dict, outline: tuple | None = None):
    """Remove the baked hair bun (and its outline) so the KIT can draw it by head angle: erase what lies outside the head circle in the bun's
    window above the head, whiten the brown that overlaps the head, then REPLACE the outline across the window with an anti-aliased arc of the
    fitted circle (centre fitted on this pose, radius from the character's stand pose, thickness measured). Everything in the arc's band is
    cleared first, so the new arc replaces the old outline instead of doubling it. Returns (image, (fx, fy, rc, t))."""
    a = np.array(rgba).copy()
    H, W = a.shape[:2]
    cx, cy, R = head["cx"], head["cy"], head["d"] / 2
    fx, fy, rc, t, col = fit_outline(a, cx, cy, R, rc=outline[2] if outline else None, hint=outline)
    if outline:
        t = outline[3]
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.hypot(xx - fx, yy - fy)
    ang = np.degrees(np.arctan2(yy - fy, xx - fx))
    win = (xx > cx - 1.25 * R) & (xx < cx + 0.15 * R) & (yy > cy - 1.6 * R) & (yy < cy - 0.45 * R)
    brown = (a[..., 0].astype(int) - a[..., 2].astype(int) > 35)
    a[win & (dist > rc + t / 2 + 1.5)] = [0, 0, 0, 0]
    a[win & (dist <= rc + t / 2 + 1.5) & brown] = [255, 255, 255, 255]
    band = (dist > rc - t / 2 - 6) & (dist < rc + t / 2 + 6) & (ang > -170) & (ang < -62)      # the old outline's pixels in the arc's span
    a[band & (a[..., 3] > 0) & (a[..., :3].sum(2) < 400)] = [255, 255, 255, 255]
    img = Image.fromarray(a, "RGBA")
    S = 4
    box = (int(fx - rc - 24), int(fy - rc - 24), int(fx + rc + 24), int(fy + 0.1 * rc))
    lay = Image.new("RGBA", ((box[2] - box[0]) * S, (box[3] - box[1]) * S), (0, 0, 0, 0))
    ro = (rc + t / 2) * S
    ccx, ccy = (fx - box[0]) * S, (fy - box[1]) * S
    ImageDraw.Draw(lay).arc((ccx - ro, ccy - ro, ccx + ro, ccy + ro), 190, 296, fill=col + (255,), width=int(round(t * S)))
    lay = lay.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS)
    img.alpha_composite(lay, (box[0], box[1]))
    return img, (fx, fy, rc, t)


def outline_profile(rgba: Image.Image, fit: tuple, a0: int = -150, a1: int = -40, step: int = 5) -> list:
    """The head outline's thickness along the circle (radial dark run at each angle), for the test that the rebuilt outline is even."""
    a = np.array(rgba)
    fx, fy, rc, t = fit[:4]
    return [round(_run_thickness(a, fx, fy, rc, [d]), 2) for d in range(a0, a1 + 1, step)]


def _white_components(rgba: Image.Image, seeds):
    """Flood-fill the opaque WHITE pixels from the seeds that are white; returns [(mask, area)] of the distinct regions (largest first)."""
    a = np.array(rgba)
    white = ((a[..., :3].min(2) > 228) & (a[..., 3] > 200))
    mark = Image.fromarray((white * 255).astype(np.uint8), "L").copy()
    out = []
    for (x, y) in seeds:
        x, y = int(x), int(y)
        if not (0 <= x < mark.width and 0 <= y < mark.height) or mark.getpixel((x, y)) != 255:
            continue
        ImageDraw.floodfill(mark, (x, y), 128)
        m = np.array(mark) == 128
        out.append((m, int(m.sum())))
        mark = Image.fromarray(np.where(m, 0, np.array(mark)).astype(np.uint8), "L").copy()          # remove it so it is not found twice
    return sorted(out, key=lambda t: -t[1])


def hip_point(rgba: Image.Image, head: dict):
    """Where a seated body rests on a seat: the bottom of the torso (the white region below the head with the largest area), as (x, y)
    in image pixels. None when no torso is found."""
    cx, cy, R = head["cx"], head["cy"], head["d"] / 2
    seeds = [(cx + i * 0.08 * head["d"], cy + R + j * 0.08 * head["d"]) for i in range(-6, 4) for j in range(2, 8)]
    comps = _white_components(rgba, seeds)
    comps = [c for c in comps if c[1] > 1500]
    if not comps:
        return None
    m = comps[0][0]
    ys, xs = np.nonzero(m)
    y = ys.max()
    band = ys > y - 12
    return [round(float(xs[band].mean()), 1), float(y)]


def hand_points(rgba: Image.Image, head: dict, hip) -> list:
    """The mitten hands of a pose with the arms forward (typing): the white regions right of the torso between the chin and below the hip;
    their centres as [x, y], the right-most first."""
    cx, cy, R = head["cx"], head["cy"], head["d"] / 2
    seeds = [(hip[0] + 60 + i * 24, cy + R + 60 + j * 22) for i in range(0, 14) for j in range(0, 14)]
    comps = [c for c in _white_components(rgba, seeds) if 300 < c[1] < 12000]
    pts = []
    for m, area in comps[:4]:
        ys, xs = np.nonzero(m)
        if xs.mean() > hip[0] + 90 and ys.mean() < hip[1] + 40:
            pts.append([round(float(xs.mean()), 1), round(float(ys.mean()), 1)])
    return sorted(pts, key=lambda p: -p[0])[:2]
