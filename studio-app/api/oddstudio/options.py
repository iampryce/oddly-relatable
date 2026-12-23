"""Owner-editable settings (brand, models, voice, edit defaults, spending limit), stored in the `settings` table."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .errors import StudioError
from .models import Setting

PREFIX = "rf:"   # keeps these apart from the retired studio's sections in the same table

DEFAULTS: dict[str, dict] = {
    "brand": {"name": "Barnaby Blinks", "tone": "warm, plain-spoken, gently curious; short sentences; never sensational",
              "intro_text": "", "outro_text": "Barnaby Blinks", "show_credits": True},
    "spending": {"monthly_limit_usd": 5.0},
    "voice": {"provider": "piper", "piper_voice": "en_GB-alan-medium", "elevenlabs_voice_id": "",
              "elevenlabs_model": "eleven_multilingual_v2", "elevenlabs_usd_per_1k_chars": 0.30, "speed": 1.0},
    "edit": {"fit": "blur", "captions": True, "caption_words": 3, "original_audio_volume": 0.12,
             "music_volume": 0.18, "max_seconds": 60},
    "clip_captions": {"templates": [
        {"name": "Relatable question", "text": "When your boss says we need to talk."},
        {"name": "POV", "text": "POV: You realise what you just agreed to."},
        {"name": "Funny reaction", "text": "Me pretending everything is under control."},
        {"name": "Relationship", "text": "When she says she's not angry."},
        {"name": "Unexpected moment", "text": "I was not expecting that answer."}]},
    # the look every new clip starts with, per kind ("top" text and "subtitles"): see captions.overrides for the fields
    "clip_style": {"top": {}, "subtitles": {}},
    "youtube": {"privacy": "private", "category_id": "22", "made_for_kids": False},
}


def get(db: Session, section: str) -> dict:
    row = db.get(Setting, PREFIX + section)
    return {**DEFAULTS[section], **(row.value if row else {})}


def put(db: Session, section: str, values: dict) -> dict:
    if section not in DEFAULTS:
        raise StudioError(f"unknown settings section {section!r}")
    clean = {}
    for k, v in values.items():
        if k not in DEFAULTS[section]:
            raise StudioError(f"unknown setting {section}.{k}")
        kind = type(DEFAULTS[section][k])
        try:
            clean[k] = bool(v) if kind is bool else kind(v)
        except (TypeError, ValueError):
            raise StudioError(f"{section}.{k} must be a {kind.__name__}")
    row = db.get(Setting, PREFIX + section)
    if row:
        row.value = {**row.value, **clean}
    else:
        db.add(Setting(key=PREFIX + section, value=clean))
    db.commit()
    return get(db, section)
