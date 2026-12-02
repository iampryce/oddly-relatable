"""The SFX library of the pose-sheet kit: short sound effects synthesised by ffmpeg (free, no files, no licence questions), placed on the video at the
times acting.sfx_events() gives. Silent explainers still carry these small sounds (and the music)."""
from __future__ import annotations

import subprocess
from pathlib import Path

RECIPES = {
    "alarm": "aevalsrc='0.5*sin(2*PI*1000*t)*lt(mod(t,0.2),0.1)':d=0.9:s=44100",
    "ding": "sine=f=1320:d=0.5:r=44100,afade=t=out:st=0.05:d=0.45",
    "thud": "aevalsrc='0.9*sin(2*PI*(70-40*t)*t)*exp(-9*t)':d=0.35:s=44100",
    "whoosh": "anoisesrc=d=0.5:c=pink:a=0.5:r=44100,highpass=f=500,lowpass=f=5000,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.3",
    "pop": "aevalsrc='0.8*sin(2*PI*(500+900*t)*t)*exp(-30*t)':d=0.12:s=44100",
    "buzz": "aevalsrc='0.5*sin(2*PI*160*t)*lt(mod(t,0.12),0.06)':d=0.6:s=44100",
    "sigh": "anoisesrc=d=0.8:c=pink:a=0.25:r=44100,lowpass=f=1200,afade=t=in:d=0.3,afade=t=out:st=0.35:d=0.45",
    "tada": "aevalsrc='0.5*(sin(2*PI*523*t)*lt(t,0.15)+sin(2*PI*659*t)*gt(t,0.15)*lt(t,0.3)+sin(2*PI*784*t)*gt(t,0.3))*exp(-2.5*t)':d=0.8:s=44100",
}


def _run(args):
    subprocess.run(args, check=True, capture_output=True)


def synth(name: str, out: Path, ffmpeg: str = "ffmpeg") -> Path:
    _run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", RECIPES[name], "-ar", "44100", "-ac", "2", str(out)])
    return out


def duration(video: Path, ffmpeg: str = "ffmpeg") -> float:
    r = subprocess.run([ffmpeg.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def track(events: list, seconds: float, out: Path, work: Path, ffmpeg: str = "ffmpeg") -> Path:
    """One WAV of `seconds` with each event's effect at its time. events: [{name, t}]."""
    work.mkdir(parents=True, exist_ok=True)
    files, cmd = [], [ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-t", f"{seconds:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
    for e in events:
        if e["name"] not in RECIPES:
            continue
        f = work / f"{e['name']}.wav"
        if not f.exists():
            synth(e["name"], f, ffmpeg)
        files.append((f, e["t"]))
        cmd += ["-i", str(f)]
    if not files:
        cmd += [str(out)]
        _run(cmd)
        return out
    parts = [f"[{i + 1}:a]adelay={int(t * 1000)}|{int(t * 1000)}[s{i}]" for i, (_, t) in enumerate(files)]
    mix = "[0:a]" + "".join(f"[s{i}]" for i in range(len(files))) + f"amix=inputs={len(files) + 1}:duration=first:dropout_transition=0,volume={len(files) + 1}[a]"
    _run(cmd + ["-filter_complex", ";".join(parts + [mix]), "-map", "[a]", "-ar", "44100", str(out)])
    return out


def overlay(video: Path, effects: Path, out: Path, ffmpeg: str = "ffmpeg", gain: float = 0.7) -> Path:
    """Put the effects track on the video (mixed with its music when it has any); the picture is copied."""
    has_audio = subprocess.run([ffmpeg.replace("ffmpeg", "ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0",
                                str(video)], capture_output=True, text=True).stdout.strip() != ""
    if has_audio:
        fc = f"[1:a]volume={gain}[e];[0:a][e]amix=inputs=2:duration=first:dropout_transition=0,volume=2[a]"
        _run([ffmpeg, "-v", "error", "-y", "-i", str(video), "-i", str(effects), "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", str(out)])
    else:
        _run([ffmpeg, "-v", "error", "-y", "-i", str(video), "-i", str(effects), "-filter_complex", f"[1:a]volume={gain}[a]", "-map", "0:v", "-map", "[a]",
              "-c:v", "copy", "-c:a", "aac", "-shortest", str(out)])
    return out
