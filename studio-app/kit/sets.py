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
def get_set(name, W, H, gy, scale=1.0):
    """The set for a W x H frame with its ground at gy. scale < 1: W, H and gy are already shrunk by it."""
    make = SETS.get(name, SETS["plain"])
    if scale == 1.0:
        return make(W, H, int(gy))
    s = make(int(round(W / scale)), int(round(H / scale)), int(gy / scale))
    return s.shrink(scale) if hasattr(s, "shrink") else make(W, H, int(gy))
