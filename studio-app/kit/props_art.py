# Everyday clutter sprites in the master's look: black outline, flat fills, drawn at 4x and scaled down.
# clutter(kind, w, h) -> RGBA sprite of exactly w x h (the item fills the box, like a block does).
from PIL import Image, ImageDraw
INK = (18, 18, 22, 255); SS = 4
KINDS = ["book", "shirt", "mug", "sock", "box", "pillow", "ball", "bottle", "plush"]

def _canvas(w, h):
    im = Image.new("RGBA", (int(w * SS), int(h * SS)), (0, 0, 0, 0)); return im, ImageDraw.Draw(im), im.width, im.height

def clutter(kind, w, h, tint=0):
    im, d, W, H = _canvas(w, h); lw = int(2.6 * SS); p = lambda fx, fy: (int(W * fx), int(H * fy)); o = dict(outline=INK, width=lw)
    if kind == "book":
        cols = [(196, 70, 70), (70, 110, 190), (90, 160, 100), (220, 170, 60)]; c = cols[tint % 4] + (255,)
        d.rounded_rectangle([*p(0.04, 0.12), *p(0.96, 0.92)], radius=int(4 * SS), fill=c, **o)
        d.rectangle([*p(0.10, 0.12), *p(0.16, 0.92)], fill=(255, 255, 255, 90)); d.rectangle([*p(0.2, 0.30), *p(0.78, 0.46)], fill=(250, 244, 220, 255), outline=INK, width=int(2 * SS))
    elif kind == "shirt":
        cols = [(90, 150, 210), (230, 120, 90), (240, 210, 90), (140, 110, 190)]; c = cols[tint % 4] + (255,)
        pts = [p(0.30, 0.10), p(0.42, 0.18), p(0.58, 0.18), p(0.70, 0.10), p(0.98, 0.34), p(0.84, 0.50), p(0.72, 0.40), p(0.72, 0.94), p(0.28, 0.94), p(0.28, 0.40), p(0.16, 0.50), p(0.02, 0.34)]
        d.polygon(pts, fill=c); d.line(pts + [pts[0]], fill=INK, width=lw, joint="curve"); d.arc([*p(0.40, 0.06), *p(0.60, 0.30)], 0, 180, fill=INK, width=int(2.2 * SS))
    elif kind == "mug":
        d.rounded_rectangle([*p(0.14, 0.18), *p(0.72, 0.92)], radius=int(7 * SS), fill=(240, 240, 236, 255), **o)
        d.arc([*p(0.58, 0.30), *p(0.98, 0.78)], 270, 90, fill=INK, width=int(5 * SS)); d.ellipse([*p(0.14, 0.12), *p(0.72, 0.30)], fill=(110, 70, 44, 255), outline=INK, width=int(2.2 * SS))
        d.rectangle([*p(0.14, 0.52), *p(0.72, 0.66)], fill=(230, 100, 90, 255))
    elif kind == "sock":
        c = (220, 120, 150, 255) if tint % 2 else (110, 170, 220, 255)
        pts = [p(0.22, 0.06), p(0.58, 0.06), p(0.58, 0.58), p(0.94, 0.70), p(0.94, 0.94), p(0.22, 0.94)]
        d.polygon(pts, fill=c); d.line(pts + [pts[0]], fill=INK, width=lw, joint="curve"); d.rectangle([*p(0.22, 0.06), *p(0.58, 0.20)], fill=(250, 250, 250, 255), outline=INK, width=int(2.2 * SS))
    elif kind == "box":
        d.rectangle([*p(0.04, 0.16), *p(0.96, 0.94)], fill=(204, 160, 104, 255), **o); d.rectangle([*p(0.42, 0.16), *p(0.58, 0.94)], fill=(226, 200, 150, 255), outline=INK, width=int(2 * SS))
        d.polygon([p(0.04, 0.16), p(0.14, 0.04), p(0.86, 0.04), p(0.96, 0.16)], fill=(180, 138, 88, 255), outline=INK)
    elif kind == "pillow":
        d.rounded_rectangle([*p(0.04, 0.12), *p(0.96, 0.92)], radius=int(16 * SS), fill=(196, 170, 230, 255), **o); d.ellipse([*p(0.44, 0.44), *p(0.56, 0.62)], fill=(150, 120, 190, 255), outline=INK, width=int(2 * SS))
    elif kind == "ball":
        d.ellipse([*p(0.12, 0.06), *p(0.88, 0.94)], fill=(240, 200, 60, 255), **o); d.arc([*p(0.12, 0.06), *p(0.88, 0.94)], 200, 340, fill=(220, 70, 70, 255), width=int(8 * SS)); d.arc([*p(0.12, 0.06), *p(0.88, 0.94)], 20, 160, fill=(70, 120, 210, 255), width=int(8 * SS))
        d.ellipse([*p(0.12, 0.06), *p(0.88, 0.94)], outline=INK, width=lw)
    elif kind == "bottle":
        d.rounded_rectangle([*p(0.30, 0.34), *p(0.70, 0.94)], radius=int(8 * SS), fill=(120, 190, 200, 255), **o); d.rectangle([*p(0.42, 0.10), *p(0.58, 0.36)], fill=(120, 190, 200, 255), outline=INK, width=int(2.4 * SS)); d.rectangle([*p(0.40, 0.04), *p(0.60, 0.14)], fill=(220, 70, 70, 255), outline=INK, width=int(2 * SS))
        d.rectangle([*p(0.30, 0.54), *p(0.70, 0.72)], fill=(250, 250, 245, 255))
    elif kind == "plush":
        b = (206, 150, 96, 255)
        for fx in (0.22, 0.78): d.ellipse([*p(fx - 0.14, 0.06), *p(fx + 0.14, 0.34)], fill=b, outline=INK, width=lw)
        d.ellipse([*p(0.12, 0.16), *p(0.88, 0.94)], fill=b, **o); d.ellipse([*p(0.34, 0.54), *p(0.66, 0.82)], fill=(240, 214, 180, 255), outline=INK, width=int(2 * SS))
        for fx in (0.34, 0.66): d.ellipse([*p(fx - 0.04, 0.38), *p(fx + 0.04, 0.50)], fill=INK)
        d.ellipse([*p(0.45, 0.58), *p(0.55, 0.66)], fill=INK)
    return im.resize((int(w), int(h)), Image.LANCZOS)

if __name__ == "__main__":
    sheet = Image.new("RGB", (9 * 100 + 20, 120), (236, 224, 210))
    for i, k in enumerate(KINDS): s = clutter(k, 90, 68, i); sheet.paste(s, (10 + i * 100, 25), s)
    sheet.save("props_sheet.png")
