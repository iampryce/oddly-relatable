"""Voiced Skit "From video": read ChatGPT's pasted answer into shots with plain code (no AI call, no network), and the
shot-list flags. Plan: docs/voiced-from-video-plan-v2.md.

The answer may be a Markdown table, "Shot 01" headings with labelled lines, or both; prompts may sit in code fences.
Rules: the text of every field is kept exactly as written (only the surrounding whitespace of a value is dropped);
nothing is guessed, rewritten or shortened. Whatever cannot be placed is returned as a flag with its raw text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------- labels
# A label (lower case, no punctuation) -> the shot field it fills. Anything else labelled inside a shot is kept verbatim
# in the shot's `extra` details (shown on the card), never dropped and never guessed into a field.
LABELS = {
    "shot": "number", "shot no": "number", "shot number": "number", "no": "number", "nr": "number", "#": "number",
    "image prompt": "image_prompt", "picture prompt": "image_prompt", "start frame prompt": "image_prompt",
    "start image prompt": "image_prompt", "still prompt": "image_prompt",
    "video prompt": "video_prompt", "clip prompt": "video_prompt", "animation prompt": "video_prompt",
    "motion prompt": "video_prompt", "grok prompt": "video_prompt", "image to video prompt": "video_prompt",
    "spoken line": "line", "line": "line", "dialogue": "line", "dialog": "line", "spoken text": "line", "voice line": "line",
    "who speaks": "speaker", "speaker": "speaker", "who": "speaker", "speaking": "speaker",
    "characters": "characters", "character": "characters", "cast": "characters", "on screen": "characters",
    "set": "set", "location": "set", "setting": "set", "background": "set",
    "references": "refs", "reference": "refs", "refs": "refs", "reference images": "refs", "reference pictures": "refs",
    "time": "time", "timing": "time", "timecode": "time", "time range": "time", "start end": "time",
    "start": "start", "start time": "start", "end": "end", "end time": "end",
    "length": "length", "duration": "length", "seconds": "length", "length s": "length", "secs": "length",
    # acting breakdown (2026-12-13): optional, stored verbatim
    "audio moment": "audio_moment", "audio": "audio_moment", "audio beat": "audio_moment", "voice moment": "audio_moment",
    "acting table": "acting_table", "acting breakdown": "acting_table", "acting": "acting_table", "acting beats": "acting_table",
    "starting expression": "start_expression", "start expression": "start_expression", "opening expression": "start_expression",
    "expression at start": "start_expression",
    "primary action": "primary_action", "main action": "primary_action",
    "secondary action": "secondary_action",
    "listener reaction": "listener_reaction", "listener reacts": "listener_reaction",
    "reaction of the listener": "listener_reaction",
}
ACTING_FIELDS = ("audio_moment", "acting_table", "start_expression", "primary_action", "secondary_action", "listener_reaction")
TEXT_FIELDS = ("speaker", "line", "image_prompt", "video_prompt", *ACTING_FIELDS)
# ChatGPT's own "Notes:" go to the shot's other details (extra): the shot's `notes` field is the owner's, never overwritten by a paste.
EXTRA_NAME = {"characters": "Characters", "set": "Set"}
NO_REF = {"", "none", "no", "n/a", "na", "-", "—", "–", "nobody", "no one"}

LABEL_RE = re.compile(
    r"^\s*(?:[-*•]\s+|\d+[.)]\s+)?(?:\*\*|__)?\s*(?P<label>[A-Za-z#][A-Za-z0-9 /()'’#.-]{0,40}?)\s*(?:\*\*|__)?\s*[:：]\s*(?:\*\*|__)?\s?(?P<value>.*)$")
HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:[-*]\s+)?(?:\*\*|__)?\s*shot\s*(?:no\.?|number|#)?\s*(?P<num>\d+[A-Za-z]?)(?![\w])\s*(?:\*\*|__)?(?P<rest>.*)$",
    re.IGNORECASE)
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TIME_TOKEN = r"(?:\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?|\d+(?:\.\d+)?)"
RANGE_RE = re.compile(rf"(?P<a>{TIME_TOKEN})\s*(?:s|sec|secs|seconds)?\s*(?:-|–|—|to)\s*(?P<b>{TIME_TOKEN})\s*(?:s|sec|secs|seconds)?")
SECONDS_RE = re.compile(rf"^\s*(?P<v>{TIME_TOKEN})\s*(?:s|sec|secs|second|seconds)?\.?\s*$", re.IGNORECASE)


# Web-research noise ChatGPT sometimes leaves in an answer: whole lines that are only a markdown image or link, a bare URL
# or image URL, a favicon, an "[image]" marker or a citation. They are left out (never part of a field) and listed in one
# flag with their raw text, so nothing disappears silently. Text inside a code fence is never touched.
_URL = r"<?https?://\S+>?"
NOISE_RES = [
    re.compile(r"^\s*(?:[-*•]\s+)?!\[[^\]]*\]\([^)]*\)\s*$"),                                      # ![alt](src)
    re.compile(r"^\s*(?:[-*•]\s+)?\[[^\]]*\]\(\s*" + _URL + r"\s*(?:\"[^\"]*\")?\)\s*[.,;]?\s*$"),   # [title](url)
    re.compile(r"^\s*(?:[-*•]\s+)?" + _URL + r"\s*$"),                                              # a bare URL
    re.compile(r"https?://\S+\.(?:png|jpe?g|gif|webp|svg|ico|avif)(?:\?\S*)?\)?\s*$", re.IGNORECASE),  # ends in an image URL
    re.compile(r"favicon", re.IGNORECASE),
    re.compile(r"^\s*\[(?:image|img|photo|picture)(?:\s*\d+)?\]\s*$", re.IGNORECASE),                 # [image]
    re.compile(r"^\s*\[\^?\d+\]:?\s+\S"),                                                             # [1] / [^1]: source
    re.compile(r"^\s*(?:【[^】]*】\s*)+$"),                                                           # 【12†source】
    re.compile(r"^\s*(?:\ue200)?cite(?:\ue202)?turn\d+\w*"),                                          # citeturn0search1
    re.compile(r"^\s*\(?(?:source|sources|citation|citations)\s*[:)]", re.IGNORECASE),
]


def is_noise(line: str) -> bool:
    return bool(line.strip()) and any(r.search(line) for r in NOISE_RES)


def _norm_label(label: str) -> str:
    s = re.sub(r"\([^)]*\)", " ", label.lower())          # "Image prompt (start frame)" -> "image prompt"
    s = re.sub(r"[^a-z0-9#]+", " ", s).strip()
    return s


def field_for(label: str) -> str | None:
    return LABELS.get(_norm_label(label))


def to_seconds(token: str) -> float:
    parts = token.split(":")
    v = 0.0
    for p in parts:
        v = v * 60 + float(p)
    return round(v, 3)


def parse_range(text: str) -> tuple[float, float] | None:
    m = RANGE_RE.search(text or "")
    if not m:
        return None
    return to_seconds(m.group("a")), to_seconds(m.group("b"))


def parse_seconds(text: str) -> float | None:
    m = SECONDS_RE.match(text or "")
    return to_seconds(m.group("v")) if m else None


def split_names(text: str) -> list[str]:
    """'Kay, Rob and Kitchen' -> ['Kay', 'Rob', 'Kitchen'] (the names themselves are kept as written)."""
    out = []
    for part in re.split(r"\s*(?:,|;|\band\b|&|\+)\s*", text or ""):
        p = part.strip().strip("*_`").strip()
        if p.lower() not in NO_REF:
            out.append(p)
    return out


# ---------------------------------------------------------------- result
@dataclass
class ParsedShot:
    number: int
    fields: dict = field(default_factory=dict)      # only what this paste states (absent fields are left alone on merge)
    extra: dict = field(default_factory=dict)       # other labelled details, verbatim
    raw: str = ""


@dataclass
class Parsed:
    shots: list = field(default_factory=list)
    flags: list = field(default_factory=list)       # {"kind", "message", "raw"}

    def flag(self, kind: str, message: str, raw: str) -> None:
        self.flags.append({"kind": kind, "message": message, "raw": raw})


class _Shot:
    def __init__(self, number: int | None, heading: str, raw_num: str):
        self.number, self.raw_num = number, raw_num
        self.fields: dict = {}
        self.extra: dict = {}
        self.lines: list[str] = [heading]
        self.names: dict[str, str] = {}           # characters / set / refs raw text
        self.unplaced: list[str] = []
        self.time_text: dict[str, str] = {}


def _set(shot: _Shot, fname: str, value: str, label: str, out: Parsed) -> None:
    if fname == "number":
        return
    if fname in ("characters", "set", "refs"):
        shot.names[fname] = value
        if fname in EXTRA_NAME:
            shot.extra[EXTRA_NAME[fname]] = value
        return
    if fname in ("time", "start", "end", "length"):
        shot.time_text[fname] = value
        return
    if fname in shot.fields:
        out.flag("twice", f"Shot {shot.raw_num}: '{label}' appears twice; the first one is used, the second is shown here.", value)
        return
    shot.fields[fname] = value


def _finish(shot: _Shot, out: Parsed) -> ParsedShot | None:
    raw = "\n".join(shot.lines).strip("\n")
    for text in shot.unplaced:
        out.flag("unplaced", f"Shot {shot.raw_num}: this text has no label, so it was not placed.", text)
    if shot.number is None:
        out.flag("number", f"'Shot {shot.raw_num}' is not a plain shot number (1, 2, 3 …). Ask ChatGPT to number the shots 1, 2, 3; "
                           "nothing from this shot was used.", raw)
        return None
    f = shot.fields
    # times: a range (heading or Time), Start/End, Length
    t = shot.time_text
    rng = None
    if "time" in t:
        rng = parse_range(t["time"])
        if rng is None:
            out.flag("time", f"Shot {shot.number}: the time '{t['time']}' could not be read (expected e.g. 0:03–0:06).", t["time"])
    if rng is None and ("start" in t or "end" in t):
        a = parse_seconds(t.get("start", "")) if "start" in t else None
        b = parse_seconds(t.get("end", "")) if "end" in t else None
        for k, v in (("start", a), ("end", b)):
            if k in t and v is None:
                out.flag("time", f"Shot {shot.number}: the {k} time '{t[k]}' could not be read.", t[k])
        if a is not None and b is not None:
            rng = (a, b)
    if rng is not None:
        if rng[1] <= rng[0]:
            out.flag("time", f"Shot {shot.number}: the end time is not after the start time.", t.get("time") or f"{t.get('start')} – {t.get('end')}")
        else:
            f["start_s"], f["end_s"] = rng
            f["seconds"] = round(rng[1] - rng[0], 3)
    if "length" in t:
        ln = parse_seconds(t["length"])
        if ln is None:
            out.flag("time", f"Shot {shot.number}: the length '{t['length']}' could not be read.", t["length"])
        elif "seconds" in f and abs(ln - f["seconds"]) > 0.05:
            out.flag("time", f"Shot {shot.number}: the length ({t['length']}) does not match the times "
                             f"({f['start_s']:g}–{f['end_s']:g} s). The times are used; ask ChatGPT which is right.", t["length"])
        elif "seconds" not in f:
            f["seconds"] = ln
    # references in order: an explicit list wins; otherwise the characters, then the set
    if "refs" in shot.names:
        f["refs"] = split_names(shot.names["refs"])
    elif "characters" in shot.names or "set" in shot.names:
        f["refs"] = split_names(shot.names.get("characters", "")) + split_names(shot.names.get("set", ""))
    return ParsedShot(number=shot.number, fields=f, extra=shot.extra, raw=raw)


def _cells(row: str) -> list[str]:
    s = row.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def _is_separator(row: str) -> bool:
    return bool(re.fullmatch(r"\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*", row))


def _table(rows: list[str], out: Parsed, shots: list) -> None:
    raw_table = "\n".join(rows)
    if len(rows) < 2 or not _is_separator(rows[1]):
        out.flag("table", "A table without a header row was not used.", raw_table)
        return
    header = _cells(rows[0])
    cols = [field_for(h) if h else None for h in header]
    if "number" not in cols:
        out.flag("table", "This table has no 'Shot' column, so its rows could not be matched to shots.", raw_table)
        return
    for row in rows[2:]:
        if _is_separator(row):
            continue
        cells = _cells(row)
        if len(cells) != len(header):
            out.flag("table", f"A table row has {len(cells)} cells but the header has {len(header)}; it was not used.", row)
            continue
        num_text = cells[cols.index("number")]
        m = re.fullmatch(r"(?:shot\s*)?0*(\d+)", num_text.strip().strip("*_"), re.IGNORECASE)
        sh = _Shot(int(m.group(1)) if m else None, row, num_text)
        sh.lines = [row]
        for h, fname, value in zip(header, cols, cells):
            if fname is None:
                if value:
                    sh.extra[h or "Column"] = value
            elif value:
                _set(sh, fname, value, h, out)
        p = _finish(sh, out)
        if p:
            shots.append(p)


def parse_answer(text: str) -> Parsed:
    """ChatGPT's answer -> shots (only the fields it states) and flags. Never raises on odd input."""
    out = Parsed()
    shots: list[ParsedShot] = []
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cur: _Shot | None = None
    outside: list[str] = []
    pending: tuple[str, str] | None = None        # (field, label) waiting for a value on the next lines
    block: list[str] = []                         # lines of a multi-line value without a fence
    i = 0

    def close_block():
        nonlocal pending, block
        if pending and cur is not None:
            value = "\n".join(block).strip("\n")
            if value.strip():
                _set(cur, pending[0], value.strip(), pending[1], out)
            else:
                out.flag("empty", f"Shot {cur.raw_num}: '{pending[1]}' has no text.", pending[1] + ":")
        pending, block = None, []

    def flush_outside():
        text_out = "\n".join(outside).strip("\n")
        if text_out.strip():
            out.flag("outside", "Text outside any shot was not used.", text_out)
        outside.clear()

    noise: list[str] = []
    while i < len(lines):
        line = lines[i]
        if is_noise(line) and not FENCE_RE.match(line):
            noise.append(line.strip())
            i += 1
            continue
        # a table (consecutive lines starting with '|')
        if line.lstrip().startswith("|") and pending is None:
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            if cur is not None:
                p = _finish(cur, out); cur = None
                if p:
                    shots.append(p)
            flush_outside()
            _table(rows, out, shots)
            continue
        # a fenced block: the value of the pending label (verbatim), or unplaced text
        if FENCE_RE.match(line):
            fence = FENCE_RE.match(line).group(1)
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                body.append(lines[i])
                i += 1
            i += 1   # the closing fence (or the end)
            value = "\n".join(body).strip("\n")
            if cur is not None and pending is not None and not "\n".join(block).strip():
                _set(cur, pending[0], value.strip(), pending[1], out)
                pending, block = None, []
            elif cur is not None:
                close_block()
                if value.strip():
                    cur.unplaced.append(value)
                cur.lines.extend([line, *body, fence])
                continue
            else:
                if value.strip():
                    outside.append(value)
            if cur is not None:
                cur.lines.extend([line, *body, fence])
            continue
        h = HEADING_RE.match(line)
        if h:
            close_block()
            if cur is not None:
                p = _finish(cur, out)
                if p:
                    shots.append(p)
            flush_outside()
            num = h.group("num")
            cur = _Shot(int(num) if num.isdigit() else None, line, num.lstrip("0") or num)
            rest = h.group("rest").strip()
            rest_clean = re.sub(r"^[\s:–—.)(*_-]+|[\s:–—.)(*_-]+$", "", rest)
            if rest_clean:
                rng = parse_range(rest_clean)
                if rng is not None:
                    cur.time_text["time"] = rest_clean
                    left = RANGE_RE.sub("", rest_clean)
                    left = re.sub(r"^[\s:–—.)(*_-]+|[\s:–—.)(*_-]+$", "", left)
                    if left:
                        cur.extra["Heading"] = left
                elif re.search(r"\d", rest_clean) and re.search(r"\b(s|sec|seconds)\b|:\d\d", rest_clean):
                    cur.time_text["time"] = rest_clean            # looks like a time but cannot be read: flagged in _finish
                else:
                    cur.extra["Heading"] = rest_clean
            i += 1
            continue
        if cur is None:
            outside.append(line)
            i += 1
            continue
        cur.lines.append(line)
        m = LABEL_RE.match(line)
        fname = field_for(m.group("label")) if m and len(m.group("label").split()) <= 5 else None
        if pending is not None:
            # a multi-line value goes on until a blank line, a known label or the next shot
            if not line.strip() and not "\n".join(block).strip():
                i += 1                                    # blank lines before the value starts
                continue
            if fname is not None or not line.strip():
                close_block()
                if not line.strip():
                    i += 1
                    continue
            else:
                block.append(line)
                i += 1
                continue
        if not line.strip():
            i += 1
            continue
        if m and fname is not None:
            value = m.group("value").strip()
            if value in ("", "**", "__"):
                pending, block = (fname, m.group("label").strip()), []
            else:
                _set(cur, fname, value, m.group("label").strip(), out)
        elif m and len(m.group("label").split()) <= 4 and m.group("value").strip():
            label = m.group("label").strip()
            if label in cur.extra:
                cur.extra[label] = cur.extra[label] + "\n" + m.group("value").strip()
            else:
                cur.extra[label] = m.group("value").strip()
        else:
            cur.unplaced.append(line.strip())
        i += 1
    close_block()
    if cur is not None:
        p = _finish(cur, out)
        if p:
            shots.append(p)
    flush_outside()
    if noise:
        out.flag("noise", f"{len(noise)} web-research line{'s were' if len(noise) != 1 else ' was'} left out (links, images, "
                          "favicons or citations). Everything else was read.", "\n".join(noise))
    # the same shot number twice in one paste: neither is used (never guess which one is meant)
    seen: dict[int, list[ParsedShot]] = {}
    for s in shots:
        seen.setdefault(s.number, []).append(s)
    for n, group in seen.items():
        if len(group) > 1:
            for s in group:
                out.flag("duplicate", f"Shot {n} appears {len(group)} times in this paste; none of them was used. "
                                      "Ask ChatGPT to send shot {n} once.".replace("{n}", str(n)), s.raw)
    out.shots = sorted((s for s in shots if len(seen[s.number]) == 1), key=lambda s: s.number)
    return out


# ---------------------------------------------------------------- Step 1 answer (cast and rooms)
# ChatGPT's Step 1 answer: a "who speaks and who listens" table, the cast list, one character-sheet prompt per character
# and a master-room prompt. Sections are found by their headings; values by labelled lines, a cast table or a code fence.
# Every text is kept as written; whatever cannot be placed is flagged with its raw text. Nothing is guessed.
STEP1_CHAR_LABELS = {
    "name": "name", "character": "name", "character name": "name",
    "role": "role", "part": "role", "who they are": "role",
    "headwear": "headwear", "head wear": "headwear", "hat": "headwear", "headgear": "headwear",
    "accessories": "accessories", "accessory": "accessories", "props": "accessories",
    "torso colour": "torso_colour", "torso color": "torso_colour", "torso": "torso_colour", "body colour": "torso_colour",
    "body color": "torso_colour", "shirt colour": "torso_colour", "shirt color": "torso_colour",
    "character sheet prompt": "sheet_prompt", "sheet prompt": "sheet_prompt", "prompt": "sheet_prompt",
    "image prompt": "sheet_prompt", "character prompt": "sheet_prompt",
}
STEP1_ROOM_LABELS = {"name": "name", "room": "name", "set": "name", "room name": "name",
                     "master room prompt": "sheet_prompt", "room prompt": "sheet_prompt", "prompt": "sheet_prompt",
                     "image prompt": "sheet_prompt", "set prompt": "sheet_prompt"}
STEP1_HEADING_RE = re.compile(r"^\s*(?:#{1,6}\s+(?P<h>.+?)|(?:\*\*|__)(?P<b>[^*_].*?)(?:\*\*|__)\s*:?)\s*$")


@dataclass
class Step1:
    speakers: str | None = None                     # the who-speaks-and-listens table, verbatim
    characters: list = field(default_factory=list)  # [{name, role, headwear, accessories, torso_colour, sheet_prompt}]
    rooms: list = field(default_factory=list)       # [{name, sheet_prompt}]
    flags: list = field(default_factory=list)

    def flag(self, kind: str, message: str, raw: str) -> None:
        self.flags.append({"kind": kind, "message": message, "raw": raw})

    @property
    def found(self) -> bool:
        return bool(self.characters or self.rooms or self.speakers)


def _section_kind(heading: str) -> tuple[str, str]:
    """(kind, name from the heading) for a Step 1 heading; kind '' when it is not a Step 1 section."""
    h = re.sub(r"[*_`]", "", heading).strip()
    low = h.lower()
    name = ""
    m = re.match(r"^[^:–—-]*?(?:\d+)?\s*[:–—-]\s*(?P<n>.+)$", h)
    if m:
        name = m.group("n").strip()
    if "speak" in low and ("listen" in low or "who" in low):
        return "speakers", ""
    if re.search(r"\bcast\b", low) and "sheet" not in low:
        return "cast", ""
    if "room" in low or ("set" in low.split() and "sheet" not in low):
        return "room", name
    if "character" in low:
        return "character", name
    return "", ""


def parse_step1(text: str) -> Step1:
    out = Step1()
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    sections: list[tuple[str, str, str, list[str]]] = []      # (kind, heading name, heading line, body lines)
    pre: list[str] = []
    noise: list[str] = []
    i = 0
    cur = None
    while i < len(lines):
        line = lines[i]
        if FENCE_RE.match(line):                               # a fence stays whole inside its section
            fence = FENCE_RE.match(line).group(1)
            block = [line]
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(fence):
                block.append(lines[i]); i += 1
            if i < len(lines):
                block.append(lines[i])
            i += 1
            (cur[3] if cur else pre).extend(block)
            continue
        if is_noise(line):
            noise.append(line.strip()); i += 1
            continue
        m = STEP1_HEADING_RE.match(line)
        if m:
            kind, name = _section_kind(m.group("h") or m.group("b") or "")
            if kind:
                cur = (kind, name, line, [])
                sections.append(cur)
                i += 1
                continue
        (cur[3] if cur else pre).append(line)
        i += 1
    if "\n".join(pre).strip():
        out.flag("outside", "Text before the first Step 1 heading was not used.", "\n".join(pre).strip("\n"))
    chars: dict[str, dict] = {}

    def char(name: str) -> dict:
        key = name.strip().lower()
        if key not in chars:
            chars[key] = {"name": name.strip()}
            out.characters.append(chars[key])
        return chars[key]

    def put(target: dict, f: str, value: str, who: str):
        if f in target and target[f] != value:
            out.flag("twice", f"{who}: '{f.replace('_', ' ')}' is stated twice with different text; the first is used.", value)
        else:
            target[f] = value

    for kind, hname, hline, body in sections:
        raw = "\n".join([hline, *body]).strip("\n")
        text_body = "\n".join(body).strip("\n")
        if kind == "speakers":
            if not text_body.strip():
                out.flag("empty", "The 'who speaks and listens' section is empty.", hline)
            elif out.speakers is not None:
                out.flag("twice", "A second 'who speaks and listens' section was not used.", raw)
            else:
                out.speakers = text_body
            continue
        if kind == "cast":
            rows = [l for l in body if l.lstrip().startswith("|")]
            other = [l for l in body if l.strip() and not l.lstrip().startswith("|")]
            if rows:
                if len(rows) < 2 or not _is_separator(rows[1]):
                    out.flag("table", "The cast table has no header row, so it was not used.", "\n".join(rows))
                else:
                    header = _cells(rows[0])
                    cols = [STEP1_CHAR_LABELS.get(_norm_label(h)) for h in header]
                    if "name" not in cols:
                        out.flag("table", "The cast table has no 'Name' column, so it was not used.", "\n".join(rows))
                    else:
                        for row in rows[2:]:
                            cells = _cells(row)
                            if len(cells) != len(header):
                                out.flag("table", f"A cast row has {len(cells)} cells but the header has {len(header)}; it was not used.", row)
                                continue
                            nm = cells[cols.index("name")].strip("*_ ")
                            if not nm:
                                out.flag("table", "A cast row has no name; it was not used.", row)
                                continue
                            c = char(nm)
                            for h, f, v in zip(header, cols, cells):
                                if f and f != "name" and v:
                                    put(c, f, v, nm)
                                elif not f and v:
                                    out.flag("unplaced", f"{nm}: the '{h}' column is not one the studio stores; it was not used.", v)
            if other:
                out.flag("unplaced", "These cast lines are not a table, so they were not placed (the character sheets below are used).",
                         "\n".join(other))
            continue
        # a character or a room: labelled lines, and the prompt in a fence or after a "Prompt:" label
        labels = STEP1_CHAR_LABELS if kind == "character" else STEP1_ROOM_LABELS
        target: dict = {}
        unplaced: list[str] = []
        fences = sum(1 for l in body if FENCE_RE.match(l)) // 2 or sum(1 for l in body if FENCE_RE.match(l))
        fence_for: str | None = None                 # the label right before a fence (its value is the fence)
        j = 0
        while j < len(body):
            line = body[j]
            if FENCE_RE.match(line):
                fence = FENCE_RE.match(line).group(1)
                k = j + 1
                inner = []
                while k < len(body) and not body[k].strip().startswith(fence):
                    inner.append(body[k]); k += 1
                value = "\n".join(inner).strip("\n").strip()
                f = fence_for or ("sheet_prompt" if fences == 1 else None)   # an unlabelled fence only when it is the only one
                fence_for = None
                if f and value:
                    put(target, f, value, hname or ("Master room" if kind == "room" else "A character"))
                elif value:
                    unplaced.append("\n".join(inner))
                j = k + 1
                continue
            lm = LABEL_RE.match(line)
            f = labels.get(_norm_label(lm.group("label"))) if lm else None
            if f:
                value = lm.group("value").strip()
                if not value:                                       # the value on the next lines (until a blank line or label)
                    k = j + 1
                    while k < len(body) and not body[k].strip():
                        k += 1
                    if k < len(body) and FENCE_RE.match(body[k]):
                        j = k
                        fence_for = f
                        continue
                    vals = []
                    while k < len(body) and body[k].strip() and not (LABEL_RE.match(body[k]) and labels.get(_norm_label(LABEL_RE.match(body[k]).group("label")))):
                        vals.append(body[k]); k += 1
                    value = "\n".join(vals).strip()
                    j = k
                else:
                    j += 1
                if value:
                    put(target, f, value, hname or ("Master room" if kind == "room" else "A character"))
                continue
            if line.strip():
                unplaced.append(line.strip())
            j += 1
        name = target.pop("name", "") or hname
        if kind == "room" and not name:
            name = "Master room"
        if not name:
            out.flag("unplaced", "A character section has no name, so it was not used.", raw)
            continue
        if unplaced:
            out.flag("unplaced", f"{name}: these lines have no label the studio stores, so they were not placed.", "\n".join(unplaced))
        if kind == "character":
            c = char(name)
            for f, v in target.items():
                put(c, f, v, name)
        else:
            out.rooms.append({"name": name, **target})
    if noise:
        out.flag("noise", f"{len(noise)} web-research line{'s were' if len(noise) != 1 else ' was'} left out (links, images, "
                          "favicons or citations). Everything else was read.", "\n".join(noise))
    return out


# ---------------------------------------------------------------- flags on the shot list
WPS_MAX = 2.5
NO_SPEECH = {"", "none", "no line", "no dialogue", "no spoken line", "silence", "silent", "n a", "nothing", "no lines"}


def spoken_words(line: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)*", line or "")


def has_speech(line: str) -> bool:
    return " ".join(spoken_words(line)).lower() not in NO_SPEECH


def shot_flags(shots: list[dict], ref_names_with_picture: set[str]) -> dict[int, list[dict]]:
    """shots: [{number, line, seconds, image_prompt, video_prompt, refs}] (active shots). Returns number -> flags."""
    flags: dict[int, list[dict]] = {s["number"]: [] for s in shots}
    by_line: dict[str, list[int]] = {}
    pictures = {n.strip().lower() for n in ref_names_with_picture}
    for s in shots:
        n, line = s["number"], s.get("line") or ""
        if has_speech(line):
            words = spoken_words(line)
            secs = s.get("seconds")
            if secs:
                wps = len(words) / secs
                if wps > WPS_MAX + 1e-9:
                    flags[n].append({"kind": "fast", "message": f"The line is too fast for the shot: {len(words)} words in {secs:g} s "
                                     f"({wps:.1f} a second; at most {WPS_MAX:g}). Ask ChatGPT for a shorter line or a longer shot."})
            else:
                flags[n].append({"kind": "no_time", "message": "This shot has no time, so the speed of its line cannot be checked."})
            by_line.setdefault(" ".join(words).lower(), []).append(n)
        if not (s.get("image_prompt") or "").strip():
            flags[n].append({"kind": "no_image_prompt", "message": "No image prompt yet: ask ChatGPT for it."})
        if not (s.get("video_prompt") or "").strip():
            flags[n].append({"kind": "no_video_prompt", "message": "No video prompt yet: ask ChatGPT for it."})
        for name in s.get("refs") or []:
            if name.strip().lower() not in pictures:
                flags[n].append({"kind": "no_picture", "message": f"{name} has no picture yet: add it on the References page.",
                                 "name": name})
    for numbers in by_line.values():
        if len(numbers) > 1:
            for n in numbers:
                others = ", ".join(str(o) for o in numbers if o != n)
                flags[n].append({"kind": "same_line", "message": f"The same line is also in shot {others}. Ask ChatGPT whether that is meant."})
    return flags


# ---------------------------------------------------------------- statuses
STATUS_TEXT = {
    "todo": "To do: add the picture",
    "image_ready": "Image ready: add the clip",
    "clip_ready": "Clip ready: check it, then Looks good or Redo",
    "approved": "Approved",
    "redo": "Redo: send the correction to ChatGPT, then add the new file",
}
STATUS_LABEL = {"todo": "To do", "image_ready": "Image ready", "clip_ready": "Clip ready", "approved": "Approved", "redo": "Redo"}


def file_status(image: dict | None, clip: dict | None) -> str:
    """The status from the attached files alone (never Approved: only the owner's click approves)."""
    return "clip_ready" if clip else "image_ready" if image else "todo"


# ---------------------------------------------------------------- M4a: the two locked prompt prefixes (warnings only)
# The owner's exact sentences (decision 6, 2026-12-13). Migration 0031 stores them as version 1 of the shared texts
# image_prefix and video_prefix; these copies seed a database made without the migration (tests). Never prepended to a
# prompt and never used to change one.
PREFIXES = {
    "image_prefix": "One single still frame, one picture only, no panels, no borders, no storyboard.",
    "video_prefix": "Animate the supplied start frame exactly as drawn, keeping every character's design, face, colours and the room unchanged.",
}


def has_prefix_line(prompt: str, prefix: str) -> bool:
    """True when the prefix sentence is a full line of its own anywhere in the prompt (ChatGPT puts the style lock
    paragraph first, then the prefix on its own line, then the shot text). Only blank space at the two ends of a line is
    ignored; the words, case, punctuation and quotes must match exactly. The sentence inside a longer line does not count.
    A prefix of several lines must appear as the same run of whole lines."""
    want = [x.strip() for x in prefix.strip().splitlines()]
    lines = [x.strip() for x in prompt.splitlines()]
    return any(lines[i:i + len(want)] == want for i in range(len(lines) - len(want) + 1))


def prefix_warnings(image_prompt: str, video_prompt: str, image_prefix: str, video_prefix: str) -> list[str]:
    """A warning for each prompt whose prefix line is missing (see has_prefix_line). An empty prompt is not given yet, and
    an empty prefix checks nothing, so neither gets a warning. The prompts are never changed."""
    out = []
    for label, prompt, prefix in (("Image", image_prompt, image_prefix), ("Video", video_prompt, video_prefix)):
        if prompt.strip() and prefix.strip() and not has_prefix_line(prompt, prefix):
            out.append(f"{label} prompt is missing the {label.lower()} prefix line: “{prefix.strip()}”")
    return out
