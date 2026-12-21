"""FFmpeg/FFprobe helpers and local transcription."""
from __future__ import annotations

import logging

import json
import re
import subprocess
from pathlib import Path

from .config import get_settings
from .errors import StudioError


def run(args: list[str], timeout: int = 900, cwd: Path | None = None) -> subprocess.CompletedProcess:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, cwd=cwd, errors="replace")
    except FileNotFoundError:
        raise StudioError(f"{args[0]} is not installed on the server")
    except subprocess.TimeoutExpired:
        raise StudioError(f"{Path(args[0]).name} took longer than {timeout} s and was stopped")
    if p.returncode != 0:
        raise StudioError(f"{Path(args[0]).name} failed: {p.stderr.strip()[-600:]}")
    return p


def ffmpeg(*args: str, timeout: int = 900, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return run([get_settings().ffmpeg, "-hide_banner", "-nostdin", "-y", *args], timeout, cwd)


# Local files only: a crafted playlist must not make FFmpeg open the network or other protocols.
SAFE = ["-protocol_whitelist", "file,pipe"]


def probe(path: Path) -> dict:
    out = run([get_settings().ffprobe, "-v", "error", *SAFE, "-print_format", "json", "-show_format", "-show_streams",
               str(path)], 120).stdout
    data = json.loads(out or "{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    width, height = (video or {}).get("width"), (video or {}).get("height")
    rotation = next((abs(int(d.get("rotation", 0))) for d in (video or {}).get("side_data_list", []) if "rotation" in d), 0)
    if rotation in (90, 270):
        width, height = height, width
    duration = data.get("format", {}).get("duration") or (video or {}).get("duration")
    return {"duration": float(duration) if duration else None, "width": width, "height": height,
            "has_video": video is not None, "has_audio": any(s.get("codec_type") == "audio" for s in streams),
            "format": data.get("format", {}).get("format_name", "")}


def codecs(path: Path) -> dict:
    """The codec of the first picture and sound streams, by kind."""
    out = run([get_settings().ffprobe, "-v", "error", *SAFE, "-print_format", "json", "-show_streams", str(path)], 120).stdout
    found: dict = {}
    for s in json.loads(out or "{}").get("streams", []):
        if not s.get("disposition", {}).get("attached_pic"):
            found.setdefault(s.get("codec_type"), s.get("codec_name", ""))
    return found


def frame(path: Path, at: float, dst: Path, width: int = 640) -> Path:
    ffmpeg("-ss", f"{max(at, 0):.3f}", *SAFE, "-i", str(path), "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", str(dst))
    if not dst.exists():
        raise StudioError("could not read a frame from the video")
    return dst


def cuts(path: Path, limit_seconds: float = 900) -> list[float]:
    """Times where the picture changes sharply."""
    p = ffmpeg("-t", str(limit_seconds), *SAFE, "-i", str(path), "-an", "-vf",
               "scale=320:-2,select='gt(scene,0.3)',showinfo", "-f", "null", "-")
    return [round(float(t), 2) for t in re.findall(r"pts_time:([0-9.]+)", p.stderr)]


def loudness(path: Path, step: float = 0.5) -> list[float]:
    """How loud each `step` seconds are, in dB. FFmpeg streams the file, so its length does not matter."""
    rate = 8000
    p = ffmpeg(*SAFE, "-i", str(path), "-vn", "-af", f"aresample={rate},asetnsamples={int(rate * step)},astats=metadata=1:reset=1,"
               "ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-")
    return [max(float(v), -90.0) if v != "-inf" else -90.0 for v in re.findall(r"RMS_level=(-inf|-?[0-9.]+)", p.stdout)]


def transcribe(path: Path, words: bool = False, progress=None) -> dict:
    """Free local transcription (faster-whisper). Returns {"available": False} when it is not installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {"available": False, "segments": []}
    try:
        model = WhisperModel("base", device="cpu", compute_type="int8", download_root=get_settings().whisper_cache or None)
        segments, info = model.transcribe(str(path), vad_filter=True, word_timestamps=words)
        heard = []
        for s in segments:      # transcribed as they are read, so this is where the time goes
            heard.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
            if words:
                heard[-1]["words"] = [{"word": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2)}
                                      for w in s.words or [] if w.word.strip()]
            if progress:
                progress(s.end)
        return {"available": True, "language": info.language, "segments": heard}
    except ValueError as e:
        if "empty sequence" in str(e):      # nothing left after removing non-speech: there are no words
            return {"available": True, "segments": []}
        error = e
    except Exception as e:                  # a transcript is extra: the shot analysis must not be lost with it
        error = e
    logging.getLogger("oddstudio").warning("transcription failed: %s: %s", type(error).__name__, error)
    return {"available": False, "segments": [], "error": f"{type(error).__name__}: {error}"[:300]}
