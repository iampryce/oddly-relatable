"""Speech recognition behind one interface, so the engine can change without the studio noticing.

A provider hears one audio file (16 kHz mono, starting at 0) and returns segments. Each segment has its words with
times, or `words=None` when the words could not be placed in time: the studio never spreads words evenly, it marks the
text "needs review" instead.

- faster-whisper (default): installed in the studio image; CPU is enough. Word times come from the model's attention.
  Its speech filter (VAD) drops lines shouted over crowd noise or music, so every stretch it left silent is heard again
  without the filter, keeping only confidently heard words (see `_listen_again`).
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


GAP = 1.0                 # a stretch with no words at least this long is heard again without the speech filter
SURE = 0.5                # words from that second pass are kept only when the model is at least this sure of them
PAD = 0.15
# What Whisper says over silence or music when there is nothing to hear: never kept from the second pass.
PHANTOMS = {"thank you", "thank you.", "thanks for watching", "thanks for watching!", "you", "bye", "bye.",
            "please subscribe", "subtitles by the amara.org community"}


def _seconds(audio) -> float:
    """Length of the (16 kHz mono WAV) piece, 0 when it cannot be read."""
    import wave
    try:
        with wave.open(str(audio)) as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        return 0.0


def _words(s, deadline) -> list[Word]:
    if deadline and time.monotonic() > deadline:
        raise Timeout("speech recognition took too long and was stopped")
    return [Word(w.word.strip(), float(w.start), float(w.end), float(w.probability))
            for w in (s.words or []) if w.word.strip() and w.end >= w.start]


def silent_stretches(segments: list[Segment], duration: float, gap: float = GAP) -> list[tuple[float, float]]:
    """Stretches of at least `gap` seconds that no heard segment covers."""
    out, at = [], 0.0
    for s in sorted(segments, key=lambda s: s.start):
        if s.start - at >= gap:
            out.append((at, s.start))
        at = max(at, s.end)
    if duration - at >= gap:
        out.append((at, duration))
    return out


def _listen_again(model, audio, language, first: list[Segment], duration: float, deadline) -> list[Segment]:
    stretches = silent_stretches(first, duration)
    if not stretches:
        return []
    clips = [t for a, b in stretches for t in (max(0.0, a - PAD), min(duration, b + PAD))]
    segments, _ = model.transcribe(str(audio), language=language or None, vad_filter=False, word_timestamps=True,
                                   clip_timestamps=clips, condition_on_previous_text=False)
    found = []
    for s in segments:
        if s.text.strip().lower() in PHANTOMS:
            continue
        kept = [w for w in _words(s, deadline) if w.confidence is not None and w.confidence >= SURE
                and any(a <= (w.start + w.end) / 2 < b for a, b in stretches)]
        if kept:
            found.append(Segment(kept[0].start, kept[-1].end, " ".join(w.text for w in kept), kept))
    return found


class FasterWhisper:
    name = "faster-whisper"

    def transcribe(self, audio, language, progress=None, deadline=None) -> Heard:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise StudioError("speech could not be transcribed: faster-whisper is not installed on this server")
        cfg = get_settings()
        compute = cfg.speech_compute or ("float16" if cfg.speech_device == "cuda" else "int8")
        model = WhisperModel(cfg.speech_model, device=cfg.speech_device, compute_type=compute,
                             download_root=cfg.whisper_cache or None)
        out = Heard(language=language or "", provider=self.name, model=cfg.speech_model)
        duration = 0.0
        try:
            segments, info = model.transcribe(str(audio), language=language or None, vad_filter=cfg.speech_vad,
                                              word_timestamps=True)
            out.language = info.language or language or ""
            duration = float(getattr(info, "duration", 0) or 0)
            for s in segments:
                words = _words(s, deadline)
                text = s.text.strip()
                if text:
                    out.segments.append(Segment(float(s.start), float(s.end), text, words or None))
                if progress:
                    progress(float(s.end))
        except ValueError as e:
            if "empty sequence" not in str(e):       # "empty sequence": nothing left after removing non-speech
                raise
            duration = _seconds(audio)               # the whole clip is then one silent stretch to hear again
        if cfg.speech_vad and cfg.speech_noisy_pass and duration > 0:
            out.segments = sorted(out.segments + _listen_again(model, audio, out.language or language, out.segments,
                                                               duration, deadline), key=lambda s: s.start)
        return out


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
