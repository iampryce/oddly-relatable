"""Character generator, part 1: new faceless head sheets from the master sheet. The master sheet's cap and hair are erased and replaced by a code-drawn hairstyle,
so every story can have its own character. usage: python3 make_heads.py <out_dir> <style> [hair_rgb]   styles: messy | spiky | buzz | bald"""
import sys, math, random, os
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter
VIEWS = dict(front=0.0, three_left=-0.55, side_left=-1.0, three_right=0.55, down=None)
INK = (22, 20, 24)
def fit_circle(img):
    g = img.min(2); h, w = g.shape; ys, xs = np.nonzero(g < 70)
    keep = (ys > h * 0.40) & (ys < h - 40)                      # lower outline only: the cap and hair hide the top and the neck stub is at the bottom
    ys, xs = ys[keep], xs[keep]; A = np.c_[2 * xs, 2 * ys, np.ones(len(xs))]; b = xs ** 2 + ys ** 2
    cx, cy, c = np.linalg.lstsq(A, b, rcond=None)[0]; r = math.sqrt(c + cx ** 2 + cy ** 2); return cx, cy, r
def outline_width(img, cx, cy, r):
    x = int(round(cx)); col = img[:, x].min(1); y = int(round(cy + r)); n = 0
    for yy in range(y + 6, y - 14, -1):
        if 0 <= yy < len(col) and col[yy] < 90: n += 1
    return max(4, n)
def hair_mask(size, cx, cy, r, f, style, seed):
    Z = 3; W, H = size; rnd = random.Random(seed); M = Image.new("L", (W * Z, H * Z), 0); d = ImageDraw.Draw(M); C = (cx * Z, cy * Z); R = r * Z
    if style == "bald": return Image.new("L", size, 0)
    amp = {"messy": 0.10, "spiky": 0.20, "buzz": 0.0, "bob": 0.02}[style]; rim = {"messy": 1.07, "spiky": 1.04, "buzz": 1.03, "bob": 1.12}[style]
    sh = 0.0 if f is None else f * 0.0           # (view shift handled by the fringe, the dome stays centred on the head circle)
    pts = []; N = 90
    for k in range(N + 1):
        a = math.radians(4 + 172 * k / N); n = 6 if style == "spiky" else 9
        bump = amp * (abs(math.sin(a * n / 2 + seed)) if style == "spiky" else 0.5 + 0.5 * math.sin(a * n + seed))
        pts.append((C[0] + R * (rim + bump) * math.cos(a), C[1] - R * (rim + bump) * math.sin(a)))
    fr = []
    for k in range(40, -1, -1):
        u = k / 40; x = C[0] + R * (1.07 - 2.14 * u)                  # left to right order reversed: we walk from the left rim back to the right
        xl = (x - C[0]) / R                                            # -1 left .. 1 right
        if f is None: y = -0.15 + 0.10 * math.sin(xl * 5)              # head tipped down: we mostly see the crown
        else:
            back = min(1.0, max(0.0, xl * (1 if f < 0 else -1) * 0.5 + 0.5)) if f != 0 else 0.0   # 0 at the face edge .. 1 at the back of the head
            y = -0.60 + 0.07 * math.sin(xl * 7 + seed) + (0.80 * back ** 1.6 * abs(f) if f != 0 else 0)
            if style == "bob": y += 0.12
        fr.append((x, C[1] + R * y))
    d.polygon(pts + fr[::-1] if False else pts + fr, fill=255)
    if style == "bob" and f is not None:                               # hair hanging down at the sides
        for sgn in (-1, 1):
            if f != 0 and sgn == (1 if f < 0 else -1) and abs(f) < 0.99: pass
            x0 = C[0] + sgn * R * 1.0; d.rectangle([min(x0, x0 - sgn * R * 0.30), C[1] - R * 0.5, max(x0, x0 - sgn * R * 0.30) + sgn * R * 0.06, C[1] + R * 0.45], fill=255)
    return M.resize(size, Image.LANCZOS)
def make(src, dst, style, rgb, seed):
    img = cv2.imread(src); H0, W0 = img.shape[:2]; cx, cy, r = fit_circle(img); lw = outline_width(img, cx, cy, r)
    out = img.copy(); yy, xx = np.mgrid[0:H0, 0:W0]; dist = np.hypot(xx - cx, yy - cy)
    erase = (yy < cy + 0.10 * r) | ((dist > r + lw * 0.8) & (yy < H0 - 40))
    out[erase] = 255
    pil = Image.fromarray(out[:, :, ::-1]).convert("RGB"); d = ImageDraw.Draw(pil, "RGBA")
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255), outline=INK, width=int(lw))   # the whole head again, clean
    # the cheeks lived in the lower part of the master sheet, which was kept; re-paste them so the upper redraw does not hide them
    pil = Image.composite(Image.fromarray(img[:, :, ::-1]).convert("RGB"), pil, Image.fromarray(((yy > cy + 0.28 * r) & (dist < r - lw)).astype(np.uint8) * 255))
    return pil, cx, cy, r, lw
if __name__ == "__main__":
    out = sys.argv[1]; style = sys.argv[2]; rgb = tuple(int(v) for v in sys.argv[3].split(",")) if len(sys.argv) > 3 else (62, 40, 30)
    os.makedirs(out, exist_ok=True)
    for v, f in VIEWS.items():
        pil, cx, cy, r, lw = make(f"heads_fl/{v}.png", None, style, rgb, 3)
        M = hair_mask(pil.size, cx, cy, r, f, style, 3); edge = M.filter(ImageFilter.MaxFilter(2 * int(lw * 0.7) + 1)); edge = Image.fromarray(np.clip(np.asarray(edge).astype(int) - np.asarray(M).astype(int), 0, 255).astype(np.uint8))
        pil.paste(Image.new("RGB", pil.size, INK), (0, 0), edge); pil.paste(Image.new("RGB", pil.size, rgb), (0, 0), M)
        # a lighter strip of highlight on the hair
        hl = M.filter(ImageFilter.GaussianBlur(6)); a = np.asarray(hl).astype(float) / 255; pil = Image.fromarray(np.clip(np.asarray(pil).astype(float) + (a[..., None] ** 6) * 0, 0, 255).astype(np.uint8))
        # keep the original bottom strip (the neck stub) untouched
        src = Image.open(f"heads_fl/{v}.png").convert("RGB"); strip = np.zeros(pil.size[::-1], np.uint8); strip[-60:, :] = 255
        sm = np.asarray(src).copy(); pa = np.asarray(pil).copy(); pa[-60:] = sm[-60:]; pil = Image.fromarray(pa)
        pil.save(f"{out}/{v}.png"); print(v, round(cx), round(cy), round(r), lw)
