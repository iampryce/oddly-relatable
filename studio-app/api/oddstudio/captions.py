"""ASS subtitles: bold phrase captions that highlight the spoken word, plus title, outro and credit text."""
from __future__ import annotations

import re
from pathlib import Path

W, H = 1080, 1920
YELLOW = r"{\c&H26E4FF&}"
WHITE = r"{\c&HFFFFFF&}"


# The DejaVu fonts come with the server image (fonts-dejavu-core); the others are bundled in oddstudio/fonts.
FONT_DIR = Path(__file__).parent / "fonts"      # bundled, all under the SIL Open Font Licence (see fonts/licenses)
ASS = f"fontsdir={FONT_DIR}"                    # added to every `ass=` filter so the bundled fonts are found wherever FFmpeg runs
FONTS = {"sans": "DejaVu Sans", "serif": "DejaVu Serif", "mono": "DejaVu Sans Mono",
         "poppins": "Poppins", "anton": "Anton", "bebas": "Bebas Neue", "archivo": "Archivo Black", "bangers": "Bangers",
         "typewriter": "Courier Prime"}
# position: how far down the picture the text starts (0 top, 1 bottom). The defaults keep clear of the buttons and
# descriptions that TikTok, Reels and Shorts lay over the edges.
LOOKS = {"top": {"font": "sans", "size": 50, "color": "#FFFFFF", "position": 0.12},
         "subtitles": {"font": "sans", "size": 54, "color": "#FFFFFF", "highlight": "#FFE426", "position": 0.66}}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


ALIGNS = ("left", "center", "right")
SIZES, POSITIONS = (36, 140), (0.02, 0.85)
OUTLINES, BAND_GAPS = (0, 12), (0, 300)


def overrides(kind: str, chosen) -> dict:
    """Only the values that were chosen and are safe. What is not here is inherited."""
    out, chosen = {}, chosen if isinstance(chosen, dict) else {}
    if chosen.get("font") in FONTS:
        out["font"] = chosen["font"]
    colours = ("color", "outline_color", "background") + (("highlight",) if kind == "subtitles" else ())
    for k in colours:
        if HEX.fullmatch(str(chosen.get(k, ""))):
            out[k] = str(chosen[k]).upper()
    if chosen.get("background") == "none":       # says so, against an inherited background
        out["background"] = "none"
    for k, (low, high), kind_ in (("size", SIZES, int), ("position", POSITIONS, float), ("outline", OUTLINES, int),
                                  ("band_gap", BAND_GAPS, int), ("background_opacity", (0.0, 1.0), float), ("margin", (0, 400), int)):
        try:
            out[k] = kind_(min(max(float(chosen[k]), low), high))
        except (KeyError, TypeError, ValueError, OverflowError):
            pass
    if chosen.get("align") in ALIGNS:
        out["align"] = chosen["align"]
    return out


def default_style(saved: dict | None) -> dict:
    """The look new clips start with: what the owner saved, made safe, for each kind."""
    saved = saved if isinstance(saved, dict) else {}
    return {kind: overrides(kind, saved.get(kind)) for kind in LOOKS}


def look(kind: str, chosen) -> dict:
    """A complete, safe look from whatever was chosen."""
    return {**LOOKS[kind], **overrides(kind, chosen)}


def resolve(kind: str, looks: dict | None, height: int = H, band: int = 0, own: dict | None = None) -> dict:
    """How one piece of text is drawn. `kind` is "overlay" (a clip's top text), "headline" or "subtitles". The video's
    own styles go over the built-in ones, and the element's own (`own`) over those. `band` is the black strip above a
    square picture: top text then sits wholly inside it."""
    looks = looks or {}
    base = "subtitles" if kind == "subtitles" else "top"
    if base == "subtitles":
        out = {"size": 82, "outline": 7, "from": "bottom", "mv": round(520 * height / H), "highlight": "#FFE426"}
    else:
        out = {"size": 68, "outline": 6, "from": "top", "mv": round(420 * height / H)}
    out.update(font="sans", color="#FFFFFF", outline_color="#101010", shadow=2, align="center", background="none",
               background_opacity=0.6, margin=70)
    layers = [overrides(base, looks.get(base))]
    if kind == "headline":
        layers.append(overrides("top", looks.get("headline")))
    layers.append(overrides(base, own))
    for layer in layers:
        out.update({k: v for k, v in layer.items() if k != "position"})
        if "position" in layer:
            out.update({"from": "top", "mv": round(layer["position"] * height)})
    if band and base == "top":      # anchored to the picture's top edge and growing upwards, so it never covers it
        size = next((x["size"] for x in reversed(layers) if "size" in x), 50)
        out.update({"size": min(size, 72), "from": "bottom", "mv": height - band + out.get("band_gap", 24), "shadow": 0,
                    "margin": 60})
    return out


def style_row(name: str, s: dict) -> str:
    align = {"left": 1, "center": 2, "right": 3}[s["align"]] + (6 if s["from"] == "top" else 0)
    boxed = s["background"] != "none"
    back = "&H80000000"
    if boxed:       # ASS: alpha first, 00 is solid
        back = f"&H{round((1 - s['background_opacity']) * 255):02X}{colour(s['background'])[2:-1]}"
    return (f"Style: {name},{FONTS[s['font']]},{s['size']},{colour(s['color'])[:-1]},&H00FFFFFF,{colour(s['outline_color'])[:-1]},"
            f"{back},-1,0,0,0,100,100,0,0,{4 if boxed else 1},{s['outline']},{12 if boxed else s['shadow']},{align},"
            f"{s['margin']},{s['margin']},{s['mv']},1")


def colour(hex_: str) -> str:
    """#RRGGBB as ASS writes it."""
    return f"&H{hex_[5:7]}{hex_[3:5]}{hex_[1:3]}&"


def stamp(t: float) -> str:
    cs = max(int(round(t * 100)), 0)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean(text: str) -> str:
    """Braces and backslashes are ASS control syntax."""
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def header(width: int = W, height: int = H, looks: dict | None = None, band: int = 0, extra: list[str] = ()) -> str:
    """`band` is the height of the black strip above a square picture. `extra` are rows for elements with their own look."""
    fixed = ("Style: {name},DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},2,"
             "{align},70,70,{mv},1")
    styles = [style_row("Caption", resolve("subtitles", looks, height, band)),
              fixed.format(name="Title", size=78, outline=7, align=8, mv=round(230 * height / H)),
              style_row("Label", resolve("overlay", looks, height, band)),
              fixed.format(name="Outro", size=96, outline=8, align=5, mv=0),
              fixed.format(name="Credit", size=28, outline=2, align=1, mv=60), *extra]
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


def highlighted(words: list[dict], spoken: int, chosen: dict) -> str:
    yellow, white = "{\\c" + colour(chosen["highlight"]) + "}", "{\\c" + colour(chosen["color"]) + "}"
    return " ".join((yellow if k == spoken else white) + clean(g["word"]).upper() for k, g in enumerate(words))


def caption_events(words: list[dict], offset: float, per_line: int, chosen: dict | None = None, style: str = "Caption") -> str:
    """Heard or spoken words, a few at a time, the one being said highlighted. `chosen` is a resolved subtitle look."""
    chosen = {**resolve("subtitles", None), **(chosen or {})}
    out = []
    groups = lines_of(words, per_line)
    for i, group in enumerate(groups):
        after = groups[i + 1][0]["start"] if i + 1 < len(groups) else float("inf")
        for j, w in enumerate(group):
            # never past the next word or line: two on screen at once push each other out of place
            limit = group[j + 1]["start"] if j + 1 < len(group) else after
            end = limit if j + 1 < len(group) else min(w["end"], after)
            out.append(event(offset + w["start"], offset + max(end, min(w["start"] + 0.05, limit)), style,
                             highlighted(group, j, chosen)))
    return "".join(out)


def line_events(line: dict, offset: float, chosen: dict, style: str, until: float) -> str:
    """One line the owner wrote or timed: exactly these words on screen from its start to its end. `until` is when the
    next line begins."""
    words, end, out = line["words"], min(line["end"], until), []
    for j, w in enumerate(words):
        start = line["start"] if j == 0 else max(w["start"], line["start"])
        stop = min(words[j + 1]["start"], end) if j + 1 < len(words) else end
        if stop - start >= 0.01:
            out.append(event(offset + start, offset + stop, style, highlighted(words, j, chosen)))
    return "".join(out)
