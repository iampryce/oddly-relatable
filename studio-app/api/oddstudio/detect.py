"""Finding moments worth clipping, from what can be measured: the words and their timing, how loud it gets, and how the
picture changes. No model is called, so it costs nothing and it does not understand the scene: it points at passages, and
the owner (or Claude, reading the transcript) judges them.

A moment always starts and ends where speech or a shot does, never at a fixed interval.
"""
from __future__ import annotations

import math
import re
import statistics

from . import audio_events

LENGTHS = ((15, 30), (30, 45), (45, 60), (60, 90))
EACH = 3                  # suggestions per length, at most
OVERLAP = 0.2             # two suggestions may share this much of the shorter one
SILENT_GAP = 6.0          # a longer stretch without words is judged by picture and sound
SILENT_PIECE = 8.0
TALKING = 1.0             # words a second: where people talk this much, quick cuts are a conversation, not action

KINDS = {"funny": "Funny moment", "argument": "Argument", "emotional": "Emotional moment", "romantic": "Romantic moment",
         "dramatic": "Dramatic moment", "reaction": "Strong reaction", "memorable": "Memorable line",
         "action": "Action", "talk": "Standalone passage"}


def _words(text: str) -> re.Pattern:
    return re.compile(rf"\b({text})\b", re.I)


CUES = {
    "funny": _words(r"ha(ha)+|lol|funny|joke|joking|kidding|hilarious|laugh(ed|ing)?|crazy|ridiculous|are you serious|abeg|wahala"),
    "argument": _words(r"never|always|shut up|how dare|liar|lied|lying|your fault|why would you|why did you|fight|stupid|"
                       r"enough|get out|excuse me|you people|don'?t you|what do you mean"),
    "emotional": _words(r"sorry|cry(ing)?|cried|miss you|hurt|afraid|scared|alone|mother|mum|mom|father|dad|died|death|"
                        r"forgive|heart|tears|proud|thank you"),
    "romantic": _words(r"love|loved|marry|married|wedding|kiss(ed)?|beautiful|darling|sweetheart|baby|relationship|"
                       r"boyfriend|girlfriend|husband|wife|date"),
    "dramatic": _words(r"truth|secret|pregnant|kill(ed)?|dead|gun|police|betray(ed)?|leave|leaving|divorce|over|"
                       r"nobody knows|listen to me|swear|promise|revenge"),
    "memorable": _words(r"the thing is|remember|nobody|everybody|the truth is|let me tell you|the best|the worst|"
                        r"in my life|rule number|lesson"),
}


def _between(series: list[float], step: float, start: float, end: float) -> list[float]:
    return series[int(start / step):max(int(math.ceil(end / step)), int(start / step) + 1)]


def units(sentences: list[dict], cuts: list[float], duration: float) -> list[dict]:
    """The pieces moments are built from: sentences, and for long stretches without words, shots."""
    out, at = [], 0.0
    for s in [*sentences, {"start": duration, "end": duration, "text": ""}]:
        if s["start"] - at >= SILENT_GAP:
            edges = [at] + [c for c in cuts if at + 1 < c < s["start"] - 1] + [s["start"]]
            a = edges[0]
            for i, b in enumerate(edges[1:], 1):
                if b - a >= SILENT_PIECE / 2 or i == len(edges) - 1:
                    pieces = max(1, math.ceil((b - a) / SILENT_PIECE))
                    size = (b - a) / pieces
                    out += [{"start": round(a + n * size, 2), "end": round(a + (n + 1) * size, 2), "text": ""} for n in range(pieces)]
                    a = b
        if s["text"]:
            out.append(dict(s))
        at = max(at, s["end"])
    return out


def measure(pieces: list[dict], signals: dict) -> None:
    """Adds to each piece what stands out about it."""
    loud, step = signals.get("loud") or [], signals.get("loud_step", 0.5)
    motion, cuts = signals.get("motion") or [], signals.get("cuts") or []
    audio = signals.get("audio") or {}
    level = statistics.median(loud) if loud else -30.0
    moving = statistics.median(motion) if motion else 0.0
    for n, u in enumerate(pieces):
        text, length = u["text"], max(u["end"] - u["start"], 0.5)
        score = {k: float(len(p.findall(text))) for k, p in CUES.items()} if text else {k: 0.0 for k in CUES}
        notes = []
        questions, shouts = text.count("?"), text.count("!")
        score["argument"] += 0.6 * questions + 0.4 * shouts
        score["dramatic"] += 0.3 * shouts
        quick = n and text and pieces[n - 1]["text"] and u["start"] - pieces[n - 1]["end"] < 0.25
        if quick and length < 3:
            score["argument"] += 0.3
        pause = u["start"] - (pieces[n - 1]["end"] if n else 0.0)
        if pause >= 1.2 and text:
            score["dramatic"] += 0.4
        after = _between(loud, step, u["start"], u["end"] + 1.5)
        peak = max(after) - level if after else 0.0
        score["reaction"] = max(0.0, (peak - 6) / 4)
        if peak >= 8:
            notes.append(("loud", round(u["start"], 1), round(peak)))
        movement = _between(motion, 1.0, u["start"], u["end"])
        busy = (statistics.fmean(movement) / (moving + 1)) if movement else 0.0
        shots = sum(1 for c in cuts if u["start"] <= c < u["end"]) / length
        near = (u["start"] - 5, u["end"] + 5)
        talk = sum(len(p["text"].split()) for p in pieces[max(n - 12, 0):n + 13] if p["start"] < near[1] and p["end"] > near[0])
        score["action"] = 0.0
        if talk / (near[1] - near[0]) < TALKING:      # weighted by time, so many tiny pieces do not add up to more
            score["action"] = (min(max(0.0, busy - 1.5), 3.0) + max(0.0, shots - 0.4) * 2) * min(length / 4, 1.0)
        if score["funny"] and peak >= 6:
            score["funny"] += 0.8
        if audio:       # what the soundtrack contains: a laugh comes just after the line, so look a little past the end
            laugh, at = audio_events.strongest(audio, "laughter", u["start"], u["end"] + 2.5)
            if laugh >= 0.3:
                score["funny"] += 1.5 * laugh
                notes.append(("laughter", round(at, 1), laugh))
            cheer, at = audio_events.strongest(audio, "applause", u["start"], u["end"] + 2.0)
            if cheer >= 0.3:
                score["reaction"] += 1.2 * cheer
                notes.append(("applause", round(at, 1), cheer))
            cry, at = audio_events.strongest(audio, "crying", u["start"], u["end"])
            if cry >= 0.3:
                score["emotional"] += 1.5 * cry
                notes.append(("crying", round(at, 1), cry))
            shout, at = audio_events.strongest(audio, "shouting", u["start"], u["end"])
            if shout >= 0.4:
                score["dramatic"] += 0.6 * shout
                score["argument"] += 0.4 * shout
                notes.append(("shouting", round(at, 1), shout))
            boom, at = audio_events.strongest(audio, "impact", u["start"], u["end"])
            if boom >= 0.3:
                score["dramatic"] += 0.8 * boom
                notes.append(("impact", round(at, 1), boom))
        u.update(score=score, questions=questions, peak=peak, notes=notes)


def overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Shared seconds as a share of the shorter passage."""
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return max(0.0, shared) / max(min(a[1] - a[0], b[1] - b[0]), 0.1)


def _windows(pieces: list[dict], lengths) -> list[tuple]:
    shortest, longest = min(a for a, _ in lengths), max(b for _, b in lengths)
    out = []
    for i, first in enumerate(pieces):
        total, silent = 0.0, 0.0
        for j in range(i, len(pieces)):
            last = pieces[j]
            total += sum(last["score"].values())
            if not last["text"] and last["score"]["action"] < 0.3 and last["score"]["reaction"] < 0.3:
                silent += last["end"] - last["start"]
            length = last["end"] - first["start"]
            if length > longest:
                break
            if length < shortest:
                continue
            bucket = next((n for n, (a, b) in enumerate(lengths) if a <= length <= b), None)
            if bucket is None:
                continue
            value = total / math.sqrt(length / 15)
            if i == 0 or first["start"] - pieces[i - 1]["end"] >= 0.6:
                value += 0.5                                    # a clean opening
            if first["questions"] or first["score"]["memorable"] or first["score"]["dramatic"] >= 1:
                value += 0.8                                    # a line that makes someone want the rest
            if last["text"].endswith((".", "!", "?")) and (j + 1 >= len(pieces) or pieces[j + 1]["start"] - last["end"] >= 0.5):
                value += 0.5                                    # it lands before a breath
            value -= 4 * silent / length
            out.append((value, bucket, i, j))
    return sorted(out, key=lambda w: (-w[0], w[2], w[3]))


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def describe(pieces: list[dict]) -> dict:
    totals = {k: sum(p["score"][k] for p in pieces) for k in pieces[0]["score"]}
    kind = max(totals, key=totals.get)
    if totals[kind] < 0.8:
        kind = "talk"
    spoken = [p for p in pieces if p["text"]]
    why = []
    questions = sum(p["questions"] for p in spoken)
    if questions >= 2:
        why.append(f"{questions} questions")
    cue = CUES.get(kind)
    if cue:
        found = list(dict.fromkeys(m.group(0).lower() for p in spoken for m in cue.finditer(p["text"])))[:4]
        if found:
            why.append("words like " + ", ".join(f"“{w}”" for w in found))
    loud = max((n for p in pieces for n in p["notes"] if n[0] == "loud"), key=lambda n: n[2], default=None)
    if loud:
        why.append(f"the sound jumps at {_clock(loud[1])}")
    for name in ("laughter", "applause", "crying", "shouting", "impact"):
        heard = max((n for p in pieces for n in p["notes"] if n[0] == name), key=lambda n: n[2], default=None)
        if heard:
            why.append(f"{audio_events.LABELS[name]} heard at {_clock(heard[1])}")
    if kind == "action":
        why.append("a lot of movement and quick cuts, little talk")
    if not why:
        why.append("a complete passage; nothing in the sound or words stands out strongly")
    best = max(spoken, key=lambda p: sum(p["score"].values()), default=None)
    title = best["text"][:80].rstrip(" ,.") if best else f"{KINDS[kind]} at {_clock(pieces[0]['start'])}"
    opens = f" opening on “{spoken[0]['text'][:90]}”" if spoken else " without dialogue"
    return {"kind": kind, "title": title, "description": f"{KINDS[kind]}{opens}",
            "reason": "; ".join(why)[0].upper() + "; ".join(why)[1:],
            "transcript": " ".join(p["text"] for p in spoken)[:2000]}


def find(sentences: list[dict], signals: dict, duration: float, *, lengths=LENGTHS, taken: list[tuple[float, float]] = (),
         each: int = EACH) -> list[dict]:
    """The strongest passages of each length that do not repeat one another or anything in `taken`."""
    pieces = units(sentences, signals.get("cuts") or [], duration)
    if not pieces:
        return []
    measure(pieces, signals)
    used, quota, out = list(taken), [each] * len(lengths), []
    for value, bucket, i, j in _windows(pieces, lengths):
        if not quota[bucket]:
            continue
        span = (pieces[i]["start"], pieces[j]["end"])
        if any(overlap(span, other) > OVERLAP for other in used):
            continue
        used.append(span)
        quota[bucket] -= 1
        out.append({"start": span[0], "end": span[1], "score": round(value, 2), **describe(pieces[i:j + 1])})
        if not any(quota):
            break
    return sorted(out, key=lambda m: m["start"])
