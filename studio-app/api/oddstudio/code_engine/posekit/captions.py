"""On-screen text of the pose-sheet kit (silent explainers): the caption chunks and the hook title bubble. Drawn on the finished frame.

* Caption chunk: 2 to 4 words (acting.chunks), a 4-frame pop-in (scale 0.6 -> 1.15 -> 1.05 -> 1.0), big white words with a black outline, the emphasis word
  in an accent colour, placed MID-LOWER: its bottom edge at 76 % of the frame height, so it is always above the bottom 18 % platform UI zone and below the
  hook.
* Hook bubble: a white rounded bubble with the story's hook text near the top (below the platform's top bar), shown for the first ~2 s, popping in and
  fading out; the text is a per-story field.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent.parent / "fonts" / "Poppins-Bold.ttf"
ACCENT = (255, 214, 10)
CAPTION_BOTTOM = 0.76                 # fraction of the frame height: the caption block ends here (the bottom 18 % is the platform UI zone)
HOOK_TOP = 0.115                      # the hook bubble starts below the platform's top bar
POP = (0.6, 1.15, 1.05, 1.0)


def _font(size):
    return ImageFont.truetype(str(FONT), size)


def _scale_for(age: int) -> float:
    return POP[age] if 0 <= age < len(POP) else 1.0


def _lines(draw, words, font, max_w):
    """Greedy wrap of [(word, colour)] into lines that fit max_w."""
    lines, cur, w = [], [], 0.0
    sp = draw.textlength(" ", font=font)
    for word, col in words:
        ww = draw.textlength(word, font=font)
        if cur and w + sp + ww > max_w:
            lines.append(cur)
            cur, w = [], 0.0
        w += (sp if cur else 0) + ww
        cur.append((word, col))
    if cur:
        lines.append(cur)
    return lines


def chunk_layer(size, words, emph, age, font_size=64):
    """RGBA layer (frame size) holding the caption chunk with its pop-in applied. The emphasis word is in ACCENT."""
    W, H = size
    f = _font(font_size)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    colored = [(w, ACCENT if i == emph else (255, 255, 255)) for i, w in enumerate(words)]
    lines = _lines(probe, colored, f, W - 120)
    lh = int(font_size * 1.22)
    bw = max(int(sum(probe.textlength(w, font=f) for w, _ in ln) + probe.textlength(" ", font=f) * (len(ln) - 1)) for ln in lines) + 40
    bh = lh * len(lines) + 30
    block = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(block)
    y = 10
    sp = d.textlength(" ", font=f)
    for ln in lines:
        tw = sum(d.textlength(w, font=f) for w, _ in ln) + sp * (len(ln) - 1)
        x = (bw - tw) / 2
        for w, col in ln:
            d.text((x, y), w, font=f, fill=col, stroke_width=8, stroke_fill=(0, 0, 0))
            x += d.textlength(w, font=f) + sp
        y += lh
    s = _scale_for(age)
    if s != 1.0:
        block = block.resize((max(1, round(bw * s)), max(1, round(bh * s))), Image.LANCZOS)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.alpha_composite(block, (round((W - block.width) / 2), round(H * CAPTION_BOTTOM - block.height)))
    return layer


def hook_layer(size, text, age, total_frames):
    """RGBA layer with the hook bubble: pops in over 4 frames, fades out over the last 4 frames of its time."""
    W, H = size
    f = _font(46)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lines = _lines(probe, [(w, (20, 20, 28)) for w in str(text).split()], f, W - 200)[:3]
    lh = 58
    tw = max(int(sum(probe.textlength(w, font=f) for w, _ in ln) + probe.textlength(" ", font=f) * (len(ln) - 1)) for ln in lines)
    bw, bh = tw + 70, lh * len(lines) + 40
    bub = Image.new("RGBA", (bw + 12, bh + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(bub)
    d.rounded_rectangle((6, 10, bw + 6, bh + 10), radius=34, fill=(0, 0, 0, 90))                       # soft drop shadow
    d.rounded_rectangle((6, 6, bw + 6, bh + 6), radius=34, fill=(255, 255, 255, 255), outline=(20, 20, 28, 255), width=6)
    y = 6 + 20
    sp = d.textlength(" ", font=f)
    for ln in lines:
        w_ln = sum(d.textlength(w, font=f) for w, _ in ln) + sp * (len(ln) - 1)
        x = 6 + (bw - w_ln) / 2
        for w, col in ln:
            d.text((x, y), w, font=f, fill=col)
            x += d.textlength(w, font=f) + sp
        y += lh
    s = _scale_for(age)
    if s != 1.0:
        bub = bub.resize((max(1, round(bub.width * s)), max(1, round(bub.height * s))), Image.LANCZOS)
    left = total_frames - age
    if left <= 4:
        a = max(0.0, left / 4.0)
        bub.putalpha(bub.getchannel("A").point(lambda v: int(v * a)))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.alpha_composite(bub, (round((W - bub.width) / 2), round(H * HOOK_TOP)))
    return layer


def overlay(img, cap, hook_age=None, hook_text=None, hook_frames=48):
    """Put the caption chunk (`cap` = {words, emph, age} or None) and the hook bubble on a finished frame (a PIL RGB image); returns the RGB image."""
    out = img.convert("RGBA")
    if hook_age is not None and hook_text:
        out = Image.alpha_composite(out, hook_layer(out.size, hook_text, hook_age, hook_frames))
    if cap:
        out = Image.alpha_composite(out, chunk_layer(out.size, cap["words"], cap["emph"], cap["age"]))
    return out.convert("RGB")
