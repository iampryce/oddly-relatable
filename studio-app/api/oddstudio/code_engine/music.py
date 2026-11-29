"""Background music (M3): the licence rules, track analysis, the start offset, preview and final mixes. No paid calls.

Licence rules (owner 2026-11-29, DECISIONS E-9 / E-11):
  - every track has a licence page URL and the platforms its licence allows (youtube, tiktok, facebook);
  - sources: youtube_audio_library (risk low; "allowed off YouTube" adds tiktok + facebook), pixabay (risk medium:
    some tracks are registered with Content ID; all platforms), owned (risk low; all platforms);
  - a "claimed" track is never auto-picked again; a track used in the last 5 shorts is not suggested;
  - posting a short whose track does not allow a platform is blocked for that platform with a warning.
Final mix: the track starts at an offset chosen so its loudest part lands on the story's last beat, is trimmed to the
video, normalised to about -15 LUFS and fades out over the last second. Pixabay has no music API (only images and
videos), so every track is uploaded by hand."""
from __future__ import annotations

import array
import json
import re
import shutil
import subprocess
from pathlib import Path

SOURCES = {"youtube_audio_library": {"label": "YouTube Audio Library", "risk": "low"},
           "pixabay": {"label": "Pixabay Music", "risk": "medium"},
           "owned": {"label": "Owned (Rivet Records)", "risk": "low"}}
PLATFORMS = ("youtube", "tiktok", "facebook")
MOODS = ("happy", "funny", "tense", "calm", "inspiring", "inspirational", "sad", "upbeat", "dramatic")
TARGET_LUFS = -15.0
NO_REPEAT = 5


def check_track_meta(source: str, licence_url: str, platforms: list, moods: list) -> list[str]:
    """Problems with a track's licence data (empty = fine)."""
    errs = []
    if source not in SOURCES:
        errs.append(f"source must be one of {', '.join(SOURCES)}")
    if not re.match(r"^https?://\S+$", licence_url or ""):
        errs.append("the licence page link (http or https) is required")
    if not platforms:
        errs.append("choose the platforms the licence allows")
    for p in platforms or []:
        if p not in PLATFORMS:
            errs.append(f"unknown platform {p!r} ({', '.join(PLATFORMS)})")
    if source == "youtube_audio_library" and "youtube" not in (platforms or []):
        errs.append("a YouTube Audio Library track is always allowed on YouTube")
    for m in moods or []:
        if not re.match(r"^[a-z][a-z -]{1,30}$", m):
            errs.append(f"mood tag {m!r}: lower-case words only")
    return errs


def risk(source: str) -> str:
    return SOURCES.get(source, {}).get("risk", "high")


def platform_warnings(track_platforms: list, wanted: list) -> list[str]:
    return [f"this track's licence does not allow {p}: posting there is blocked until the track is swapped"
            for p in wanted if p not in (track_platforms or [])]


AUDIO_MAGIC = ((b"ID3", 0), (b"RIFF", 0), (b"OggS", 0), (b"fLaC", 0), (b"ftyp", 4))


def looks_like_audio(head: bytes) -> bool:
    """Only real audio containers reach ffmpeg (a crafted playlist file could make ffmpeg read other local files)."""
    if any(head[o:o + len(m)] == m for m, o in AUDIO_MAGIC):
        return True
    return len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0    # MPEG audio / ADTS frame sync


def _ff(name: str) -> str:
    import os
    return os.environ.get(name.upper(), shutil.which(name) or name)


def analyse(path: Path) -> dict:
    """Duration, integrated loudness, short-term loudness per second and 240 waveform peaks (ffmpeg only)."""
    ff = _ff("ffmpeg")
    with open(path, "rb") as fh:
        head = fh.read(16)
    if not looks_like_audio(head):
        raise ValueError("not an audio file (MP3, WAV, M4A, OGG or FLAC)")
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-protocol_whitelist", "file", "-i", str(path), "-af", "ebur128=framelog=info", "-f",
                        "null", "-"], capture_output=True, text=True)
    if r.returncode != 0:
        raise ValueError("not an audio file ffmpeg can read")
    st: dict[int, float] = {}
    for m in re.finditer(r"t:\s*([\d.]+)\s+TARGET.*?S:\s*(-?[\d.]+|-inf)", r.stderr):
        sec = int(float(m.group(1)))
        if m.group(2) != "-inf":
            st[sec] = float(m.group(2))
    mi = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
    integrated = float(mi[-1]) if mi else None
    dur_m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    duration = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3)) if dur_m else 0.0
    pcm = subprocess.run([ff, "-v", "error", "-protocol_whitelist", "file", "-i", str(path), "-ac", "1", "-ar", "4000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    n = 240
    step = max(1, len(a) // n)
    peaks = [round(max((abs(x) for x in a[i:i + step]), default=0) / 32768, 3) for i in range(0, step * n, step)][:n]
    per_sec = [st.get(i, -70.0) for i in range(int(duration) + 1)]
    return {"duration": round(duration, 2), "loudness": {"integrated": integrated, "short_term": per_sec},
            "waveform": peaks}


def choose_offset(short_term: list, track_s: float, video_s: float, last_beat_start: float, end_s: float) -> float:
    """Where the track starts so its loudest stretch lands on the last beat (to the end of the video). Half-second
    steps; ties go to the earliest start. A track shorter than the video starts at 0."""
    if track_s <= video_s + 0.5 or not short_term:
        return 0.0
    best, best_o = None, 0.0
    o = 0.0
    while o + video_s <= track_s:
        a, b = int(o + last_beat_start), max(int(o + last_beat_start) + 1, int(o + end_s))
        win = short_term[a:b] or [-70.0]
        score = sum(win) / len(win)
        if best is None or score > best + 1e-6:
            best, best_o = score, o
        o += 0.5
    return best_o


def music_chain(idx: int, total: float, fade_s: float, gain_db: float = 0.0, loudnorm: bool = False) -> str:
    """The music track: trimmed to the video, levelled, faded out over the last fade_s seconds."""
    level = f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11," if loudnorm else (f"volume={gain_db:.2f}dB," if gain_db else "")
    return (f"[{idx}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,{level}"
            f"afade=t=out:st={max(0.0, total - fade_s):.3f}:d={fade_s:.3f}[a]")


def _duration(video: Path) -> float:
    return float(subprocess.run([_ff("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(video)], capture_output=True, text=True, check=True).stdout.strip())


def mix(video: Path, out: Path, music: Path, offset: float = 0.0, fade_s: float = 1.0, final: bool = True,
        integrated: float | None = None) -> dict:
    """final: the export (picture copied, track loudness-normalised to about -15 LUFS). Otherwise a fast low-res
    preview (360x640, simple gain from the track's measured loudness)."""
    total = _duration(video)
    if final:
        chain = music_chain(1, total, fade_s, loudnorm=True)
        vargs = ["-c:v", "copy"]
    else:
        gain = (TARGET_LUFS - integrated) if integrated is not None else 0.0
        chain = music_chain(1, total, fade_s, gain_db=max(-20.0, min(20.0, gain)))
        vargs = ["-vf", "scale=360:640:flags=fast_bilinear", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
                 "-r", "24"]
    cmd = [_ff("ffmpeg"), "-v", "error", "-y", "-i", str(video), "-ss", f"{max(0.0, offset):.3f}", "-i", str(music),
           "-filter_complex", chain, "-map", "0:v", "-map", "[a]", *vargs, "-c:a", "aac", "-b:a",
           "192k" if final else "96k", "-movflags", "+faststart", "-t", f"{total:.3f}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-1500:])
    return {"out": str(out), "seconds": total, "offset": offset}


def add_music(video: Path, out: Path, music: Path, fade_s: float = 1.0, ffmpeg: str = "ffmpeg",
              ffprobe: str = "ffprobe") -> dict:
    """Put a track under a rendered video from its start (used by the code_render job's music_key option)."""
    return mix(video, out, music, 0.0, fade_s, final=True)


def suggest(tracks: list[dict], mood: str | None, recent_ids: list[int], n: int = 3, page: int = 0) -> list[dict]:
    """Up to n tracks for a short: not claimed, not used in the last NO_REPEAT shorts, matching the mood first; page
    shuffles through the rest. Each track dict: {id, moods, claimed, ...}."""
    usable = [t for t in tracks if not t.get("claimed") and t["id"] not in recent_ids[:NO_REPEAT]]
    m = (mood or "").lower().strip()
    match = [t for t in usable if m and m in [x.lower() for x in t.get("moods", [])]]
    rest = [t for t in usable if t not in match]
    ordered = match + rest
    if not ordered:
        return []
    start = (page * n) % len(ordered)
    out = (ordered[start:] + ordered[:start])[:n]
    return [dict(t, mood_match=t in match) for t in out]


def details(t) -> dict:
    """A MusicTrack row -> what the dashboard shows."""
    return {"id": t.id, "title": t.title, "artist": t.artist, "source": t.source,
            "source_label": SOURCES.get(t.source, {}).get("label", t.source), "risk": risk(t.source),
            "licence_url": t.licence_url, "platforms": t.platforms or [], "moods": t.moods or [],
            "content_id": t.content_id, "claimed": t.claimed, "duration": t.duration, "file_name": t.file_name,
            "waveform": t.waveform or [], "integrated_lufs": (t.loudness or {}).get("integrated"), "notes": t.notes,
            "created_at": t.created_at.isoformat() if t.created_at else None}


def dumps(x) -> str:
    return json.dumps(x, sort_keys=True)
