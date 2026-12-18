"""How footage is looked for: what to type, which source to ask, what to refuse and how to order it. Plain code.

Everything here works on the words a source publishes about a clip. It has not watched anything: the picture is checked
afterwards, by looking at thumbnails (preview_candidates).
"""
from __future__ import annotations

import re

# Words that describe the request, not anything a camera could see.
STOP = set("""a about after again all also an and any are around as at be been before being between both but by can clip clips
close could create do does download during each for footage free from get had has have he her here his how i if in into is
it its just like look make me more most my need no not of off on only or other our out over own picture please real results
reuse she short show shown so some someone something story such than that the their them then there these they thing this
those through to too up use user using very video videos want was we were what when where which while who why will with
would you your options option first any each other one two three end ending scene narration tell""".split())
# Sentences that are instructions to the studio or to Claude.
INSTRUCTION = re.compile(r"(free to (re)?use|real footage only|before (any )?download|options? shown|do not|don't|please|"
                         r"\b\d+[ -]?(second|sec|s)\b|\b(9:16|16:9|1:1)\b|\bchannel\b)", re.I)

CATEGORIES = ("stock", "broll", "documentary", "educational", "historical", "archival")
# Search every configured, downloadable source for every visual category. The category describes the
# scene's purpose, not a provider allow-list: stock can illustrate fiction and archival sources can
# sometimes contain useful everyday footage. Results retain their source and rights metadata.
ALL_FOOTAGE_SOURCES = ("wikimedia", "internet_archive", "pexels", "pixabay", "coverr")
ROUTES = {category: ALL_FOOTAGE_SOURCES for category in CATEGORIES}
FALLBACK = ALL_FOOTAGE_SOURCES


def keywords(text: str) -> list[str]:
    """The words worth searching for, in order, without repeats."""
    sentences = re.split(r"(?<=[.!?;\n])\s+", text or "")
    kept = " ".join(s for s in sentences if not INSTRUCTION.search(s)) or (text or "")
    return list(dict.fromkeys(w for w in re.findall(r"[a-z0-9]+", kept.lower()) if w not in STOP and len(w) > 2))


def fallback_queries(text: str) -> list[str]:
    """Short searches from a description, for when nobody wrote a scene plan."""
    words = keywords(text)[:9]
    groups = [words[i:i + 2] for i in range(0, len(words), 2)]
    out = [" ".join(g) for g in groups if len(g) == 2]
    if not out and words:
        out = [" ".join(words[:2])]
    return out[:3]


def stem(word: str) -> str:
    """Enough to match 'welding' with 'welder' and 'volunteers' with 'volunteer'."""
    for end in ("ings", "ing", "ers", "er", "ies", "es", "ed", "s"):
        if word.endswith(end) and len(word) - len(end) >= 3:
            return word[:-len(end)] + ("y" if end == "ies" else "")
    return word


def words_of(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z0-9]+", (text or "").lower())}


# ---- safety --------------------------------------------------------------------------------------------------------

EXPLICIT = re.compile(r"\b(porn\w*|xxx|nsfw|sex|sexual(ly)?|f[\*u]ck\w*|nude|nudes|nudity|naked|erotic\w*|onlyfans|hentai|stag (film|movie)|"
                      r"blow ?job|orgasm|strip ?tease|escort service|milf|fetish|bdsm)\b", re.I)
# Slogans, movements and channels of hate or terrorism propaganda, and graphic violence. Ordinary history words
# (war, nazi, battle) are not here: documentaries use them.
EXTREME = re.compile(r"\b(zog|white power|white genocide|race war|heil hitler|sieg heil|great replacement|jared taylor|"
                     r"american renaissance|wehrwolf|jihad\w*|isis (video|execution)|al[- ]?qaeda (video|message)|"
                     r"beheading\w*|behead(ed)?|snuff|gore|massacre footage|dead bod(y|ies)|corpses?|suicide (video|footage))\b"
                     r"|(\bshoot|\bkill|\btear|\btore)\w* each other|\bkill(ing)? (jews|muslims|christians|blacks|whites)\b", re.I)


def unsafe(*texts: str) -> str:
    """Why a result must not be shown, or an empty string. Checks everything the source says about the clip."""
    text = " ".join(t for t in texts if t).replace("_", " ")
    if EXPLICIT.search(text):
        return "sexually explicit"
    if EXTREME.search(text):
        return "extremist or graphic"
    return ""


# ---- ranking -------------------------------------------------------------------------------------------------------

NEWS = re.compile(r"\b(news|president|prime minister|minister|parliament|congress(man|woman)?|senator|senate|election|campaign "
                  r"rally|press (briefing|conference)|briefing|white house|oval office|bilateral|spokesperson|remarks|statement|"
                  r"address to|interview|broadcast|voa|cgtn|xinhua|governor|mayor|protests?|protesters?)\b", re.I)
TALK = re.compile(r"\b(webinar|lecture|seminar|podcast|commission meeting|council meeting|hearing|session|panel|keynote|"
                  r"conference|presentation|vlog)\b", re.I)


def need_from_words(words: list[str]) -> dict:
    return {"subject": words[:3], "action": words[3:6], "setting": words[6:9], "shot_type": "", "category": "",
            "news_ok": False, "aspect": ""}


def rank(need: dict, *, title: str, description: str = "", tags: str = "", creator: str = "", provider: str = "",
         rights_status: str = "", duration=None, width=None, height=None) -> tuple[float, str]:
    """Visual relevance first (up to about 75), then technical fit (20), then the licence (10)."""
    head, rest = words_of(title + " " + tags), words_of(description)
    score, hits, why = 0.0, [], []
    for part, weight in (("subject", 40), ("action", 20), ("setting", 15)):
        wanted = {stem(w): w for w in keywords(" ".join(need.get(part) or []))}
        if not wanted:
            continue
        found = {k for k in wanted if k in head}
        faint = {k for k in wanted if k in rest} - found
        score += weight * min(1.0, (len(found) + 0.4 * len(faint)) / min(len(wanted), 2))
        hits += [wanted[k] for k in (*found, *faint)]
    why.append("mentions " + ", ".join(dict.fromkeys(hits)) if hits else "nothing in its text matches the scene")
    if not hits:
        score -= 60        # length, size and licence must never lift a clip that does not match over one that does
    shot = (need.get("shot_type") or "").lower().replace("-", " ")
    if shot and all(stem(w) in head | rest for w in shot.split()):
        score += 5
        why.append(shot)
    everything = f"{title} {tags} {creator} {description[:600]}"
    if not need.get("news_ok") and NEWS.search(everything):
        score -= 35
        why.append("looks like news or politics")
    if not need.get("news_ok") and TALK.search(f"{title} {tags}"):
        score -= 20
        why.append("looks like a talk or meeting recording")
    if provider in ROUTES.get(need.get("category") or "", ()):
        score += 6
    if duration:
        if 4 <= duration <= 120:
            score += 8
        elif duration > 600:
            score -= 20
        why.append(f"{duration:.0f}s")
    if (height or 0) >= 720:
        score += 6
        why.append(f"{height}p")
    if width and height and need.get("aspect"):
        wide, want_wide = width > height, need["aspect"] == "16:9"
        score += 6 if wide == want_wide else 0
    score += {"allowed": 10, "prohibited": -20}.get(rights_status, 0)
    if rights_status == "prohibited":
        why.append("licence forbids this use")
    elif rights_status == "permission_required":
        why.append("needs the creator's permission")
    return round(score, 1), "; ".join(why)


def same_clip(title: str, duration) -> tuple[str, int] | None:
    """Two listings of one video: the same name apart from labels and extension, and the same length."""
    name = re.sub(r"\.(webm|ogv|mp4|mov)$", "", title.lower())
    name = re.sub(r"\(?\b\d{3,4}p\b\)?|\(\d{6,}\)", "", name)      # another size or upload of the same video
    name = re.sub(r"\(?\b(no |without |with )?(labels?|text|captions?|subtitles?)\b\)?", "", name)
    name = re.sub(r"[^a-z0-9]+", "", name)[:60]
    return (name, round(duration)) if name and duration else None


def route(category: str, configured: set[str]) -> tuple[list[str], list[str]]:
    """(sources to ask, preferred sources that are not set up)."""
    wanted = ROUTES.get(category, FALLBACK)
    use = [k for k in wanted if k in configured]
    # Do not fall back to a single provider: that would silently narrow discovery.
    return use, [k for k in wanted if k not in configured]


def shown(candidate) -> bool:
    """Results saved before the filter existed are hidden too (never deleted)."""
    return not unsafe(candidate.title, candidate.description, candidate.creator, candidate.external_id)


# Everyday situations a description names in words no footage title uses. Stock sources need every word of a search to
# match, so these give plain searches. Only for acted or illustrative footage, never for documentaries.
SITUATIONS = (
    (re.compile(r"\b(gist\w*|gossip\w*|chit[- ]?chat\w*)\b", re.I),
     ["friends"], ["gossiping", "talking", "chatting"], ["friends talking", "gossiping", "friends"]),
    (re.compile(r"\b(argu\w*|quarrel\w*|fight(ing|s)?|shout(ing|s)?|yell\w*)\b", re.I),
     ["angry", "argument"], ["arguing", "fighting", "shouting"], ["angry", "people arguing", "upset woman"]),
    (re.compile(r"\b(relationship\w*|couples?|girlfriend|boyfriend|husband|wife|marriage|dating|break[- ]?up)\b", re.I),
     ["couple"], ["talking"], ["couple talking", "couple"]),
)


def situation(text: str) -> dict:
    """Subject, action and searches for the everyday situations in a description (empty when there are none)."""
    found = [s for s in SITUATIONS if s[0].search(text or "")]
    if not found:
        return {}
    turns = [q for i in range(3) for _, _, _, queries in found for q in queries[i:i + 1]]     # each gets a say
    return {"subject": [w for _, subject, _, _ in found for w in subject][:5],
            "action": [w for _, _, action, _ in found for w in action][:4], "queries": list(dict.fromkeys(turns))[:3]}


def auto_plan(prompt: str, script_scenes: list[dict], content_format: str) -> list[dict]:
    """A plain plan when nobody wrote one: the script's scenes, or else the idea itself."""
    texts = [s.get("visual") or s.get("narration") or "" for s in script_scenes]
    texts = [t for t in texts if keywords(t)][:10] or [prompt]
    category = "documentary" if content_format == "documentary" else "broll"
    return [{"description": t, "category": category, **(situation(t) if category == "broll" else {})} for t in texts]
