"""Render a scene: frames to ffmpeg (H.264, yuv420p, faststart; the same settings as render_set.py) or PNG stills.

A scene comes from load_scene(source):
  {"story": "video1_perfectionist", "set": "B"}     a hand-keyframed story module (Video 1's v6 port)
  {"story_json": {...}}                              a story JSON, compiled by compiler.py (every new story)

    python -m oddstudio.code_engine.render video <source.json | story id> out.mp4 [seconds]
    python -m oddstudio.code_engine.render still <source.json | story id> out.png <t>
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from .scene import frame


def load_scene(source: dict) -> dict:
    """A render source -> a scene dict (scene.py). Raises ValueError when a story JSON does not compile."""
    if source.get("story_json") is not None:
        from .compiler import compile_story
        res = compile_story(source["story_json"], set_override=source.get("set"))
        if res["flags"]:
            raise ValueError("story does not compile: " + "; ".join(f["message"] for f in res["flags"]))
        return res["scene"]
    from .sets import set_id
    from .stories import load
    name = source.get("story") or "video1_perfectionist"
    return load(name, set_id(source["set"]) if source.get("set") else None)


def scene_set(scene: dict) -> str:
    return ",".join(sorted({p["set"] for p in scene["panels"]}))


def render_video(scene: dict, out: Path, seconds: float | None = None, ffmpeg: str = "ffmpeg", progress=None,
                 scale: float = 1.0, crf: int = 20) -> dict:
    """scale < 1 renders a fast low-res draft (e.g. 0.333 -> 360x640) for previews."""
    W, H = scene.get("size", (1080, 1920))
    fps = scene["fps"]
    n = int(round((seconds if seconds is not None else scene["seconds"]) * fps))
    ow, oh = int(round(W * scale / 2) * 2), int(round(H * scale / 2) * 2)
    t0 = time.time()
    vf = [] if scale == 1.0 else ['-vf', f'scale={ow}:{oh}:flags=area']
    p = subprocess.Popen([ffmpeg, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}',
                          '-r', str(fps), '-i', '-', *vf, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(crf),
                          '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(bytes(frame(scene, i / fps).get_data()))
        if progress and i % fps == 0:
            progress(i, n)
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the code-engine render")
    return {"out": str(out), "frames": n, "seconds": n / fps, "set": scene_set(scene),
            "render_seconds": round(time.time() - t0, 1), "width": ow, "height": oh}


def render_still(scene: dict, t: float, out: Path) -> dict:
    s = frame(scene, t)
    s.write_to_png(str(out))
    return {"out": str(out), "t": t, "set": scene_set(scene), "width": s.get_width(), "height": s.get_height()}


def _source(arg: str) -> dict:
    p = Path(arg)
    if p.suffix == ".json" and p.is_file():
        d = json.loads(p.read_text())
        return d if ("story" in d and isinstance(d["story"], str)) or "story_json" in d else {"story_json": d}
    return {"story": arg}


if __name__ == "__main__":
    mode, src, out = sys.argv[1:4]
    sc = load_scene(_source(src))
    if mode == "still":
        print(render_still(sc, float(sys.argv[4]), Path(out)))
    else:
        print(render_video(sc, Path(out), float(sys.argv[4]) if len(sys.argv) > 4 else None))
