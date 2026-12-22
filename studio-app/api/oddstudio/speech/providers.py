"""Speech recognition behind one interface, so the engine can change without the studio noticing.

A provider hears one audio file (16 kHz mono, starting at 0) and returns segments. Each segment has its words with
times, or `words=None` when the words could not be placed in time: the studio never spreads words evenly, it marks the
text "needs review" instead.

- faster-whisper (default): installed in the studio image; CPU is enough. Word times come from the model's attention.
- whisperx: optional. Whisper plus a separate forced-alignment model, which times words more tightly. It is not in
  the default image (see docs/SPEECH.md); selecting it where it is missing fails the job with a clear message.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from ..config import get_settings
from ..errors import StudioError


@dataclass
class Word:
    text: str
    start: float
    end: float
    confidence: float | None = None
    speaker: str | None = None


@dataclass
class Segment:
    start: float
    end: float
    text: str
    words: list[Word] | None = None      # None: heard, but not placed in time


@dataclass
class Heard:
    language: str
    segments: list[Segment] = field(default_factory=list)
    provider: str = ""
    model: str = ""


class Provider(Protocol):
    name: str

    def transcribe(self, audio: Path, language: str | None, progress: Callable[[float], None] | None = None,
                   deadline: float | None = None) -> Heard: ...


class Timeout(StudioError):
    pass


class FasterWhisper:
    name = "faster-whisper"

    def transcribe(self, audio, language, progress=None, deadline=None) -> Heard:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise StudioError("speech could not be transcribed: faster-whisper is not installed on this server")
        cfg = get_settings()
        compute = cfg.speech_compute or ("float16" if cfg.speech_device == "cuda" else "int8")
        try:
            model = WhisperModel(cfg.speech_model, device=cfg.speech_device, compute_type=compute,
                                 download_root=cfg.whisper_cache or None)
            segments, info = model.transcribe(str(audio), language=language or None, vad_filter=cfg.speech_vad,
                                              word_timestamps=True)
            out = Heard(language=info.language or language or "", provider=self.name, model=cfg.speech_model)
            for s in segments:
                if deadline and time.monotonic() > deadline:
                    raise Timeout("speech recognition took too long and was stopped")
                words = [Word(w.word.strip(), float(w.start), float(w.end), float(w.probability))
                         for w in (s.words or []) if w.word.strip() and w.end >= w.start]
                text = s.text.strip()
                if text:
                    out.segments.append(Segment(float(s.start), float(s.end), text, words or None))
                if progress:
                    progress(float(s.end))
            return out
        except ValueError as e:
            if "empty sequence" in str(e):       # nothing left after removing non-speech
                return Heard(language=language or "", provider=self.name, model=cfg.speech_model)
            raise


class WhisperX:
    name = "whisperx"

    def transcribe(self, audio, language, progress=None, deadline=None) -> Heard:
        try:
            import whisperx
        except ImportError:
            raise StudioError("the whisperx provider is not installed on this server (see docs/SPEECH.md), "
                              "or choose SPEECH_PROVIDER=faster-whisper")
        cfg = get_settings()
        compute = cfg.speech_compute or ("float16" if cfg.speech_device == "cuda" else "int8")
        model = whisperx.load_model(cfg.speech_model, cfg.speech_device, compute_type=compute, language=language or None,
                                    download_root=cfg.whisper_cache or None)
        sound = whisperx.load_audio(str(audio))
        heard = model.transcribe(sound, batch_size=8 if cfg.speech_device == "cuda" else 1)
        lang = heard.get("language") or language or ""
        if deadline and time.monotonic() > deadline:
            raise Timeout("speech recognition took too long and was stopped")
        out = Heard(language=lang, provider=self.name, model=cfg.speech_model)
        try:
            aligner, meta = whisperx.load_align_model(language_code=lang, device=cfg.speech_device)
            aligned = whisperx.align(heard["segments"], aligner, meta, sound, cfg.speech_device, return_char_alignments=False)
            segments = aligned["segments"]
        except Exception:       # no alignment model for this language, or it failed: the text is kept, untimed
            segments = [{**s, "words": None} for s in heard["segments"]]
        for s in segments:
            text = str(s.get("text", "")).strip()
            if not text:
                continue
            raw = s.get("words") or []
            # a word the aligner could not place (a number, a symbol) leaves the whole segment untimed
            ok = raw and all("start" in w and "end" in w for w in raw)
            words = [Word(str(w["word"]).strip(), float(w["start"]), float(w["end"]), float(w["score"]) if "score" in w else None,
                          w.get("speaker")) for w in raw] if ok else None
            out.segments.append(Segment(float(s.get("start", 0)), float(s.get("end", 0)), text, words))
            if progress:
                progress(float(s.get("end", 0)))
        return out


PROVIDERS = {"faster-whisper": FasterWhisper, "whisperx": WhisperX}


def get(name: str | None = None) -> Provider:
    name = name or get_settings().speech_provider
    if name not in PROVIDERS:
        raise StudioError(f"unknown speech provider {name!r}: choose one of {', '.join(PROVIDERS)}")
    return PROVIDERS[name]()
