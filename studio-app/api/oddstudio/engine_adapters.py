"""Video engine adapters (see engines.py). Every price, limit and terms status here is DATA with its source and date.

Registered on import of engines.engines(). Adding an engine = one class here plus its tests; nothing else changes.
Network clients are imported only inside submit(), so the data and the guard work without the web stack.
"""
from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from .engines import Adapter, Capabilities, EngineRefused, Price, Terms, register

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
