"""Acting layer: applies the animation principles to a Blender track so each story can have its own performance.
usage: python3 acting.py <in_track_dir> <out_track_dir> <profile.json>
profile: ex (exaggeration 0..2), anticip (0..1), squash (0..1), lag (0..1), breath (0..1), hop_at ('proud_pose'), hop (px), tempo_note"""
import json, sys, math, shutil, os
import numpy as np
src, dst, prof = sys.argv[1], sys.argv[2], json.load(open(sys.argv[3]))
T = json.load(open(f"{src}/track.json")); P = json.load(open(f"{src}/plan.json")); N = len(T); fps = 24.0
EX = prof.get("ex", 1.0); AN = prof.get("anticip", 1.0); SQ = prof.get("squash", 1.0); LG = prof.get("lag", 1.0); BR = prof.get("breath", 1.0)
ground = max(max(f["feetL"][1], f["feetR"][1]) for f in T)
plan = P["plan"]; ev = P["events"]
def bump(t, c, w):           # smooth 0..1 pulse centred at c, half-width w
    x = (t - c) / w; return math.exp(-x * x * 2.2) if abs(x) < 2.2 else 0.0
sy = np.ones(N); hop = np.zeros(N); sway = np.zeros(N); ts = [f["t"] for f in T]
for i, t in enumerate(ts):
    v = 0.0
    for st in plan:                                     # ANTICIPATION: crouch just before an action starts, release (stretch) as it begins
        a = st["action"]
        if a in ("idle",): continue
        v += -0.055 * AN * EX * bump(t, st["t0"] - 0.16, 0.14) + 0.035 * AN * EX * bump(t, st["t0"] + 0.12, 0.12)
        if a == "sigh":   v += -0.05 * EX * math.sin(math.pi * min(1, max(0, (t - st["t0"]) / st["dur"])))      # exhale: deflate and come back
        if a == "slump" and st["t0"] <= t < st["t0"] + st["dur"]: v += -0.05 * EX * min(1, (t - st["t0"]) / 0.6)
        if a == "proud_pose" and st["t0"] <= t < st["t0"] + st["dur"]: v += 0.045 * EX * min(1, (t - st["t0"]) / 0.5)   # chest out, taller
    for e in ev:                                        # IMPACT: small squash when an item is set down, stretch on the grab
        if e["type"] == "release": v += -0.04 * EX * bump(t, e["t"], 0.08)
        if e["type"] == "grab": v += -0.03 * EX * bump(t, e["t"], 0.08)
    v += 0.012 * BR * math.sin(2 * math.pi * 0.33 * t)  # SECONDARY: breathing
    sy[i] = 1 + v * SQ
    for st in plan:                                     # JOY HOP with an ARC and a squash on landing
        if st["action"] == prof.get("hop_at", "proud_pose"):
            for k, (dt, h) in enumerate(((0.35, 1.0), (1.35, 0.55))):
                u = (t - (st["t0"] + dt)) / 0.55
                if 0 <= u <= 1: hop[i] += prof.get("hop", 46) * h * 4 * u * (1 - u) * EX
                if 0 <= (t - (st["t0"] + dt + 0.55)) < 0.12: sy[i] -= 0.07 * EX * SQ * (1 - (t - (st["t0"] + dt + 0.55)) / 0.12)
            if 0 <= (t - (st["t0"] + 0.1)) < 0.25: sy[i] -= 0.06 * EX * SQ * math.sin(math.pi * (t - st["t0"] - 0.1) / 0.25)   # crouch before the hop
    sway[i] = math.sin(2 * math.pi * 0.21 * t) * 3.0 * prof.get("sway", 1.0)
# FOLLOW-THROUGH / OVERLAP: head and arms are dragged by a spring and overshoot when the body stops
def spring(series, k=0.22, d=0.58):
    out = np.zeros_like(series); x = series[0].copy(); v = np.zeros_like(x)
    for i in range(len(series)):
        v = v * d + (series[i] - x) * k; x = x + v; out[i] = x
    return out
head_off = np.array([[f["head"][0] - f["neck"][0], f["head"][1] - f["neck"][1]] for f in T]); ho = spring(head_off, 0.20, 0.62)
el_off = {s: np.array([[f["el" + s][0] - f["sh" + s][0], f["el" + s][1] - f["sh" + s][1]] for f in T]) for s in "LR"}
wr_off = {s: np.array([[f["wr" + s][0] - f["el" + s][0], f["wr" + s][1] - f["el" + s][1]] for f in T]) for s in "LR"}
wo = {s: spring(wr_off[s], 0.34, 0.55) for s in "LR"}
JOINTS = ["head", "wrL", "wrR", "root", "feetL", "feetR", "shL", "elL", "hpL", "knL", "shR", "elR", "hpR", "knR", "neck"]
out = []
for i, f in enumerate(T):
    g = json.loads(json.dumps(f)); cx = f["root"][0]; s_y = sy[i]; s_x = 1.0 / math.sqrt(s_y)
    g["head"] = [f["neck"][0] + (f["head"][0] - f["neck"][0]) * (1 - 0.7 * LG) + ho[i][0] * 0.7 * LG + sway[i] * 0.4, f["neck"][1] + (f["head"][1] - f["neck"][1]) * (1 - 0.7 * LG) + ho[i][1] * 0.7 * LG]
    for s in "LR":
        mix = 0.5 * LG; g["wr" + s] = [f["el" + s][0] + wr_off[s][i][0] * (1 - mix) + wo[s][i][0] * mix, f["el" + s][1] + wr_off[s][i][1] * (1 - mix) + wo[s][i][1] * mix]
    if f.get("holding"):                                # a held item keeps the hands exactly where the grab planned them
        for s in "LR": g["wr" + s] = f["wr" + s]
    for k in JOINTS:                                    # SQUASH & STRETCH about the feet, volume kept (wider when shorter)
        x, y = g[k]; g[k] = [cx + (x - cx) * s_x + (sway[i] * (ground - y) / 400.0), ground - (ground - y) * s_y - hop[i]]
    for s in "LR": g["feet" + s][1] = min(g["feet" + s][1], ground - hop[i] * 0 if hop[i] == 0 else g["feet" + s][1])
    out.append(g)
os.makedirs(dst, exist_ok=True); json.dump(out, open(f"{dst}/track.json", "w")); shutil.copy(f"{src}/plan.json", f"{dst}/plan.json")
print("acted", N, "frames; squash range", round(sy.min(), 3), round(sy.max(), 3), "hop max", round(hop.max(), 1))
