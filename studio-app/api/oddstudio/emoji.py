"""Colour emoji on the video.

Every word on the video is drawn by libass from one subtitle file. libass cannot draw colour bitmap fonts such as Noto
Color Emoji, and DejaVu has no skull or flame: the characters came out as empty squares. So an emoji is left out of the
text and a gap of its size is left in its place (an invisible inline drawing, so the line is laid out, centred and wrapped
exactly as before). The gap is found by drawing the line once with the gap painted, and the emoji, drawn from the font
with Pillow, is overlaid there by FFmpeg.

    plain, overlays = layer(ass, work)        # the subtitle file to burn in, and the pictures to lay over it
    inputs, graph = overlay_graph(overlays, first_input, "t", "v", offset)

An emoji the font does not have is left out with a warning, never drawn as a square.
"""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from . import captions, ffexpr, media

log = logging.getLogger("oddstudio.emoji")

FONTS = ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", "/usr/share/fonts/noto/NotoColorEmoji.ttf",
         "/usr/share/fonts/truetype/NotoColorEmoji.ttf", "/Library/Fonts/NotoColorEmoji.ttf")
STRIKE = 109            # the one size the bitmaps in Noto Color Emoji are drawn at
CELL = (136, 128)       # what one emoji occupies at that size

# Emoji by default (they need no variation selector), then everything else that is one only with U+FE0F, keycaps, flags.
_DEFAULT = ("\u231a\u231b\u23e9-\u23ec\u23f0\u23f3\u25fd\u25fe\u2614\u2615\u2648-\u2653\u267f\u2693\u26a1\u26aa\u26ab\u26bd\u26be"
            "\u26c4\u26c5\u26ce\u26d4\u26ea\u26f2\u26f3\u26f5\u26fa\u26fd\u2705\u270a\u270b\u2728\u274c\u274e\u2753-\u2755\u2757"
            "\u2795-\u2797\u27b0\u27bf\u2b1b\u2b1c\u2b50\u2b55")
_TEXT = "\u00a9\u00ae\u203c\u2049\u2122\u2139\u2194-\u21aa\u2328\u23cf-\u23fa\u24c2\u25aa-\u25fe\u2600-\u27bf\u2934\u2935\u2b05-\u2b07\u3030\u303d\u3297\u3299"
_ONE = (rf"(?:[\U0001F1E6-\U0001F1FF]{{2}}|[0-9#*]\ufe0f?\u20e3|(?:[\U0001F300-\U0001FAFF{_DEFAULT}]|[{_TEXT}](?=\ufe0f))"
        rf"[\ufe0f\U0001F3FB-\U0001F3FF]*)")
EMOJI = re.compile(rf"{_ONE}(?:\u200d{_ONE})*")
_COLOUR = re.compile(r"\\c&H[0-9A-Fa-f]{6}&")
_TAGS = re.compile(r"\{[^}]*\}")


def font_path() -> str | None:
    for path in (os.environ.get("EMOJI_FONT"), *FONTS):
        if path and Path(path).is_file():
            return path
    return None


@lru_cache(maxsize=512)
def glyph(sequence: str):
    """The emoji as an RGBA picture of CELL size, or None when the font cannot draw it."""
    path = font_path()
    if path is None:
        return None
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = ImageFont.truetype(path, STRIKE)
        canvas = Image.new("RGBA", (CELL[0] + 40, CELL[1] + 40), (0, 0, 0, 0))
        ImageDraw.Draw(canvas).text((20, 20), sequence, font=font, embedded_color=True)
    except Exception as e:      # no Pillow, an unreadable font
        log.warning("cannot draw emoji: %s: %s", type(e).__name__, e)
        return None
    if canvas.getbbox() is None:
        return None
    return canvas.crop((20, 20, 20 + CELL[0], 20 + CELL[1]))


def _usable(sequence: str) -> bool:
    if glyph(sequence) is None:
        log.warning("emoji %r is not in the emoji font: left out of the video", sequence)
        return False
    return True


def has_emoji(text: str) -> bool:
    return EMOJI.search(text) is not None


# ---- the gap in the text -------------------------------------------------------------------------------------------

def _gap(size: int, mode: str, shown: bool) -> str:
    """An inline drawing as wide as the font is tall. `hidden` is the real one; `ink` shows it in the style's own colour (to
    measure a layout); the probe paints the emoji being looked for."""
    if mode == "hidden" or (mode == "probe" and not shown):
        tag = "\\p1\\alpha&HFF&\\bord0\\shad0"
    elif mode == "probe":
        tag = "\\p1\\1c&HFF00FF&\\bord0\\shad0"
    else:
        tag = "\\p1\\bord0\\shad0"
    return "{" + tag + "}m 0 0 l %d 0 %d %d 0 %d{\\p0}{\\r}" % (size, size, size, size)


def _convert(text: str, size: int, mode: str, only: int | None) -> str:
    out, at, n = [], 0, 0
    for m in EMOJI.finditer(text):
        out.append(text[at:m.start()])
        at = m.end()
        if not _usable(m.group()):
            continue
        out.append(_gap(size, mode, only == n))
        n += 1
        if last := _COLOUR.findall(text[:m.start()]):       # \r forgets the highlighted word's colour
            out.append("{" + last[-1] + "}")
    out.append(text[at:])
    return "".join(out)


def prepare(ass: str, mode: str = "hidden", only: int | None = None) -> str:
    """The subtitle file with every emoji replaced by its gap. Text without emoji comes back untouched."""
    if not has_emoji(ass):
        return ass
    sizes, out = {}, []
    for line in ass.split("\n"):
        if line.startswith("Style:"):
            fields = line[6:].strip().split(",")
            sizes[fields[0]] = float(fields[2])
        elif line.startswith("Dialogue:"):
            fields = line.split(",", 9)
            if len(fields) == 10 and has_emoji(fields[9]):
                fields[9] = _convert(fields[9], round(sizes.get(fields[3], 50)), mode, only)
                line = ",".join(fields)
        out.append(line)
    return "\n".join(out)


# ---- where the gaps are, and the pictures to put in them ---------------------------------------------------------

@dataclass
class Overlay:
    png: str
    x: int
    y: int
    width: int
    height: int
    times: list = field(default_factory=list)       # [[start, end]] in seconds of the finished video


def _seconds(stamp: str) -> float:
    h, m, s = stamp.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _page(ass: str) -> tuple[int, int]:
    return (int(re.search(r"PlayResX:\s*(\d+)", ass).group(1)), int(re.search(r"PlayResY:\s*(\d+)", ass).group(1)))


def _sizes(ass: str) -> dict[str, int]:
    return {l[6:].strip().split(",")[0]: round(float(l[6:].strip().split(",")[2])) for l in ass.split("\n") if l.startswith("Style:")}


def _where(head: str, style: str, text: str, index: int, page: tuple[int, int], work: Path) -> tuple[int, int, int, int] | None:
    """The box the gap of the `index`th emoji of this text takes, found by drawing it in a colour nothing else has."""
    import numpy as np
    doc = head + f"Dialogue: 0,0:00:00.00,0:00:10.00,{style},,0,0,0,,{_convert(text, _sizes(head).get(style, 50), 'probe', index)}\n"
    (work / "probe.ass").write_text(doc, encoding="utf-8")
    media.ffmpeg("-f", "lavfi", "-i", f"color=c=black:s={page[0]}x{page[1]}:d=0.04:r=25", "-vf", f"ass=probe.ass:{captions.ASS}", "-frames:v", "1",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "probe.rgb", cwd=work)
    frame = np.frombuffer((work / "probe.rgb").read_bytes(), np.uint8).reshape(page[1], page[0], 3)
    hit = (frame[..., 0] > 180) & (frame[..., 1] < 80) & (frame[..., 2] > 180)
    ys, xs = np.nonzero(hit)
    if not len(xs):
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def layer(ass: str, work: Path) -> tuple[str, list[Overlay]]:
    """(the subtitle file without emoji, the emoji to lay over the video). Nothing to do for text without emoji."""
    if not has_emoji(ass):
        return ass, []
    page = _page(ass)
    head = ass[:ass.index("[Events]")]
    head += "[Events]\n" + next(l for l in ass.split("\n") if l.startswith("Format: Layer")) + "\n"
    found: dict[tuple, list[Overlay]] = {}
    for line in ass.split("\n"):
        if not line.startswith("Dialogue:"):
            continue
        fields = line.split(",", 9)
        if len(fields) != 10 or not has_emoji(fields[9]):
            continue
        sequences = [m.group() for m in EMOJI.finditer(fields[9]) if _usable(m.group())]
        if not sequences:
            continue
        key = (fields[3], _TAGS.sub("", fields[9]))
        if key not in found:
            found[key] = []
            for i, sequence in enumerate(sequences):
                box = _where(head, fields[3], fields[9], i, page, work)
                if box is None:
                    log.warning("could not place emoji %r", sequence)
                    continue
                name = f"emoji{len(list(work.glob('emoji*.png')))}.png"
                glyph(sequence).save(work / name)
                width = box[2] - box[0]
                found[key].append(Overlay(name, box[0], box[1] + (box[3] - box[1] - round(width * CELL[1] / CELL[0])) // 2 + round(width * 0.1), width,
                                          round(width * CELL[1] / CELL[0])))
        span = [_seconds(fields[1]), _seconds(fields[2])]
        for o in found[key]:
            if o.times and span[0] - o.times[-1][1] <= 0.02:
                o.times[-1][1] = max(o.times[-1][1], span[1])
            else:
                o.times.append(span)
    return prepare(ass), [o for group in found.values() for o in group]


def overlay_graph(overlays: list[Overlay], first_input: int, src: str, dst: str, offset: float = 0.0) -> tuple[list[str], str]:
    """(FFmpeg input arguments, filter graph) laying the overlays on `[src]` to make `[dst]`. `offset` is the time the first
    frame of the video has, when it does not start at 0."""
    args, parts, last = [], [], src
    for n, o in enumerate(overlays):
        args += ["-loop", "1", "-framerate", "2", "-i", o.png]
        label = dst if n == len(overlays) - 1 else f"{dst}{n}"
        when = ffexpr.total([f"between(t,{a:.2f},{b:.2f})" for a, b in o.times], empty="")
        parts.append(f"[{first_input + n}:v]setpts=PTS+{offset:.3f}/TB,format=rgba,scale={o.width}:{o.height}:flags=lanczos[{dst}e{n}]")
        parts.append(f"[{last}][{dst}e{n}]overlay=x={o.x}:y={o.y}:enable='{when}':format=auto[{label}]")
        last = label
    return args, ";".join(parts) if parts else f"[{src}]null[{dst}]"
