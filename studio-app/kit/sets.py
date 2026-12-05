"""Kit sets: code-drawn backgrounds chosen by the story's "set" field. Each set is f(W, H, ground_y) -> RGB PIL image.
Add a set by writing one function and registering it in SETS; nothing else in the pipeline changes."""
import random, math, numpy as np
from PIL import Image, ImageDraw, ImageFilter

def _grad(W, H, gy, stops):
    px = np.zeros((H, W, 3), np.float32)
    for y in range(H):
        u = min(1.0, y / max(1, gy)); (u0, c0), (u1, c1) = next(((s0, s1) for s0, s1 in zip(stops, stops[1:]) if u <= s1[0]), (stops[-2], stops[-1]))
        k = (u - u0) / (u1 - u0); px[y, :] = [c0[j] + (c1[j] - c0[j]) * k for j in range(3)]
    return Image.fromarray(px.astype(np.uint8))

def _haze(layer, col, amt):
    """atmospheric perspective: pull a layer toward the horizon colour"""
    a = np.asarray(layer.convert("RGBA")).astype(np.float32); c = np.array(col, np.float32)
    a[..., :3] = a[..., :3] * (1 - amt) + c * amt; return Image.fromarray(a.astype(np.uint8), "RGBA")

def construction_sunset(W, H, gy):
    rnd = random.Random(11)
    im = _grad(W, H, gy, [(0, (96, 108, 160)), (0.22, (196, 128, 150)), (0.5, (246, 160, 112)), (0.8, (255, 205, 140)), (1.0, (255, 232, 176))]).convert("RGBA")
    # soft clouds, lit from below by the sun
    cl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); cd = ImageDraw.Draw(cl)
    for _ in range(14):
        cx, cy = rnd.randint(-40, W), rnd.randint(int(gy * 0.08), int(gy * 0.62)); w = rnd.randint(130, 320); h = rnd.randint(14, 34)
        for k in range(6): cd.ellipse([cx + rnd.randint(-w // 3, w // 3) - w // 2, cy - h // 2 + rnd.randint(-8, 8), cx + rnd.randint(-w // 3, w // 3) + w // 2, cy + h // 2 + rnd.randint(-8, 8)], fill=(255, 190 + rnd.randint(0, 40), 150 + rnd.randint(0, 40), rnd.randint(34, 70)))
    im.alpha_composite(cl.filter(ImageFilter.GaussianBlur(7)))
    sx, sy = int(W * 0.76), int(gy - 250); gl = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(gl)
    for r, al in ((330, 18), (240, 26), (170, 38), (110, 60), (68, 255)): gd.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 236, 184, al) if r > 68 else (255, 247, 220, 255))
    im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(6)))
    hz = (250, 196, 150)
    def skyline(base_col, hmin, hmax, wmin, wmax, haze, blur, lights):
        L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); x = -30
        while x < W:
            w = rnd.randint(wmin, wmax); h = rnd.randint(hmin, hmax); d.rectangle([x, gy - h, x + w, gy], fill=base_col)
            if rnd.random() < 0.3: d.rectangle([x + w // 2 - 3, gy - h - rnd.randint(14, 40), x + w // 2 + 3, gy - h], fill=base_col)   # antenna
            if lights:
                for wy in range(gy - h + 12, gy - 10, 17):
                    for wx in range(x + 7, x + w - 9, 14):
                        if rnd.random() < 0.28: d.rectangle([wx, wy, wx + 5, wy + 8], fill=(255, 214, 120, 255))
            x += w + rnd.randint(-4, 10)
        return _haze(L, hz, haze).filter(ImageFilter.GaussianBlur(blur))
    im.alpha_composite(skyline((170, 112, 126, 255), 150, 360, 40, 80, 0.55, 1.6, False))
    im.alpha_composite(skyline((132, 84, 108, 255), 90, 230, 50, 100, 0.30, 0.8, True))
    # half-built tower with scaffolding and a crane
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); dk = (84, 58, 78, 255); mid = (110, 76, 92, 255)
    bx0, bx1, bt = int(W * 0.30), int(W * 0.62), gy - 470
    for fy in range(bt, gy, 64): d.rectangle([bx0, fy, bx1, fy + 9], fill=dk)
    for cx in range(bx0, bx1 + 1, 64): d.rectangle([cx, bt, cx + 8, gy], fill=mid)
    for fy in range(bt + 64, gy, 128): d.polygon([(bx0, fy), (bx0 + 64, fy + 64), (bx0 + 74, fy + 64), (bx0 + 10, fy)], fill=mid)   # cross bracing
    d.rectangle([bx1 + 6, bt - 4, bx1 + 14, gy], fill=(228, 168, 74, 255))   # hoist
    cx = int(W * 0.12); d.rectangle([cx, gy - 560, cx + 12, gy], fill=(150, 92, 70, 255)); d.rectangle([cx - 140, gy - 560, cx + 330, gy - 548], fill=(150, 92, 70, 255)); d.rectangle([cx - 150, gy - 548, cx - 138, gy - 470], fill=(120, 80, 76, 255))
    d.polygon([(cx - 6, gy - 560), (cx + 6, gy - 620), (cx + 18, gy - 560)], fill=(150, 92, 70, 255))
    for k in range(0, 330, 22): d.line([(cx + k, gy - 548), (cx + k + 11, gy - 560), (cx + k + 22, gy - 548)], fill=(150, 92, 70, 255), width=2)
    d.line([(cx + 6, gy - 620), (cx + 330, gy - 552)], fill=(110, 76, 92, 255), width=2); d.line([(cx + 270, gy - 548), (cx + 270, gy - 450)], fill=(60, 44, 56, 255), width=2); d.rectangle([cx + 254, gy - 450, cx + 286, gy - 424], fill=(228, 168, 74, 255))
    im.alpha_composite(_haze(L, hz, 0.16).filter(ImageFilter.GaussianBlur(0.6)))
    # ground: layered concrete, speckle, cracks, kerb
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(g)
    d.rectangle([0, gy, W, H], fill=(122, 112, 110, 255))
    for y in range(gy, H, 2):
        k = (y - gy) / max(1, H - gy); c = int(138 - 38 * k); d.line([(0, y), (W, y)], fill=(c, c - 8, c - 10, 255), width=2)
    d.rectangle([0, gy, W, gy + 7], fill=(176, 160, 150, 255)); d.rectangle([0, gy + 7, W, gy + 11], fill=(70, 62, 62, 255))   # kerb lip and shadow line
    arr = np.asarray(g).astype(np.int16); noise = np.random.RandomState(3).randint(-9, 10, (H, W, 1)); arr[gy + 11:, :, :3] = np.clip(arr[gy + 11:, :, :3] + noise[gy + 11:], 0, 255)
    g = Image.fromarray(arr.astype(np.uint8), "RGBA"); d = ImageDraw.Draw(g)
    for _ in range(9):
        x = rnd.randint(0, W); y = gy + rnd.randint(30, H - gy - 10); pts = [(x, y)]
        for _ in range(5): x += rnd.randint(-26, 26); y += rnd.randint(4, 18); pts.append((x, y))
        d.line(pts, fill=(80, 72, 72, 255), width=2)
    for x in range(0, W, 110): d.rectangle([x, gy + 92, x + 56, gy + 99], fill=(206, 190, 120, 255))   # painted site line
    im.alpha_composite(g)
    # site hoarding fence just behind the working line: planks, posts, warning stripe
    f = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(f); ft = gy - 78
    d.rectangle([0, ft, W, gy], fill=(92, 78, 82, 255)); d.rectangle([0, ft, W, ft + 6], fill=(60, 50, 56, 255))
    for x in range(0, W, 38): d.line([(x, ft + 6), (x, gy)], fill=(70, 60, 66, 255), width=2)
    for x in range(-40, W, 52): d.polygon([(x, gy - 20), (x + 26, gy - 20), (x + 38, gy - 8), (x + 12, gy - 8)], fill=(235, 184, 52, 255)); d.polygon([(x + 26, gy - 20), (x + 52, gy - 20), (x + 64, gy - 8), (x + 38, gy - 8)], fill=(50, 44, 48, 255))
    for x in range(10, W, 190): d.rectangle([x, ft - 8, x + 9, gy], fill=(58, 48, 54, 255))
    im.alpha_composite(f.filter(ImageFilter.GaussianBlur(0.4)))
    # vignette and light grain
    a = np.asarray(im.convert("RGB")).astype(np.float32); yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2)
    a *= (1 - 0.22 * np.clip(r - 0.35, 0, 1))[..., None]; a += np.random.RandomState(5).normal(0, 2.2, (H, W, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

PAD = 130   # layers are drawn wider than the frame so parallax never shows an edge

class ConstructionSunset:
    """Layered dusk construction site with a little life: layers drift against the character's walk (parallax), clouds creep, the sun glow breathes, the crane hook sways.
    frame(t, camx) -> RGB image; camx = character's horizontal offset in px from where he spends most of the video."""
    def __init__(self, W, H, gy):
        self.k = 1.0; self.W, self.H, self.gy = W, H, gy; W2 = W + 2 * PAD; rnd = random.Random(11); hz = (250, 196, 150)
        self.sky = _grad(W2, H, gy, [(0, (96, 108, 160)), (0.22, (196, 128, 150)), (0.5, (246, 160, 112)), (0.8, (255, 205, 140)), (1.0, (255, 232, 176))]).convert("RGBA")
        sx, sy = int(PAD + W * 0.76), int(gy - 345); gl = Image.new("RGBA", (W2, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(gl)
        for r, al in ((330, 18), (240, 26), (170, 38), (110, 60)): gd.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 236, 184, al))
        self.glow = gl.filter(ImageFilter.GaussianBlur(6)); d = ImageDraw.Draw(self.glow); d.ellipse([sx - 68, sy - 68, sx + 68, sy + 68], fill=(255, 238, 190, 255)); d.ellipse([sx - 46, sy - 46, sx + 46, sy + 46], fill=(255, 247, 220, 255))
        cl = Image.new("RGBA", (W2, H), (0, 0, 0, 0)); cd = ImageDraw.Draw(cl)
        for _ in range(16):
            cx, cy = rnd.randint(-40, W2), rnd.randint(int(gy * 0.08), int(gy * 0.62)); w = rnd.randint(130, 320); h = rnd.randint(14, 34)
            for k in range(6): cd.ellipse([cx + rnd.randint(-w // 3, w // 3) - w // 2, cy - h // 2 + rnd.randint(-8, 8), cx + rnd.randint(-w // 3, w // 3) + w // 2, cy + h // 2 + rnd.randint(-8, 8)], fill=(255, 190 + rnd.randint(0, 40), 150 + rnd.randint(0, 40), rnd.randint(34, 70)))
        self.clouds = cl.filter(ImageFilter.GaussianBlur(7))
        def skyline(base_col, hmin, hmax, wmin, wmax, haze, blur, lights):
            L = Image.new("RGBA", (W2, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); x = -30
            while x < W2:
                w = rnd.randint(wmin, wmax); h = rnd.randint(hmin, hmax); d.rectangle([x, gy - h, x + w, gy], fill=base_col)
                if rnd.random() < 0.3: d.rectangle([x + w // 2 - 3, gy - h - rnd.randint(14, 40), x + w // 2 + 3, gy - h], fill=base_col)
                if lights:
                    for wy in range(gy - h + 12, gy - 10, 17):
                        for wx in range(x + 7, x + w - 9, 14):
                            if rnd.random() < 0.28: d.rectangle([wx, wy, wx + 5, wy + 8], fill=(255, 214, 120, 255))
                x += w + rnd.randint(-4, 10)
            return _haze(L, hz, haze).filter(ImageFilter.GaussianBlur(blur))
        self.far = skyline((170, 112, 126, 255), 150, 360, 40, 80, 0.55, 1.6, False); self.near = skyline((132, 84, 108, 255), 90, 230, 50, 100, 0.30, 0.8, True)
        L = Image.new("RGBA", (W2, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); dk = (84, 58, 78, 255); mid = (110, 76, 92, 255)
        bx0, bx1, bt = PAD + int(W * 0.30), PAD + int(W * 0.62), gy - 470
        for fy in range(bt, gy, 64): d.rectangle([bx0, fy, bx1, fy + 9], fill=dk)
        for cx_ in range(bx0, bx1 + 1, 64): d.rectangle([cx_, bt, cx_ + 8, gy], fill=mid)
        for fy in range(bt + 64, gy, 128): d.polygon([(bx0, fy), (bx0 + 64, fy + 64), (bx0 + 74, fy + 64), (bx0 + 10, fy)], fill=mid)
        d.rectangle([bx1 + 6, bt - 4, bx1 + 14, gy], fill=(228, 168, 74, 255))
        cx = PAD + int(W * 0.12); self.crane_x = cx; d.rectangle([cx, gy - 560, cx + 12, gy], fill=(150, 92, 70, 255)); d.rectangle([cx - 140, gy - 560, cx + 330, gy - 548], fill=(150, 92, 70, 255)); d.rectangle([cx - 150, gy - 548, cx - 138, gy - 470], fill=(120, 80, 76, 255))
        d.polygon([(cx - 6, gy - 560), (cx + 6, gy - 620), (cx + 18, gy - 560)], fill=(150, 92, 70, 255))
        for k in range(0, 330, 22): d.line([(cx + k, gy - 548), (cx + k + 11, gy - 560), (cx + k + 22, gy - 548)], fill=(150, 92, 70, 255), width=2)
        d.line([(cx + 6, gy - 620), (cx + 330, gy - 552)], fill=(110, 76, 92, 255), width=2)
        self.tower = _haze(L, hz, 0.16).filter(ImageFilter.GaussianBlur(0.6))
        # static foreground (ground, hoarding), vignette and grain: the part that does not move
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(g); d.rectangle([0, gy, W, H], fill=(122, 112, 110, 255))
        for y in range(gy, H, 2):
            k = (y - gy) / max(1, H - gy); c = int(138 - 38 * k); d.line([(0, y), (W, y)], fill=(c, c - 8, c - 10, 255), width=2)
        d.rectangle([0, gy, W, gy + 7], fill=(176, 160, 150, 255)); d.rectangle([0, gy + 7, W, gy + 11], fill=(70, 62, 62, 255))
        arr = np.asarray(g).astype(np.int16); noise = np.random.RandomState(3).randint(-9, 10, (H, W, 1)); arr[gy + 11:, :, :3] = np.clip(arr[gy + 11:, :, :3] + noise[gy + 11:], 0, 255)
        g = Image.fromarray(arr.astype(np.uint8), "RGBA"); d = ImageDraw.Draw(g)
        for _ in range(9):
            x = rnd.randint(0, W); y = gy + rnd.randint(30, H - gy - 10); pts = [(x, y)]
            for _ in range(5): x += rnd.randint(-26, 26); y += rnd.randint(4, 18); pts.append((x, y))
            d.line(pts, fill=(80, 72, 72, 255), width=2)
        for x in range(0, W, 110): d.rectangle([x, gy + 92, x + 56, gy + 99], fill=(206, 190, 120, 255))
        f = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(f); ft = gy - 78
        d.rectangle([0, ft, W, gy], fill=(92, 78, 82, 255)); d.rectangle([0, ft, W, ft + 6], fill=(60, 50, 56, 255))
        for x in range(0, W, 38): d.line([(x, ft + 6), (x, gy)], fill=(70, 60, 66, 255), width=2)
        for x in range(-40, W, 52): d.polygon([(x, gy - 20), (x + 26, gy - 20), (x + 38, gy - 8), (x + 12, gy - 8)], fill=(235, 184, 52, 255)); d.polygon([(x + 26, gy - 20), (x + 52, gy - 20), (x + 64, gy - 8), (x + 38, gy - 8)], fill=(50, 44, 48, 255))
        for x in range(10, W, 190): d.rectangle([x, ft - 8, x + 9, gy], fill=(58, 48, 54, 255))
        g.alpha_composite(f.filter(ImageFilter.GaussianBlur(0.4))); self.fg = g
        yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2)
        self.vig = (1 - 0.22 * np.clip(r - 0.35, 0, 1))[..., None].astype(np.float32); self.grain = np.random.RandomState(5).normal(0, 2.2, (H, W, 1)).astype(np.float32)
    def frame(self, t, camx=0.0):
        k = self.k; W, H, gy = self.W, self.H, self.gy; PADk = int(round(PAD * k)); clip = lambda v: int(max(-PADk + 2, min(PADk - 2, v)))
        im = self.sky.crop((PADk, 0, PADk + W, H)).copy()
        glow = self.glow.crop((PADk + clip(-camx * 0.02), 0, PADk + clip(-camx * 0.02) + W, H)); pulse = 0.88 + 0.12 * math.sin(t * 0.9)
        a = np.asarray(glow).astype(np.float32); a[..., 3] *= pulse; im.alpha_composite(Image.fromarray(a.astype(np.uint8), "RGBA"))
        for lay, fac, drift in ((self.clouds, 0.03, -3.0), (self.far, 0.06, 0.0), (self.near, 0.11, 0.0), (self.tower, 0.17, 0.0)):
            dx = clip(-camx * fac + drift * k * t); im.alpha_composite(lay.crop((PADk - dx, 0, PADk - dx + W, H)))
        d = ImageDraw.Draw(im); dxT = clip(-camx * 0.17); hx = self.crane_x * k - PADk + dxT + (270 + 5 * math.sin(t * 0.8)) * k; top = gy - 548 * k; ln = (98 + 3 * math.sin(t * 1.3)) * k
        d.line([(self.crane_x * k - PADk + dxT + 270 * k, top), (hx, top + ln)], fill=(60, 44, 56, 255), width=max(1, int(round(2 * k)))); d.rectangle([hx - 16 * k, top + ln, hx + 16 * k, top + ln + 26 * k], fill=(228, 168, 74, 255))
        im.alpha_composite(self.fg); arr = np.asarray(im.convert("RGB")).astype(np.float32) * self.vig + self.grain
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    def shrink(self, k):
        """The same picture at k times the size (previews)."""
        size = lambda im: im.resize((int(round(im.width * k)), int(round(im.height * k))), Image.LANCZOS)
        for name in ("sky", "glow", "clouds", "far", "near", "tower", "fg"):
            setattr(self, name, size(getattr(self, name)))
        self.W, self.H, self.gy, self.k = self.fg.width, self.fg.height, self.gy * k, k
        for name in ("vig", "grain"):
            layer = getattr(self, name)[..., 0]
            setattr(self, name, np.asarray(Image.fromarray(layer, "F").resize((self.W, self.H)), np.float32)[..., None])
        return self

class StaticSet:
    def __init__(self, img): self.img = img
    def frame(self, t, camx=0.0): return self.img

def plain(W, H, gy):
    return Image.new("RGB", (W, H), (255, 255, 255))

SETS = {"construction_sunset": ConstructionSunset, "plain": lambda W, H, gy: StaticSet(plain(W, H, gy))}
SETS["key"] = lambda W, H, gy: StaticSet(Image.new("RGB", (W, H), (255, 0, 255)))   # flat chroma key: a second character's layer in a two-shot
class BedroomEvening:
    """Warm evening bedroom: striped wall, window onto a dusk sky (clouds drift, curtains sway), unmade bed, bedside lamp that breathes,
    wall clock with a moving second hand, poster, plant, wooden floor and rug. Same interface as ConstructionSunset: frame(t, camx)."""
    PAD = 160
    def __init__(self, W, H, gy):
        self.W, self.H, self.gy = W, H, gy; s = self.s = min(W, gy) / 1000.0; rnd = random.Random(21); PAD = self.PAD
        wall = _grad(W, H, gy, [(0, (244, 222, 200)), (0.6, (236, 206, 186)), (1.0, (222, 190, 172))]).convert("RGBA"); d = ImageDraw.Draw(wall)
        for x in range(0, W, int(70 * s)): d.rectangle([x, 0, x + int(26 * s), gy], fill=(255, 255, 255, 7))   # soft wallpaper stripes
        # floor: boards, a rug, baseboard
        d.rectangle([0, gy, W, H], fill=(178, 130, 94, 255)); bh = max(10, int(46 * s)); y = gy; k = 0
        while y < H: d.line([(0, y), (W, y)], fill=(138, 98, 70, 255), width=2); y += bh + k * 4; k += 1
        for yy in range(gy, H, int(46 * s)):
            for xx in range(rnd.randint(0, 200), W, int(260 * s)): d.line([(xx, yy), (xx, yy + int(46 * s))], fill=(150, 108, 78, 255), width=2)
        d.rectangle([0, gy - int(26 * s), W, gy + 3], fill=(250, 244, 236, 255)); d.rectangle([0, gy + 3, W, gy + 8], fill=(150, 110, 84, 255))
        rx0, rx1, ry0, ry1 = int(W * 0.12), int(W * 0.88), gy + int(60 * s), gy + int(60 * s) + int(250 * s)
        d.ellipse([rx0, ry0, rx1, ry1], fill=(108, 144, 164, 255)); d.ellipse([rx0 + int(26 * s), ry0 + int(18 * s), rx1 - int(26 * s), ry1 - int(18 * s)], outline=(236, 220, 190, 255), width=max(3, int(8 * s)))
        d.ellipse([rx0 + int(60 * s), ry0 + int(44 * s), rx1 - int(60 * s), ry1 - int(44 * s)], outline=(236, 236, 230, 90), width=max(2, int(4 * s)))
        # window (sky is a separate wide layer that drifts behind the frame)
        self.wx0, self.wy0, self.wx1, self.wy1 = int(W * 0.34), int(gy * 0.15), int(W * 0.34) + int(360 * s), int(gy * 0.15) + int(430 * s)
        ww, wh = self.wx1 - self.wx0, self.wy1 - self.wy0; SW = ww + 2 * PAD
        sky = _grad(SW, wh, wh, [(0, (110, 112, 170)), (0.35, (214, 140, 160)), (0.7, (250, 176, 120)), (1.0, (255, 220, 160))]).convert("RGBA"); sd = ImageDraw.Draw(sky)
        for _ in range(9):
            cx, cy = rnd.randint(0, SW), rnd.randint(int(wh * 0.10), int(wh * 0.55)); w_ = rnd.randint(int(90 * s), int(190 * s)); h_ = int(w_ * 0.22)
            sd.ellipse([cx - w_ // 2, cy - h_ // 2, cx + w_ // 2, cy + h_ // 2], fill=(255, 224, 206, 210)); sd.ellipse([cx - w_ // 3, cy - h_, cx + w_ // 4, cy + h_ // 3], fill=(255, 236, 224, 190))
        sd.polygon([(0, wh), (0, int(wh * 0.82))] + [(x, int(wh * (0.80 + 0.05 * math.sin(x / 41.0 + 1)))) for x in range(0, SW, 24)] + [(SW, wh)], fill=(150, 98, 120, 255))   # far rooftops
        self.sky = sky
        # window frame, sill, curtains (curtains are redrawn each frame because they sway)
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0)); fd = ImageDraw.Draw(fr); t_ = max(8, int(16 * s)); wx0, wy0, wx1, wy1 = self.wx0, self.wy0, self.wx1, self.wy1
        fd.rectangle([wx0 - t_, wy0 - t_, wx1 + t_, wy0], fill=(250, 244, 236, 255)); fd.rectangle([wx0 - t_, wy0 - t_, wx0, wy1 + t_], fill=(250, 244, 236, 255)); fd.rectangle([wx1, wy0 - t_, wx1 + t_, wy1 + t_], fill=(250, 244, 236, 255))
        fd.rectangle([wx0 - t_, wy1, wx1 + t_, wy1 + t_ * 2], fill=(250, 244, 236, 255)); fd.rectangle([(wx0 + wx1) // 2 - t_ // 2, wy0, (wx0 + wx1) // 2 + t_ // 2, wy1], fill=(250, 244, 236, 255)); fd.rectangle([wx0 - t_ * 2, wy1 + t_ * 2, wx1 + t_ * 2, wy1 + t_ * 3], fill=(206, 178, 150, 255))
        for fx, ph in ((0.12, 0.0), (0.88, 1.7)): pass
        # plant on the sill
        px = wx1 - int(70 * s); py = wy1
        fd.polygon([(px - 26 * s, py), (px + 26 * s, py), (px + 20 * s, py - 40 * s), (px - 20 * s, py - 40 * s)], fill=(204, 120, 90, 255), outline=(40, 30, 30, 255))
        for ang, ln in ((-55, 60), (-20, 78), (15, 70), (50, 56), (0, 90)): fd.line([(px, py - 40 * s), (px + math.sin(math.radians(ang)) * ln * s, py - 40 * s - math.cos(math.radians(ang)) * ln * s)], fill=(84, 150, 96, 255), width=max(6, int(16 * s)))
        self.frame_fg = fr
        # wall decor: poster, little frames, clock
        dec = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dd = ImageDraw.Draw(dec)
        qx0, qy0 = int(W * 0.70), int(gy * 0.20); dd.rectangle([qx0, qy0, qx0 + int(190 * s), qy0 + int(250 * s)], fill=(250, 246, 238, 255), outline=(60, 44, 40, 255), width=max(4, int(8 * s)))
        dd.polygon([(qx0 + 20 * s, qy0 + 210 * s), (qx0 + 80 * s, qy0 + 110 * s), (qx0 + 120 * s, qy0 + 170 * s), (qx0 + 150 * s, qy0 + 130 * s), (qx0 + 175 * s, qy0 + 210 * s)], fill=(90, 150, 130, 255)); dd.ellipse([qx0 + 110 * s, qy0 + 36 * s, qx0 + 160 * s, qy0 + 86 * s], fill=(244, 190, 80, 255))
        for fx, fy in ((0.06, 0.18), (0.14, 0.30)): dd.rectangle([int(W * fx), int(gy * fy), int(W * fx) + int(80 * s), int(gy * fy) + int(100 * s)], fill=(244, 238, 226, 255), outline=(60, 44, 40, 255), width=max(3, int(6 * s)))
        self.clock_c = (int(W * 0.17), int(gy * 0.065) + int(56 * s)); cr = int(50 * s); cx, cy = self.clock_c; self.clock_r = cr
        dd.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(252, 250, 244, 255), outline=(60, 44, 40, 255), width=max(4, int(7 * s)))
        for k in range(12): a_ = math.radians(k * 30); dd.line([(cx + math.sin(a_) * cr * 0.82, cy - math.cos(a_) * cr * 0.82), (cx + math.sin(a_) * cr * 0.92, cy - math.cos(a_) * cr * 0.92)], fill=(60, 44, 40, 255), width=max(2, int(3 * s)))
        dd.line([(cx, cy), (cx + math.sin(math.radians(250)) * cr * 0.5, cy - math.cos(math.radians(250)) * cr * 0.5)], fill=(40, 30, 30, 255), width=max(4, int(6 * s))); dd.line([(cx, cy), (cx + math.sin(math.radians(10)) * cr * 0.72, cy - math.cos(math.radians(10)) * cr * 0.72)], fill=(40, 30, 30, 255), width=max(3, int(5 * s)))
        # bed (unmade) at the left edge, bedside table and lamp
        bx1 = int(W * 0.25); by = gy - int(150 * s); dd.rectangle([-30, gy - int(460 * s), int(W * 0.035), by + int(40 * s)], fill=(120, 82, 60, 255), outline=(40, 30, 30, 255), width=max(3, int(5 * s)))
        dd.rectangle([-30, by, bx1, gy - int(20 * s)], fill=(236, 230, 222, 255), outline=(40, 30, 30, 255), width=max(3, int(5 * s))); dd.rectangle([-30, gy - int(60 * s), bx1, gy - int(12 * s)], fill=(120, 82, 60, 255), outline=(40, 30, 30, 255), width=max(3, int(5 * s)))
        blanket = [(int(W * 0.05), by - int(40 * s))] + [(int(W * 0.05) + i * int(40 * s), by - int(40 * s) - int(14 * s * math.sin(i * 1.3))) for i in range(1, 9)] + [(bx1 + int(30 * s), by + int(120 * s)), (int(W * 0.05), by + int(120 * s))]
        dd.polygon(blanket, fill=(88, 160, 152, 255), outline=(40, 30, 30, 255)); dd.ellipse([int(W * 0.04), by - int(92 * s), int(W * 0.04) + int(150 * s), by - int(12 * s)], fill=(250, 246, 240, 255), outline=(40, 30, 30, 255), width=max(3, int(5 * s)))
        dd.polygon([(bx1 - int(30 * s), by + int(120 * s)), (bx1 + int(60 * s), by + int(120 * s)), (bx1 + int(40 * s), gy - int(30 * s)), (bx1 - int(10 * s), gy - int(10 * s))], fill=(88, 160, 152, 255), outline=(40, 30, 30, 255))   # blanket dragging on the floor
        nx0 = bx1 + int(60 * s); dd.rectangle([nx0, gy - int(150 * s), nx0 + int(110 * s), gy - int(10 * s)], fill=(150, 104, 76, 255), outline=(40, 30, 30, 255), width=max(3, int(5 * s))); dd.rectangle([nx0 + 14 * s, gy - 100 * s, nx0 + 96 * s, gy - 96 * s], fill=(40, 30, 30, 255))
        lx = nx0 + int(55 * s); ly = gy - int(150 * s); dd.rectangle([lx - 5 * s, ly - 90 * s, lx + 5 * s, ly], fill=(60, 50, 50, 255)); dd.polygon([(lx - 52 * s, ly - 84 * s), (lx + 52 * s, ly - 84 * s), (lx + 30 * s, ly - 150 * s), (lx - 30 * s, ly - 150 * s)], fill=(250, 222, 150, 255), outline=(40, 30, 30, 255))
        self.lamp = (lx, ly - int(118 * s)); self.decor = dec
        # floor plant (right corner)
        gx = int(W * 0.94); gyp = gy; dd.polygon([(gx - 40 * s, gyp), (gx + 40 * s, gyp), (gx + 30 * s, gyp - 90 * s), (gx - 30 * s, gyp - 90 * s)], fill=(190, 110, 84, 255), outline=(40, 30, 30, 255))
        for ang, ln in ((-60, 110), (-25, 160), (10, 190), (40, 150), (65, 100), (-5, 130)): dd.line([(gx, gyp - 90 * s), (gx + math.sin(math.radians(ang)) * ln * s, gyp - 90 * s - math.cos(math.radians(ang)) * ln * s)], fill=(70, 138, 86, 255), width=max(8, int(26 * s)))
        wall.alpha_composite(dec); self.base = wall.convert("RGB")
        yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2)
        self.vig = (1 - 0.20 * np.clip(r - 0.35, 0, 1))[..., None].astype(np.float32); self.grain = np.random.RandomState(5).normal(0, 1.8, (H, W, 1)).astype(np.float32)
    def frame(self, t, camx=0.0):
        W, H, s, PAD = self.W, self.H, self.s, self.PAD; im = self.base.copy().convert("RGBA")
        ww, wh = self.wx1 - self.wx0, self.wy1 - self.wy0; dx = int(max(-PAD + 2, min(PAD - 2, -camx * 0.04 - 4.0 * t)))
        im.paste(self.sky.crop((PAD - dx, 0, PAD - dx + ww, wh)), (self.wx0, self.wy0))
        # light from the window falls on the floor and breathes a little
        k = 0.85 + 0.15 * math.sin(t * 0.8); lt = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ld = ImageDraw.Draw(lt)
        ld.polygon([(self.wx0, self.wy1 + 30), (self.wx1, self.wy1 + 30), (self.wx1 + int(260 * s), self.gy + int(300 * s)), (self.wx0 - int(160 * s), self.gy + int(300 * s))], fill=(255, 226, 170, int(34 * k)))
        im.alpha_composite(lt.filter(ImageFilter.GaussianBlur(12)))
        im.alpha_composite(self.frame_fg)
        d = ImageDraw.Draw(im); t_ = max(8, int(16 * s))
        for side in (0, 1):   # curtains sway
            x_in = self.wx0 - t_ if side == 0 else self.wx1 + t_; sg = -1 if side == 0 else 1; sw = 6 * s * math.sin(t * 0.9 + side * 1.7); cwid = int(90 * s)
            pts = [(x_in, self.wy0 - 30 * s)] + [(x_in + sg * (cwid * (0.55 + 0.45 * (i / 10)) + sw * (i / 10)), self.wy0 - 30 * s + (self.wy1 - self.wy0 + 130 * s) * (i / 10)) for i in range(11)] + [(x_in, self.wy1 + 100 * s)]
            d.polygon(pts, fill=(214, 108, 96, 255), outline=(60, 40, 40, 255))
            for j in range(1, 4): d.line([(x_in + sg * cwid * 0.25 * j, self.wy0 - 20 * s), (x_in + sg * (cwid * 0.25 * j + sw * 0.5), self.wy1 + 90 * s)], fill=(176, 80, 72, 255), width=max(2, int(4 * s)))
        d.rectangle([self.wx0 - cwid_ if (cwid_ := int(130 * s)) else 0, self.wy0 - 44 * s, self.wx1 + cwid_, self.wy0 - 34 * s], fill=(120, 82, 60, 255))
        cx, cy = self.clock_c; a_ = math.radians((t * 6) % 360); d.line([(cx, cy), (cx + math.sin(a_) * self.clock_r * 0.84, cy - math.cos(a_) * self.clock_r * 0.84)], fill=(210, 70, 60, 255), width=max(2, int(3 * s)))
        lx, ly = self.lamp; g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); gd = ImageDraw.Draw(g); b = 0.9 + 0.1 * math.sin(t * 1.4); r_ = int(240 * s)
        for rr, al in ((r_, 22), (int(r_ * 0.7), 30), (int(r_ * 0.4), 44)): gd.ellipse([lx - rr, ly - rr, lx + rr, ly + rr], fill=(255, 224, 150, int(al * b)))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(10)))
        arr = np.asarray(im.convert("RGB")).astype(np.float32) * self.vig + self.grain
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

SETS["bedroom_evening"] = BedroomEvening


class Shrunk:
    """A set with no shrink() of its own: each frame is drawn at full size, then made smaller (previews)."""
    RATE = 3                                                       # new pictures a second; the same moment always gives the same one
    def __init__(self, full, W, H, k): self.full, self.size, self.k, self._last = full, (W, H), k, (None, None)
    def frame(self, t, camx=0.0):
        key = (int(t * self.RATE), int(round(camx / self.k / 25.0)))
        if self._last[0] != key:
            self._last = (key, self.full.frame(key[0] / self.RATE, key[1] * 25.0).resize(self.size, Image.LANCZOS))
        return self._last[1]

class WorkshopWarm:
    """A warm carpenter's workshop: cream wall, a window onto the day, bunting, a plant, sawhorses and stacked boards, a plank floor.
    Everything is sized by the ground line, so a closer shot (ground lower in the frame) shows a bigger workshop. Same interface as the other sets."""
    def __init__(self, W, H, gy):
        self.W, self.H, self.gy = W, H, gy; s = self.s = max(0.3, gy / 1000.0); rnd = random.Random(31)
        gyc = int(min(gy, H - 2))
        im = _grad(W, H, max(gyc, 4), [(0, (252, 236, 206)), (0.6, (248, 222, 184)), (1.0, (236, 204, 164))]).convert("RGBA"); d = ImageDraw.Draw(im)
        wx0, wy0 = int(W * 0.56), int(gy * 0.12 - 120 * s); ww, wh = int(300 * s), int(380 * s)
        d.rectangle([wx0, wy0, wx0 + ww, wy0 + wh], fill=(170, 210, 232, 255), outline=(150, 100, 64, 255), width=max(4, int(10 * s)))
        d.line([(wx0 + ww // 2, wy0), (wx0 + ww // 2, wy0 + wh)], fill=(150, 100, 64, 255), width=max(3, int(8 * s))); d.line([(wx0, wy0 + wh // 2), (wx0 + ww, wy0 + wh // 2)], fill=(150, 100, 64, 255), width=max(3, int(8 * s)))
        d.polygon([(wx0 + ww * 0.1, wy0 + wh), (wx0 + ww * 0.5, wy0 + wh), (wx0 + ww * 0.1 + 120 * s, wy0 + wh + 160 * s)], fill=(255, 240, 200, 70))
        for i in range(0, W + int(60 * s), max(20, int(64 * s))):          # bunting along the top
            c = ((226, 90, 80), (244, 190, 60), (90, 160, 210), (110, 180, 110))[(i // max(20, int(64 * s))) % 4]
            y = int(30 * s + 14 * s * math.sin(i / (80 * s))); d.polygon([(i, y), (i + int(50 * s), y), (i + int(25 * s), y + int(52 * s))], fill=c + (255,), outline=(60, 44, 40, 255))
        for k in range(4):                                                  # boards leaning on the back wall
            x = int(W * (0.04 + 0.05 * k)); d.polygon([(x, gy), (x + int(46 * s), gy), (x + int(60 * s) + k * 6, gy - int(520 * s)), (x + int(14 * s) + k * 6, gy - int(520 * s))], fill=(212 - 6 * k, 160 - 5 * k, 96, 255), outline=(60, 44, 40, 255))
        px, py = int(W * 0.84), gy                                          # plant in a pot
        d.polygon([(px - 30 * s, py), (px + 30 * s, py), (px + 22 * s, py - 60 * s), (px - 22 * s, py - 60 * s)], fill=(204, 120, 90, 255), outline=(60, 44, 40, 255))
        for ang, ln in ((-50, 90), (-15, 120), (20, 110), (55, 80), (0, 140)): d.line([(px, py - 60 * s), (px + math.sin(math.radians(ang)) * ln * s, py - 60 * s - math.cos(math.radians(ang)) * ln * s)], fill=(84, 150, 96, 255), width=max(6, int(18 * s)))
        if gy < H + 40:                                                     # floor: planks and a baseboard
            d.rectangle([0, gyc, W, H], fill=(200, 150, 104, 255)); y = gyc; k = 0
            while y < H: d.line([(0, y), (W, y)], fill=(160, 112, 76, 255), width=2); y += max(8, int(40 * s)) + k * 5; k += 1
            d.rectangle([0, gyc - int(20 * s), W, gyc + 3], fill=(250, 244, 236, 255)); d.rectangle([0, gyc + 3, W, gyc + 7], fill=(150, 110, 84, 255))
        a = np.asarray(im.convert("RGB")).astype(np.float32); yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / (W * 0.8)) ** 2 + ((yy - H * 0.45) / (H * 0.8)) ** 2)
        a *= (1 - 0.18 * np.clip(r - 0.35, 0, 1))[..., None]; self.base = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    def frame(self, t, camx=0.0): return self.base

SETS["workshop_warm"] = WorkshopWarm

def get_set(name, W, H, gy, scale=1.0):
    """The set for a W x H frame with its ground at gy. scale < 1: W, H and gy are already shrunk by it."""
    make = SETS.get(name, SETS["plain"])
    if scale == 1.0:
        return make(W, H, int(gy))
    s = make(int(round(W / scale)), int(round(H / scale)), int(gy / scale))
    return s.shrink(scale) if hasattr(s, "shrink") else Shrunk(s, W, H, scale)
