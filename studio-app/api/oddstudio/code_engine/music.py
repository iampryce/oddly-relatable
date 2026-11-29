"""Background music under a rendered video (the app-side copy of studio-work's assemble.py music input, same filter):
the track is trimmed to the video's length and fades out over the last `fade_s` seconds; the picture is copied, not
re-encoded. Without a track the render stays silent. The track must be licensed for commercial YouTube use."""
from __future__ import annotations

import subprocess
from pathlib import Path


def music_chain(idx: int, total: float, fade_s: float) -> str:
    return (f"[{idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=out:st={max(0.0, total - fade_s):.3f}:d={fade_s:.3f}[a]")


def add_music(video: Path, out: Path, music: Path, fade_s: float = 1.0, ffmpeg: str = "ffmpeg",
              ffprobe: str = "ffprobe") -> dict:
    total = float(subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  str(video)], capture_output=True, text=True, check=True).stdout.strip())
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(video), "-i", str(music), "-filter_complex", music_chain(1, total, fade_s),
           "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed while adding the music: " + r.stderr[-800:])
    return {"out": str(out), "seconds": total}
