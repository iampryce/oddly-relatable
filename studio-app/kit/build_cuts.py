"""Cut-based build: one story, several characters in one panel, shown as a sequence of single-character shots (like the interview reference).
usage: python3 build_cuts.py <story.json> <out.mp4> [--work DIR] [--preview]
story["kit"]["cuts"] = {"theme": "work", "size": [720, 1280], "shots": [{"actor", "t0", "t1", "focus": body|upper|head|hands, "zoom"}]}
Each actor is directed once for the whole timeline (director.py, Blender), so every cut shows the same moment from another shot.
Free: no provider is called. Separate from build.py (the two-panel builds): nothing in the dashboard path uses this yet."""
import argparse, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B

KIT, FPS, KEY = B.KIT, 24, "255,0,255"
SPAN = {"upper": (330.0, 0.62), "head": (170.0, 0.45), "hands": (220.0, 0.50)}     # track pixels shown, share of the frame height they fill


def plan_shot(shot, track, a, b, W, H):
    """(scale, centre) for draw_exact: the shot's focus point lands in the frame and the character is as big as the shot wants."""
    fr = track[a:b] or track[-1:]
    mean = lambda pts: (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    facing = 1 if mean([[f["yaw"], 0] for f in fr])[0] > 0 else -1
    head = mean([f["head"] for f in fr])
    if shot.get("focus", "body") == "body":
        top = min(f["head"][1] for f in fr) - 80; bottom = max(max(f["feetL"][1], f["feetR"][1]) for f in fr)
        span, frac, fx, fy, ty = bottom - top, 0.70, head[0], (top + bottom) / 2, 0.54
    else:
        span, frac = SPAN[shot["focus"]]
        pts = {"upper": [(head[0], head[1] + 110)], "head": [head], "hands": [mean([f["wrL"] for f in fr] + [f["wrR"] for f in fr])]}[shot["focus"]]
        fx, fy = pts[0]; ty = 0.46
    S = frac * H / span * float(shot.get("zoom", 1.0))
    t = (W * (0.5 - 0.05 * facing), H * ty)                                 # a little looking room in front of the face
    cx, cy = (t[0] - S * fx) / (1 - S), (t[1] - S * fy) / (1 - S)
    return S, (cx, cy)


def build_cuts(story_path, out, work, preview=False, log=print):
    story = json.loads(Path(story_path).read_text()); cfg = story["kit"]; cuts = cfg["cuts"]
    W, H = cuts.get("size", [720, 1280]); k = 0.6 if preview else 1.0
    W, H = int(round(W * k / 2) * 2), int(round(H * k / 2) * 2)
    work = Path(work); work.mkdir(parents=True, exist_ok=True); out = Path(out)
    panel = story["panels"][0]["id"]; cast = story["panels"][0]["cast"]
    master = B.asset(cfg.get("master", "char_master_flatcap_s72.png"))
    notes = []
    def prep(actor):
        full = work / f"full_{actor}"
        if not (full / "track.json").is_file():
            B.run([sys.executable, "-I", KIT / "director.py", story_path, panel, actor, full, "0"], what=f"director ({actor})")
        look = (cfg.get("actors") or {}).get(actor, {})
        return B.perform(actor, look, full, work, notes.append), B.appearance(actor, look, work, notes.append), look
    with ThreadPoolExecutor(max_workers=len(cast)) as pool:
        prepared = dict(zip(cast, pool.map(prep, cast)))
    for n in sorted(notes): log(n)
    pieces = []
    for i, shot in enumerate(cuts["shots"]):
        actor = shot["actor"]; trk, appear, look = prepared[actor]
        track = json.loads((trk / "track.json").read_text()); a, b = int(round(shot["t0"] * FPS)), int(round(shot["t1"] * FPS))
        S, C = plan_shot(shot, track, a, b, W, H)
        d = work / f"shot{i}_{'p' if preview else 'f'}"; shutil.rmtree(d, ignore_errors=True); d.mkdir()
        env = {**appear, "PW": str(W), "PH": str(H), "BGC": KEY, "SCALE": f"{S:.4f}", "CENTER": f"{C[0]:.2f},{C[1]:.2f}", "VARIANT": json.dumps(B.variant(look)),
               "TORSO": str(look.get("torso", 1.0)), "DRAW_SS": "1.5" if preview else "2"}
        log(f"shot {i + 1}: {actor} {shot.get('focus', 'body')} {shot['t0']}-{shot['t1']} s")
        B.run([sys.executable, KIT / "draw_exact.py", trk / "track.json", master, "heads", d / "d", a, b, "1.25", trk / "plan.json"], env=env, what=f"drawing shot {i + 1}")
        raw, ov = d / "raw.mp4", d / f"shot{i}.mp4"
        B.ffmpeg("-framerate", FPS, "-start_number", a, "-i", d / "d/%04d.png", "-frames:v", b - a, "-c:v", "libx264", "-pix_fmt", "yuv444p", "-crf", "12", "-preset", "ultrafast", raw)
        B.run([sys.executable, "-I", KIT / "overlay.py", raw, trk / "plan.json", d / "d/track_draw.json", ov, "--w", W, "--h", H, "--fps", FPS, "--first", a, "--bw", f"{80 * S:.2f}", "--bh", f"{60 * S:.2f}",
               "--key", KEY, "--front", d / "d/front", "--set", story.get("set", "plain"), "--theme", cuts.get("theme", "block")], what=f"overlay shot {i + 1}")
        pieces.append(ov)
    lst = work / "cuts.txt"; lst.write_text("".join(f"file '{p}'\n" for p in pieces))
    B.ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out)
    log(f"finished {out.name}: {len(pieces)} shots, {W}x{H}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("story"); ap.add_argument("out"); ap.add_argument("--work", default=""); ap.add_argument("--preview", action="store_true")
    a = ap.parse_args(); build_cuts(Path(a.story).resolve(), Path(a.out).resolve(), a.work or Path(a.out).resolve().parent / "work", a.preview)
