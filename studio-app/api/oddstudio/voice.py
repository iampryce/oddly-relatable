"""Voice providers behind one call: synth(text) -> (audio file, word timings).

To add a provider, write one function with that signature and add it to PROVIDERS."""
from __future__ import annotations

import base64
import hashlib
import json
import subprocess
from pathlib import Path

from sqlalchemy.orm import Session

from . import media, options, usage
from .config import get_settings
from .errors import NotConfigured, StudioError
from .net import client
from .secrets_store import secret

ELEVEN = "https://api.elevenlabs.io/v1"


def spread_words(text: str, duration: float) -> list[dict]:
    """Approximate word timings, shared out by word length, for voices that report none."""
    words = text.split()
    weights = [len(w) + 2 for w in words]
    total, t, out = sum(weights) or 1, 0.0, []
    for w, k in zip(words, weights):
        step = duration * k / total
        out.append({"word": w, "start": round(t, 3), "end": round(t + step, 3)})
        t += step
    return out


def piper_voices() -> list[str]:
    d = get_settings().piper_voices_dir
    return sorted(p.stem for p in Path(d).glob("*.onnx")) if d and Path(d).is_dir() else []


def _piper(db, text: str, cfg: dict, out: Path, project_id) -> tuple[Path, list[dict]]:
    voice = cfg["piper_voice"]
    if voice not in piper_voices():
        raise NotConfigured(f"the free Piper voice {voice!r} is not installed (PIPER_VOICES_DIR)")
    wav = out.with_suffix(".wav")
    try:
        p = subprocess.run([get_settings().piper_bin, "--model", str(Path(get_settings().piper_voices_dir) / f"{voice}.onnx"),
                            "--output_file", str(wav), "--length_scale", f"{1 / cfg['speed']:.3f}"],
                           input=text, capture_output=True, text=True, timeout=300)
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        raise StudioError(f"Piper could not run: {type(e).__name__}")
    if p.returncode != 0 or not wav.exists():
        raise StudioError(f"Piper failed: {p.stderr[-300:]}")
    return wav, spread_words(text, media.probe(wav)["duration"])


def words_from_alignment(alignment: dict) -> list[dict]:
    words, cur, start, end = [], "", 0.0, 0.0
    for ch, s, e in zip(alignment["characters"], alignment["character_start_times_seconds"],
                        alignment["character_end_times_seconds"]):
        if ch.isspace():
            if cur:
                words.append({"word": cur, "start": start, "end": end})
            cur = ""
            continue
        if not cur:
            start = s
        cur, end = cur + ch, e
    if cur:
        words.append({"word": cur, "start": start, "end": end})
    return words


def _elevenlabs(db, text: str, cfg: dict, out: Path, project_id) -> tuple[Path, list[dict]]:
    key = secret("elevenlabs_api_key")
    if not key:
        raise NotConfigured("ElevenLabs is awaiting credentials: add ELEVENLABS_API_KEY in Settings, or use the free Piper voice.")
    if not cfg["elevenlabs_voice_id"].isalnum():
        raise StudioError("choose an ElevenLabs voice in Voiceovers")
    cost = len(text) * cfg["elevenlabs_usd_per_1k_chars"] / 1000
    usage.check_budget(db, cost)
    with client(timeout=180) as http:
        r = http.post(f"{ELEVEN}/text-to-speech/{cfg['elevenlabs_voice_id']}/with-timestamps",
                      headers={"xi-api-key": key},
                      json={"text": text, "model_id": cfg["elevenlabs_model"],
                            "voice_settings": {"speed": min(max(cfg["speed"], 0.7), 1.2)}})
    if r.status_code >= 400:
        raise StudioError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    usage.record(db, "elevenlabs", "voiceover", cost, project_id, len(text))
    data = r.json()
    mp3 = out.with_suffix(".mp3")
    mp3.write_bytes(base64.b64decode(data["audio_base64"]))
    alignment = data.get("alignment") or data.get("normalized_alignment")
    return mp3, words_from_alignment(alignment) if alignment else spread_words(text, media.probe(mp3)["duration"])


def elevenlabs_voices() -> list[dict]:
    key = secret("elevenlabs_api_key")
    if not key:
        return []
    with client() as http:
        r = http.get(f"{ELEVEN}/voices", headers={"xi-api-key": key})
    if r.status_code >= 400:
        raise StudioError(f"ElevenLabs error {r.status_code}")
    return [{"id": v["voice_id"], "name": v["name"], "preview_url": v.get("preview_url", "")} for v in r.json().get("voices", [])]


PROVIDERS = {"piper": _piper, "elevenlabs": _elevenlabs}


def settings_for(db: Session, project_edit: dict | None = None) -> dict:
    cfg = options.get(db, "voice")
    cfg.update({k: v for k, v in (project_edit or {}).get("voice", {}).items() if k in cfg and v not in ("", None)})
    cfg["speed"] = min(max(float(cfg["speed"]), 0.5), 2.0)
    return cfg


def fingerprint(text: str, cfg: dict) -> str:
    """Audio is reused while the words and the voice stay the same, so nothing is paid for twice."""
    keys = ("provider", "speed") + (("piper_voice",) if cfg["provider"] == "piper" else ("elevenlabs_voice_id", "elevenlabs_model"))
    return hashlib.sha256(json.dumps([text, {k: cfg[k] for k in keys}], sort_keys=True).encode()).hexdigest()[:20]


def synth(db: Session, text: str, cfg: dict, out: Path, project_id=None) -> tuple[Path, list[dict]]:
    if cfg["provider"] not in PROVIDERS:
        raise StudioError(f"unknown voice provider {cfg['provider']!r}")
    return PROVIDERS[cfg["provider"]](db, text, cfg, out, project_id)
