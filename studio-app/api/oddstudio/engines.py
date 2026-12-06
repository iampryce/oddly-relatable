"""Swappable video engines: one interface, many provider adapters (owner request 2026-11-28).

Each adapter declares what it can do AS DATA (modes, reference limits, durations, resolutions, aspect ratios, whether
audio can be switched off), its price table (with source URL and the date it was checked), its billing unit and the
state of its commercial-use terms. The core never trusts a caller:

    estimate_cost(request)  -> dollars, with every assumption written out; free, never calls a provider
    generate(request, ctx)  -> runs the SPEND GUARD, then the adapter; returns the generation record
    poll(job_id)            -> the stored record of a generation

SPEND GUARD (runs before every paid call, in this order; any failure REFUSES the call, it never only warns)
  1. the engine is enabled (implemented, key present, and terms checked "yes" OR enabled explicitly by the owner in
     ODD_ENGINES_ENABLED; anything with unknown terms or no key stays off)
  2. the request fits the engine's declared capabilities (mode, reference count, duration, resolution, aspect, audio)
  3. the estimate is computed (and returned to be shown) before anything is sent
  4. estimate <= per-run ceiling (ODD_ENGINE_RUN_CEILING_USD, default $10)
  5. spent today + estimate <= daily ceiling (ODD_ENGINE_DAILY_CEILING_USD, default $20); today's spend is read from
     the generation records (actual cost when known, else the estimate)
  6. request.approve is True. Tests and dry runs never set it; a dry run is recorded and returns before step 6.

Every generation (and every dry run and refusal) is appended to a JSON-lines record file under
<work_dir>/engine-records/: provider, model, parameters, estimated and actual cost, seed, sha256 of every input
asset, output path, status and the UTC date. Keys are never recorded; adapters read them from the environment (or the
studio's credential store, which falls back to the environment) only at the moment of a call.

Standard library only, so the guard and the records can be tested without the web stack.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

MODES = ("text", "image", "reference", "first_last", "code")   # code = a code-engine story, no model
RESOLUTIONS = ("360p", "480p", "720p", "1080p", "4k")


class EngineRefused(Exception):
    """The spend guard or the capability check refused the request. Nothing was sent and nothing was billed."""


# ------------------------------------------------------------------ declared data
@dataclass(frozen=True)
class Price:
    per_second: dict                 # resolution -> USD per output second (the price we budget with)
    unit: str                        # how the provider bills, in words
    source: str                      # URL the price was read from
    checked: str                     # date checked, YYYY-MM-DD
    minimum_seconds: int = 0         # billed at least this many seconds
    note: str = ""


@dataclass(frozen=True)
class Terms:
    commercial: str                  # "yes" | "no" | "unknown"
    source: str = ""
    checked: str = ""
    note: str = ""


@dataclass(frozen=True)
class Capabilities:
    modes: tuple
    max_refs: int = 0
    min_seconds: int = 1
    max_seconds: int = 10
    durations: tuple = ()            # when the engine only accepts fixed lengths (e.g. 5 or 10); empty = any whole second
    resolutions: tuple = ("720p",)
    aspect_ratios: tuple = ("16:9",)
    audio_off: bool = True           # the engine can be told not to generate audio
    audio_on: bool = False           # the engine can generate audio


@dataclass
class Request:
    engine: str
    mode: str
    prompt: str
    duration_s: int
    resolution: str
    aspect_ratio: str = "16:9"
    references: list = field(default_factory=list)     # local file paths, in the order the prompt names them
    audio: bool = False
    seed: int | None = None
    approve: bool = False            # the owner's explicit go for THIS paid call; tests and dry runs never set it
    dry_run: bool = False
    note: str = ""


@dataclass
class Estimate:
    usd: float
    billed_seconds: int
    rate: float
    assumptions: list
    basis: str = ""                  # set by a price hook not billed per second (e.g. "1 image + 2 references")

    def text(self) -> str:
        if self.basis:                   # small per-image prices: 3 decimals ($0.036, not $0.04)
            return f"${self.usd:.3f} ({self.basis}); " + "; ".join(self.assumptions)
        return f"${self.usd:.2f} ({self.billed_seconds} s x ${self.rate:.4f}/s); " + "; ".join(self.assumptions)


class Adapter:
    """Base class. Subclasses set the class attributes and implement submit() (or stay unimplemented stubs)."""
    id = ""
    provider = ""
    model = ""
    label = ""
    caps: Capabilities = Capabilities(modes=())
    price: Price | None = None
    terms: Terms = Terms("unknown")
    key_name = ""                    # credential name (studio credential store / environment)
    key_env = ""                     # environment variable that holds the key
    implemented = False
    off_reason = ""                  # a fixed reason this engine must stay off, whatever the owner enables

    def key_present(self) -> bool:
        if not self.key_env:
            return False
        if os.environ.get(self.key_env, "").strip():
            return True
        try:
            from .secrets_store import secret
            return bool(secret(self.key_name)) if self.key_name else False
        except Exception:
            return False

    def billed_seconds(self, req: Request) -> int:
        return max(req.duration_s, self.price.minimum_seconds if self.price else 0)

    def extra_checks(self, req: Request) -> list:
        """Optional: problems the declared capabilities cannot express (e.g. how many images a mode needs). Default none."""
        return []

    def estimate(self, req: Request) -> "Estimate | None":
        """Optional price hook for engines not billed per output second (e.g. per image). None = the per-second table."""
        return None

    def submit(self, req: Request, ctx: dict) -> dict:
        """Run the paid call. Returns {"job_id", "output", "actual_usd", "seed", ...}. Only called by generate()."""
        raise EngineRefused(f"{self.id}: adapter not implemented yet")


# ------------------------------------------------------------------ registry
_REGISTRY: dict[str, Adapter] = {}


def register(adapter):
    """Register an adapter instance, or a class (used as a decorator: an instance is registered, the class returned)."""
    inst = adapter() if isinstance(adapter, type) else adapter
    _REGISTRY[inst.id] = inst
    return adapter


def engines() -> dict[str, Adapter]:
    from . import engine_adapters  # noqa: F401  (registers the real adapters on first use)
    return dict(_REGISTRY)


def get(engine_id: str) -> Adapter:
    reg = engines()
    if engine_id not in reg:
        raise EngineRefused(f"unknown engine {engine_id!r}; known: {', '.join(sorted(reg))}")
    return reg[engine_id]


def owner_enabled() -> set:
    return {s.strip() for s in os.environ.get("ODD_ENGINES_ENABLED", "").split(",") if s.strip()}


def enabled(adapter: Adapter) -> tuple[bool, str]:
    """(on, why). Off unless implemented, keyed, and its terms are checked or the owner enabled it by name."""
    if adapter.off_reason:
        return False, adapter.off_reason
    if not adapter.implemented:
        return False, "adapter not implemented"
    if not adapter.key_present():
        return False, f"no key ({adapter.key_env})"
    if adapter.terms.commercial != "yes" and adapter.id not in owner_enabled():
        return False, (f"terms '{adapter.terms.commercial}': off until checked, or until the owner lists "
                       f"{adapter.id} in ODD_ENGINES_ENABLED")
    return True, "on"


# ------------------------------------------------------------------ capability check and estimate
def validate(adapter: Adapter, req: Request, check_files: bool = True) -> None:
    c = adapter.caps
    problems = []
    if req.mode not in c.modes:
        problems.append(f"mode {req.mode!r} not supported (has {', '.join(c.modes) or 'none'})")
    if len(req.references) > c.max_refs:
        problems.append(f"{len(req.references)} references, max {c.max_refs}")
    if req.mode == "reference" and not req.references:
        problems.append("reference mode needs at least one reference")
    if c.durations:
        if req.duration_s not in c.durations:
            problems.append(f"{req.duration_s} s not allowed (only {', '.join(map(str, c.durations))} s)")
    elif not c.min_seconds <= req.duration_s <= c.max_seconds:
        problems.append(f"{req.duration_s} s outside {c.min_seconds}-{c.max_seconds} s")
    if req.resolution not in c.resolutions:
        problems.append(f"{req.resolution} not supported (has {', '.join(c.resolutions)})")
    if req.aspect_ratio not in c.aspect_ratios:
        problems.append(f"aspect {req.aspect_ratio} not supported (has {', '.join(c.aspect_ratios)})")
    if req.audio and not c.audio_on:
        problems.append("audio requested but the engine cannot generate it")
    if not req.audio and not c.audio_off:
        problems.append("the engine cannot switch audio off")
    for p in req.references if check_files else ():
        if not Path(p).is_file():
            problems.append(f"reference not found: {p}")
    problems += list(adapter.extra_checks(req))
    if problems:
        raise EngineRefused(f"{adapter.id}: " + "; ".join(problems))


def estimate_cost(req: Request, adapter: Adapter | None = None, check_files: bool = True) -> Estimate:
    """Price of the request from the adapter's declared table (or its own price hook). Free: never calls a provider.
    check_files=False prices a plan whose reference images are not downloaded yet (only their count matters)."""
    a = adapter or get(req.engine)
    validate(a, req, check_files)
    custom = a.estimate(req)
    if custom is not None:
        if a.terms.commercial != "yes":
            custom.assumptions.append(f"commercial-use terms: {a.terms.commercial}")
        return custom
    if a.price is None or req.resolution not in a.price.per_second:
        raise EngineRefused(f"{a.id}: no price for {req.resolution}")
    rate = float(a.price.per_second[req.resolution])
    billed = a.billed_seconds(req)
    usd = round(rate * billed, 4)
    notes = [f"{a.provider} {a.model}", f"{req.resolution}, {req.duration_s} s requested, {billed} s billed",
             f"price {a.price.unit} (source {a.price.source}, checked {a.price.checked})"]
    if a.price.note:
        notes.append(a.price.note)
    if a.terms.commercial != "yes":
        notes.append(f"commercial-use terms: {a.terms.commercial}")
    return Estimate(usd=usd, billed_seconds=billed, rate=rate, assumptions=notes)


# ------------------------------------------------------------------ ceilings and records
@dataclass
class Ceilings:
    per_run: float
    daily: float

    @classmethod
    def from_env(cls) -> "Ceilings":
        return cls(float(os.environ.get("ODD_ENGINE_RUN_CEILING_USD", "10")),
                   float(os.environ.get("ODD_ENGINE_DAILY_CEILING_USD", "20")))


def records_dir() -> Path:
    d = os.environ.get("ODD_ENGINE_RECORDS_DIR")
    if d:
        return Path(d)
    from .config import get_settings
    return Path(get_settings().work_dir) / "engine-records"


def _today() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")


def _sha(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _write(rec: dict, folder: Path | None = None) -> dict:
    folder = folder or records_dir()
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{rec['date'][:7]}.jsonl", "a") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")
    return rec


def read_records(folder: Path | None = None) -> list[dict]:
    folder = folder or records_dir()
    out = []
    if folder.is_dir():
        for f in sorted(folder.glob("*.jsonl")):
            out += [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
    return out


def spent_today(folder: Path | None = None) -> float:
    """Money committed today: generations that were sent (actual cost when known, else their estimate)."""
    day = _today()
    tot = 0.0
    for r in read_records(folder):
        if r.get("date", "").startswith(day) and r.get("status") in ("sent", "done", "failed_after_send"):
            tot += float(r["actual_usd"] if r.get("actual_usd") is not None else r.get("estimated_usd") or 0)
    return round(tot, 4)


def _record(req: Request, a: Adapter, est: Estimate | None, status: str, **extra) -> dict:
    params = {k: v for k, v in asdict(req).items() if k not in ("references", "approve")}
    rec = {"id": extra.pop("id", uuid.uuid4().hex), "date": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
           "engine": a.id, "provider": a.provider, "model": a.model, "params": params, "approved": bool(req.approve),
           "estimated_usd": est.usd if est else None, "estimate_text": est.text() if est else None,
           "actual_usd": None, "seed": req.seed, "inputs": [{"path": str(p), "sha256": _sha(p)} for p in req.references
                                                            if Path(p).is_file()],
           "output": None, "job_id": None, "status": status, "terms": a.terms.commercial}
    rec.update(extra)
    return rec


# ------------------------------------------------------------------ the core calls
def generate(req: Request, ctx: dict | None = None, ceilings: Ceilings | None = None,
             folder: Path | None = None) -> dict:
    """Spend guard, then ONE call to the adapter. Returns the generation record. Refusals raise EngineRefused (and are
    recorded with status 'refused')."""
    a = get(req.engine)
    ceilings = ceilings or Ceilings.from_env()
    est = None
    try:
        on, why = enabled(a)
        if not on:
            raise EngineRefused(f"{a.id} is off: {why}")
        est = estimate_cost(req, a)
        if est.usd > ceilings.per_run + 1e-9:
            raise EngineRefused(f"{a.id}: estimate ${est.usd:.2f} is above the per-run ceiling ${ceilings.per_run:.2f}")
        today = spent_today(folder)
        if today + est.usd > ceilings.daily + 1e-9:
            raise EngineRefused(f"{a.id}: ${today:.2f} spent today + ${est.usd:.2f} is above the daily ceiling "
                                f"${ceilings.daily:.2f}")
        if req.dry_run:
            return _write(_record(req, a, est, "dry_run"), folder)
        if est.usd > 0 and not req.approve:
            raise EngineRefused(f"{a.id}: paid call (${est.usd:.2f}) needs the owner's explicit approval (approve=True)")
    except EngineRefused as e:
        _write(_record(req, a, est, "refused", reason=str(e)), folder)
        raise
    rec = _record(req, a, est, "sent")
    try:
        res = a.submit(req, ctx or {})
    except Exception as e:
        # whether the provider billed it is unknown: the estimate stays counted against today's ceiling
        _write({**rec, "status": "failed_after_send", "reason": f"{type(e).__name__}: {str(e)[:300]}"}, folder)
        raise
    rec.update(status="done", job_id=res.get("job_id"), output=str(res["output"]) if res.get("output") else None,
               actual_usd=res.get("actual_usd"), seed=res.get("seed", req.seed))
    if res.get("provider_data"):
        rec["provider_data"] = res["provider_data"]        # e.g. the provider's result URL (no keys)
    return _write(rec, folder)


def poll(job_id: str, folder: Path | None = None) -> dict | None:
    """The latest record for a provider job id (or a record id)."""
    hits = [r for r in read_records(folder) if job_id in (r.get("job_id"), r.get("id"))]
    return hits[-1] if hits else None


def table(engine_ids=None) -> list[dict]:
    """Capabilities, prices, terms and on/off for the listed engines (all by default): what a plan or page shows."""
    rows = []
    for eid, a in sorted(engines().items()):
        if engine_ids and eid not in engine_ids:
            continue
        on, why = enabled(a)
        rows.append({"engine": eid, "provider": a.provider, "model": a.model, "label": a.label, "on": on, "why": why,
                     "caps": asdict(a.caps), "price": asdict(a.price) if a.price else None, "terms": asdict(a.terms)})
    return rows
