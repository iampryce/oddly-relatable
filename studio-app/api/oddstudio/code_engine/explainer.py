"""Explainer Shorts API, part 2 (M3 + M4): the flow from an idea to the export, and the music library.

Flow (one ExplainerShort row):
  1. Idea      the owner types an idea; the dashboard builds the ChatGPT prompt from the stored template (Copy button;
               "Generate with OpenAI API" stays disabled until an OpenAI key is set, and is not built yet: no paid calls)
  2. Story     the owner pastes ChatGPT's JSON answer (story, beats, character specs, style); it is compiled at once
  3. Review    the beat table, the cast and the sets, with every flag ("new action needed", ...); all editable
  4. Preview   one still per beat
  5. Render    the code_render worker job (progress shown)
  6. Music     Try music: 3 picks for the story's mood (not claimed, not used in the last 5 shorts), a fast low-res
               preview of each over the video, Shuffle, or no music
  7. Approve
  8. Export    the explainer_export job: final mix (-15 LUFS, 1 s fade, auto offset), a 1080x1920 thumbnail (the last
               story frame with the hook line) and the caption with hashtags, all downloadable
"""
from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import current_user
from ..config import get_settings
from ..db import get_db
from ..models import ExplainerShort, Job, MusicTrack, MusicUsage, Setting, now
from ..queue import enqueue
from ..storage import storage

router = APIRouter(prefix="/api/explainer", dependencies=[Depends(current_user)])

MAX_TRACK = 60 * 1024 * 1024
TEMPLATE_KEY = "explainer_prompt"

DEFAULT_TEMPLATE = """You write short animated explainer videos (YouTube Shorts / TikTok / Reels, 9:16) for the channel
Mister Archibald. Simple, warm, funny stick-figure style; no dialogue, no voiceover: the acting tells the story.

IDEA: <<IDEA>>

Design a NEW story for this idea, with NEW characters made for it (do not reuse characters from other videos). Answer
with ONE JSON object only (no text before or after), exactly in this shape (schema_version 1):

<<EXAMPLE>>

The renderer draws ONLY the vocabulary below. Anything else (another action, emotion, set, prop, hair type, colour
word, field...) is flagged and the video cannot be made until it is replaced, so stay inside these lists.

STYLE: <<STYLES>>

LAYOUT: "stack" (2 panels on top of each other, e.g. a comparison: the best choice for two characters) or "single" (one
scene). Use 1 or 2 panels, never more, and never "side" (side by side is too narrow in a vertical video). Each panel: "id"
(short, lower-case), "label" (short UPPER-CASE words that mean something on screen, like "SAVER", or null; never "P1" or the
panel id), "set", "cast" (the character ids in that panel), and, when people carry things or use furniture, a "scene". A stack may
have a dark caption bar between its panels: "layout": {"type": "stack", "bars": [{"after": "<upper panel id>", "text": "6 MONTHS
LATER"}]} (up to 32 characters). Every
panel is framed automatically so its characters fill it: do not add a "camera".

SETS (per panel, or one default "set"): <<SETS>>
Each set lists the furniture that belongs in it (a bed does not belong on a street, a desk not on a construction site): use
only that furniture in the set's panel, or choose another set.

PROPS: <<PROPS>>
- Piles and slots use OBJECT props only. A pile: {"id", "prop", "count" (1-30), "at": "left" | "center" | "right"}.
  A slot group (where things are put): {"id", "prop", "cols", "rows" (cols x rows = 1-30), "at"}. Piles usually left,
  slots right. Hand tools (tape measure, spirit level) are never in piles: the measure actions bring them out.
- Furniture and loose objects go in the scene's "items" (up to 12 per panel):
  {"id" (short, unique), "prop", "at": "left" | "center" | "right"}. Furniture: a desk, a bed, a chair, a counter (a standing-height counter, workbench or market stall). A chair can sit
  beside a desk: {"id": "chair1", "prop": "chair", "at": "<the desk's id>"}. A bed is wide (about half the panel): give it
  "center". An object can stand on a desk: {"id": "laptop1", "prop": "laptop", "on": "<the desk's id>", "at": "left" |
  "center" | "right"}. Piles and slot groups can also sit on a desk with "on". Things must not overlap: a desk is about a
  third of the panel wide, a bed about half, a chair a tenth; a bed in the middle leaves room only at the far left and right,
  so put piles and slot groups there ("at": "left" / "right") or on a desk. Nobody types on a laptop on the floor: put the laptop "on" a desk (the character sits at it or stands beside it) or a counter
  (they stand behind it). Characters' feet are always on the floor: they stand beside a desk or bed, never on or in it, and
  they only sit or lie on furniture with the sit and sleep actions. Each character needs their own space: never send two
  characters to the same spot at the same time (different targets, or different beats). Actions that need furniture (sit, sleep) use the
  items; actions that use an object (use_phone, read, eat, drink, type_laptop, wake_up's alarm) find it among the items or
  piles by prop, or by "target": "<its id>"; the objects they use are picked up automatically.
- "signature_prop": one object or hand tool id from the list (or null); never furniture.

BEATS: 3 to 8 beats, any lengths ("seconds"), total 10 to 60 seconds. Each beat: {"beat", "seconds", "steps": {<panel
id>: [steps]}}. A step: {"who" (a character id in that panel), "action", "emotion", "target" (optional), "seconds"
(optional), "detail" (a short note for people; ignored by the renderer), "say" (optional: a short line, 1 to 8 words, shown in a
speech bubble over the character while the step runs; use it with the "talk" action, sparingly, for the lines that matter)}. One character's steps run one after the
other inside the beat; different characters in the same beat act at the same time. Leave room: the steps' default
lengths (below) should add up to about the beat's seconds.
"target" is a pile id, a slot group id, "left" | "center" | "right", or left out (actions have sensible defaults).
A beat may carry "label": a short time or place pill shown at the top of the panel from that beat on (a hard cut): "DAY 2" for
every panel, or {"<panel id>": "MON, MAR 3 6:02 PM"} for one panel (up to 32 characters).

ACTIONS (only these names; "needs" = what must be true before the step, or the step is flagged):
<<ACTIONS>>

EMOTIONS (only these; they set the face): <<EMOTIONS>>

CHARACTERS: one spec per character, designed for this story, using only these fields and values:
<<CHARACTER_SCHEMA>>
STYLE LOCK (the studio's stickman look is fixed; do not fight it): every character has a plain white round head, a thin black line
body, thin black limbs, open hook hands and line feet. So do NOT set skin_tone, top, bottom, hands, shoes, tie_colour or any
clothing: they are filled in for you. Make characters easy to tell apart with 1 or 2 IDENTITY DETAILS only, chosen from: hair
(type and colour), one piece of headwear (headgear), glasses, or one small accessory (pencil), and at most ONE accent colour, the
colour of that item (headgear.colour or hair.colour; black and dark browns are neutral). Colour fields are "#RRGGBB" or one of the
colour words listed.

ALSO:
- "end_card": {"lines": 1 to 3 short lines (the last one is the punchline), "seconds": 2}, or null.
- "music_mood": one or two words (e.g. inspiring, funny, calm, tense, upbeat).
- "thumbnail": {"hook": 2-5 words}. "caption": {"text": one sentence, "hashtags": 3-6 tags}.
"""


def _example() -> dict:
    return {"schema_version": 1, "idea": "<the idea>", "title": "<short title>", "style": "code_vector",
            "layout": "stack", "set": "construction_sunset", "music_mood": "inspiring",
            "characters": {"ana": {"spec_version": 1, "name": "Ana", "body": {"width": "slim", "height": "average"},
                                   "hair": {"type": "bun", "colour": "#3A2A20"}, "headgear": {"type": "none"},
                                   "accessories": ["glasses"], "signature_prop": "tape_measure"}},
            "panels": [{"id": "top", "label": "LABEL", "cast": ["ana"],
                        "scene": {"piles": [{"id": "heap", "prop": "block", "count": 6, "at": "left"}],
                                  "slots": [{"id": "wall", "prop": "block", "cols": 3, "rows": 2, "at": "right"}]}}],
            "beats": [{"beat": 1, "seconds": 6, "steps": {"top": [
                {"who": "ana", "action": "pick_up", "emotion": "calm", "target": "heap", "detail": "..."},
                {"who": "ana", "action": "place", "emotion": "satisfied", "target": "wall", "detail": "..."}]}}],
            "end_card": {"lines": ["Line one", "Punchline."], "seconds": 2},
            "thumbnail": {"hook": "Hook words"}, "caption": {"text": "...", "hashtags": ["#tag"]}}


def template(db: Session) -> str:
    row = db.get(Setting, TEMPLATE_KEY)
    return (row.value or {}).get("template") if row and (row.value or {}).get("template") else DEFAULT_TEMPLATE


def build_prompt(db: Session, idea: str) -> str:
    from .routes import engine
    characters, props, sets, styles = engine()
    from . import actions
    def _act(a):
        extra = [f"about {a['seconds']:g} s (at least {a['min_seconds']:g} s)"]
        if a["needs"]:
            extra.append("needs " + a["needs"])
        if a["uses"]:
            extra.append("works with: " + ", ".join(f'"{p.id}"' for p in props.PROPS.values() if a["uses"] in p.tags))
        if a["params"]:
            extra.append("options: " + ", ".join(f'"{k}" ({v})' for k, v in a["params"].items()))
        return f"- {a['name']}: {a['doc']} [{'; '.join(extra)}]"
    act = "\n".join(_act(a) for a in actions.list_actions())
    return (template(db)
            .replace("<<IDEA>>", idea.strip())
            .replace("<<EXAMPLE>>", json.dumps(_example(), indent=1))
            .replace("<<STYLES>>", "always " + ", ".join(f'"{s["id"]}"' for s in styles.list_styles() if s["status"] == "ready")
                     + " (" + "; ".join(f'"{s["id"]}" is not available yet' for s in styles.list_styles()
                                         if s["status"] != "ready") + ")")
            .replace("<<SETS>>", ", ".join(f'"{s["id"]}" ({s["label"]}; furniture: {", ".join(s["furniture"]) or "none" if s["furniture"] is not None else "any"})' for s in sets.list_sets()))
            .replace("<<PROPS>>", "objects: " + ", ".join(f'"{p.id}" ({p.label.lower()})' for p in props.PROPS.values()
                                                          if p.kind == "object")
                     + "; hand tools: " + ", ".join(f'"{p.id}" ({p.label.lower()})' for p in props.PROPS.values()
                                                   if p.kind == "hand_tool")
                     + "; furniture: " + ", ".join(f'"{p.id}" ({p.label.lower()})' for p in props.PROPS.values()
                                                  if p.kind == "furniture"))
            .replace("<<ACTIONS>>", act)
            .replace("<<EMOTIONS>>", ", ".join(actions.EMOTIONS))
            .replace("<<CHARACTER_SCHEMA>>", json.dumps(characters.schema())))


class TemplateIn(BaseModel):
    template: str


@router.get("/prompt-template")
def get_template(db: Session = Depends(get_db)):
    return {"template": template(db), "default": DEFAULT_TEMPLATE,
            "placeholders": ["<<IDEA>>", "<<EXAMPLE>>", "<<STYLES>>", "<<SETS>>", "<<PROPS>>", "<<ACTIONS>>",
                             "<<EMOTIONS>>", "<<CHARACTER_SCHEMA>>"]}


@router.put("/prompt-template")
def put_template(body: TemplateIn, db: Session = Depends(get_db)):
    if "<<IDEA>>" not in body.template:
        raise HTTPException(422, "the template must contain <<IDEA>>")
    row = db.get(Setting, TEMPLATE_KEY)
    if row:
        row.value = {"template": body.template}
    else:
        db.add(Setting(key=TEMPLATE_KEY, value={"template": body.template}))
    db.commit()
    return {"template": body.template}


# ---------------------------------------------------------------- shorts
def _short(db: Session, sid: int) -> ExplainerShort:
    s = db.get(ExplainerShort, sid)
    if not s or s.deleted_at:
        raise HTTPException(404, "short not found")
    return s


def story_hash(story) -> str:
    return hashlib.sha256(json.dumps(story, sort_keys=True).encode()).hexdigest()


def _compile(s: ExplainerShort) -> dict:
    if not s.story:
        return {"flags": [], "plan": [], "scene": None, "story": None}
    from .compiler import compile_story
    from .routes import engine
    engine()
    return compile_story(s.story)


def _url(key: str) -> str | None:
    return storage().url(key) if key else None


def _job(db, jid):
    j = db.get(Job, jid) if jid else None
    return {"id": j.id, "status": j.status, "progress": j.progress or {}, "error": j.error} if j else None


def view(db: Session, s: ExplainerShort, compiled: dict | None = None) -> dict:
    from . import channels as CH
    c = compiled if compiled is not None else _compile(s)
    sc = c.get("scene")
    st = c.get("story") or {}
    track = db.get(MusicTrack, s.music_track_id) if s.music_track_id else None
    from . import music as M
    rj, fj = _job(db, s.render_job_id), _job(db, s.final_job_id)
    if rj and rj["status"] == "succeeded" and not s.render_key:
        _adopt_render(db, s)
    stale = bool(s.render_key) and s.render_story_hash != story_hash(s.story)
    return {
        "id": s.id, "title": s.title or (st.get("title") if st else "") or "Untitled", "idea": s.idea,
        "prompt": s.prompt, "story": s.story, "status": s.status, "flags": c.get("flags", []), "plan": c.get("plan", []),
        "seconds": sc["seconds"] if sc else None, "beat_starts": sc.get("beat_starts") if sc else None,
        "style": st.get("style"), "music_mood": st.get("music_mood"),
        "characters": st.get("characters") or {}, "panels": [
            {"id": p.get("id"), "label": p.get("label"), "set": p.get("_set") or p.get("set") or st.get("set"),
             "cast": p.get("cast", [])} for p in st.get("panels", [])],
        "beats": [{"beat": b.get("beat", i + 1), "seconds": b.get("seconds"), "steps": b.get("steps", {})}
                  for i, b in enumerate(st.get("beats", []))],
        "end_card": st.get("end_card"), "thumbnail_hook": (st.get("thumbnail") or {}).get("hook", ""),
        "render": {"job": rj, "url": _url(s.render_key), "stale": stale},
        "music": {"track": M.details(track) if track else None, "offset": s.music_offset},
        "final": {"job": fj, "url": _url(s.final_key), "thumbnail": _url(s.thumbnail_key), "caption": s.caption},
        "approved_at": s.approved_at.isoformat() if s.approved_at else None,
        "channel": CH.profile(CH.channel_of(db, s)),
        "platform_warnings": M.platform_warnings(track.platforms, list(M.PLATFORMS)) if track else [],
        "openai_key": _openai_key_set(db),
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _openai_key_set(db) -> bool:
    try:
        from ..secrets_store import secret
        return bool(secret("openai_api_key", db))
    except Exception:
        return False


class IdeaIn(BaseModel):
    idea: str
    studio: str = "stick-man"                 # the selected studio: its channel is stored on the short at creation


@router.get("/shorts")
def list_shorts(db: Session = Depends(get_db)):
    rows = db.query(ExplainerShort).filter(ExplainerShort.deleted_at.is_(None)).order_by(ExplainerShort.id.desc()).all()
    return [{"id": s.id, "title": s.title or (s.story or {}).get("title") or s.idea[:60], "idea": s.idea,
             "status": s.status, "updated_at": s.updated_at.isoformat() if s.updated_at else None} for s in rows]


@router.post("/shorts")
def new_short(body: IdeaIn, db: Session = Depends(get_db)):
    idea = body.idea.strip()
    if len(idea) < 3:
        raise HTTPException(422, "type an idea first")
    from . import channels as CH
    s = ExplainerShort(idea=idea[:4000], prompt=build_prompt(db, idea), status="idea", channel_id=CH.ensure_default(db, body.studio).id, created_at=now(), updated_at=now())
    db.add(s)
    db.commit()
    return view(db, s)


@router.get("/shorts/{sid}")
def get_short(sid: int, db: Session = Depends(get_db)):
    return view(db, _short(db, sid))


@router.put("/shorts/{sid}/idea")
def set_idea(sid: int, body: IdeaIn, db: Session = Depends(get_db)):
    s = _short(db, sid)
    s.idea = body.idea.strip()[:4000]
    s.prompt = build_prompt(db, s.idea)
    db.commit()
    return view(db, s)


@router.delete("/shorts/{sid}")
def delete_short(sid: int, db: Session = Depends(get_db)):
    s = _short(db, sid)
    s.deleted_at = now()
    db.commit()
    return {"ok": True}


class StoryIn(BaseModel):
    story: dict | None = None
    text: str | None = None


def parse_story_text(text: str) -> dict:
    """ChatGPT's answer -> the JSON object (code fences and text around it are ignored)."""
    t = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
    if m:
        t = m.group(1)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        raise ValueError("no JSON object found in the answer")
    try:
        d = json.loads(t[a:b + 1])
    except json.JSONDecodeError as e:
        raise ValueError(f"the answer is not valid JSON ({e.msg} at line {e.lineno})")
    if not isinstance(d, dict):
        raise ValueError("the answer must be one JSON object")
    return d


@router.put("/shorts/{sid}/story")
def set_story(sid: int, body: StoryIn, db: Session = Depends(get_db)):
    s = _short(db, sid)
    if body.story is None and body.text is None:
        raise HTTPException(422, "paste the story JSON")
    try:
        story = body.story if body.story is not None else parse_story_text(body.text or "")
    except ValueError as e:
        raise HTTPException(422, str(e))
    s.story = story
    s.title = str(story.get("title") or "")[:200]
    if s.status in ("idea", "story", "rendered", "approved", "exported"):
        s.status = "story"
    s.approved_at = None
    db.commit()
    return view(db, s)


class FillIn(BaseModel):
    character: str
    saved_id: int


@router.post("/shorts/{sid}/use-saved-character")
def use_saved(sid: int, body: FillIn, db: Session = Depends(get_db)):
    """Replace one of the story's characters with a saved one (optional reuse)."""
    from ..models import SavedCharacter
    s = _short(db, sid)
    c = db.get(SavedCharacter, body.saved_id)
    if not c or not s.story or body.character not in (s.story.get("characters") or {}):
        raise HTTPException(404, "character or saved character not found")
    story = json.loads(json.dumps(s.story))
    story["characters"][body.character] = c.spec
    s.story = story
    s.approved_at = None
    db.commit()
    return view(db, s)


def _stills_dir(s: ExplainerShort) -> Path:
    p = get_settings().work_dir / "code-engine" / "stills" / f"short{s.id}" / story_hash(s.story)[:16]
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.post("/shorts/{sid}/stills")
def stills(sid: int, db: Session = Depends(get_db)):
    """One preview frame per beat (the middle of each beat), plus the end card. Rendered on the server's CPU, $0."""
    s = _short(db, sid)
    c = _compile(s)
    if c["flags"] or not c["scene"]:
        raise HTTPException(422, "fix the flagged items first")
    from .scene import frame
    sc = c["scene"]
    starts = sc["beat_starts"] + [sc["end_card"]["start"] if sc["end_card"] else sc["seconds"]]
    times = [(starts[i] + starts[i + 1]) / 2 for i in range(len(starts) - 1)]
    if sc["end_card"]:
        times.append(sc["seconds"] - 0.3)
    folder = _stills_dir(s)
    out = []
    for i, t in enumerate(times):
        f = folder / f"{i}.png"
        if not f.exists():
            surf = frame(sc, t)
            # half size for the browser
            import cairo
            half = cairo.ImageSurface(cairo.FORMAT_RGB24, 540, 960)
            cc = cairo.Context(half)
            cc.scale(0.5, 0.5)
            cc.set_source_surface(surf, 0, 0)
            cc.paint()
            half.write_to_png(str(f))
        out.append({"index": i, "t": round(t, 2), "url": f"/api/explainer/shorts/{s.id}/stills/{i}.png?h={folder.name}",
                    "label": f"Beat {i + 1}" if i < len(sc["beat_starts"]) else "End card"})
    return {"stills": out}


@router.get("/shorts/{sid}/stills/{i}.png")
def still_png(sid: int, i: int, db: Session = Depends(get_db)):
    s = _short(db, sid)
    f = _stills_dir(s) / f"{i}.png"
    if not f.exists():
        raise HTTPException(404, "make the preview stills first")
    return Response(f.read_bytes(), media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


@router.post("/shorts/{sid}/render")
def render(sid: int, db: Session = Depends(get_db)):
    s = _short(db, sid)
    c = _compile(s)
    if c["flags"] or not c["scene"]:
        raise HTTPException(422, "fix the flagged items first")
    if s.render_job_id:
        j = db.get(Job, s.render_job_id)
        if j and j.status in ("queued", "running"):
            raise HTTPException(409, "a render is already running")
    job = enqueue(db, "code_render", payload={"story_json": s.story, "short_id": s.id})
    s.render_job_id, s.render_key, s.status = job.id, "", "rendering"
    s.render_story_hash = story_hash(s.story)
    s.final_key, s.thumbnail_key, s.approved_at = "", "", None
    db.commit()
    return view(db, s, c)


def _adopt_render(db, s: ExplainerShort):
    j = db.get(Job, s.render_job_id)
    if j and j.status == "succeeded" and (j.result or {}).get("storage_key"):
        s.render_key = j.result["storage_key"]
        if s.status == "rendering":
            s.status = "rendered"
        db.commit()


# ---------------------------------------------------------------- music on a short
def _recent_track_ids(db, exclude_short: int | None = None) -> list[int]:
    # short_id below 0 is an AI shots run id (the negative run id): it counts here as its own "short" for the no-repeat
    # rule, and anything that looks up short_id in explainer_shorts must skip negative ids.
    rows = db.query(MusicUsage).order_by(MusicUsage.used_at.desc()).limit(50).all()
    out, seen = [], set()
    for u in rows:
        if u.short_id == exclude_short or u.short_id in seen:
            continue
        seen.add(u.short_id)
        out.append(u.track_id)
    return out


@router.get("/shorts/{sid}/music/suggest")
def suggest_music(sid: int, page: int = 0, db: Session = Depends(get_db)):
    from . import music as M
    s = _short(db, sid)
    mood = (s.story or {}).get("music_mood")
    tracks = [M.details(t) for t in db.query(MusicTrack).filter(MusicTrack.deleted_at.is_(None)).all()]
    recent = _recent_track_ids(db, s.id)
    picks = M.suggest(tracks, mood, recent, 3, page)
    for p in picks:
        p["warnings"] = M.platform_warnings(p["platforms"], list(M.PLATFORMS))
    return {"mood": mood, "picks": picks, "library_size": len(tracks),
            "excluded_recent": [t for t in recent[:M.NO_REPEAT]]}


def _offset_for(s, track, render_path: Path) -> float:
    from . import music as M
    c = _compile(s)
    sc = c["scene"]
    if not sc:
        return 0.0
    last = sc["beat_starts"][-1] if sc["beat_starts"] else 0.0
    return M.choose_offset((track.loudness or {}).get("short_term", []), track.duration, sc["seconds"], last, sc["seconds"])


def _local(key: str, name: str) -> Path:
    st = storage()
    p = st.local_path(key) if hasattr(st, "local_path") else None
    if p and Path(p).exists():
        return Path(p)
    d = get_settings().work_dir / "code-engine" / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return st.get_to_file(key, d / name)


@router.post("/shorts/{sid}/music/preview/{tid}")
def music_preview(sid: int, tid: int, db: Session = Depends(get_db)):
    """A fast low-res preview (360x640) of the render with this track under it, from the auto start offset."""
    from . import music as M
    s = _short(db, sid)
    if not s.render_key:
        raise HTTPException(409, "render the short first")
    t = db.get(MusicTrack, tid)
    if not t or t.deleted_at:
        raise HTTPException(404, "track not found")
    video = _local(s.render_key, f"render{s.id}.mp4")
    off = _offset_for(s, t, video)
    folder = get_settings().work_dir / "code-engine" / "music-previews" / f"short{s.id}"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{s.render_story_hash[:12]}-t{t.id}-o{off:.1f}.mp4"
    if not out.exists():
        M.mix(video, out, _local(t.storage_key, f"track{t.id}{Path(t.storage_key).suffix}"), off, final=False,
              integrated=(t.loudness or {}).get("integrated"))
    return {"track_id": t.id, "offset": off, "url": f"/api/explainer/shorts/{s.id}/music/preview/{t.id}/{out.name}"}


@router.get("/shorts/{sid}/music/preview/{tid}/{name}")
def music_preview_file(sid: int, tid: int, name: str, db: Session = Depends(get_db)):
    _short(db, sid)
    if not re.match(r"^[\w.-]+\.mp4$", name):
        raise HTTPException(404, "not found")
    f = get_settings().work_dir / "code-engine" / "music-previews" / f"short{sid}" / name
    if not f.exists():
        raise HTTPException(404, "not found")
    from fastapi.responses import FileResponse
    return FileResponse(f, media_type="video/mp4")


class MusicChoice(BaseModel):
    track_id: int | None = None


@router.put("/shorts/{sid}/music")
def choose_music(sid: int, body: MusicChoice, db: Session = Depends(get_db)):
    s = _short(db, sid)
    if body.track_id is None:
        s.music_track_id, s.music_offset = None, 0.0
    else:
        t = db.get(MusicTrack, body.track_id)
        if not t or t.deleted_at:
            raise HTTPException(404, "track not found")
        if t.claimed:
            raise HTTPException(422, "this track was claimed and cannot be used")
        s.music_track_id = t.id
        s.music_offset = _offset_for(s, t, Path("."))
    s.final_key, s.thumbnail_key, s.approved_at = "", "", None
    if s.status in ("approved", "exported"):
        s.status = "rendered"
    db.commit()
    return view(db, s)


@router.post("/shorts/{sid}/approve")
def approve(sid: int, db: Session = Depends(get_db)):
    s = _short(db, sid)
    if not s.render_key:
        raise HTTPException(409, "render the short first")
    if s.render_story_hash != story_hash(s.story):
        raise HTTPException(409, "the story changed after the render: render again first")
    s.approved_at, s.status = now(), "approved"
    db.commit()
    return view(db, s)


@router.post("/shorts/{sid}/export")
def export(sid: int, db: Session = Depends(get_db)):
    s = _short(db, sid)
    if not s.approved_at:
        raise HTTPException(409, "approve the short first")
    if s.final_job_id:
        j = db.get(Job, s.final_job_id)
        if j and j.status in ("queued", "running"):
            raise HTTPException(409, "an export is already running")
    job = enqueue(db, "explainer_export", payload={"short_id": s.id})
    s.final_job_id = job.id
    db.commit()
    return view(db, s)


@router.get("/shorts/{sid}/caption.txt")
def caption_txt(sid: int, db: Session = Depends(get_db)):
    from . import channels as CH
    s = _short(db, sid)
    return Response(s.caption or "", media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{CH.file_prefix(CH.channel_of(db, s))}short{s.id}-caption.txt"'})


# ---------------------------------------------------------------- music library
@router.get("/music")
def music_list(db: Session = Depends(get_db)):
    from . import music as M
    rows = db.query(MusicTrack).filter(MusicTrack.deleted_at.is_(None)).order_by(MusicTrack.id.desc()).all()
    last = {}
    for u in db.query(MusicUsage).order_by(MusicUsage.used_at.desc()).all():
        last.setdefault(u.track_id, u.used_at.isoformat() if u.used_at else None)
    return {"tracks": [dict(M.details(t), last_used=last.get(t.id)) for t in rows],
            "sources": M.SOURCES, "platforms": M.PLATFORMS, "moods": M.MOODS}


def _csv(v: str) -> list[str]:
    return [x.strip().lower() for x in (v or "").split(",") if x.strip()]


@router.put("/music/upload")
async def music_upload(request: Request, title: str, source: str, licence_url: str, platforms: str, moods: str = "",
                       artist: str = "", content_id: bool = False, notes: str = "", file_name: str = "",
                       db: Session = Depends(get_db)):
    from . import music as M
    errs = M.check_track_meta(source, licence_url, _csv(platforms), _csv(moods))
    if not title.strip():
        errs.append("a title is required")
    if errs:
        raise HTTPException(422, "; ".join(errs))
    body = await request.body()
    if not body:
        raise HTTPException(400, "empty upload")
    if len(body) > MAX_TRACK:
        raise HTTPException(413, "file larger than 60 MB")
    ext = Path(file_name).suffix.lower() if Path(file_name).suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac") else ".mp3"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / f"track{ext}"
        f.write_bytes(body)
        try:
            info = M.analyse(f)
        except ValueError as e:
            raise HTTPException(400, str(e))
        sha = hashlib.sha256(body).hexdigest()[:16]
        key = f"music/{sha}{ext}"
        storage().put_file(key, f, request.headers.get("content-type") or "audio/mpeg")
    t = MusicTrack(title=title.strip()[:200], artist=artist.strip()[:200], source=source, licence_url=licence_url.strip(),
                   platforms=_csv(platforms), moods=_csv(moods), content_id=bool(content_id), storage_key=key,
                   file_name=(file_name or "")[:300], duration=info["duration"], loudness=info["loudness"],
                   waveform=info["waveform"], notes=notes[:2000], created_at=now(), updated_at=now())
    db.add(t)
    db.commit()
    return M.details(t)


class TrackEdit(BaseModel):
    title: str | None = None
    artist: str | None = None
    source: str | None = None
    licence_url: str | None = None
    platforms: list[str] | None = None
    moods: list[str] | None = None
    content_id: bool | None = None
    claimed: bool | None = None
    notes: str | None = None


@router.put("/music/{tid}")
def music_edit(tid: int, body: TrackEdit, db: Session = Depends(get_db)):
    from . import music as M
    t = db.get(MusicTrack, tid)
    if not t or t.deleted_at:
        raise HTTPException(404, "track not found")
    data = body.model_dump(exclude_none=True)
    merged = {"source": t.source, "licence_url": t.licence_url, "platforms": t.platforms, "moods": t.moods,
              **{k: v for k, v in data.items() if k in ("source", "licence_url", "platforms", "moods")}}
    errs = M.check_track_meta(merged["source"], merged["licence_url"], merged["platforms"],
                              [m.lower() for m in merged["moods"]])
    if errs:
        raise HTTPException(422, "; ".join(errs))
    for k, v in data.items():
        setattr(t, k, [x.lower() for x in v] if k == "moods" else v)
    db.commit()
    return M.details(t)


@router.delete("/music/{tid}")
def music_delete(tid: int, db: Session = Depends(get_db)):
    t = db.get(MusicTrack, tid)
    if not t or t.deleted_at:
        raise HTTPException(404, "track not found")
    t.deleted_at = now()      # hidden; the file stays (the licence record may still be needed)
    db.commit()
    return {"ok": True}


@router.get("/music/{tid}/audio")
def music_audio(tid: int, db: Session = Depends(get_db)):
    t = db.get(MusicTrack, tid)
    if not t:
        raise HTTPException(404, "track not found")
    return RedirectResponse(storage().url(t.storage_key), status_code=302)
