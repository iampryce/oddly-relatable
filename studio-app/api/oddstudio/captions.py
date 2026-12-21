"""ASS subtitles: bold phrase captions that highlight the spoken word, plus title, outro and credit text."""
from __future__ import annotations

import re

W, H = 1080, 1920
YELLOW = r"{\c&H26E4FF&}"
WHITE = r"{\c&HFFFFFF&}"


# Only fonts the server image has (fonts-dejavu-core).
FONTS = {"sans": "DejaVu Sans", "serif": "DejaVu Serif", "mono": "DejaVu Sans Mono"}
# position: how far down the picture the text starts (0 top, 1 bottom). The defaults keep clear of the buttons and
# descriptions that TikTok, Reels and Shorts lay over the edges.
LOOKS = {"top": {"font": "sans", "size": 50, "color": "#FFFFFF", "position": 0.12},
         "subtitles": {"font": "sans", "size": 54, "color": "#FFFFFF", "highlight": "#FFE426", "position": 0.66}}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def look(kind: str, chosen) -> dict:
    """A complete, safe look from whatever was chosen."""
    out, chosen = dict(LOOKS[kind]), chosen if isinstance(chosen, dict) else {}
    if chosen.get("font") in FONTS:
        out["font"] = chosen["font"]
    for k in ("color", "highlight"):
        if k in out and HEX.fullmatch(str(chosen.get(k, ""))):
            out[k] = chosen[k].upper()
    for k, low, high in (("size", 36, 140), ("position", 0.02, 0.85)):
        try:
            out[k] = type(out[k])(min(max(float(chosen[k]), low), high))
        except (KeyError, TypeError, ValueError):
            pass
    return out


def colour(hex_: str) -> str:
    """#RRGGBB as ASS writes it."""
    return f"&H{hex_[5:7]}{hex_[3:5]}{hex_[1:3]}&"


def stamp(t: float) -> str:
    cs = max(int(round(t * 100)), 0)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean(text: str) -> str:
    """Braces and backslashes are ASS control syntax."""
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def header(width: int = W, height: int = H, looks: dict | None = None, band: int = 0) -> str:
    """`band` is the height of the black strip above a square picture: the top caption then sits wholly inside it."""
    style = "Style: {name},DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},2,{align},70,70,{mv},1"
    styles = [style.format(name="Caption", size=82, outline=7, align=2, mv=round(520 * height / H)),
              style.format(name="Title", size=78, outline=7, align=8, mv=round(230 * height / H)),
              style.format(name="Label", size=68, outline=6, align=8, mv=round(420 * height / H)),
              style.format(name="Outro", size=96, outline=8, align=5, mv=0),
              style.format(name="Credit", size=28, outline=2, align=1, mv=60)]
    for n, (name, kind) in enumerate((("Caption", "subtitles"), ("Label", "top"))):
        if looks and kind in looks:
            chosen = look(kind, looks[kind])
            n = 0 if name == "Caption" else 2
            styles[n] = (f"Style: {name},{FONTS[chosen['font']]},{chosen['size']},{colour(chosen['color'])[:-1]},&H00FFFFFF,&H00101010,"
                         f"&H80000000,-1,0,0,0,100,100,0,0,1,6,2,8,70,70,{round(chosen['position'] * height)},1")
    if band:        # anchored to the picture's top edge and growing upwards, so it never covers the picture
        chosen = look("top", (looks or {}).get("top"))
        styles[2] = (f"Style: Label,{FONTS[chosen['font']]},{min(chosen['size'], 72)},{colour(chosen['color'])[:-1]},&H00FFFFFF,"
                     f"&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,6,0,2,60,60,{height - band + 24},1")
    return ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {width}\nPlayResY: {height}\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
            "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            + "\n".join(styles) + "\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")


def event(start: float, end: float, style: str, text: str) -> str:
    return f"Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{text}\n"


def lines_of(words: list[dict], per_line: int) -> list[list[dict]]:
    """Words as they are shown together: a new line when the last is full, or after a pause."""
    groups: list[list[dict]] = []
    for w in words:
        if not groups or len(groups[-1]) >= max(1, min(per_line, 6)) or w["start"] - groups[-1][-1]["end"] > 0.7:
            groups.append([])
        groups[-1].append(w)
    return groups


def edited_words(line: dict, heard: list[dict]) -> list[dict]:
    """The words of a subtitle line the owner wrote or retimed. Unchanged words keep their heard times; new wording is
    spread over the line's time by length."""
    text = str(line["text"]).split()
    inside = [w for w in heard if line["start"] - 0.05 <= (w["start"] + w["end"]) / 2 < line["end"] + 0.05]
    if [w["word"] for w in inside] == text:
        return inside
    total, at, out = sum(len(w) + 1 for w in text), line["start"], []
    for w in text:
        end = at + (line["end"] - line["start"]) * (len(w) + 1) / total
        out.append({"word": w, "start": round(at, 3), "end": round(end, 3)})
        at = end
    return out


def caption_events(words: list[dict], offset: float, per_line: int, subtitles: dict | None = None) -> str:
    yellow, white = YELLOW, WHITE
    if subtitles:
        chosen = look("subtitles", subtitles)
        yellow, white = "{\\c" + colour(chosen["highlight"]) + "}", "{\\c" + colour(chosen["color"]) + "}"
    out = []
    groups = lines_of(words, per_line)
    for i, group in enumerate(groups):
        after = groups[i + 1][0]["start"] if i + 1 < len(groups) else float("inf")
        for j, w in enumerate(group):
            # never past the next word or line: two on screen at once push each other out of place
            limit = group[j + 1]["start"] if j + 1 < len(group) else after
            end = limit if j + 1 < len(group) else min(w["end"], after)
            text = " ".join((yellow if k == j else white) + clean(g["word"]).upper() for k, g in enumerate(group))
            out.append(event(offset + w["start"], offset + max(end, min(w["start"] + 0.05, limit)), "Caption", text))
    return "".join(out)
