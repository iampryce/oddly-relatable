"""Build a video from a story JSON with the kit: python3 build.py <story.json> <landscape|shorts> <out.mp4> [--work DIR] [--music FILE]

Steps (per panel, then once): director (joint tracks and prop events; needs bpy, renders nothing) -> draw_exact (the character from the
master art) -> overlay (set, props, tools) -> stack with the badges -> typed message -> channel card -> music.
Layout numbers per format are in formats.json; everything about the video (looks, badges, message, brand, music and its mix) is in the story's "kit" block.
Free: no provider is called."""
import argparse, json, os, re, shutil, subprocess, sys, time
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
    for panel, actor in panels_of(story):
        d = work / f"full_{actor}"
        if (d / "track.json").is_file():
            continue
        log(f"director: {actor}")
        run([sys.executable, "-I", KIT / "director.py", story_path, panel, actor, d, "0"], what=f"director ({actor})")


def build(story_path, fmt, out, work, music=None, log=print, skip_draw=False):
    from PIL import Image
    t0 = time.time()
    story_path, out, work = Path(story_path).resolve(), Path(out).resolve(), Path(work).resolve()
    story = json.loads(story_path.read_text())
    cfg = story.get("kit") or {}
    formats = json.loads((KIT / "formats.json").read_text())
    if fmt not in formats:
        raise RuntimeError(f"unknown format {fmt}: one of {', '.join(formats)}")
    F = formats[fmt]
    work.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    pairs = check(story)
    master = asset(cfg.get("master", "char_master_flatcap_s72.png"))
    beats = sum(b["seconds"] for b in story["beats"])
    direct(story_path, work, log)

    draws = []                                                              # the two characters are drawn side by side
    for panel, actor in pairs:
        look = (cfg.get("actors") or {}).get(actor, {})
        full, frames = work / f"full_{actor}", work / f"draw_{actor}_{fmt}"
        if skip_draw and (frames / "track_draw.json").is_file():
            continue
        shutil.rmtree(frames, ignore_errors=True)
        n = min(int(round(beats * FPS)), len(json.loads((full / "track.json").read_text())))
        env = {**os.environ, "PW": str(F["panel_w"]), "PH": str(F["panel_h"]), "BGC": KEY, "SCALE": str(F["scale"]), "CENTER": F["center"],
               "VARIANT": json.dumps(look.get("look", {})), "TORSO": str(look.get("torso", 1.0))}
        log(f"drawing {actor} ({fmt}, {n} frames)")
        draws.append((actor, subprocess.Popen([sys.executable, str(KIT / "draw_exact.py"), str(full / "track.json"), str(master), "heads", str(frames), "0", str(n),
                                               "1.25", str(full / "plan.json")], cwd=KIT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)))
    for actor, p in draws:
        err = p.communicate()[1]
        if p.returncode != 0:
            raise RuntimeError(f"drawing {actor} failed: {err[-600:]}")

    panels, badges = [], []
    for panel, actor in pairs:
        full, frames = work / f"full_{actor}", work / f"draw_{actor}_{fmt}"
        raw, ov = work / f"raw_{actor}_{fmt}.mp4", work / f"ov_{actor}_{fmt}.mp4"
        ffmpeg("-framerate", str(FPS), "-i", frames / "%04d.png", "-c:v", "libx264", "-pix_fmt", "yuv444p", "-crf", "0", "-preset", "veryfast", raw, what=f"frames ({actor})")
        log(f"overlay: set and props for {actor}")
        run([sys.executable, "-I", KIT / "overlay.py", raw, full / "plan.json", frames / "track_draw.json", ov, "--w", F["panel_w"], "--h", F["panel_h"], "--fps", FPS,
             "--bw", F["block_w"], "--bh", F["block_h"], "--key", KEY, "--front", frames / "front", "--set", story.get("set", "plain")], what=f"overlay ({actor})")
        panels.append(ov)
        badge = (cfg.get("actors") or {}).get(actor, {}).get("badge")
        if badge:
            im = Image.open(asset(badge))
            s = F["badge_scale"]
            im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS).save(work / f"badge_{actor}_{fmt}.png")
        badges.append(work / f"badge_{actor}_{fmt}.png" if badge else None)

    log("stacking the panels")
    off = int(22 * F["badge_scale"])
    inputs = [a for p in panels for a in ("-i", p)]
    chain, labels, k = [], [], 2
    for i, b in enumerate(badges):
        if b is None:
            labels.append(f"[{i}:v]")
            continue
        inputs += ["-i", b]
        chain.append(f"[{i}:v][{k}:v]overlay={off}:{off}[p{i}]")
        labels.append(f"[p{i}]")
        k += 1
    stack = "hstack" if F["stack"] == "h" else "vstack"
    bar = f"drawbox=x={F['divider']}:y=0:w=6:h=ih" if F["stack"] == "h" else f"drawbox=x=0:y={F['divider']}:w=iw:h=6"
    chain.append(f"{''.join(labels)}{stack}=inputs=2,{bar}:color={INK}:t=fill")
    stacked = work / f"stacked_{fmt}.mp4"
    ffmpeg(*inputs, "-filter_complex", ";".join(chain), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", stacked, what="stack")

    W, H = F["width"], F["height"]
    last = stacked
    typing = cfg.get("typing")
    if typing and typing.get("lines"):
        log("typing the message")
        typed = work / f"typed_{fmt}.mp4"
        run([sys.executable, KIT / "typing_overlay.py", stacked, typed, "|".join(typing["lines"]), typing.get("start", beats - 4.4), typing.get("cps", 13), W, H],
            env={"TY_CY": str(F["typing_cy"]), "TY_SC": str(F["typing_scale"])}, what="typing")
        last = typed
    brand = cfg.get("brand")
    total = beats
    if brand:
        log("channel card")
        card, fin, lst = work / f"logo_{fmt}.mp4", work / f"fin_{fmt}.mp4", work / f"list_{fmt}.txt"
        secs = float(brand.get("seconds", 2))
        run([sys.executable, KIT / "logo_card.py", card, W, H, secs],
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
    return {"format": fmt, "seconds": round(total, 3), "width": W, "height": H, "music": bool(music), "build_seconds": round(time.time() - t0, 1)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("story"); ap.add_argument("format"); ap.add_argument("out")
    ap.add_argument("--work", default=""); ap.add_argument("--music", default=""); ap.add_argument("--skip-draw", action="store_true", help="reuse already drawn frames")
    a = ap.parse_args(argv)
    print(json.dumps(build(a.story, a.format, a.out, a.work or str(Path(a.out).resolve().parent / "work"), a.music or None, skip_draw=a.skip_draw)))


if __name__ == "__main__":
    main()
