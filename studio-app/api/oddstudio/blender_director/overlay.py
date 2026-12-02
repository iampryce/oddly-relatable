"""Kit prop overlay (bpy-free): draws the props from plan.json + track.json on top of a driving video or a repainted clip.

The driving video deliberately has NO props (a video model would invent a different shape every time), so the kit draws them from the data:
  * a messy, seeded heap that loses its topmost block at each grab;
  * a wall of blocks snapped to a neat grid fitted to where the hands were at each release, standing on a plinth;
  * the held block at the midpoint of the wrists;
  * the tape and the level on the block named in the tool_on event (its row and column);
  * an end card (text and an optional logo).
Scenery is drawn BEHIND the character: a mask of the clip's non-white pixels is put back over it. Calibration maps Blender pixels to the clip's pixels:
p' = s * p + (ox, oy) (identity for the Blender video itself).

Pure functions + a CLI:  python -m oddstudio.blender_director.overlay <in.mp4> <plan.json> <track.json> <out.mp4> [--s S --ox OX --oy OY] [--bw 80 --bh 60] [--endcard TEXT] [--logo logo.png]
Needs numpy, Pillow and ffmpeg only. No paid provider.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent.parent / "code_engine" / "fonts" / "Poppins-Bold.ttf"
BLOCK_FILL = (196, 138, 84)
WALL_FILL = (214, 160, 100)
INK = (60, 40, 25)


def _load(p):
    return p if isinstance(p, (dict, list)) else json.loads(Path(p).read_text())


class Props:
    """Everything the overlay needs, derived from plan.json (events, targets) and track.json (per-frame head, wrists, feet, held object)."""

    def __init__(self, plan, track, *, s=1.0, ox=0.0, oy=0.0, bw=80.0, bh=60.0, fps=24.0, w=720, h=960):
        self.plan, self.tr = _load(plan), _load(track)
        self.ev = self.plan["events"]
        self.S, self.ox, self.oy, self.fps, self.W, self.H = s, ox, oy, fps, w, h
        self.bwu, self.bhu = bw, bh                         # block size in Blender pixels
        self.bw, self.bh = bw * s, bh * s                   # ... and in the clip's pixels
        self.ground = max(f["feetL"][1] for f in self.tr)
        self.grabs = [e for e in self.ev if e["type"] == "grab"]
        self.rels = [e for e in self.ev if e["type"] == "release"]
        tg = self.plan.get("targets", {}).values()
        self.hx = float(np.mean([self.mid(self.at(e["t"]))[0] for e in self.grabs])) if self.grabs else self.tr[0]["root"][0] - 200
        self.count = next((t["count"] for t in tg if t.get("kind") == "pile"), len(self.grabs))
        self.wcols = next((t["cols"] for t in tg if t.get("kind") == "slots"), 3)
        self.pitch_x, self.pitch_y = bw + 4, bh + 4
        # wall geometry from the data: each slot is where the hands were at its release; fitted (least squares) to a neat grid
        pos = {(int(e["row"]), int(e["col"])): self.mid(self.at(e["t"])) for e in self.rels if e.get("row") is not None}
        self.slotpos = pos
        self.bx = float(np.mean([m[0] - c * self.pitch_x for (r, c), m in pos.items()])) if pos else self.tr[0]["root"][0] + 200
        self.by = float(np.mean([m[1] + r * self.pitch_y for (r, c), m in pos.items()])) if pos else self.ground - 150
        self.row0_c = self.by
        self.wcols_x = [self.bx + c * self.pitch_x for c in range(self.wcols)]
        self.heap = self.make_heap(self.count, self.hx, self.ground)
        self.heap_order = sorted(range(len(self.heap)), key=lambda i: self.heap[i]["y"])      # the topmost block is taken first
        try:
            self.font = ImageFont.truetype(str(FONT), int(46 * (w / 720)))
        except Exception:
            self.font = ImageFont.load_default()

    # ---- geometry
    def T(self, p):
        return (self.S * p[0] + self.ox, self.S * p[1] + self.oy)

    def at(self, t):
        return self.tr[min(len(self.tr) - 1, max(0, int(round(t * self.fps))))]

    @staticmethod
    def mid(f):
        return ((f["wrL"][0] + f["wrR"][0]) / 2, (f["wrL"][1] + f["wrR"][1]) / 2)

    def slot_xy(self, row, col):
        """Where the block of wall row `row`, column `col` sits (Blender px, on the fitted grid)."""
        return (self.bx + col * self.pitch_x, self.by - row * self.pitch_y)

    def make_heap(self, n, cx, base):
        """A jumbled heap: blocks tossed in a mound, each with its own tilt, offset and shade (seeded: the same every frame and every run)."""
        rnd = random.Random(7)
        out, rows, k, r = [], [4, 3, 2, 1, 1, 1], 0, 0
        while k < n:
            m = min(rows[min(r, len(rows) - 1)], n - k)
            for c in range(m):
                x = cx + (c - (m - 1) / 2) * self.bwu * 0.95 + rnd.uniform(-16, 16)
                y = base - self.bhu / 2 - r * self.bhu * 0.78 + rnd.uniform(-5, 5)
                ang = rnd.uniform(-28, 28) if r else rnd.uniform(-9, 9)
                sh = rnd.randint(-14, 14)
                out.append(dict(x=x, y=y, ang=ang, col=(196 + sh, 138 + sh, 84 + sh // 2), r=r))
            k += m
            r += 1
        return out

    def heap_left(self, t):
        """How many heap blocks are still there at time t (one is taken at each grab)."""
        return max(0, len(self.heap) - sum(1 for e in self.grabs if e["t"] <= t))

    # ---- drawing
    def block(self, d, c, fill=BLOCK_FILL, s=1.0, ang=0.0):
        """One block centred at c (Blender px), with a seam line."""
        x, y = self.T(c)
        w, h = self.bw * s / 2, self.bh * s / 2
        ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        pts = [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in ((-w, -h), (w, -h), (w, h), (-w, h))]
        d.polygon(pts, fill=fill, outline=INK)
        d.line(pts + [pts[0]], fill=INK, width=max(2, int(3 * self.S)))
        mx1, my1 = (pts[0][0] + pts[3][0]) / 2, (pts[0][1] + pts[3][1]) / 2
        mx2, my2 = (pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2
        d.line([mx1, my1, mx2, my2], fill=INK, width=max(1, int(2 * self.S)))

    def draw_scenery(self, d, t):
        """The heap (minus the blocks already taken), the plinth and the wall blocks placed so far: all BEHIND the character."""
        gone = set(self.heap_order[:sum(1 for e in self.grabs if e["t"] <= t)])
        for i in sorted(range(len(self.heap)), key=lambda i: -self.heap[i]["y"]):
            if i not in gone:
                hb = self.heap[i]
                self.block(d, (hb["x"], hb["y"]), fill=hb["col"], ang=hb["ang"])
        x1, y1 = self.T((min(self.wcols_x) - self.bwu / 2 - 4, self.row0_c + self.bhu / 2 + 2))     # the plinth the wall stands on (always there)
        x2, y2 = self.T((max(self.wcols_x) + self.bwu / 2 + 4, self.ground))
        d.rectangle([x1, y1, x2, y2], fill=(150, 150, 158), outline=(70, 70, 78), width=max(2, int(3 * self.S)))
        for e in self.rels:
            if e["t"] <= t and e.get("row") is not None:
                self.block(d, self.slot_xy(int(e["row"]), int(e["col"])), fill=WALL_FILL)

    def draw_front(self, d, t):
        """What is drawn in FRONT of the character: the block in his hands and the tape / level on the block named in the tool_on event."""
        f = self.at(t)
        if f.get("holding"):
            self.block(d, self.mid(f))
        ons = [e for e in self.ev if e["type"] == "tool_on" and e["t"] <= t]
        offs = [e for e in self.ev if e["type"] == "tool_off"]
        for e in ons:
            off = next((x["t"] for x in offs if x["t"] > e["t"]), e["t"] + 3)
            if t > off or e.get("row") is None:
                continue
            u = (t - e["t"]) / max(0.01, off - e["t"])
            bx, by = self.slot_xy(int(e["row"]), int(e.get("col") or 0))
            x1, y1 = self.T((bx - self.bwu / 2, by - self.bhu / 2))
            x2, y2 = self.T((bx + self.bwu / 2, by - self.bhu / 2))                                  # the top edge of the block
            S = self.S
            if e["tool"] == "tape":
                ext = min(1, max(0, (u - 0.18) / 0.27)) if u < 0.6 else max(0, 1 - (u - 0.6) / 0.18)
                xe = x2 + (x1 - x2) * ext
                d.line([x2, y1 - 3 * S, xe, y1 - 3 * S], fill=(235, 235, 220), width=max(3, int(5 * S)))
                d.rounded_rectangle([x2 - 4 * S, y1 - 22 * S, x2 + 40 * S, y1 + 2 * S], 6, fill=(240, 200, 40), outline=(60, 50, 10), width=3)
            elif e["tool"] == "level":
                tilt = math.radians(9 * math.exp(-2.2 * u) * math.sin(u * 22))
                cx, cy, L = (x1 + x2) / 2, y1 - 9 * S, (x2 - x1) * 0.8
                dx, dy = L * math.cos(tilt), L * math.sin(tilt)
                d.line([cx - dx, cy - dy, cx + dx, cy + dy], fill=(70, 170, 90), width=max(8, int(16 * S)))
                d.ellipse([cx - 8 * S, cy - 8 * S, cx + 8 * S, cy + 8 * S], fill=(250, 250, 160), outline=(30, 80, 40), width=2)

    def draw_frame(self, img, i):
        """One frame: the clip's picture `img` (PIL RGB, W x H) with the scenery behind the character and the props in front of him."""
        t = i / self.fps
        src = np.asarray(img).astype(int)
        mask = np.abs(src - 255).sum(axis=2) > 60                                 # the character: the non-white pixels of the clip
        base = np.asarray(img).copy()
        scen = img.copy()
        self.draw_scenery(ImageDraw.Draw(scen), t)
        out = np.asarray(scen).copy()
        out[mask] = base[mask]                                                    # put the character back over the scenery
        res = Image.fromarray(out)
        self.draw_front(ImageDraw.Draw(res), t)
        return res

    def end_card(self, text, logo=""):
        img = Image.new("RGB", (self.W, self.H), (250, 247, 240))
        d = ImageDraw.Draw(img)
        lines, cur = [], ""
        for w_ in text.split():
            t_ = (cur + " " + w_).strip()
            if d.textlength(t_, font=self.font) > self.W * 0.86 and cur:
                lines.append(cur)
                cur = w_
            else:
                cur = t_
        lines.append(cur)
        y = self.H * 0.40
        size = getattr(self.font, "size", 46)
        for ln in lines:
            d.text(((self.W - d.textlength(ln, font=self.font)) / 2, y), ln, fill=(30, 30, 30), font=self.font)
            y += size * 1.3
        if logo:
            lg = Image.open(logo).convert("RGBA")
            lg.thumbnail((self.W * 0.35, self.H * 0.14))
            img.paste(lg, ((self.W - lg.width) // 2, int(self.H * 0.78)), lg)
        return img


def overlay_video(inp, plan, track, out, *, endcard="", endsecs=2.0, logo="", ffmpeg="ffmpeg", **kw) -> int:
    """Decode `inp`, draw the props on every frame, add the end card, encode `out`. Returns the number of clip frames."""
    p = Props(plan, track, **kw)
    W, H = p.W, p.H
    dec = subprocess.Popen([ffmpeg, "-v", "error", "-i", str(inp), "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(p.fps), "-i", "-",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    i = 0
    while True:
        buf = dec.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        img = Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1).copy()
        enc.stdin.write(p.draw_frame(img, i).tobytes())
        i += 1
    if endcard:
        ec = p.end_card(endcard, logo).tobytes()
        for _ in range(int(endsecs * p.fps)):
            enc.stdin.write(ec)
    enc.stdin.close()
    enc.wait()
    dec.wait()
    if enc.returncode != 0 or i == 0:
        raise RuntimeError("ffmpeg could not read or write the video")
    return i


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="overlay")
    ap.add_argument("inp")
    ap.add_argument("plan")
    ap.add_argument("track")
    ap.add_argument("out")
    ap.add_argument("--s", type=float, default=1.0)
    ap.add_argument("--ox", type=float, default=0.0)
    ap.add_argument("--oy", type=float, default=0.0)
    ap.add_argument("--bw", type=float, default=80)
    ap.add_argument("--bh", type=float, default=60)
    ap.add_argument("--endcard", default="")
    ap.add_argument("--endsecs", type=float, default=2.0)
    ap.add_argument("--logo", default="")
    ap.add_argument("--w", type=int, default=720)
    ap.add_argument("--h", type=int, default=960)
    ap.add_argument("--fps", type=float, default=24)
    a = ap.parse_args(argv)
    n = overlay_video(a.inp, a.plan, a.track, a.out, endcard=a.endcard, endsecs=a.endsecs, logo=a.logo,
                      s=a.s, ox=a.ox, oy=a.oy, bw=a.bw, bh=a.bh, w=a.w, h=a.h, fps=a.fps)
    print("frames", n, "->", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
