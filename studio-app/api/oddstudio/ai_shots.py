"""AI shots (step 2): a shot list -> keyframes (Seedream 5.5 edit) -> the owner checks them -> clips (Wan 3.0
image-to-video) -> a 9:16 video assembled by ffmpeg -> final approval -> export with music. This module holds the shot
list schema (v1), its flags, the price of a list and the plan of paid steps; ai_shots_job.py runs it and
ai_shots_routes.py is the API. Plain data and arithmetic: no network, no database, no spend.

Shot list v1
  {"version": 1, "title": "...", "layout": "single" | "stack2", "seconds_per_clip_max": 5,
   "shots": [{"id": "b1", "stacked_keyframe": false, "caption": "...",
              "panels": [{"keyframe": {"prompt", "reference_urls": [...], "reuse_url": null, "resolution": "1k"},
                          "clip": {"prompt", "seconds": 5, "resolution": "720p", "last_image_url": null, "seed": null}}]}],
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
PANEL = {"keyframe", "clip"}
KEYFRAME = {"prompt", "reference_urls", "reuse_url", "resolution"}
CLIP = {"prompt", "seconds", "resolution", "last_image_url", "seed"}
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
                    if not isinstance(refs, list) or not 1 <= len(refs) <= MAX_REFS:
                        _flag(flags, f"{pw}.keyframe.reference_urls", f"give 1 to {MAX_REFS} reference pictures")
                    else:
                        for k, u in enumerate(refs):
                            if not _url_ok(u):
                                _flag(flags, f"{pw}.keyframe.reference_urls[{k}]", "each reference must be an https link")
                    if kf.get("resolution", "1k") not in KEYFRAME_RES:
                        _flag(flags, f"{pw}.keyframe.resolution", f"keyframe resolution must be {' or '.join(KEYFRAME_RES)}")
            if not isinstance(cl, dict):
                _flag(flags, f"{pw}.clip", "the clip is missing")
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


def plan(shot_list: dict) -> list[dict]:
    """The paid steps of a VALID list, in order: per shot and panel a keyframe (or a reused one) and a clip. panel -1 =
    a stacked keyframe (both halves in one picture, one clip)."""
    steps = []
    for shot in shot_list["shots"]:
        aspect = panel_aspect(shot_list, shot)
        stacked = bool(shot.get("stacked_keyframe"))
        for j, p in enumerate(shot["panels"]):
            panel = -1 if stacked else j
            kf, cl = p["keyframe"], p["clip"]
            reuse = kf.get("reuse_url")
            refs = list(kf.get("reference_urls") or [])
            beat = estimate_beat(int(cl.get("seconds", 5)), cl.get("resolution", "720p"), aspect,
                                 None if reuse else len(refs), kf.get("resolution", "1k"),
                                 cl.get("last_image_url") is not None)
            kf_usd = next((x["usd"] for x in beat["lines"] if x["what"] == "keyframe"), 0.0)
            clip_usd = next(x["usd"] for x in beat["lines"] if x["what"] == "clip")
            steps.append({"shot_id": shot["id"], "panel": panel, "kind": "keyframe", "engine": KEYFRAME_ENGINE,
                          "prompt": kf.get("prompt", ""), "estimated_usd": kf_usd,
                          "request": {"reference_urls": refs, "reuse_url": reuse, "aspect_ratio": aspect,
                                      "resolution": kf.get("resolution", "1k")}})
            steps.append({"shot_id": shot["id"], "panel": panel, "kind": "clip", "engine": CLIP_ENGINE,
                          "prompt": cl["prompt"], "estimated_usd": clip_usd,
                          "request": {"seconds": int(cl.get("seconds", 5)), "resolution": cl.get("resolution", "720p"),
                                      "aspect_ratio": aspect, "last_image_url": cl.get("last_image_url"),
                                      "seed": cl.get("seed")}})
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
        else:
            r = s["request"]
            what = f"clip {r['seconds']} s at {r['resolution']}" + (" with a last frame" if r["last_image_url"] else "")
        items.append({"shot_id": s["shot_id"], "panel": s["panel"], "kind": s["kind"], "usd": s["estimated_usd"],
                      "text": what})
    kf = round(sum(i["usd"] for i in items if i["kind"] == "keyframe"), 4)
    clips = round(sum(i["usd"] for i in items if i["kind"] == "clip"), 4)
    total = round(kf + clips, 4)
    ceiling = E.Ceilings.from_env().per_run
    n_kf = sum(1 for s in steps if s["kind"] == "keyframe" and not s["request"]["reuse_url"])
    n_clips = sum(1 for s in steps if s["kind"] == "clip")
    return {"usd": total, "keyframes_usd": kf, "clips_usd": clips, "items": items, "ceiling_usd": ceiling,
            "over_ceiling": total > ceiling + 1e-9, "note": REAL_CHARGE_NOTE,
            "text": f"{n_kf} picture(s) ${kf:.3f} + {n_clips} clip(s) ${clips:.2f} = ${total:.2f} at list price. "
                    f"{REAL_CHARGE_NOTE}"}


def engines_off(steps: list[dict]) -> list[str]:
    """The engines a run still needs that are off (empty = ready). Reused keyframes need nothing."""
    need = {s["engine"] for s in steps if not (s["kind"] == "keyframe" and (s.get("request") or {}).get("reuse_url"))}
    return sorted(e for e in need if not E.enabled(E.get(e))[0])


def status_text(status: str, done: int = 0, total: int = 0, price: float | None = None, error: str = "") -> str:
    t = STATUS_TEXT.get(status, status)
    return t.format(done=done, total=total, price=f"${price:.2f}" if price is not None else "the price",
                    error=error or "see the details")
