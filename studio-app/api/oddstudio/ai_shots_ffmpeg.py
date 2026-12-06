"""ffmpeg pieces of AI shots that need no database and no network (the job and the local preview script share them).

animation_segment(): limited animation for ONE panel = the base picture held, whole-picture hard cuts to the variant
pictures at the timeline's times, an optional slow push-in. Nothing is drawn or removed: every expression detail
(sweat, brows, mouth) lives in the variant picture itself.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

W, H, FPS = 1080, 1920, 24
PANEL_H = H // 2


def _ff(name: str = "ffmpeg") -> str:
    from .code_engine.music import _ff as ff
    return ff(name)


def _ffrun(args: list) -> None:
    r = subprocess.run([_ff(), "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])


def duration(path: Path) -> float:
    r = subprocess.run([_ff("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _cover(w: int, h: int) -> str:
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={FPS},format=yuv420p")


def _encode_args(out: Path, seconds: float) -> list:
    return ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), "-pix_fmt", "yuv420p",
            "-t", f"{seconds:.3f}", str(out)]


PUSH_IN_END = 1.06            # the slow push-in ends at 106% of the picture (centred)


def spans(timeline: list[dict], seconds: float) -> list[tuple[float, float, str]]:
    """The timeline as (start, end, picture) stretches covering 0..seconds: "base" until the first entry, then each
    entry holds until the next one. A cut lands on the first frame at or after its time (24 frames a second)."""
    out, cur, t0 = [], "base", 0.0
    for e in sorted(timeline or [], key=lambda x: float(x["t"])):
        t = float(e["t"])
        if t > t0 or cur != e["variant"]:
            out.append((t0, t, cur))
        cur, t0 = e["variant"], t
    out.append((t0, float(seconds), cur))
    return [s for s in out if s[1] > s[0]]


def animation_segment(base: Path, variants: dict[str, Path], timeline: list[dict], seconds: float, size: tuple[int, int],
                      push_in: bool, out: Path) -> Path:
    """One panel of `seconds` at `size`: the base picture, hard cuts to `variants[id]` at the timeline's times (an entry
    {"t", "variant"}; "base" goes back to the base picture), and an optional slow push-in over the finished picture."""
    w, h = size
    ins = ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}", "-i", str(base)]
    names = {}
    for vid, p in variants.items():
        names[vid] = len(names) + 1
        ins += ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}", "-i", str(p)]
    parts = [f"[0:v]{_cover(w, h)}[p0]"]
    for vid, n in names.items():
        parts.append(f"[{n}:v]{_cover(w, h)}[q{n}]")
    cur = "p0"
    k = 0
    for a, b, pic in spans(timeline, seconds):
        if pic == "base":
            continue
        if pic not in names:
            raise ValueError(f"the timeline uses {pic!r} but no such picture was given")
        k += 1
        parts.append(f"[{cur}][q{names[pic]}]overlay=0:0:enable='gte(t,{a:.4f})*lt(t,{b:.4f})':format=auto[o{k}]")
        cur = f"o{k}"
    if push_in:
        frames = max(1, int(round(seconds * FPS)))
        grow = PUSH_IN_END - 1.0
        parts.append(f"[{cur}]scale={w * 2}:{h * 2}:flags=bicubic,"
                     f"zoompan=z='min(1+{grow}*on/{frames},{PUSH_IN_END})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                     f":d=1:s={w}x{h}:fps={FPS},format=yuv420p[final]")
        cur = "final"
    _ffrun([*ins, "-filter_complex", ";".join(parts), "-map", f"[{cur}]", *_encode_args(out, seconds)])
    return out
