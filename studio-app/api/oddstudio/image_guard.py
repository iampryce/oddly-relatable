"""Spend guard for OpenAI image calls (gpt-image-2), same pattern as the engine layer (engines.py).

Owner 2026-12-10: the OpenAI API draws the layered character art; every call goes through this guard.

    estimate_call(call)      -> Estimate: dollars and every assumption, free, never calls anything
    estimate_run(calls)      -> the whole run, priced before anything is sent
    run(calls, send, ...)    -> SPEND GUARD, then each call through `send` (the caller's HTTP function)

SPEND GUARD (any failure REFUSES; it never only warns)
  1. every call is priced first; the run total is returned to be shown before anything is sent
  2. run total <= per-run ceiling (ODD_IMAGE_RUN_CEILING_USD, default $2.50)
  3. spent today + run total <= daily ceiling (ODD_IMAGE_DAILY_CEILING_USD, default $4.00); today's spend is read from
     the records (actual cost when known, else the estimate)
  4. approve is True (the owner's explicit go). Tests and dry runs never set it; a dry run is recorded and stops here.
  Before EACH call the run and daily ceilings are checked again against what was really spent so far.
  No automatic retries: a failed or rejected layer is redone only in a new run the owner approves.

Every call, dry run and refusal is appended to <records>/<YYYY-MM>.jsonl: model, size, quality, prompt sha256, sha256 of
each reference image, estimated and actual cost (from the response's usage), output path and sha256, status, UTC date.
Keys are never recorded; `send` reads the key only at the moment of the call.

Prices: OpenAI's token rates for gpt-image-2 (developers.openai.com/api/docs/pricing, read 2026-12-10): text input $5,
image input $8, image output $30 per 1M tokens (batch is half, not used). OpenAI publishes no per-image table, so output
tokens per pixel come from our one measured call (2026-11-24, 1536x864 high: 4312 output image tokens; 3 references:
4580 input image tokens), with a 15% safety margin. Only "high" quality is measured, so only "high" is priced.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path

MODEL = "gpt-image-2"
PRICE_SOURCE = "https://developers.openai.com/api/docs/pricing (read 2026-12-10)"
RATE = {"text_in": 5.00, "image_in": 8.00, "image_out": 30.00}       # USD per 1M tokens, standard tier
OUT_TOKENS_PER_PX = {"high": 4312 / (1536 * 864)}                     # measured 2026-11-24
IN_TOKENS_PER_REF = 4580 / 3                                          # measured 2026-11-24 (3 references)
MARGIN = 1.15
CHARS_PER_TOKEN = 4.0


class SpendRefused(Exception):
    """The guard refused. Nothing was sent and nothing was billed."""


@dataclass
class Call:
    id: str                      # layer id, e.g. "head_talk"
    prompt: str
    size: str = "1024x1024"
    quality: str = "high"
    references: list = field(default_factory=list)   # paths (sent to /v1/images/edits); empty = /v1/images/generations
    out: str = ""                # output path


@dataclass
class Estimate:
    usd: float
    tokens: dict
    assumptions: list


def _px(size: str) -> int:
    w, h = (int(v) for v in size.lower().split("x"))
    if w % 16 or h % 16 or max(w, h) > 3840 or max(w, h) > 3 * min(w, h) or not 655_360 <= w * h <= 8_294_400:
        raise ValueError(f"size {size} breaks gpt-image-2's size rules")
    return w * h


def estimate_call(c: Call) -> Estimate:
    if c.quality not in OUT_TOKENS_PER_PX:
        raise ValueError(f"quality {c.quality!r} has no measured price (only {', '.join(OUT_TOKENS_PER_PX)})")
    out_t = round(_px(c.size) * OUT_TOKENS_PER_PX[c.quality] * MARGIN)
    img_t = round(len(c.references) * IN_TOKENS_PER_REF * MARGIN)
    txt_t = round(len(c.prompt) / CHARS_PER_TOKEN * MARGIN)
    usd = (out_t * RATE["image_out"] + img_t * RATE["image_in"] + txt_t * RATE["text_in"]) / 1e6
    return Estimate(round(usd, 4), {"image_out": out_t, "image_in": img_t, "text_in": txt_t},
                    [f"{MODEL} {c.size} {c.quality}, {len(c.references)} reference(s)",
                     f"token rates from {PRICE_SOURCE}", f"tokens per pixel measured 2026-11-24, +{round((MARGIN - 1) * 100)}%"])


def cost_from_usage(usage: dict) -> float:
    """Actual dollars from the response's usage block."""
    d = usage.get("input_tokens_details") or {}
    img_in, txt_in = d.get("image_tokens", 0), d.get("text_tokens", 0)
    out = (usage.get("output_tokens_details") or {}).get("image_tokens", usage.get("output_tokens", 0))
    return round((img_in * RATE["image_in"] + txt_in * RATE["text_in"] + out * RATE["image_out"]) / 1e6, 4)


def estimate_run(calls: list[Call]) -> float:
    return round(sum(estimate_call(c).usd for c in calls), 4)


# ------------------------------------------------------------------ ceilings and records
@dataclass
class Ceilings:
    per_run: float
    daily: float

    @classmethod
    def from_env(cls) -> "Ceilings":
        return cls(float(os.environ.get("ODD_IMAGE_RUN_CEILING_USD", "2.50")),
                   float(os.environ.get("ODD_IMAGE_DAILY_CEILING_USD", "4.00")))


def records_dir() -> Path:
    d = os.environ.get("ODD_IMAGE_RECORDS_DIR")
    if d:
        return Path(d)
    from .config import get_settings
    return Path(get_settings().work_dir) / "image-records"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _sha(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _write(rec: dict, folder: Path) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{rec['date'][:7]}.jsonl", "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def read_records(folder: Path) -> list[dict]:
    out = []
    if folder.is_dir():
        for f in sorted(folder.glob("*.jsonl")):
            out += [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    return out


def spent_today(folder: Path) -> float:
    day = _now()[:10]
    return round(sum(float(r["actual_usd"] if r.get("actual_usd") is not None else r.get("estimated_usd") or 0)
                     for r in read_records(folder)
                     if r.get("date", "").startswith(day) and r.get("status") in ("sent", "done", "failed_after_send")), 4)


def _record(run_id: str, c: Call, est: Estimate | None, status: str, approve: bool, **extra) -> dict:
    rec = {"id": uuid.uuid4().hex, "run": run_id, "date": _now(), "layer": c.id, "model": MODEL, "size": c.size,
           "quality": c.quality, "prompt_sha256": hashlib.sha256(c.prompt.encode()).hexdigest(), "approved": approve,
           "references": [{"path": str(p), "sha256": _sha(p)} for p in c.references if Path(p).is_file()],
           "estimated_usd": est.usd if est else None, "actual_usd": None, "output": None, "output_sha256": None,
           "status": status}
    rec.update(extra)
    return rec


# ------------------------------------------------------------------ the run
def run(calls: list[Call], send=None, approve: bool = False, dry_run: bool = False,
        ceilings: Ceilings | None = None, folder: Path | None = None) -> list[dict]:
    """Guard the whole run, then send each call once. `send(call) -> {"output": path, "usage": {...}}` does the HTTP
    call (only reached with approve=True). Returns the records written."""
    ceilings = ceilings or Ceilings.from_env()
    folder = Path(folder) if folder else records_dir()
    run_id = uuid.uuid4().hex[:12]
    ests = [estimate_call(c) for c in calls]
    total = round(sum(e.usd for e in ests), 4)

    def refuse(msg):
        _write({"id": uuid.uuid4().hex, "run": run_id, "date": _now(), "status": "refused", "reason": msg,
                "estimated_usd": total, "layers": [c.id for c in calls], "approved": approve}, folder)
        raise SpendRefused(msg)

    if total > ceilings.per_run + 1e-9:
        refuse(f"run estimate ${total:.2f} is above the per-run ceiling ${ceilings.per_run:.2f} (nothing was sent)")
    today = spent_today(folder)
    if today + total > ceilings.daily + 1e-9:
        refuse(f"${today:.2f} spent today + ${total:.2f} is above the daily ceiling ${ceilings.daily:.2f} (nothing was sent)")
    if dry_run:
        return [_write(_record(run_id, c, e, "dry_run", approve), folder) for c, e in zip(calls, ests)]
    if not approve:
        refuse(f"paid run (${total:.2f}) needs the owner's explicit go (approve=True); nothing was sent")
    if send is None:
        raise ValueError("send is required for a real run")
    out, run_spent = [], 0.0
    for c, e in zip(calls, ests):
        if run_spent + e.usd > ceilings.per_run + 1e-9 or spent_today(folder) + e.usd > ceilings.daily + 1e-9:
            refuse(f"{c.id}: stopping, the next call would pass a ceiling (run ${run_spent:.2f}, today "
                   f"${spent_today(folder):.2f})")
        try:
            res = send(c)
        except Exception as ex:   # billed or not is unknown: the estimate stays counted against today
            out.append(_write(_record(run_id, c, e, "failed_after_send", approve,
                                      reason=f"{type(ex).__name__}: {str(ex)[:300]}"), folder))
            run_spent += e.usd
            continue
        actual = cost_from_usage(res["usage"]) if res.get("usage") else None
        run_spent += actual if actual is not None else e.usd
        outp = res.get("output")
        out.append(_write(_record(run_id, c, e, "done", approve, actual_usd=actual, usage=res.get("usage"),
                                  output=str(outp) if outp else None,
                                  output_sha256=_sha(outp) if outp and Path(outp).is_file() else None), folder))
    return out
