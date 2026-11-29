"""Two-panel Explainer Short assembly (ffmpeg), as a function the dashboard can call.

assemble(top, bottom, out, voice=..., words=..., ...) stacks two panels into a 1080x1920 (9:16) video:
  1. each panel's clips are scaled to 1080x1080, centre-cropped to 1080x960, set to 24 fps and joined in order
  2. both panels hold their last frame for `hold_s` (the end card sits on top of the frozen frames)
  3. top over bottom (vstack); labels: top-left of the top panel, bottom-left of the bottom panel (the seam is for captions)
  4. word-by-word captions on the seam between the panels (ASS subtitles, libass); they stop when the end card starts
  5. the end card (white box + text) for the last `hold_s` seconds
  6. the voiceover at full level, padded with silence to the video's length; no music
Inputs may be video clips or still images (a still is shown for `still_s` seconds: that is the animatic).
Stdlib only; ffmpeg must be on PATH (the studio's worker image has it, with libass and DejaVu fonts).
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


def _ts(s: float) -> str:
    h, rem = divmod(max(0.0, s), 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


def words_from_lines(lines: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Word timings spread over each line's real start/end, by word length (used until real word timings exist)."""
    out = []
    for start, end, text in lines:
        ws = text.split()
        tot = sum(len(w) + 1 for w in ws) or 1
        t = start
        for w in ws:
            d = (end - start) * (len(w) + 1) / tot
            out.append((round(t, 3), round(t + d, 3), w))
            t += d
    return out


def write_ass(words: list[tuple[float, float, str]], path: Path, per_screen: int = 3, until: float | None = None) -> Path:
    """Captions: up to `per_screen` words at a time, each group shown until its last word ends; middle of the frame."""
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: Cap,DejaVu Sans,78,&H00FFFFFF,&H00000000,&H00000000,1,1,7,0,5,60,60,0\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Text\n")
    ev = []
    if until is not None:
        words = [w for w in words if w[0] < until - 0.05]
    for i in range(0, len(words), per_screen):
        g = words[i:i + per_screen]
        ev.append(f"Dialogue: 0,{_ts(g[0][0])},{_ts(g[-1][1])},Cap,{' '.join(w for _, _, w in g)}")
    path.write_text(head + "\n".join(ev) + "\n")
    return path


def _input_args(item, still_s: float) -> list[str]:
    """A clip path, a still path (shown for still_s) or (path, seconds) for a still with its own length."""
    p, secs = (Path(item[0]), float(item[1])) if isinstance(item, (tuple, list)) else (Path(item), still_s)
    if p.suffix.lower() in (".png", ".jpg", ".jpeg"):
        return ["-loop", "1", "-framerate", str(FPS), "-t", f"{secs:.3f}", "-i", str(p)]
    return ["-i", str(p)]


def build_command(top: list, bottom: list, out: Path, voice: Path | None = None, words: list | None = None,
                  labels=("PERFECTIONIST", "CONSISTENCY"), end_card="Consistency beats perfection. Just start.",
                  hold_s: float = 2.0, still_s: float = 6.0, workdir: Path | None = None, font: str = FONT,
                  ffmpeg: str = "ffmpeg", kw_until: float | None = None) -> list[str]:
    """The exact ffmpeg command (shown to the owner before it runs)."""
    workdir = Path(workdir or Path(out).parent)
    workdir.mkdir(parents=True, exist_ok=True)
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
    vf = (f"[t][b]vstack=inputs=2,"
          f"drawtext=fontfile={font}:text='{_esc(labels[0])}':x=40:y=36:fontsize=60:fontcolor=white:borderw=6:bordercolor=black,"
          f"drawtext=fontfile={font}:text='{_esc(labels[1])}':x=40:y={H - 100}:fontsize=60:fontcolor=white:borderw=6:bordercolor=black")
    if words:
        # captions stop when the end card starts (TEND is replaced by the panels' length in assemble())
        ass = write_ass(words, workdir / "captions.ass", until=kw_until)
        vf += f",subtitles='{ass}'"
    # end card over the frozen last frames (the last hold_s seconds)
    vf += (f",drawbox=x=60:y={H // 2 - 170}:w={W - 120}:h=340:color=white@0.94:t=fill:enable='gte(t,TEND)',"
           f"drawtext=fontfile={font}:text='{_esc(end_card.split('. ')[0])}.':x=(w-text_w)/2:y={H // 2 - 110}:fontsize=54:"
           f"fontcolor=black:enable='gte(t,TEND)',"
           f"drawtext=fontfile={font}:text='{_esc(end_card.split('. ', 1)[1] if '. ' in end_card else '')}':x=(w-text_w)/2:"
           f"y={H // 2 + 20}:fontsize=84:fontcolor=black:enable='gte(t,TEND)'[v]")
    chains.append(vf)
    a_map = []
    if voice:
        args += ["-i", str(voice)]
        chains.append(f"[{idx}:a]apad[a]")
        a_map = ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
    graph = ";".join(chains)
    return args + ["-filter_complex", graph, "-map", "[v]", *a_map, "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                   "-pix_fmt", "yuv420p", "-r", str(FPS), "-t", "TOTAL", str(out)]


def assemble(top: list, bottom: list, out: Path, panel_seconds: float, hold_s: float = 2.0, **kw) -> dict:
    """Build and run the command. `panel_seconds` = length of each panel's joined clips (both panels equal)."""
    if not shutil.which(kw.get("ffmpeg", "ffmpeg")):
        raise RuntimeError("ffmpeg not found (run on the studio worker)")
    total = panel_seconds + hold_s
    cmd = [a.replace("TEND", f"{panel_seconds:.3f}") if "TEND" in a else a for a in
           build_command(top, bottom, Path(out), hold_s=hold_s, kw_until=panel_seconds, **kw)]
    cmd = [str(total) if a == "TOTAL" else a for a in cmd]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
    return {"out": str(out), "seconds": total, "command": cmd}
