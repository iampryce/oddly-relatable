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


@register
class PolloWan30Reference(Adapter):
    """Pollo API, Wan 3.0 reference-to-video: DISABLED STUB. Docs (docs.pollo.ai/alibaba/wan-v3-0.md, read 2026-11-28):
    POST /v1/generation/alibaba/wan-v3-0/video, input.refs (at most 10 images), 2-30 s, 480p/720p/1080p,
    generateAudio defaults to TRUE (must be sent false). Price from api.pollo.ai/pricing as checked by the owner."""
    id = "pollo-wan-3.0-reference"
    provider = "pollo"
    model = "alibaba/wan-v3-0"
    label = "Wan 3.0 reference-to-video (Pollo API)"
    caps = Capabilities(modes=("reference",), max_refs=10, min_seconds=2, max_seconds=30,
                        resolutions=("480p",), aspect_ratios=("16:9", "9:16", "1:1"), audio_off=True, audio_on=True)
    price = Price(per_second={"480p": 0.0498}, unit="per output second", source="https://api.pollo.ai/pricing",
                  checked="2026-11-28", note="price checked by the owner; 720p/1080p not recorded; top-ups start at $80")
    terms = Terms("unknown", source="pollo.ai terms not reachable to automated reads",
                  note="commercial use, ownership and use of uploads unknown")
    key_name, key_env = "", "POLLO_API_KEY"
    implemented = False
    off_reason = "off until the owner supplies a Pollo key and the terms are checked"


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
