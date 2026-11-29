"""Render a story: frames to ffmpeg (H.264, yuv420p, faststart; the same settings as render_set.py) or one PNG still.

    python -m oddstudio.code_engine.render video video1_perfectionist sunset-site out.mp4 [seconds]
    python -m oddstudio.code_engine.render still video1_perfectionist sunset-site out.png <t>
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

from .draw import H, W
from .layout import frame
from .sets import set_id
from .stories import load


def render_video(story_name: str, set_name: str | None, out: Path, seconds: float | None = None,
                 ffmpeg: str = "ffmpeg", progress=None) -> dict:
    story = load(story_name)
    sid = set_id(set_name or story["default_set"])
    fps = story["fps"]
    n = int((seconds if seconds is not None else story["seconds"]) * fps)
    t0 = time.time()
    p = subprocess.Popen([ffmpeg, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgra', '-s', f'{W}x{H}',
                          '-r', str(fps), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                          '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out)], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(bytes(frame(story, i / fps, sid).get_data()))
        if progress and i % fps == 0:
            progress(i, n)
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the code-engine render")
    return {"out": str(out), "frames": n, "seconds": n / fps, "set": sid, "render_seconds": round(time.time() - t0, 1)}


def render_still(story_name: str, set_name: str | None, t: float, out: Path) -> dict:
    story = load(story_name)
    sid = set_id(set_name or story["default_set"])
    s = frame(story, t, sid)
    s.write_to_png(str(out))
    return {"out": str(out), "t": t, "set": sid, "width": s.get_width(), "height": s.get_height()}


if __name__ == "__main__":
    mode, story_name, set_name, out = sys.argv[1:5]
    if mode == "still":
        print(render_still(story_name, set_name, float(sys.argv[5]), Path(out)))
    else:
        print(render_video(story_name, set_name, Path(out), float(sys.argv[5]) if len(sys.argv) > 5 else None))
