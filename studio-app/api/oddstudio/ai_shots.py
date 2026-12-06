"""AI shots (step 2): a shot list -> keyframes (Seedream 5.5 edit) -> the owner checks them -> clips (Wan 3.0
image-to-video) -> a 9:16 video assembled by ffmpeg -> final approval -> export with music. This module holds the shot
list schema (v1), its flags, the price of a list and the plan of paid steps; ai_shots_job.py runs it and
ai_shots_routes.py is the API. Plain data and arithmetic: no network, no database, no spend.

Shot list v1
  {"version": 1, "title": "...", "layout": "single" | "stack2", "seconds_per_clip_max": 5,
   "shots": [{"id": "b1", "stacked_keyframe": false, "caption": "...",
              "panels": [{"keyframe": {"prompt", "reference_urls": [...], "reuse_url": null, "resolution": "1k"},
                          "clip": {"prompt", "seconds": 5, "resolution": "720p", "last_image_url": null, "seed": null}}]}],
   A panel has EITHER a "clip" (image-to-video) OR an "animation" (limited animation, no clip step, no clip cost):
     "animation": {"seconds": 3, "push_in": false,
                   "variants": [{"id": "talk_o", "prompt": "...", "reference_urls": []}],
                   "timeline": [{"t": 1.2, "variant": "talk_o"}, {"t": 1.5, "variant": "base"}]}
   The base picture is the panel's keyframe held; each variant is a whole-picture edit of that base (kind "variant"
   step, made after its base); the timeline hard-cuts between them. An empty variants/timeline is a still shot (the base
   held, with the optional push-in). Not allowed on a stacked keyframe (flag). Both panels of a shot are equally long.
   Neutral base rule: the prompt of an animation panel's base picture must not mention expression (smile, sweat, angry,
   eyebrows, ...): that is a flag the author sees, never an automatic edit. Variants change only the face, its
   expression elements and optionally the pose.
   "music": {"track_id": null}, "end_card": {"style": "channel" | "none"}}
Rules: panels = 1 for single, 2 for stack2, exactly 1 (the combined prompt) when stacked_keyframe (stack2 only);
references 1-10 (none when reuse_url is given: the keyframe is reused, $0); keyframe resolution 1k or 1.5k; clip
seconds a whole number 2-30 and at most seconds_per_clip_max; both panels of a shot equally long; clip resolution 480p,
720p or 1080p; audio is always off (the adapter sends it). Every URL must be https. Unknown fields, missing prompts
and bad URLs are FLAGS: nothing is guessed, and a list with flags has no price and cannot be approved.
"""
from __future__ import annotations

import hashlib
import json
import re

from . import engines as E
from .engine_adapters import CLIP_ENGINE, KEYFRAME_ENGINE, estimate_beat

LAYOUTS = ("single", "stack2")
KEYFRAME_RES = ("1k", "1.5k")
CLIP_RES = ("480p", "720p", "1080p")
END_CARD_STYLES = ("channel", "none")
MAX_REFS = 10
TOP = {"version", "title", "layout", "seconds_per_clip_max", "shots", "music", "end_card"}
SHOT = {"id", "panels", "stacked_keyframe", "caption"}
PANEL = {"keyframe", "clip", "animation"}
KEYFRAME = {"prompt", "reference_urls", "reuse_url", "resolution"}
CLIP = {"prompt", "seconds", "resolution", "last_image_url", "seed"}
ANIMATION = {"seconds", "push_in", "variants", "timeline"}
VARIANT = {"id", "prompt", "reference_urls"}
TIMELINE = {"t", "variant"}
MAX_VARIANTS = 12
STILL_SECONDS = 3
# House rule: the base picture of an animation panel is neutral. Anything expression-related belongs to a variant (which
# may change the face, its expression elements and the pose). Whole words, any case; the author is told, nothing is edited.
EXPRESSION_WORDS = (
    "smile", "smiles", "smiling", "smiley", "grin", "grinning", "smirk", "smirking", "frown", "frowning", "scowl",
    "scowling", "laugh", "laughs", "laughing", "giggle", "giggling", "cry", "cries", "crying", "tear", "tears", "sob",
    "sobbing", "sweat", "sweats", "sweating", "sweaty", "blush", "blushing", "angry", "anger", "furious", "mad", "sad",
    "sadness", "happy", "happiness", "joy", "joyful", "glad", "excited", "surprised", "surprise", "shocked", "shock",
    "worried", "worry", "anxious", "nervous", "scared", "afraid", "fear", "fearful", "terrified", "annoyed", "irritated",
    "disgusted", "disgust", "embarrassed", "proud", "confused", "puzzled", "shy", "wink", "winking", "squint",
    "squinting", "grimace", "grimacing", "pout", "pouting", "gasp", "gasping", "expression", "expressions",
    "expressive", "emotion", "emotions", "emotional", "eyebrow", "eyebrows", "furrowed", "open-mouthed")
_EXPR = re.compile(r"(?<![A-Za-z])(" + "|".join(sorted(EXPRESSION_WORDS, key=len, reverse=True)) + r")(?![A-Za-z])", re.I)


def expression_words(prompt) -> list[str]:
    """The expression words in a base prompt (in order, once each), so the author can move them into a variant."""
    seen: list[str] = []
    for m in _EXPR.finditer(prompt or ""):
        w = m.group(1).lower()
        if w not in seen:
            seen.append(w)
    return seen


def neutral_base_message(words: list[str]) -> str:
    return ("the base picture must be neutral: its prompt mentions " + ", ".join(repr(w) for w in words) +
            ". Move expression words into a variant (a variant may change the face, its expression and the pose)")
MUSIC = {"track_id"}
END_CARD = {"style"}
URL = re.compile(r"^https://[A-Za-z0-9.-]+(:\d+)?/\S*$")
OFF_MESSAGE = ("This needs the picture and clip tools switched on. That's a server setting: ask for them to be "
               "enabled.")
REAL_CHARGE_NOTE = "List price. WaveSpeed's real charge is usually about 10% lower."

STATUS_TEXT = {
    "draft": "Waiting for you: fix the shot list",
    "estimated": "Waiting for you: approve {price}",
    "approved": "Approved: press Start",
    "keyframes": "Making pictures ({done} of {total})",
    "keyframes_ready": "Waiting for you: check the pictures, then Continue",
    "clips": "Making clips ({done} of {total})",
    "assembling": "Putting the video together",
    "ready": "Waiting for you: watch the preview",
    "approved_final": "Approved: press Export",
    "exported": "Ready to post",
    "failed": "Stopped: {error}",
}


def _flag(flags: list, where: str, message: str) -> None:
    flags.append({"where": where, "message": message})


def _unknown(flags: list, obj: dict, allowed: set, where: str) -> None:
    for k in sorted(set(obj) - allowed):
        _flag(flags, f"{where}.{k}" if where else k, f"unknown field {k!r}: remove it (allowed: {', '.join(sorted(allowed))})")


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _url_ok(v) -> bool:
    return isinstance(v, str) and bool(URL.match(v))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_animation(flags: list, an, w: str, lengths: list) -> None:
    """Limited animation for one panel: seconds, the variants (each a paid picture) and the timeline of cuts."""
    if not isinstance(an, dict):
        _flag(flags, w, "animation must be an object")
        return
    _unknown(flags, an, ANIMATION, w)
    sec = an.get("seconds", STILL_SECONDS)
    sec_ok = _is_int(sec) and 1 <= sec <= 30
    if not sec_ok:
        _flag(flags, f"{w}.seconds", "animation seconds must be a whole number from 1 to 30")
    else:
        lengths.append(sec)
    if not isinstance(an.get("push_in", False), bool):
        _flag(flags, f"{w}.push_in", "push_in must be true or false")
    variants = an.get("variants", [])
    ids: set = set()
    if not isinstance(variants, list):
        _flag(flags, f"{w}.variants", "variants must be a list")
        variants = []
    if len(variants) > MAX_VARIANTS:
        _flag(flags, f"{w}.variants", f"at most {MAX_VARIANTS} variants per panel (each one is paid for)")
    for k, v in enumerate(variants):
        vw = f"{w}.variants[{k}]"
        if not isinstance(v, dict):
            _flag(flags, vw, "each variant must be an object")
            continue
        _unknown(flags, v, VARIANT, vw)
        vid = v.get("id")
        if not isinstance(vid, str) or not re.match(r"^[A-Za-z0-9_-]{1,40}$", vid or ""):
            _flag(flags, f"{vw}.id", "each variant needs an id (letters, digits, - or _)")
        elif vid == "base":
            _flag(flags, f"{vw}.id", "'base' is the held base picture: choose another id")
        elif vid in ids:
            _flag(flags, f"{vw}.id", f"variant id {vid!r} is used twice")
        else:
            ids.add(vid)
        if not isinstance(v.get("prompt"), str) or not v.get("prompt", "").strip():
            _flag(flags, f"{vw}.prompt", "the variant prompt is missing")
        refs = v.get("reference_urls") or []
        if not isinstance(refs, list) or len(refs) > MAX_REFS - 1:
            _flag(flags, f"{vw}.reference_urls", f"0 to {MAX_REFS - 1} extra reference pictures (the base is always one)")
        else:
            for r, u in enumerate(refs):
                if not _url_ok(u):
                    _flag(flags, f"{vw}.reference_urls[{r}]", "each reference must be an https link")
    timeline = an.get("timeline", [])
    if not isinstance(timeline, list):
        _flag(flags, f"{w}.timeline", "timeline must be a list")
        timeline = []
    used, last = set(), -1.0
    for k, e in enumerate(timeline):
        ew = f"{w}.timeline[{k}]"
        if not isinstance(e, dict):
            _flag(flags, ew, "each timeline entry must be an object like {\"t\": 1.2, \"variant\": \"talk_o\"}")
            continue
        _unknown(flags, e, TIMELINE, ew)
        t = e.get("t")
        if not _num(t) or t < 0:
            _flag(flags, f"{ew}.t", "t must be a number of seconds, 0 or more")
        else:
            if sec_ok and t >= sec:
                _flag(flags, f"{ew}.t", f"t is {t} s, at or after the end of the panel ({sec} s)")
            if t <= last:
                _flag(flags, f"{ew}.t", "timeline times must go up, one entry per moment")
            last = max(last, float(t))
        vid = e.get("variant")
        if vid != "base" and vid not in ids:
            _flag(flags, f"{ew}.variant", f"{vid!r} is not 'base' or one of this panel's variants")
        elif vid in ids:
            used.add(vid)
    for k, v in enumerate(variants):
        if isinstance(v, dict) and v.get("id") in ids and v.get("id") not in used:
            _flag(flags, f"{w}.variants[{k}]", f"variant {v['id']!r} is never used in the timeline: remove it or use it "
                                              "(it would be paid for)")


def validate(shot_list) -> list[dict]:
    """Every problem with a shot list, as flags [{"where", "message"}]. Empty = the list can be priced and run."""
    flags: list = []
    if not isinstance(shot_list, dict):
        return [{"where": "", "message": "the shot list must be a JSON object"}]
    _unknown(flags, shot_list, TOP, "")
    if shot_list.get("version") != 1:
        _flag(flags, "version", "version must be 1")
    if not isinstance(shot_list.get("title", ""), str):
        _flag(flags, "title", "title must be text")
    layout = shot_list.get("layout")
    if layout not in LAYOUTS:
        _flag(flags, "layout", f"layout must be one of {', '.join(LAYOUTS)}")
    cap = shot_list.get("seconds_per_clip_max", 5)
    if not _is_int(cap) or not 2 <= cap <= 30:
        _flag(flags, "seconds_per_clip_max", "seconds_per_clip_max must be a whole number from 2 to 30")
        cap = 30
    shots = shot_list.get("shots")
    if not isinstance(shots, list) or not shots:
        _flag(flags, "shots", "add at least one shot")
        shots = []
    seen = set()
    for i, shot in enumerate(shots):
        w = f"shots[{i}]"
        if not isinstance(shot, dict):
            _flag(flags, w, "each shot must be an object")
            continue
        _unknown(flags, shot, SHOT, w)
        sid = shot.get("id")
        if not isinstance(sid, str) or not re.match(r"^[A-Za-z0-9_-]{1,60}$", sid or ""):
            _flag(flags, f"{w}.id", "each shot needs an id (letters, digits, - or _)")
        elif sid in seen:
            _flag(flags, f"{w}.id", f"shot id {sid!r} is used twice")
        else:
            seen.add(sid)
        stacked = shot.get("stacked_keyframe", False)
        if not isinstance(stacked, bool):
            _flag(flags, f"{w}.stacked_keyframe", "stacked_keyframe must be true or false")
            stacked = False
        if stacked and layout != "stack2":
            _flag(flags, f"{w}.stacked_keyframe", "stacked_keyframe only applies to the stack2 layout")
        if not isinstance(shot.get("caption", ""), str):
            _flag(flags, f"{w}.caption", "caption must be text")
        panels = shot.get("panels")
        want = 1 if (stacked or layout == "single") else 2
        if not isinstance(panels, list) or len(panels) != want:
            why = ("a stacked keyframe has exactly 1 panel entry (the combined prompt for both halves)" if stacked
                   else f"the {layout} layout needs exactly {want} panel entr{'y' if want == 1 else 'ies'}")
            _flag(flags, f"{w}.panels", why)
            panels = panels if isinstance(panels, list) else []
        lengths = []
        for j, p in enumerate(panels):
            pw = f"{w}.panels[{j}]"
            if not isinstance(p, dict):
                _flag(flags, pw, "each panel must be an object")
                continue
            _unknown(flags, p, PANEL, pw)
            kf, cl = p.get("keyframe"), p.get("clip")
            animated = p.get("animation") is not None and cl is None
            if not isinstance(kf, dict):
                _flag(flags, f"{pw}.keyframe", "the keyframe is missing")
            else:
                _unknown(flags, kf, KEYFRAME, f"{pw}.keyframe")
                reuse = kf.get("reuse_url")
                refs = kf.get("reference_urls") or []
                if reuse is not None:
                    if not _url_ok(reuse):
                        _flag(flags, f"{pw}.keyframe.reuse_url", "reuse_url must be an https link to the picture")
                    if refs:
                        _flag(flags, f"{pw}.keyframe.reference_urls",
                              "a reused keyframe is not made again: remove reference_urls (or remove reuse_url)")
                else:
                    if not isinstance(kf.get("prompt"), str) or not kf.get("prompt", "").strip():
                        _flag(flags, f"{pw}.keyframe.prompt", "the keyframe prompt is missing")
                    elif animated and expression_words(kf["prompt"]):
                        _flag(flags, f"{pw}.keyframe.prompt", neutral_base_message(expression_words(kf["prompt"])))
                    if not isinstance(refs, list) or not 1 <= len(refs) <= MAX_REFS:
                        _flag(flags, f"{pw}.keyframe.reference_urls", f"give 1 to {MAX_REFS} reference pictures")
                    else:
                        for k, u in enumerate(refs):
                            if not _url_ok(u):
                                _flag(flags, f"{pw}.keyframe.reference_urls[{k}]", "each reference must be an https link")
                    if kf.get("resolution", "1k") not in KEYFRAME_RES:
                        _flag(flags, f"{pw}.keyframe.resolution", f"keyframe resolution must be {' or '.join(KEYFRAME_RES)}")
            an = p.get("animation")
            if cl is not None and an is not None:
                _flag(flags, pw, "a panel has either a clip or an animation, not both")
                continue
            if an is not None:
                if stacked:
                    _flag(flags, f"{pw}.animation", "limited animation is not supported on a stacked keyframe: "
                                                    "give each panel its own picture (stacked_keyframe false) or use a clip")
                _check_animation(flags, an, f"{pw}.animation", lengths)
                continue
            if not isinstance(cl, dict):
                _flag(flags, f"{pw}.clip", "the clip is missing (or give an animation)")
                continue
            _unknown(flags, cl, CLIP, f"{pw}.clip")
            if not isinstance(cl.get("prompt"), str) or not cl.get("prompt", "").strip():
                _flag(flags, f"{pw}.clip.prompt", "the clip prompt is missing")
            sec = cl.get("seconds", 5)
            if not _is_int(sec) or not 2 <= sec <= 30:
                _flag(flags, f"{pw}.clip.seconds", "clip seconds must be a whole number from 2 to 30")
            elif sec > cap:
                _flag(flags, f"{pw}.clip.seconds", f"clip is {sec} s, longer than seconds_per_clip_max ({cap} s)")
            else:
                lengths.append(sec)
            if cl.get("resolution", "720p") not in CLIP_RES:
                _flag(flags, f"{pw}.clip.resolution", f"clip resolution must be {', '.join(CLIP_RES)}")
            if cl.get("last_image_url") is not None and not _url_ok(cl.get("last_image_url")):
                _flag(flags, f"{pw}.clip.last_image_url", "last_image_url must be an https link")
            if cl.get("seed") is not None and not _is_int(cl.get("seed")):
                _flag(flags, f"{pw}.clip.seed", "seed must be a whole number")
        if len(set(lengths)) > 1:
            _flag(flags, f"{w}.panels", "both panels of a shot must have the same clip seconds")
    music = shot_list.get("music", {})
    if not isinstance(music, dict):
        _flag(flags, "music", "music must be an object like {\"track_id\": null}")
    else:
        _unknown(flags, music, MUSIC, "music")
        if music.get("track_id") is not None and not _is_int(music.get("track_id")):
            _flag(flags, "music.track_id", "track_id must be a track number from the Music library (or null)")
    ec = shot_list.get("end_card", {})
    if not isinstance(ec, dict):
        _flag(flags, "end_card", "end_card must be an object like {\"style\": \"channel\"}")
    else:
        _unknown(flags, ec, END_CARD, "end_card")
        if ec.get("style", "channel") not in END_CARD_STYLES:
            _flag(flags, "end_card.style", f"end card style must be {' or '.join(END_CARD_STYLES)}")
    return flags


def fingerprint(shot_list) -> str:
    """The list's identity for the approval: any edit changes it and voids an earlier approval."""
    return hashlib.sha256(json.dumps(shot_list, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def panel_aspect(shot_list: dict, shot: dict) -> str:
    """9:16 for a single panel or a stacked keyframe; 1:1 per panel of a two-panel shot (cropped to 1080x960)."""
    return "1:1" if shot_list["layout"] == "stack2" and not shot.get("stacked_keyframe") else "9:16"


def _picture_usd(aspect: str, refs: int, resolution: str) -> float:
    """The list price of one Seedream picture made from `refs` reference pictures (free arithmetic)."""
    beat = estimate_beat(2, "480p", aspect, refs, resolution)
    return next(x["usd"] for x in beat["lines"] if x["what"] == "keyframe")


def plan(shot_list: dict) -> list[dict]:
    """The paid steps of a VALID list, in order: per shot and panel a keyframe (or a reused one), then either its clip or
    its face variants (limited animation: no clip step). panel -1 = a stacked keyframe (both halves in one picture, one
    clip; never animated)."""
    steps = []
    for shot in shot_list["shots"]:
        aspect = panel_aspect(shot_list, shot)
        stacked = bool(shot.get("stacked_keyframe"))
        for j, p in enumerate(shot["panels"]):
            panel = -1 if stacked else j
            kf, cl, an = p["keyframe"], p.get("clip"), p.get("animation")
            reuse = kf.get("reuse_url")
            refs = list(kf.get("reference_urls") or [])
            kf_res = kf.get("resolution", "1k")
            if cl is not None:
                beat = estimate_beat(int(cl.get("seconds", 5)), cl.get("resolution", "720p"), aspect,
                                     None if reuse else len(refs), kf_res, cl.get("last_image_url") is not None)
                kf_usd = next((x["usd"] for x in beat["lines"] if x["what"] == "keyframe"), 0.0)
                clip_usd = next(x["usd"] for x in beat["lines"] if x["what"] == "clip")
            else:
                kf_usd = 0.0 if reuse else _picture_usd(aspect, len(refs), kf_res)
            steps.append({"shot_id": shot["id"], "panel": panel, "kind": "keyframe", "engine": KEYFRAME_ENGINE,
                          "prompt": kf.get("prompt", ""), "estimated_usd": kf_usd,
                          "request": {"reference_urls": refs, "reuse_url": reuse, "aspect_ratio": aspect,
                                      "resolution": kf_res}})
            if cl is not None:
                steps.append({"shot_id": shot["id"], "panel": panel, "kind": "clip", "engine": CLIP_ENGINE,
                              "prompt": cl["prompt"], "estimated_usd": clip_usd,
                              "request": {"seconds": int(cl.get("seconds", 5)), "resolution": cl.get("resolution", "720p"),
                                          "aspect_ratio": aspect, "last_image_url": cl.get("last_image_url"),
                                          "seed": cl.get("seed")}})
                continue
            for v in an.get("variants") or []:       # each is an edit of THIS panel's base picture (base + extras as references)
                extra = list(v.get("reference_urls") or [])
                steps.append({"shot_id": shot["id"], "panel": panel, "kind": "variant", "engine": KEYFRAME_ENGINE,
                              "prompt": v["prompt"], "estimated_usd": _picture_usd(aspect, 1 + len(extra), kf_res),
                              "request": {"variant_id": v["id"], "reference_urls": extra, "aspect_ratio": aspect,
                                          "resolution": kf_res}})
    return steps


def estimate_shot_list(shot_list) -> dict:
    """The itemised price of a list at LIST price (free: never calls a provider). Raises ValueError when the list has
    flags. over_ceiling: the total is above the per-run ceiling (ODD_ENGINE_RUN_CEILING_USD), so it cannot be approved."""
    flags = validate(shot_list)
    if flags:
        raise ValueError("the shot list has problems: " + "; ".join(f["message"] for f in flags[:3]))
    steps = plan(shot_list)
    items = []
    for s in steps:
        if s["kind"] == "keyframe" and s["request"]["reuse_url"]:
            what = "keyframe reused ($0)"
        elif s["kind"] == "keyframe":
            what = f"keyframe from {len(s['request']['reference_urls'])} reference picture(s)"
        elif s["kind"] == "variant":
            what = f"face variant {s['request']['variant_id']} (the base + {len(s['request']['reference_urls'])} reference(s))"
        else:
            r = s["request"]
            what = f"clip {r['seconds']} s at {r['resolution']}" + (" with a last frame" if r["last_image_url"] else "")
        item = {"shot_id": s["shot_id"], "panel": s["panel"], "kind": s["kind"], "usd": s["estimated_usd"], "text": what}
        if s["kind"] == "variant":
            item["variant_id"] = s["request"]["variant_id"]
        items.append(item)
    kf = round(sum(i["usd"] for i in items if i["kind"] == "keyframe"), 4)
    clips = round(sum(i["usd"] for i in items if i["kind"] == "clip"), 4)
    variants = round(sum(i["usd"] for i in items if i["kind"] == "variant"), 4)
    total = round(kf + variants + clips, 4)
    ceiling = E.Ceilings.from_env().per_run
    n_kf = sum(1 for s in steps if s["kind"] == "keyframe" and not s["request"]["reuse_url"])
    n_clips = sum(1 for s in steps if s["kind"] == "clip")
    n_var = sum(1 for s in steps if s["kind"] == "variant")
    var_text = f" + {n_var} face variant(s) ${variants:.3f}" if n_var else ""      # unchanged text when there are none
    return {"usd": total, "keyframes_usd": kf, "variants_usd": variants, "clips_usd": clips, "items": items,
            "ceiling_usd": ceiling, "over_ceiling": total > ceiling + 1e-9, "note": REAL_CHARGE_NOTE,
            "text": f"{n_kf} picture(s) ${kf:.3f}{var_text} + {n_clips} clip(s) ${clips:.2f} = ${total:.2f} at list price. "
                    f"{REAL_CHARGE_NOTE}"}


def engines_off(steps: list[dict]) -> list[str]:
    """The engines a run still needs that are off (empty = ready). Reused keyframes need nothing."""
    need = {s["engine"] for s in steps if not (s["kind"] == "keyframe" and (s.get("request") or {}).get("reuse_url"))}
    return sorted(e for e in need if not E.enabled(E.get(e))[0])


def status_text(status: str, done: int = 0, total: int = 0, price: float | None = None, error: str = "") -> str:
    t = STATUS_TEXT.get(status, status)
    return t.format(done=done, total=total, price=f"${price:.2f}" if price is not None else "the price",
                    error=error or "see the details")
