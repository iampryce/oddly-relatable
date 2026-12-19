"""ASS subtitles: bold phrase captions that highlight the spoken word, plus title, outro and credit text."""
from __future__ import annotations

W, H = 1080, 1920
YELLOW = r"{\c&H26E4FF&}"
WHITE = r"{\c&HFFFFFF&}"


def stamp(t: float) -> str:
    cs = max(int(round(t * 100)), 0)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean(text: str) -> str:
    """Braces and backslashes are ASS control syntax."""
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def header(width: int = W, height: int = H) -> str:
    style = "Style: {name},DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},2,{align},70,70,{mv},1"
    styles = [style.format(name="Caption", size=82, outline=7, align=2, mv=round(520 * height / H)),
              style.format(name="Title", size=78, outline=7, align=8, mv=round(230 * height / H)),
              style.format(name="Label", size=68, outline=6, align=8, mv=round(420 * height / H)),
              style.format(name="Outro", size=96, outline=8, align=5, mv=0),
              style.format(name="Credit", size=28, outline=2, align=1, mv=60)]
    return ("[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
            f"PlayResX: {width}\nPlayResY: {height}\n\n[V4+ Styles]\n"
            "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
            "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            + "\n".join(styles) + "\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")


def event(start: float, end: float, style: str, text: str) -> str:
    return f"Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{text}\n"


def caption_events(words: list[dict], offset: float, per_line: int) -> str:
    out = []
    per_line = max(1, min(per_line, 6))
    groups: list[list[dict]] = []
    for w in words:      # a new line when the last is full, or after a pause
        if not groups or len(groups[-1]) >= per_line or w["start"] - groups[-1][-1]["end"] > 0.7:
            groups.append([])
        groups[-1].append(w)
    for group in groups:
        for j, w in enumerate(group):
            end = group[j + 1]["start"] if j + 1 < len(group) else w["end"]
            text = " ".join((YELLOW if k == j else WHITE) + clean(g["word"]).upper() for k, g in enumerate(group))
            out.append(event(offset + w["start"], offset + max(end, w["start"] + 0.05), "Caption", text))
    return "".join(out)
