"""Two-panel Explainer Short assembly (ffmpeg), as a function the dashboard can call.

assemble(top, bottom, out, panel_seconds, music=None, ...) stacks two panels into a 1080x1920 (9:16) video:
  1. each panel's clips are scaled to 1080x1080, centre-cropped to 1080x960, set to 24 fps and joined in order
  2. both panels hold their last frame for `hold_s` (the end card sits on top of the frozen frames)
  3. top over bottom (vstack); labels: top-left of the top panel, bottom-left of the bottom panel
  4. the end card (white box + text) for the last `hold_s` seconds
  5. audio: optional background music, trimmed to the video length with a fade-out over the last `fade_s` seconds;
     without a track the video is silent. No voiceover, no captions (Video 1 has none, owner 2026-11-29).
Inputs may be video clips or still images (a still is shown for `still_s` seconds, or give (path, seconds)).
Stdlib only; ffmpeg must be on PATH (the studio's worker image has it, with DejaVu fonts).
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

W, PANEL_H, H, FPS = 1080, 960, 1920, 24
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _esc(t: str) -> str:
    """drawtext text escaping (inside single quotes in the filter graph)."""
    return t.replace("\\", "\\\\").replace("'", "’").replace(":", "\\:").replace("%", "\\%")


def _input_args(item, still_s: float) -> list[str]:
    """A clip path, a still path (shown for still_s) or (path, seconds) for a still with its own length."""
    p, secs = (Path(item[0]), float(item[1])) if isinstance(item, (tuple, list)) else (Path(item), still_s)
    if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
        return ["-loop", "1", "-framerate", str(FPS), "-t", f"{secs:.3f}", "-i", str(p)]
    return ["-i", str(p)]


def _music_chain(idx: int, total: float, fade_s: float) -> str:
    """The music track: trimmed to the video length, a fade-out over the last fade_s seconds."""
    return (f"[{idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=out:st={max(0.0, total - fade_s):.3f}:d={fade_s:.3f}[a]")


def add_music(video: Path, out: Path, music: Path, fade_s: float = 1.0, ffmpeg: str = "ffmpeg",
              ffprobe: str = "ffprobe") -> dict:
    """Put a background-music track under an already rendered video (e.g. the code engine's render): the track is
    trimmed to the video's length and fades out over the last `fade_s` seconds; the picture is copied, not re-encoded."""
    if not shutil.which(ffmpeg):
        raise RuntimeError("ffmpeg not found (run on the studio worker)")
    total = float(subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  str(video)], capture_output=True, text=True, check=True).stdout.strip())
    cmd = [ffmpeg, "-y", "-i", str(video), "-i", str(music), "-filter_complex", _music_chain(1, total, fade_s),
           "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
    return {"out": str(out), "seconds": total, "command": cmd}


def build_command(top: list, bottom: list, out: Path, panel_seconds: float, music: Path | None = None,
                  labels=("PERFECTIONIST", "CONSISTENCY"), end_card="Consistency beats perfection. Just start.",
                  hold_s: float = 2.0, fade_s: float = 1.0, still_s: float = 6.0, font: str = FONT,
                  ffmpeg: str = "ffmpeg") -> list[str]:
    """The exact ffmpeg command (shown to the owner before it runs)."""
    total = panel_seconds + hold_s
    args, chains, idx = [ffmpeg, "-y"], [], 0
    for panel_name, clips in (("t", top), ("b", bottom)):
        labs = []
        for c in clips:
            args += _input_args(c, still_s)
            chains.append(f"[{idx}:v]scale={W}:{W}:force_original_aspect_ratio=increase,crop={W}:{PANEL_H},"
                          f"fps={FPS},setsar=1,format=yuv420p[{panel_name}{idx}]")
            labs.append(f"[{panel_name}{idx}]")
            idx += 1
        chains.append(f"{''.join(labs)}concat=n={len(labs)}:v=1:a=0,tpad=stop_mode=clone:stop_duration={hold_s}[{panel_name}]")
    line1, line2 = (end_card.split(". ", 1) + [""])[:2]
    on = f"enable='gte(t,{panel_seconds:.3f})'"
    chains.append(
        f"[t][b]vstack=inputs=2,"
        f"drawtext=fontfile={font}:text='{_esc(labels[0])}':x=40:y=36:fontsize=60:fontcolor=white:borderw=6:bordercolor=black,"
        f"drawtext=fontfile={font}:text='{_esc(labels[1])}':x=40:y={H - 100}:fontsize=60:fontcolor=white:borderw=6:bordercolor=black,"
        f"drawbox=x=60:y={H // 2 - 170}:w={W - 120}:h=340:color=white@0.94:t=fill:{on},"
        f"drawtext=fontfile={font}:text='{_esc(line1 + '.' if line2 else line1)}':x=(w-text_w)/2:y={H // 2 - 110}:"
        f"fontsize=54:fontcolor=black:{on},"
        f"drawtext=fontfile={font}:text='{_esc(line2)}':x=(w-text_w)/2:y={H // 2 + 20}:fontsize=84:fontcolor=black:{on}[v]")
    a_map = ["-an"]
    if music:
        args += ["-i", str(music)]
        chains.append(_music_chain(idx, total, fade_s))
        a_map = ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    return args + ["-filter_complex", ";".join(chains), "-map", "[v]", *a_map, "-c:v", "libx264", "-crf", "18",
                   "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", f"{total:.3f}", str(out)]


def assemble(top: list, bottom: list, out: Path, panel_seconds: float, **kw) -> dict:
    """Build and run the command. `panel_seconds` = length of each panel's joined clips (both panels equal)."""
    if not shutil.which(kw.get("ffmpeg", "ffmpeg")):
        raise RuntimeError("ffmpeg not found (run on the studio worker)")
    cmd = build_command(top, bottom, Path(out), panel_seconds, **kw)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
    return {"out": str(out), "seconds": panel_seconds + kw.get("hold_s", 2.0), "command": cmd}
