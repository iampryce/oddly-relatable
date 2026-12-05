"""Build a video from a story JSON with the kit: python3 build.py <story.json> <landscape|shorts> <out.mp4> [--work DIR] [--music FILE] [--preview]

--preview: the same picture, small (panel height about 480 px) and at 12 fps, so it is ready in about a minute.

Steps (per panel, then once): director (joint tracks and prop events; needs bpy, renders nothing) -> draw_exact (the character from the
master art) -> overlay (set, props, tools) -> stack with the badges -> typed message -> channel card -> music.
Layout numbers per format are in formats.json; everything about the video (looks, badges, message, brand, music and its mix) is in the story's "kit" block.
Free: no provider is called."""
import argparse, json, math, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KIT = Path(__file__).resolve().parent
FPS = 24
KEY = "255,0,255"
INK = "0x18141f"


def run(cmd, env=None, what=""):
    r = subprocess.run([str(c) for c in cmd], cwd=KIT, env={**os.environ, **(env or {})}, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{what or cmd[0]} failed: {(r.stderr or r.stdout)[-600:]}")
    return r.stdout


def ffmpeg(*args, what="ffmpeg"):
    run([os.environ.get("FFMPEG", "ffmpeg"), "-y", "-loglevel", "error", *args], what=what)


NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


def asset(name):
    """A file the story names (master art, badge, logo): a plain file name inside the kit, never a path."""
    name = str(name)
    p = KIT / name
    if Path(name).name != name or name.startswith(".") or not p.is_file():
        raise RuntimeError(f"the kit has no file called {name!r}")
    return p


STYLES = ("stick", "round")
HAIR = ("messy", "spiky", "bob", "buzz", "bald")
ACTING = {"ex": (0, 2), "anticip": (0, 1), "squash": (0, 1), "lag": (0, 1), "breath": (0, 1), "sway": (0, 1), "hop": (0, 120)}


def number(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise RuntimeError(f"{what} must be a number from {lo} to {hi}")


def colour(v, what):
    if not (isinstance(v, list) and len(v) == 3 and all(isinstance(c, int) and 0 <= c <= 255 for c in v)):
        raise RuntimeError(f"{what} must be a colour [red, green, blue]")


def check_actor(actor, a):
    """The look and the performance a story gives one character (all optional)."""
    if a.get("style", "stick") not in STYLES:
        raise RuntimeError(f"{actor}: the body style is stick or round")
    if a.get("hair"):
        if a["hair"].get("style") not in HAIR:
            raise RuntimeError(f"{actor}: the hair style is one of {', '.join(HAIR)}")
        colour(a["hair"].get("colour"), f"{actor}: the hair colour")
    for key, lo, hi in (("head_scale", 0.5, 1.6), ("torso", 0.4, 2.0)):
        if key in a:
            number(a[key], lo, hi, f"{actor}: {key.replace('_', ' ')}")
    for key in ("skin", "shoe"):
        if key in a:
            colour(a[key], f"{actor}: the {key} colour")
    look = a.get("look") or {}
    if set(look) - {"cap", "glasses", "shirt"} or look.get("cap") not in (None, "light"):
        raise RuntimeError(f"{actor}: the look may set cap (light), glasses and shirt")
    if "shirt" in look:
        colour(look["shirt"], f"{actor}: the shirt colour")
    acting = a.get("acting")
    if acting:
        if set(acting) - set(ACTING) - {"hop_at"}:
            raise RuntimeError(f"{actor}: unknown acting setting")
        for key, (lo, hi) in ACTING.items():
            if key in acting:
                number(acting[key], lo, hi, f"{actor}: {key}")
        if not NAME.match(str(acting.get("hop_at", "proud_pose"))):
            raise RuntimeError(f"{actor}: the hop names an action")


def check(story):
    """What must hold before anything is built (used by the API too)."""
    if not isinstance(story, dict) or not story.get("beats"):
        raise RuntimeError("the story needs panels and beats")
    pairs = panels_of(story)
    for panel, actor in pairs:
        if not (NAME.match(str(panel)) and NAME.match(str(actor))):
            raise RuntimeError("panel and character ids may only use letters, digits, - and _")
    if pairs[0][1] == pairs[1][1]:
        raise RuntimeError("the two panels need two different characters")
    cfg = story.get("kit") or {}
    names = [cfg.get("master", "char_master_flatcap_s72.png")] + [a.get("badge") for a in (cfg.get("actors") or {}).values()]
    names.append((cfg.get("brand") or {}).get("logo"))
    names.append((cfg.get("music") or {}).get("file"))
    for n in names:
        if n:
            asset(n)
    for actor, a in (cfg.get("actors") or {}).items():
        check_actor(actor, a)
    if cfg.get("theme", "block") not in ("block", "clutter"):
        raise RuntimeError("the prop theme is block or clutter")
    return pairs


def panels_of(story):
    """[(panel_id, actor)] for the two stacked panels."""
    out = [(p["id"], p["cast"][0]) for p in story.get("panels") or [] if p.get("cast")]
    if len(out) != 2:
        raise RuntimeError("the kit builds two-panel stories: the story needs exactly two panels, each with one character in its cast")
    return out


def direct(story_path, work, log=print):
    """Joint tracks and events for both actors (<work>/full_<actor>/{track,plan}.json). Shared by both formats."""
    story = json.loads(Path(story_path).read_text())

    def one(pair):
        panel, actor = pair
        run([sys.executable, "-I", KIT / "director.py", story_path, panel, actor, work / f"full_{actor}", "0"], what=f"director ({actor})")

    todo = [p for p in panels_of(story) if not (work / f"full_{p[1]}" / "track.json").is_file()]
    for _, actor in todo:                                  # log only from the caller's thread (the worker's log writes to the database)
        log(f"director: {actor}")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(one, todo))


def perform(actor, look, full, work, log):
    """The track the character is drawn from: the director's, or the same after the acting layer (acting.py)."""
    if not look.get("acting"):
        return full
    acted, profile = work / f"acted_{actor}", work / f"acting_{actor}.json"
    wanted = json.dumps(look["acting"], sort_keys=True)
    if not ((acted / "track.json").is_file() and profile.is_file() and profile.read_text() == wanted):
        log(f"acting: {actor}")
        profile.write_text(wanted)
        run([sys.executable, KIT / "acting.py", full, acted, profile], what=f"acting ({actor})")
    return acted


def variant(look):
    """The shirt, cap and glasses settings for the drawing. The light cap is a recolour of the brown cap, so with a new
    hairstyle it is left out (it would turn brown hair grey)."""
    v = dict(look.get("look") or {})
    if look.get("hair") or look.get("pack"):
        v.pop("cap", None)
    if look.get("pack") and "shirt" not in v:                      # the sheet's body is bare skin: the torso takes the pack's skin colour
        v["shirt"] = json.loads((KIT / "chars" / look["pack"] / "pack.json").read_text())["skin"]
    return v


def appearance(actor, look, work, log):
    """The drawing settings of one character's look; a new hairstyle gets its own head sheet (make_heads.py)."""
    env = {}
    if look.get("pack"):                                           # a character cut from its own model sheet (load_sheet.py)
        pack = KIT / "chars" / look["pack"]
        skin = json.loads((pack / "pack.json").read_text())["skin"]
        env.update(HEADS=str(pack / "heads"), CHAR_PACK=str(pack), FACE_SKIN=",".join(str(c) for c in skin))
    elif look.get("hair"):
        rgb = ",".join(str(c) for c in look["hair"]["colour"])
        heads = work / f"heads_{actor}_{look['hair']['style']}_{rgb.replace(',', '-')}"
        if not (heads / "down.png").is_file():
            log(f"new head: {actor}")
            run([sys.executable, KIT / "make_heads.py", heads, look["hair"]["style"], rgb], what=f"new head ({actor})")
        env["HEADS"] = str(heads)
    else:
        env["HEADS"] = "heads_fl"
    env["STYLE"] = look.get("style", "stick")
    env["HS"] = str(look.get("head_scale", 1.0))
    for key, name in (("skin", "SKIN"), ("shoe", "SHOE")):
        if key in look:
            env[name] = ",".join(str(c) for c in look[key])
    return env


def build(story_path, fmt, out, work, music=None, log=print, skip_draw=False, preview=False):
    from PIL import Image
    t0 = time.time()
    story_path, out, work = Path(story_path).resolve(), Path(out).resolve(), Path(work).resolve()
    story = json.loads(story_path.read_text())
    cfg = story.get("kit") or {}
    formats = json.loads((KIT / "formats.json").read_text())
    if fmt not in formats:
        raise RuntimeError(f"unknown format {fmt}: one of {', '.join(formats)}")
    F = formats[fmt]
    k = float(F["preview_scale"]) if preview else 1.0                       # size of the output relative to the full format
    step = 2 if preview else 1                                              # every n-th frame
    fps = FPS // step
    size = lambda v: int(round(v * k))
    tag = f"{fmt}_preview" if preview else fmt
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    pairs = check(story)
    master = asset(cfg.get("master", "char_master_flatcap_s72.png"))
    beats = sum(b["seconds"] for b in story["beats"])
    direct(story_path, work, log)

    # Each panel is cut into pieces (one for a full build): draw the character, then set and props, as many pieces at once as there are cores.
    workers = int(os.environ.get("KIT_WORKERS") or min(4, os.cpu_count() or 2))
    pieces = max(1, workers // len(pairs)) if preview else 1                 # each piece costs a few seconds to start
    jobs, parts, badges = [], {}, []
    notes = []                                                              # said from this thread afterwards: the log writes to the database

    def prepare(actor):                                                     # the acting layer and the new head, for both characters at once
        look = (cfg.get("actors") or {}).get(actor, {})
        return perform(actor, look, work / f"full_{actor}", work, notes.append), appearance(actor, look, work, notes.append)

    with ThreadPoolExecutor(max_workers=len(pairs)) as pool:
        prepared = dict(zip([a for _, a in pairs], pool.map(prepare, [a for _, a in pairs])))
    for line in sorted(notes):
        log(line)
    for panel, actor in pairs:
        look = (cfg.get("actors") or {}).get(actor, {})
        full, frames = work / f"full_{actor}", work / f"draw_{actor}_{tag}"
        if not (skip_draw and (frames / "track_draw.json").is_file()):
            shutil.rmtree(frames, ignore_errors=True)
        total_frames = min(int(round(beats * FPS)), len(json.loads((full / "track.json").read_text())))
        n = len(range(0, total_frames, step))
        cuts = [round(n * c / pieces) for c in range(pieces + 1)]
        track_dir, appear = prepared[actor]
        env = {**appear, "PW": str(F["panel_w"]), "PH": str(F["panel_h"]), "BGC": KEY, "SCALE": str(F["scale"]), "CENTER": F["center"], "VARIANT": json.dumps(variant(look)),
               "TORSO": str(look.get("torso", 1.0)), "DRAW_SCALE": str(k), "DRAW_SS": "1.5" if preview else "2", "DRAW_STEP": str(step)}
        parts[actor] = []
        for c in range(pieces):
            a, b = cuts[c], cuts[c + 1]
            if b > a:
                ov = work / f"ov_{actor}_{tag}_{c}.mp4"
                parts[actor].append(ov)
                jobs.append((actor, full, track_dir, frames, env, a, b, c, ov, min(b * step, total_frames)))

    def piece(job):
        actor, full, track_dir, frames, env, a, b, c, ov, end = job
        if not (skip_draw and (frames / f"{b - 1:04d}.png").is_file()):
            run([sys.executable, KIT / "draw_exact.py", track_dir / "track.json", master, "heads", frames, a, end if step == 1 else b, "1.25", full / "plan.json"], env=env, what=f"drawing ({actor})")
        raw = work / f"raw_{actor}_{tag}_{c}.mp4"
        ffmpeg("-framerate", str(fps), "-start_number", str(a), "-i", frames / "%04d.png", "-frames:v", str(b - a), "-c:v", "libx264", "-pix_fmt", "yuv444p",
               "-crf", "12" if preview else "0", "-preset", "ultrafast" if preview else "veryfast", raw, what=f"frames ({actor})")
        run([sys.executable, "-I", KIT / "overlay.py", raw, full / "plan.json", frames / "track_draw.json", ov, "--w", size(F["panel_w"]), "--h", size(F["panel_h"]), "--fps", fps,
             "--start", a, "--s", k, "--bw", F["block_w"], "--bh", F["block_h"], "--key", KEY, "--front", frames / "front", "--set", story.get("set", "plain"), "--theme", cfg.get("theme", "block")], what=f"overlay ({actor})")

    log(f"drawing both panels ({tag}, {len(jobs)} pieces, {workers} at a time)")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(piece, jobs))

    panels = []
    for panel, actor in pairs:
        if len(parts[actor]) == 1:
            panels.append(parts[actor][0])
        else:
            lst, joined = work / f"parts_{actor}_{tag}.txt", work / f"ov_{actor}_{tag}.mp4"
            lst.write_text("".join(f"file '{p}'\n" for p in parts[actor]))
            ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined, what=f"join ({actor})")
            panels.append(joined)
        badge = (cfg.get("actors") or {}).get(actor, {}).get("badge")
        if badge:
            im = Image.open(asset(badge))
            sc = F["badge_scale"] * k
            im.resize((int(im.width * sc), int(im.height * sc)), Image.LANCZOS).save(work / f"badge_{actor}_{tag}.png")
        badges.append(work / f"badge_{actor}_{tag}.png" if badge else None)

    log("stacking the panels")
    off = int(22 * F["badge_scale"] * k)
    inputs = [a for p in panels for a in ("-i", p)]
    chain, labels, extra = [], [], 2
    for i, b in enumerate(badges):
        if b is None:
            labels.append(f"[{i}:v]")
            continue
        inputs += ["-i", b]
        chain.append(f"[{i}:v][{extra}:v]overlay={off}:{off}[p{i}]")
        labels.append(f"[p{i}]")
        extra += 1
    stack = "hstack" if F["stack"] == "h" else "vstack"
    at, thick = size(F["divider"]), max(2, size(6))
    bar = f"drawbox=x={at}:y=0:w={thick}:h=ih" if F["stack"] == "h" else f"drawbox=x=0:y={at}:w=iw:h={thick}"
    chain.append(f"{''.join(labels)}{stack}=inputs=2,{bar}:color={INK}:t=fill")
    stacked = work / f"stacked_{tag}.mp4"
    typing = cfg.get("typing") or {}
    said = float(typing.get("start", beats - 4.4)) if typing.get("lines") else None   # when the message starts to type
    cut = math.floor(said * fps) if said is not None else 0                 # preview: cut at the message's frame, so only the rest is typed
    split = preview and said is not None and 0 < cut < round(beats * fps)
    ffmpeg(*inputs, "-filter_complex", ";".join(chain), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
           *(["-preset", "veryfast", "-force_key_frames", f"{cut / fps:.6f}"] if split else []), stacked, what="stack")

    W, H = size(F["width"]), size(F["height"])
    last = stacked
    if said is not None:
        log("typing the message")
        typed = work / f"typed_{tag}.mp4"
        src, start = stacked, said
        if split:
            head, src, start = work / f"part_{tag}_0.mp4", work / f"part_{tag}_1.mp4", said - cut / fps
            ffmpeg("-i", stacked, "-c", "copy", "-f", "segment", "-segment_frames", str(cut), "-reset_timestamps", "1", work / f"part_{tag}_%d.mp4", what="cut")
        run([sys.executable, KIT / "typing_overlay.py", src, typed, "|".join(typing["lines"]), f"{start:.4f}", typing.get("cps", 13), W, H, fps],
            env={"TY_CY": str(F["typing_cy"] * k), "TY_SC": str(F["typing_scale"] * k)}, what="typing")
        if split:
            lst, both = work / f"typed_{tag}.txt", work / f"typed_all_{tag}.mp4"
            lst.write_text(f"file '{head}'\nfile '{typed}'\n")
            ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", both, what="join")
            typed = both
        last = typed
    brand = cfg.get("brand")
    total = beats
    if brand:
        log("channel card")
        card, fin, lst = work / f"logo_{tag}.mp4", work / f"fin_{tag}.mp4", work / f"list_{tag}.txt"
        secs = float(brand.get("seconds", 2))
        run([sys.executable, KIT / "logo_card.py", card, W, H, secs, fps],
            env={"BRAND_LOGO": str(asset(brand["logo"])), "BRAND_NAME": brand["name"], "BRAND_FOLLOW": brand.get("follow", "Follow for more")}, what="channel card")
        lst.write_text(f"file '{last}'\nfile '{card}'\n")
        ffmpeg("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", fin, what="join")
        last, total = fin, beats + secs

    m = cfg.get("music") or {}
    if not music and m.get("file"):                                        # the story's own track, kept in the kit
        music = asset(m["file"])
    if music:
        fade_out = float(m.get("fade_out", 3))
        af = (f"[1:a]atrim=0:{total:g},asetpts=N/SR/TB,volume={m.get('volume', 0.45)},afade=t=in:d={m.get('fade_in', 1.2)},"
              f"afade=t=out:st={total - fade_out:g}:d={fade_out:g}[a]")
        log("mixing the music")
        ffmpeg("-i", last, "-i", Path(music).resolve(), "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:g}", out, what="music")
    else:
        shutil.copyfile(last, out)
    log(f"finished {out.name} in {time.time() - t0:.0f} s")
    return {"format": fmt, "preview": preview, "fps": fps, "seconds": round(total, 3), "width": W, "height": H, "music": bool(music), "build_seconds": round(time.time() - t0, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("story"); ap.add_argument("format"); ap.add_argument("out")
    ap.add_argument("--work", default=""); ap.add_argument("--music", default=""); ap.add_argument("--skip-draw", action="store_true", help="reuse already drawn frames")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args(argv)
    print(json.dumps(build(a.story, a.format, a.out, a.work or str(Path(a.out).resolve().parent / "work"), a.music or None, skip_draw=a.skip_draw, preview=a.preview)))


if __name__ == "__main__":
    main()
