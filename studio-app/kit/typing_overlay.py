"""Typewriter text over the last seconds of a video.
python3 typing_overlay.py in.mp4 out.mp4 "line1|line2" start_sec [cps=13] [w=720] [h=1920] [fps=24]   env: TY_CY (card centre y), TY_SC (size multiplier)"""
import sys, os, subprocess
from PIL import Image, ImageDraw, ImageFont
inp, out, lines, t0 = sys.argv[1], sys.argv[2], sys.argv[3].split("|"), float(sys.argv[4])
cps = float(sys.argv[5]) if len(sys.argv) > 5 else 13; W = int(sys.argv[6]) if len(sys.argv) > 6 else 720; H = int(sys.argv[7]) if len(sys.argv) > 7 else 1920; fps = float(sys.argv[8]) if len(sys.argv) > 8 else 24
sc = float(os.environ.get("TY_SC", 1)); cy = float(os.environ.get("TY_CY", H / 2)); Z = lambda v: v * sc
font = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Black.otf", int(Z(46))); n = sum(len(l) for l in lines)
LH = Z(58); boxw = max(font.getlength(l) for l in lines) + Z(96); boxh = LH * len(lines) + Z(30); cx = W / 2; bx0, by0 = cx - boxw / 2, cy - boxh / 2
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", inp, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
i = 0
while True:
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3: break
    t = i / fps; img = Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1).copy()
    if t >= t0:
        k = min(n, int((t - t0) * cps) + 1); a = min(1.0, (t - t0) / 0.35); ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); r = int(Z(30))
        d.rounded_rectangle([bx0 + Z(4), by0 + Z(8), bx0 + boxw + Z(4), by0 + boxh + Z(8)], radius=r, fill=(0, 0, 0, int(90 * a)))
        d.rounded_rectangle([bx0, by0, bx0 + boxw, by0 + boxh], radius=r, fill=(24, 20, 32, int(225 * a)))
        d.rounded_rectangle([bx0 + Z(14), by0 + Z(18), bx0 + Z(21), by0 + boxh - Z(18)], radius=int(Z(4)), fill=(255, 200, 70, int(255 * a)))
        left = k; y = by0 + Z(14); last = (bx0, y)
        for l in lines:
            s = l[:max(0, left)]; left -= len(l); col = (255, 200, 70, int(255 * a)) if l == lines[-1] else (255, 255, 255, int(255 * a))
            d.text((bx0 + Z(44), y), s, font=font, fill=col); last = (bx0 + Z(44) + font.getlength(s), y); y += LH
            if left <= 0: break
        if k < n or int(t * 2.2) % 2 == 0: d.rectangle([last[0] + Z(4), last[1] + Z(6), last[0] + Z(9), last[1] + Z(46)], fill=(255, 200, 70, 255))
        img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    enc.stdin.write(img.tobytes()); i += 1
enc.stdin.close(); enc.wait(); print("typed", i, "->", out)
