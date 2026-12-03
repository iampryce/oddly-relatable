"""Channel outro card in the set's dusk colours. python3 logo_card.py out.mp4 W H [secs=2] [fps=24]   env: BRAND_LOGO, BRAND_NAME, BRAND_FOLLOW"""
import os, sys, subprocess, numpy as np
from PIL import Image, ImageDraw, ImageFont
out, W, H = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); secs = float(sys.argv[4]) if len(sys.argv) > 4 else 2; fps = int(sys.argv[5]) if len(sys.argv) > 5 else 24
stops = [(0, (96, 108, 160)), (0.3, (196, 128, 150)), (0.62, (246, 160, 112)), (1.0, (255, 226, 168))]
px = np.zeros((H, W, 3), np.uint8)
for y in range(H):
    u = y / (H - 1); (u0, c0), (u1, c1) = next(((a, b) for a, b in zip(stops, stops[1:]) if u <= b[0]), (stops[-2], stops[-1])); k = (u - u0) / (u1 - u0); px[y, :] = [int(c0[j] + (c1[j] - c0[j]) * k) for j in range(3)]
img = Image.fromarray(px); S = 3; sz = int(min(W, H) * 0.40)
lg = Image.open(os.environ["BRAND_LOGO"]).convert("RGBA").resize((sz * S, sz * S), Image.LANCZOS); m = Image.new("L", lg.size, 0); ImageDraw.Draw(m).ellipse([0, 0, sz * S - 1, sz * S - 1], fill=255); lg.putalpha(m)
ring = Image.new("RGBA", ((sz + 24) * S, (sz + 24) * S), (0, 0, 0, 0)); ImageDraw.Draw(ring).ellipse([0, 0, (sz + 24) * S - 1, (sz + 24) * S - 1], fill=(255, 255, 255, 255)); ring.paste(lg, (12 * S, 12 * S), lg); ring = ring.resize((sz + 24, sz + 24), Image.LANCZOS)
fb = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-Black.otf", int(sz * 0.17)); ff = ImageFont.truetype("/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf", int(sz * 0.105))
d = ImageDraw.Draw(img); brand, follow = os.environ["BRAND_NAME"], os.environ.get("BRAND_FOLLOW", "Follow for more"); bw_, fw_ = d.textlength(brand, font=fb), d.textlength(follow, font=ff)
tot = (sz + 24) + 34 + fb.size + 22 + ff.size * 1.9; y0 = (H - tot) / 2; img.paste(ring, ((W - ring.width) // 2, int(y0)), ring); y = y0 + sz + 24 + 34
d.text(((W - bw_) / 2 + 2, y + 3), brand, font=fb, fill=(40, 20, 40)); d.text(((W - bw_) / 2, y), brand, font=fb, fill=(255, 255, 255)); y += fb.size + 22
pw, ph = fw_ + ff.size * 1.6, ff.size * 1.8; d.rounded_rectangle([(W - pw) / 2, y, (W + pw) / 2, y + ph], radius=int(ph / 2), fill=(24, 20, 32)); d.text(((W - fw_) / 2, y + (ph - ff.size) / 2 - ff.size * 0.12), follow, font=ff, fill=(255, 200, 70))
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
b = img.tobytes()
for _ in range(int(secs * fps)): enc.stdin.write(b)
enc.stdin.close(); enc.wait(); print("logo", out)
