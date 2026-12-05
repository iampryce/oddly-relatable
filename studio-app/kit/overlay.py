"""Kit prop overlay: draws props from plan.json + track.json on top of a driving or Wan-repainted video.
Usage: python3 -I overlay.py <in.mp4> <plan.json> <track.json> <out.mp4> [--s S --ox OX --oy OY] [--bw 80 --bh 60] [--endcard TEXT] [--logo logo.png]
Calibration maps Blender pixels to the clip's pixels: p' = s*p + (ox, oy). Identity for the Blender video itself.
Everything is derived from the data: heap/wall positions come from where the wrists are at grab/release events."""
import json, sys, subprocess, argparse, math, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tools_art, sets, props_art
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument("inp"); ap.add_argument("plan"); ap.add_argument("track"); ap.add_argument("out")
ap.add_argument("--s", type=float, default=1.0); ap.add_argument("--ox", type=float, default=0.0); ap.add_argument("--oy", type=float, default=0.0)
ap.add_argument("--bw", type=float, default=80); ap.add_argument("--bh", type=float, default=60)
ap.add_argument("--endcard", default=""); ap.add_argument("--endsecs", type=float, default=2.0)
ap.add_argument("--logo", default=""); ap.add_argument("--brand", default=""); ap.add_argument("--follow", default="Follow for more"); ap.add_argument("--logosecs", type=float, default=2.0); ap.add_argument("--w", type=int, default=720); ap.add_argument("--h", type=int, default=960)
ap.add_argument("--theme", default="block"); ap.add_argument("--start", type=int, default=0); ap.add_argument("--first", type=int, default=0); ap.add_argument("--fps", type=float, default=24); ap.add_argument("--set", default="construction_sunset"); ap.add_argument("--key", default=""); ap.add_argument("--front", default="")   # directory of per-frame RGBA layers drawn above the props (the hands)
a = ap.parse_args()

plan = json.load(open(a.plan)); tr = json.load(open(a.track)); ev = plan["events"]
W, H = a.w, a.h
S = a.s
bw, bh = a.bw * S, a.bh * S
T = lambda p: (S * p[0] + a.ox, S * p[1] + a.oy)
def at(t):  # nearest track frame
    return tr[min(len(tr) - 1, max(0, int(round(t * a.fps))))]
def mid(f): return ((f["wrL"][0] + f["wrR"][0]) / 2, (f["wrL"][1] + f["wrR"][1]) / 2)

ground = max(f["feetL"][1] for f in tr)
THEME = a.theme; OBJ = {"clutter": "clutter", "work": "board"}.get(THEME, "block")
grabs = [e for e in ev if e["type"] == "grab" and e.get("obj", "block") == OBJ]; rels = [e for e in ev if e["type"] == "release" and e.get("obj", "block") == OBJ]
bag_rel = [e for e in ev if e["type"] == "release" and e.get("obj") == "bag"]; bag_open_t = next((e["t"] for e in ev if e["type"] == "bag_open"), None)
hx = np.mean([mid(at(e["t"]))[0] for e in grabs]) if grabs else tr[0]["root"][0] - 200
count = next((t["count"] for t in plan["targets"].values() if t.get("kind") == "pile"), len(grabs))
wcols = next((t["cols"] for t in plan["targets"].values() if t.get("kind") == "slots"), 3)
PITCH_X, PITCH_Y = a.bw + 4, a.bh + 4
# wall geometry is read from the data: each slot is exactly where the hands were at its release, so the block lands where he put it
slotpos = {}
for e in rels:
    m = mid(at(e["t"])); slotpos[(int(e["row"]), int(e["col"]))] = m
rowy = {}
for (r, c), m in slotpos.items(): rowy.setdefault(r, []).append(m[1])
rowy = {r: float(np.mean(v)) for r, v in rowy.items()}
colxs = sorted({m[0] for m in slotpos.values()}) if slotpos else [tr[0]["root"][0] + 200]
cx0 = min(m[0] for m in slotpos.values()) if slotpos else tr[0]["root"][0] + 200
step = PITCH_X
wcols_x = [m[0] for (r, c), m in slotpos.items() if r == 0]
row0_c = rowy.get(0, ground - 150)
# snap to a neat grid (least-squares fit to where his hands actually were), so the wall is tidy while still sitting where he worked
_bx = float(np.mean([m[0] - c * PITCH_X for (r, c), m in slotpos.items()])) if slotpos else cx0
_by = float(np.mean([m[1] + r * PITCH_Y for (r, c), m in slotpos.items()])) if slotpos else row0_c
row0_c = _by
wcols_x = [_bx + c * PITCH_X for c in range(wcols)]
def slot_xy(row, col): return (_bx + col * PITCH_X, _by - row * PITCH_Y)
import random
def make_heap(n, cx, base):
    """A jumbled heap: blocks tossed in a mound, each with its own tilt, offset and shade (seeded, so it is the same every frame)."""
    rnd = random.Random(7); out = []
    rows = [4, 3, 2, 1, 1, 1]; k = 0; r = 0
    while k < n:
        m = min(rows[min(r, len(rows) - 1)], n - k)
        for c in range(m):
            x = cx + (c - (m - 1) / 2) * a.bw * 0.95 + rnd.uniform(-16, 16)
            y = base - a.bh / 2 - r * a.bh * 0.78 + rnd.uniform(-5, 5)
            ang = rnd.uniform(-28, 28) if r else rnd.uniform(-9, 9)
            sh = rnd.randint(-14, 14); out.append(dict(x=x, y=y, ang=ang, col=(196 + sh, 138 + sh, 84 + sh // 2), r=r))
        k += m; r += 1
    return out
HEAP = make_heap(0 if THEME == "work" else count, hx, ground)
_PK = list(props_art.KINDS); random.Random(5).shuffle(_PK)
for _i, _hb in enumerate(HEAP): _hb["kind"] = _PK[_i % len(_PK)]; _hb["tint"] = _i
HEAP_ORDER = sorted(range(len(HEAP)), key=lambda i: HEAP[i]["y"])   # the topmost block is taken first

def block(d, c, fill=(196, 138, 84), s=1.0, ang=0.0):
    x, y = T(c); w, h = bw * s / 2, bh * s / 2; ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    pts = [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in ((-w, -h), (w, -h), (w, h), (-w, h))]
    d.polygon(pts, fill=fill, outline=(60, 40, 25))
    d.line(pts + [pts[0]], fill=(60, 40, 25), width=max(2, int(3 * S)))
    mx1, my1 = (pts[0][0] + pts[3][0]) / 2, (pts[0][1] + pts[3][1]) / 2; mx2, my2 = (pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2
    d.line([mx1, my1, mx2, my2], fill=(60, 40, 25), width=max(1, int(2 * S)))

try: font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(46 * (W / 720)))
except Exception: font = ImageFont.load_default()

_BG = None
ROOTX_MEAN = float(np.mean([T(f['root'])[0] for f in tr]))
from scipy import ndimage
KEY = np.array([int(v) for v in a.key.split(",")]) if a.key else None
def char_mask(raw):
    src = np.asarray(raw).astype(int)
    if KEY is not None: return ((src - KEY) ** 2).sum(axis=2) > 1600            # chroma key (distance over 40): exact cut-out, no guessing from white
    white = (np.abs(src - 255).sum(axis=2) <= 12); lab, n = ndimage.label(white)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    return ~np.isin(lab, list(edge))

INKC = (28, 22, 26)
def itm(c, kind, tint, ang):
    """paste one clutter item centred on c (track pixels), like block() does for bricks"""
    spr = props_art.clutter(kind, max(8, int(bw)), max(8, int(bh)), tint)
    if ang: spr = spr.rotate(-ang, expand=True, resample=Image.BICUBIC)
    x, y = T(c); _IMG[0].paste(spr, (int(x - spr.width / 2), int(y - spr.height / 2)), spr)
_IMG = [None]
def shelf_unit(d, x1, x2, ybase, yg):
    """a bookcase: drawers underneath, a back panel and a board under every row of slots"""
    rows_n = next((t_["rows"] for t_ in plan["targets"].values() if t_.get("kind") == "slots"), 2); lw = max(3, int(5 * S)); post = max(10, int(18 * S))
    ytop = T((0, _by - (rows_n - 1) * PITCH_Y - a.bh / 2 - 12))[1]
    d.rectangle([x1 - post, ybase, x2 + post, yg], fill=(150, 104, 76), outline=INKC, width=lw)
    for hx_ in (x1 + (x2 - x1) * 0.25, x1 + (x2 - x1) * 0.75): d.rectangle([hx_ - 16 * S, ybase + (yg - ybase) * 0.45, hx_ + 16 * S, ybase + (yg - ybase) * 0.45 + 7 * S], fill=(230, 200, 140))
    d.line([(x1 + (x2 - x1) / 2, ybase), (x1 + (x2 - x1) / 2, yg)], fill=INKC, width=max(2, int(3 * S)))
    d.rectangle([x1 - post, ytop, x2 + post, ybase], fill=(206, 168, 128), outline=INKC, width=lw)
    d.rectangle([x1 - post, ytop, x1, ybase], fill=(150, 104, 76), outline=INKC, width=lw); d.rectangle([x2, ytop, x2 + post, ybase], fill=(150, 104, 76), outline=INKC, width=lw)
    d.rectangle([x1 - post, ytop - post * 0.6, x2 + post, ytop], fill=(120, 82, 60), outline=INKC, width=lw)
    for r in range(1, rows_n): yb = T((0, _by - r * PITCH_Y + a.bh / 2 + 2))[1]; d.rectangle([x1, yb - 4 * S, x2, yb + 8 * S], fill=(150, 104, 76), outline=INKC, width=max(2, int(3 * S)))

def draw(img, i):
    global _BG
    if _BG is None: _BG = sets.get_set(a.set, W, H, T((0, ground))[1], scale=S)
    t = (i + a.first) / a.fps; raw = np.asarray(img).copy(); mask = char_mask(img)
    img = _BG.frame(t, T(at(t)['root'])[0] - ROOTX_MEAN).copy(); d = ImageDraw.Draw(img)
    n_grabbed = sum(1 for e in grabs if e["t"] <= t); _IMG[0] = img
    gone = set(HEAP_ORDER[:n_grabbed])
    for i in sorted(range(len(HEAP)), key=lambda i: -HEAP[i]['y']):
        if i not in gone:
            hb = HEAP[i]
            if THEME == "clutter": itm((hb['x'], hb['y']), hb['kind'], hb['tint'], hb['ang'])
            else: block(d, (hb['x'], hb['y']), fill=hb['col'], ang=hb['ang'])
    x1, y1 = T((min(wcols_x or [cx0]) - a.bw / 2 - 4, row0_c + a.bh / 2 + 2)); x2, y2 = T((max(wcols_x or [cx0]) + a.bw / 2 + 4, ground))
    if THEME == "clutter": shelf_unit(d, x1, x2, y1, y2)
    elif THEME == "work": pass                                       # the working set has no wall of blocks
    else: d.rectangle([x1, y1, x2, y2], fill=(150, 150, 158), outline=(70, 70, 78), width=max(2, int(3 * S)))
    for k_, e in enumerate(rels):
        if e["t"] <= t:
            if THEME == "clutter": hb = HEAP[HEAP_ORDER[k_ % len(HEAP_ORDER)]]; itm(slot_xy(int(e["row"]), int(e["col"])), hb["kind"], hb["tint"], 0)
            else: block(d, slot_xy(int(e["row"]), int(e["col"])), fill=(214, 160, 100))
    ff = at(t); sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh); gy2 = T((0, ground))[1]
    for fk in (() if a.set == "key" else ("feetL", "feetR")):           # no foot shadow on a key layer (it would not key out)
        fx = T(ff[fk])[0]; sd.ellipse([fx - 34 * S, gy2 - 5 * S, fx + 34 * S, gy2 + 12 * S], fill=(30, 20, 30, 110))
    box = sh.getbbox()
    if box:                                                            # blur and lay only the patch around the feet
        pad = int(16 * S) + 8
        box = (max(0, box[0] - pad), max(0, box[1] - pad), min(W, box[2] + pad), min(H, box[3] + pad))
        patch = Image.alpha_composite(img.crop(box).convert("RGBA"), sh.crop(box).filter(ImageFilter.GaussianBlur(4 * S))).convert("RGB")
        img = img.copy(); img.paste(patch, box[:2])
    out = np.array(img)
    ys, xs = np.nonzero(mask)
    if len(ys):                                                        # only the rectangle holding the character
        m = 3
        y0, y1, x0, x1 = max(0, ys.min() - m), min(H, ys.max() + m + 1), max(0, xs.min() - m), min(W, xs.max() + m + 1)
        mk = mask[y0:y1, x0:x1]; scen = out[y0:y1, x0:x1].astype(float); rawf = raw[y0:y1, x0:x1].astype(float)
        band = mk & ndimage.binary_dilation(~mk, iterations=2)          # antialiased edge: un-blend from white, then lay over the scenery
        px = rawf[band]
        if KEY is not None: al = np.clip(np.sqrt(((px - KEY) ** 2).sum(axis=1)) / 361.0 * 1.15, 0.05, 1.0)[:, None]; bgc = KEY.astype(float)
        else: al = np.clip(1 - px.min(axis=1) / 255.0, 0.05, 1.0)[:, None]; bgc = 255.0
        col = np.clip((px - bgc * (1 - al)) / al, 0, 255)
        inner = mk & ~band; scen[inner] = rawf[inner]
        scen[band] = col * al + scen[band] * (1 - al)
        out[y0:y1, x0:x1] = scen.astype(np.uint8)
    img = Image.fromarray(out); d = ImageDraw.Draw(img)
    f = at(t); _IMG[0] = img
    hold = f.get("holding"); K = bw / 80.0
    def put(spr, cx, cy, ang=0.0):   # paste a sprite centred on (cx, cy), rotated, scaled by K
        spr = spr.resize((max(2, int(spr.width * K)), max(2, int(spr.height * K))), Image.LANCZOS)
        if ang: spr = spr.rotate(-math.degrees(ang), expand=True, resample=Image.BICUBIC)
        img.paste(spr, (int(cx - spr.width / 2), int(cy - spr.height / 2)), spr)
    if THEME == "work":                           # a board held in both hands; a drill in the right hand with the board it is driven into
        wob = 0.0
        for e in ev:
            if e["type"] == "wobble" and e["t"] <= t < e["t"] + e["dur"]: wob += e["amp"] * math.sin(2 * math.pi * 7 * (t - e["t"])) * (1 - (t - e["t"]) / e["dur"])
        if hold == "board":
            cx, cy = T(mid(f)); put(tools_art.board(), cx, cy - 4 * K, math.radians(wob))
        dr = [e for e in ev if e["type"] == "tool_in_hand" and e["tool"] == "drill" and e["t"] <= t]
        if dr:
            off = next((x["t"] for x in ev if x["type"] == "tool_off" and x["tool"] == "drill" and x["t"] > dr[-1]["t"]), 1e9)
            if t <= off + 0.7:
                sx = 1 if f.get("yaw", 0) > 0 else -1; wx, wy = T(f["wrR"]); spr = tools_art.drill(); buzz = 0.0
                if any(e["type"] == "tool_on" and e["tool"] == "drill" and e["t"] <= t for e in ev) and t <= off: buzz = 1.2 * K * math.sin(t * 2 * math.pi * 24)
                if sx < 0: spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
                cxp, cyp = wx + sx * 0.13 * spr.width * K, wy - 0.15 * spr.height * K + buzz
                tipx = cxp + sx * 0.48 * spr.width * K; tipy = cyp - 0.24 * spr.height * K
                if t <= off: put(tools_art.board(), tipx + sx * 17 * K, tipy + 36 * K, math.radians(90 + wob))     # the post the screw goes into
                put(spr, cxp, cyp)
    if hold == "block": block(d, mid(f))
    elif hold == "clutter" and n_grabbed: hb = HEAP[HEAP_ORDER[(n_grabbed - 1) % len(HEAP_ORDER)]]; itm(mid(f), hb["kind"], hb["tint"], 0)
    if bag_rel and t >= bag_rel[0]["t"]:          # the bag stands where it was put down, opens, and the tape comes out of it
        rt = bag_rel[0]["t"]; bx = (T(at(rt)["wrL"])[0] + T(at(rt)["wrR"])[0]) / 2; by = T((0, ground))[1]
        oa = 0.0 if bag_open_t is None or t < bag_open_t else min(1.0, (t - bag_open_t) / 0.4)
        taken = [e["t"] for e in ev if e["type"] == "tool_in_hand" and e["tool"] == "tape" and bag_open_t is not None and e["t"] > bag_open_t]
        spr = tools_art.bag(oa, tape_in=not (taken and t >= taken[0])); put(spr, bx, by - spr.height * K / 2 + 6 * K)
    elif hold == "bag":                           # carried by the handle: hangs from the right hand
        wx, wy = T(f["wrR"]); spr = tools_art.bag(0.0); put(spr, wx, wy + spr.height * K * 0.30)
    # tools: taken from the bag into the hand (tool_in_hand .. tool_off); while measuring, the work end touches the block (tool_on)
    fL, fR = T(f["wrL"]), T(f["wrR"]); tool_offs = [e for e in ev if e["type"] == "tool_off"]
    held_now = {}
    for e in [x for x in ev if x["type"] == "tool_in_hand" and x["t"] <= t]:
        off = next((x["t"] for x in tool_offs if x["t"] > e["t"] and x["tool"] == e["tool"]), None)
        if off is None or t <= off: held_now[e["tool"]] = e
    for tool, e0 in held_now.items():
        if tool not in ("tape", "level"): continue
        on = next((x for x in ev if x["type"] == "tool_on" and x["tool"] == tool and x["t"] >= e0["t"] - 1e-6 and x["t"] <= t), None)
        off = next((x["t"] for x in tool_offs if x["t"] > e0["t"] and x["tool"] == tool), e0["t"] + 3)
        u = 0.0 if on is None else (t - on["t"]) / max(0.01, off - on["t"])
        if tool == "tape":
            hold_pt = fR; ext = 0.0
            if on is not None and on.get("row") is not None:
                bx0, by0 = slot_xy(int(on["row"]), int(on["col"])); xa, ya = T((bx0 - a.bw / 2, by0 - a.bh / 2)); xb, yb2 = T((bx0 + a.bw / 2, by0 - a.bh / 2))
                tgt_pt = (xa, ya - 3 * S); ext = min(1, max(0, (u - 0.18) / 0.27)) if u < 0.6 else max(0, 1 - (u - 0.6) / 0.18)
                hold_pt = fR if abs(fR[0] - xb) < abs(fL[0] - xb) else fL
                ang = math.atan2(tgt_pt[1] - hold_pt[1], tgt_pt[0] - hold_pt[0]); dist = math.hypot(tgt_pt[0] - hold_pt[0], tgt_pt[1] - hold_pt[1])
            else: ang, dist = 0.0, 0.0
            spr, (acx, acy) = tools_art.tape(blade=max(1, dist / K), ext=ext if ext > 0.02 else 0.0)
            cs = spr.resize((max(2, int(spr.width * K)), max(2, int(spr.height * K))), Image.LANCZOS)
            pivot = (acx * K, acy * K); big = Image.new("RGBA", (int(cs.width * 2 + 40), int(cs.height * 2 + 40)), (0, 0, 0, 0)); big.paste(cs, (int(big.width / 2 - pivot[0]), int(big.height / 2 - pivot[1])), cs)
            big = big.rotate(-math.degrees(ang), center=(big.width / 2, big.height / 2), resample=Image.BICUBIC)
            img.paste(big, (int(hold_pt[0] - big.width / 2), int(hold_pt[1] - big.height / 2)), big)
        else:
            tilt = 0.0 if on is None else math.radians(9 * math.exp(-2.2 * u) * math.sin(u * 22)); cx, cy = (fL[0] + fR[0]) / 2, (fL[1] + fR[1]) / 2
            lv = tools_art.level(L=max(150, abs(fR[0] - fL[0]) / K + 90), bubble=0.0 if on is None else math.sin(u * 22) * math.exp(-2.2 * u)); put(lv, cx, cy, tilt)
    return img

def message_card(text):
    """Card 1: the message alone, centred."""
    img = Image.new("RGB", (W, H), (250, 247, 240)); d = ImageDraw.Draw(img)
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t_ = (cur + " " + w_).strip()
        if d.textlength(t_, font=font) > W * 0.86: lines.append(cur); cur = w_
        else: cur = t_
    lines.append(cur)
    y = H / 2 - len(lines) * font.size * 1.3 / 2
    for ln in lines:
        d.text(((W - d.textlength(ln, font=font)) / 2, y), ln, fill=(30, 30, 30), font=font); y += font.size * 1.3
    return img

def logo_card(logo, brand, follow):
    """Card 2: the channel badge, the channel name and the call to follow. Shown after the message card, never with it."""
    img = Image.new("RGB", (W, H), (250, 247, 240)); d = ImageDraw.Draw(img)
    sz = int(W * 0.46); lg = Image.open(logo).convert("RGBA").resize((sz, sz), Image.LANCZOS)
    m = Image.new("L", (sz, sz), 0); ImageDraw.Draw(m).ellipse([0, 0, sz - 1, sz - 1], fill=255); lg.putalpha(m)   # round badge, like the profile picture
    x0, y0 = (W - sz) // 2, int(H * 0.26); img.paste(lg, (x0, y0), lg)
    bf = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(40 * (W / 720))); y = y0 + sz + 26
    if brand: d.text(((W - d.textlength(brand, font=bf)) / 2, y), brand, fill=(60, 40, 20), font=bf); y += bf.size * 1.5
    if follow: d.text(((W - d.textlength(follow, font=font)) / 2, y + 10), follow, fill=(30, 30, 30), font=font)
    return img

dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", a.inp, "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(a.fps), "-i", "-",
                        *(["-c:v", "ffv1", "-pix_fmt", "bgr0"] if a.set == "key" else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]), a.out], stdin=subprocess.PIPE)   # key layers lossless: clean edges
i = a.start      # the input may be a piece of the video that starts at this frame
while True:
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3: break
    img = Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1).copy()
    img = draw(img, i)
    if a.front:
        try: fl = Image.open(f"{a.front}/{i + a.first:04d}.png").convert("RGBA"); img.paste(fl, (0, 0), fl)
        except FileNotFoundError: pass
    enc.stdin.write(img.tobytes()); i += 1
if a.endcard:                                   # card 1: the message on its own
    ec = message_card(a.endcard).tobytes()
    for _ in range(int(a.endsecs * a.fps)): enc.stdin.write(ec)
if a.logo:                                      # card 2: the logo with "Follow for more"
    lc = logo_card(a.logo, a.brand, a.follow).tobytes()
    for _ in range(int(a.logosecs * a.fps)): enc.stdin.write(lc)
enc.stdin.close(); enc.wait(); print("frames", i, "->", a.out)
