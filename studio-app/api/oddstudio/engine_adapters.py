"""Video engine adapters (see engines.py). Every price, limit and terms status here is DATA with its source and date.

Registered on import of engines.engines(). Adding an engine = one class here plus its tests; nothing else changes.
Network clients are imported only inside submit(), so the data and the guard work without the web stack.
"""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from .engines import Adapter, Capabilities, EngineRefused, Estimate, Price, Request, Terms, estimate_cost, register

ASPECTS_SEEDANCE = ("16:9", "9:16", "4:3", "3:4", "1:1", "21:9")


def _db(ctx: dict):
    """The caller's database session (the providers' shared experimental-budget ledger lives there), else a new one."""
    if ctx.get("db") is not None:
        return ctx["db"]
    from .db import new_session
    ctx["db"] = new_session()
    return ctx["db"]


def _out(ctx: dict, req, ext: str = "mp4") -> Path:
    out = Path(ctx.get("out") or f"engine-{req.engine}.{ext}")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


@register
class WaveSpeedSeedance20Reference(Adapter):
    """Seedance 2.0 reference-to-video on WaveSpeed. Checked 2026-11-28 in WaveSpeed's API docs: reference_images is an
    array of 0-9 image URLs (prompt refers to them as @Image 1, @Image 2, ...), duration is a whole number 4-15 s,
    resolution 480p/720p/1080p/4k, generate_audio defaults to TRUE (we always send it), no seed field is documented.
    So 2 references and 15 s are accepted."""
    id = "wavespeed-seedance-2.0-reference"
    provider = "wavespeed"
    model = "bytedance/seedance-2.0/reference-to-video"
    label = "Seedance 2.0 reference-to-video (WaveSpeed)"
    caps = Capabilities(modes=("reference", "text"), max_refs=9, min_seconds=4, max_seconds=15,
                        resolutions=("480p", "720p"), aspect_ratios=ASPECTS_SEEDANCE, audio_off=True, audio_on=True)
    price = Price(per_second={"480p": 0.12, "720p": 0.24}, unit="per output second, whole seconds",
                  source="https://wavespeed.ai/models/bytedance/seedance-2.0/reference-to-video", checked="2026-11-28",
                  note="list price; the page also shows 10% off ($0.108 / $0.216 per s); budgeted at list. "
                       "1080p/4k prices not read, so not offered here")
    terms = Terms("unknown", note="ByteDance Seedance output terms via WaveSpeed not checked yet")
    key_name, key_env = "wavespeed_api_key", "WAVESPEED_API_KEY"
    implemented = True

    def body(self, req, urls: list[str]) -> dict:
        return {"prompt": req.prompt, "reference_images": urls, "duration": int(req.duration_s),
                "resolution": req.resolution, "aspect_ratio": req.aspect_ratio, "generate_audio": bool(req.audio)}

    def submit(self, req, ctx):
        from . import wavespeed
        urls = [wavespeed.upload(Path(p)) for p in req.references]       # uploads are free (not generations)
        est = round(self.price.per_second[req.resolution] * self.billed_seconds(req), 4)
        out = _out(ctx, req)
        data, tm = wavespeed.run(_db(ctx), self.model, self.body(req, urls), est, req.note or self.id, out,
                                 ctx.get("log") or print)
        return {"job_id": tm.get("request_id"), "output": out, "actual_usd": None, "seed": None, "provider_data": {
            "output_url": tm.get("output_url"), "seconds": tm.get("seconds")}}



# ------------------------------------------------------------------ AI shots (keyframe image, then a clip from it)
# Both checked 2026-12-05 against WaveSpeed's live model schemas and price quotes (owner, WaveSpeed MCP in the chat
# session). Budgeted at LIST price (WaveSpeed shows about 5-10% off). Terms unknown: off until the owner names them in
# ODD_ENGINES_ENABLED.
ASPECTS_SEEDREAM = ("1:1", "1:2", "2:1", "1:3", "3:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9",
                    "9:21", "21:9")
ASPECTS_WAN3 = ("16:9", "9:16", "1:1", "4:3", "3:4")


@register
class WaveSpeedSeedream55Edit(Adapter):
    """Seedream 5.5 edit on WaveSpeed: the KEYFRAME maker (one full-frame still from 1-10 reference images: the owner's
    sheet, a previous keyframe). Live schema 2026-12-05: required prompt, images (array, max 10); optional aspect_ratio,
    resolution 1k (default) | 1.5k | 2k | 3k, output_format png (default) | jpeg, background auto | transparent | opaque.
    No seed field. Billed per image, not per second: duration_s is ignored (send 1).
    Price: live quote 2 images, 9:16, 1k = $0.036 list ($0.0342 discounted). The split behind it (a $0.02 output fee plus
    $0.008 per reference image) is from the web page and NOT verified for other counts; 1.5k is priced as 1k per the web
    page; 2k and 3k are refused until their prices are confirmed."""
    id = "wavespeed-seedream-5.5-edit"
    provider = "wavespeed"
    model = "bytedance/seedream-v5.5/edit"
    label = "Seedream 5.5 edit: keyframe image (WaveSpeed)"
    caps = Capabilities(modes=("reference",), max_refs=10, min_seconds=0, max_seconds=1, resolutions=("1k", "1.5k"),
                        aspect_ratios=ASPECTS_SEEDREAM, audio_off=True, audio_on=False)
    OUTPUT_FEE = 0.02          # per image (1k and 1.5k)
    PER_REFERENCE = 0.008      # per input image (web page; the live quote confirms only the 2-image total)
    price = Price(per_second={"1k": OUTPUT_FEE, "1.5k": OUTPUT_FEE},
                  unit="per image: $0.02 output fee + $0.008 per reference image (list)",
                  source="WaveSpeed live quote via the WaveSpeed MCP (2 images, 9:16, 1k = $0.036 list) + "
                         "https://wavespeed.ai/models/bytedance/seedream-v5.5/edit",
                  checked="2026-12-05",
                  note="only the 2-reference 1k total is verified live; 2k/3k not offered until confirmed")
    terms = Terms("unknown", note="ByteDance Seedream output terms via WaveSpeed not checked yet")
    key_name, key_env = "wavespeed_api_key", "WAVESPEED_API_KEY"
    implemented = True

    def estimate(self, req):
        n = len(req.references)
        usd = round(self.OUTPUT_FEE + self.PER_REFERENCE * n, 4)
        return Estimate(usd=usd, billed_seconds=0, rate=0.0, basis=f"1 image + {n} reference(s)", assumptions=[
            f"{self.provider} {self.model}", f"1 image at {req.resolution}, {req.aspect_ratio}, {n} reference image(s)",
            f"${self.OUTPUT_FEE:.3f} output fee + {n} x ${self.PER_REFERENCE:.3f} per reference (list; "
            f"source {self.price.source}, checked {self.price.checked})", self.price.note])

    def body(self, req, urls: list[str]) -> dict:
        return {"prompt": req.prompt, "images": urls, "aspect_ratio": req.aspect_ratio, "resolution": req.resolution,
                "output_format": "png"}

    def submit(self, req, ctx):
        from . import wavespeed
        urls = [wavespeed.upload(Path(p)) for p in req.references]       # uploads are free (not generations)
        est = self.estimate(req).usd
        out = _out(ctx, req, "png")
        data, tm = wavespeed.run(_db(ctx), self.model, self.body(req, urls), est, req.note or self.id, out,
                                 ctx.get("log") or print, accepted=ctx.get("accepted"), max_bytes=ctx.get("max_bytes"))
        return {"job_id": tm.get("request_id"), "output": out, "actual_usd": None, "seed": None, "provider_data": {
            "output_url": tm.get("output_url"), "seconds": tm.get("seconds")}}


@register
class WaveSpeedWan30Image(Adapter):
    """Wan 3.0 image-to-video on WaveSpeed: the CLIP maker. Live schema 2026-12-05: required image (first frame),
    prompt; optional last_image (first+last frame control), resolution 480p | 720p (default) | 1080p, aspect_ratio
    16:9 | 9:16 | 1:1 | 4:3 | 3:4, duration integer 2-30 (default 5; 1 is rejected by the API), enable_prompt_expansion
    (default false), generate_audio (DEFAULT TRUE: we always send false), seed (-1 = random).
    Modes: "image" = references [first frame]; "first_last" = references [first frame, last frame].
    Price: live quote 5 s at 720p = $0.50 list ($0.45 discounted); $0.05 / $0.10 / $0.20 per second (480p/720p/1080p)."""
    id = "wavespeed-wan-3.0-image"
    provider = "wavespeed"
    model = "alibaba/wan-3.0/image-to-video"
    label = "Wan 3.0 image-to-video, first (+ last) frame, audio off (WaveSpeed)"
    caps = Capabilities(modes=("image", "first_last"), max_refs=2, min_seconds=2, max_seconds=30,
                        resolutions=("480p", "720p", "1080p"), aspect_ratios=ASPECTS_WAN3, audio_off=True, audio_on=False)
    price = Price(per_second={"480p": 0.05, "720p": 0.10, "1080p": 0.20},
                  unit="per output second, whole seconds, 2-30 s (list)",
                  source="WaveSpeed live quote via the WaveSpeed MCP (5 s 720p = $0.50 list) + "
                         "https://wavespeed.ai/models/alibaba/wan-3.0/image-to-video",
                  checked="2026-12-05", minimum_seconds=2,
                  note="WaveSpeed shows about 10% off ($0.45 for 5 s 720p); budgeted at list")
    terms = Terms("unknown", note="Alibaba Wan output terms via WaveSpeed not checked yet")
    key_name, key_env = "wavespeed_api_key", "WAVESPEED_API_KEY"
    implemented = True

    def extra_checks(self, req):
        need = {"image": 1, "first_last": 2}.get(req.mode)
        if need is not None and len(req.references) != need:
            return [f"mode {req.mode!r} needs exactly {need} image(s) (first frame{', last frame' if need == 2 else ''}),"
                    f" got {len(req.references)}"]
        return []

    def body(self, req, urls: list[str]) -> dict:
        b = {"prompt": req.prompt, "image": urls[0], "resolution": req.resolution, "aspect_ratio": req.aspect_ratio,
             "duration": int(req.duration_s), "generate_audio": False, "enable_prompt_expansion": False}
        if req.mode == "first_last":
            b["last_image"] = urls[1]
        if req.seed is not None:
            b["seed"] = int(req.seed)
        return b

    def submit(self, req, ctx):
        from . import wavespeed
        urls = [wavespeed.upload(Path(p)) for p in req.references]       # uploads are free (not generations)
        est = round(self.price.per_second[req.resolution] * self.billed_seconds(req), 4)
        out = _out(ctx, req)
        data, tm = wavespeed.run(_db(ctx), self.model, self.body(req, urls), est, req.note or self.id, out,
                                 ctx.get("log") or print, accepted=ctx.get("accepted"), max_bytes=ctx.get("max_bytes"))
        return {"job_id": tm.get("request_id"), "output": out, "actual_usd": None, "seed": req.seed, "provider_data": {
            "output_url": tm.get("output_url"), "seconds": tm.get("seconds")}}


KEYFRAME_ENGINE, CLIP_ENGINE = WaveSpeedSeedream55Edit.id, WaveSpeedWan30Image.id


def estimate_beat(seconds: int, resolution: str = "720p", aspect_ratio: str = "9:16", keyframe_refs: int | None = None,
                  keyframe_resolution: str = "1k", last_frame: bool = False) -> dict:
    """Price of ONE beat of an AI shot list, before anything exists (free; never calls a provider).
    keyframe_refs=None: the keyframe already exists (an accepted one is reused, $0); otherwise a new keyframe is made from
    that many reference images. The clip is `seconds` long from the keyframe (plus a last frame when last_frame).
    Returns {"usd", "lines": [{"what", "usd", "text"}], "text"}; refusals (bad duration, tier, aspect) raise EngineRefused."""
    lines = []
    if keyframe_refs is not None:
        kf = Request(engine=KEYFRAME_ENGINE, mode="reference", prompt="", duration_s=1, resolution=keyframe_resolution,
                     aspect_ratio=aspect_ratio, references=[f"ref{i + 1}" for i in range(int(keyframe_refs))])
        e = estimate_cost(kf, check_files=False)
        lines.append({"what": "keyframe", "usd": e.usd, "text": e.text()})
    clip = Request(engine=CLIP_ENGINE, mode="first_last" if last_frame else "image", prompt="", duration_s=int(seconds),
                   resolution=resolution, aspect_ratio=aspect_ratio,
                   references=["first", "last"] if last_frame else ["first"])
    e = estimate_cost(clip, check_files=False)
    lines.append({"what": "clip", "usd": e.usd, "text": e.text()})
    usd = round(sum(x["usd"] for x in lines), 4)
    return {"usd": usd, "lines": lines, "text": f"${usd:.3f}: " + " + ".join(f"{x['what']} ${x['usd']:.3f}" for x in lines)}


@register
class FalKling26ProImage(Adapter):
    """The EXISTING Kling 2.6 Pro image-to-video route of the shot comparison (shot_compare.MODELS on fal.ai), wrapped:
    same endpoint, rate, negative prompt and fal.run client. shot_compare keeps calling fal.run directly; this only lets
    the same model be called through the engine interface."""
    id = "fal-kling-2.6-pro-image"
    provider = "fal"
    model = "fal-ai/kling-video/v2.6/pro/image-to-video"
    label = "Kling 2.6 Pro image-to-video, audio off (fal.ai)"
    caps = Capabilities(modes=("image",), max_refs=1, durations=(5, 10), resolutions=("1080p",),
                        aspect_ratios=("16:9", "9:16", "1:1"), audio_off=True, audio_on=False)
    price = Price(per_second={"1080p": 0.07}, unit="per output second, 5 or 10 s clips",
                  source="shot_compare.py (fal.ai price list, 2026-11-21)", checked="2026-11-21",
                  note="fal takes no resolution field; the output size follows the model (recorded as 1080p, not re-verified)")
    terms = Terms("unknown", note="Kling terms not yet confirmed in writing: not for publishing")
    key_name, key_env = "fal_key", "FAL_KEY"
    implemented = True

    def body(self, req) -> dict:
        from .shot_compare import NEGATIVE
        p = Path(req.references[0])
        mime = mimetypes.guess_type(str(p))[0] or "image/png"
        return {"prompt": req.prompt, "start_image_url": f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}",
                "duration": str(int(req.duration_s)), "generate_audio": False, "negative_prompt": NEGATIVE}

    def submit(self, req, ctx):
        from . import fal
        from .shot_compare import MODELS
        m = MODELS["kling-2.6-pro-i2v"]
        if m["endpoint"] != self.model or abs(m["rate"] - self.price.per_second["1080p"]) > 1e-9:
            raise EngineRefused(f"{self.id}: shot_compare's Kling entry changed; update this adapter's data first")
        est = round(m["rate"] * int(req.duration_s), 4)
        out = _out(ctx, req)
        data, tm = fal.run(_db(ctx), m["endpoint"], m["label"], self.body(req), est, req.note or self.id, out,
                           ctx.get("log") or print)
        return {"job_id": tm.get("request_id"), "output": out, "actual_usd": est, "seed": None}


POLLO_API = "https://pollo.ai/api/platform"
_pollo_http = None      # tests only: an object with .post(url, headers=, json=) and .get(url, headers=) like httpx
_pollo_sleep = None     # tests only


def _http():
    if _pollo_http is not None:
        return _pollo_http
    import httpx
    return httpx


def studio_public_url(path: Path) -> str:
    """A short-lived HTTPS URL for a local reference image, served by the studio's own storage (signed, 2 h)."""
    import hashlib
    from .comparison import public_url
    from .storage import storage
    key = f"engine-refs/{hashlib.sha256(Path(path).read_bytes()).hexdigest()[:24]}{Path(path).suffix.lower()}"
    st = storage()
    st.put_file(key, Path(path), mimetypes.guess_type(str(path))[0] or "image/png")
    url = public_url(st.url(key, 7200))
    if not url.startswith("https://"):
        raise EngineRefused("Pollo needs HTTPS reference URLs: set PUBLIC_URL to the studio's public address")
    return url


@register
class PolloWan30Reference(Adapter):
    """Pollo API, Wan 3.0 reference-to-video. Docs read 2026-11-29 (docs.pollo.ai/alibaba/wan-v3-0.md,
    /task/get-task-status.md): POST {POLLO_API}/v1/generation/alibaba/wan-v3-0/video, header x-api-key, body
    {"input": {"refs": [{"url", "type"}], "prompt", "duration" 2-30, "aspectRatio", "resolution", "generateAudio",
    "seed"}} -> {"taskId", "status"}; poll GET /v1/generation/{taskId}/status -> generations[0].status
    waiting|processing|succeed|failed, .url (kept 14 days), costUsd (credits are charged at submission).
    References must be HTTP(S) URLs (no upload endpoint is documented): the studio's signed storage URL is used.
    The API docs list no "Pollo 3.0" model: the app's "Pollo 3.0" is not shown to be this model (owner to confirm).
    OFF by default: no key on the server and the terms are unchecked; the owner enables it by name after both."""
    id = "pollo-wan-3.0-reference"
    provider = "pollo"
    model = "alibaba/wan-v3-0"
    label = "Wan 3.0 reference-to-video (Pollo API)"
    caps = Capabilities(modes=("reference",), max_refs=10, min_seconds=2, max_seconds=30, resolutions=("480p",),
                        aspect_ratios=("adaptive", "16:9", "9:16", "4:3", "3:4", "1:1"), audio_off=True, audio_on=True)
    price = Price(per_second={"480p": 0.0498}, unit="per output second (credits charged at submission; $0.06/credit)",
                  source="https://api.pollo.ai/pricing", checked="2026-11-28",
                  note="price checked by the owner; 720p/1080p not recorded, so not offered; top-ups start at $80")
    terms = Terms("unknown", source="no terms page linked from docs.pollo.ai; pollo.ai refuses automated reads",
                  note="commercial use, ownership and use of uploads unknown")
    key_name, key_env = "", "POLLO_API_KEY"
    implemented = True
    POLL_S, TIMEOUT_S = 3.0, 1800

    def body(self, req, urls: list[str]) -> dict:
        inp = {"refs": [{"url": u, "type": "image"} for u in urls], "prompt": req.prompt, "duration": int(req.duration_s),
               "aspectRatio": req.aspect_ratio, "resolution": req.resolution, "generateAudio": bool(req.audio)}
        if req.seed is not None:
            inp["seed"] = int(req.seed)
        return {"input": inp}

    def submit(self, req, ctx):
        import os
        import time
        key = os.environ.get(self.key_env, "").strip()
        if not key:
            raise EngineRefused(f"{self.id}: no key ({self.key_env})")
        url_for = ctx.get("url_for") or studio_public_url
        urls = [url_for(Path(p)) for p in req.references]
        http, h = _http(), {"x-api-key": key, "Content-Type": "application/json"}
        r = http.post(f"{POLLO_API}/v1/generation/alibaba/wan-v3-0/video", headers=h, json=self.body(req, urls))
        if r.status_code >= 400:     # refused: not charged; never retried
            raise EngineRefused(f"{self.id}: submit HTTP {r.status_code}: {r.text[:300].replace(key, '***')}")
        tid = ((r.json() or {}).get("data") or r.json() or {}).get("taskId")
        if not tid:
            raise EngineRefused(f"{self.id}: no taskId in the answer")
        log, sleep, t0 = ctx.get("log") or print, _pollo_sleep or time.sleep, time.time()
        log(f"Pollo: task {tid} accepted")
        while True:
            g = http.get(f"{POLLO_API}/v1/generation/{tid}/status", headers={"x-api-key": key})
            d = (g.json() or {}).get("data") or g.json() or {}
            gen = (d.get("generations") or [{}])[0]
            st = gen.get("status") or d.get("status")
            if st == "succeed" and gen.get("url"):
                break
            if st == "failed":
                raise RuntimeError(f"Pollo task {tid} failed: {str(gen.get('failMsg') or '')[:300]}")
            if time.time() - t0 > self.TIMEOUT_S:
                raise RuntimeError(f"Pollo task {tid}: no result after {self.TIMEOUT_S} s")
            sleep(self.POLL_S)
        out = _out(ctx, req)
        out.write_bytes(http.get(gen["url"], headers={}).content)
        actual = d.get("costUsd")
        return {"job_id": tid, "output": out, "actual_usd": float(actual) if actual is not None else None,
                "seed": req.seed, "provider_data": {"output_url": gen["url"], "credit": d.get("credit")}}


@register
class FalStub(Adapter):
    """fal.ai as a generic engine: interface stub only (no implementation yet). fal's existing models stay reachable
    through their own routes (fal.py, shot_compare.py)."""
    id = "fal-generic"
    provider = "fal"
    model = "(any fal model)"
    label = "fal.ai (stub)"
    terms = Terms("unknown")
    key_name, key_env = "fal_key", "FAL_KEY"
    implemented = False
    off_reason = "interface stub only: no implementation yet"

@register
class CodeEngine(Adapter):
    """The code engine (code_engine/): Explainer Shorts drawn and animated in code, rendered on the studio's own CPU.
    $0, our own code and drawings, no key; the spend guard passes it (approve is only needed above $0) and it is
    recorded like every generation. The request's prompt is JSON, a render source (code_engine/render.load_scene):
    {"story": <hand-keyframed story id>, "set": <set id>} or {"story_json": {...}} (compiled by code_engine/compiler).
    ctx may carry "music" (a licensed track path) and "fade_s"."""
    id = "code-engine"
    provider = "code"
    model = "code-engine-v1"
    label = "Code engine (vector drawing + keyframes, local CPU)"
    caps = Capabilities(modes=("code",), max_refs=0, min_seconds=1, max_seconds=120, resolutions=("1080p",),
                        aspect_ratios=("9:16",), audio_off=True, audio_on=False)
    price = Price(per_second={"1080p": 0.0}, unit="local CPU (about 70 s of render per 32 s video on the server)",
                  source="our own code", checked="2026-11-29")
    terms = Terms("yes", note="our own code and drawings")
    implemented = True

    def key_present(self) -> bool:
        return True

    def submit(self, req, ctx):
        import json
        from .code_engine.render import load_scene, render_video
        source = json.loads(req.prompt or "{}")
        out = _out(ctx, req)
        r = render_video(load_scene(source), out, seconds=ctx.get("seconds") or req.duration_s, progress=ctx.get("progress"))
        if ctx.get("music"):
            from .code_engine.music import add_music
            mixed = out.with_name(out.stem + "-music.mp4")
            add_music(out, mixed, Path(ctx["music"]), float(ctx.get("fade_s") or 1.0))
            out = mixed
        log = ctx.get("log") or print
        log(f"Code engine: {r['frames']} frames on set {r['set']} in {r['render_seconds']} s")
        return {"job_id": None, "output": out, "actual_usd": 0.0, "seed": None,
                "provider_data": {"set": r["set"], "frames": r["frames"], "render_seconds": r["render_seconds"]}}
