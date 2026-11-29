"""Animatic (free): kit stills, 6 s per beat, assembled with assemble(). Video 1 has NO voiceover (2026-11-29); the
voice() helper and vo/ are kept only from the earlier voiceover test.
Lines play back to back with GAP s between them; each panel's still i lasts as long as line i (+ gap); line 6 is the
end card. Builds animatic/voice.wav locally (stdlib), then needs ffmpeg (the worker) for the video:
    python make_animatic.py voice          # voice.wav + timing.json (anywhere)
    python make_animatic.py video <work>   # the animatic video (where ffmpeg exists)
"""
import json
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
GAP = 0.35


def timeline():
    t = json.loads((ROOT / "vo" / "timing.json").read_text())["lines"]
    out, at = [], 0.0
    for ln in t:
        out.append((round(at, 3), round(at + ln["seconds"], 3), ln["text"]))
        at += ln["seconds"] + GAP
    return out


def voice():
    lines, frames, params = timeline(), b"", None
    for i, (start, _, _) in enumerate(lines, 1):
        with wave.open(str(ROOT / "vo" / f"line{i}.wav")) as w:
            params = params or w.getparams()
            pad = int(round(start * params.framerate)) * params.sampwidth * params.nchannels - len(frames)
            frames += b"\0" * max(0, pad) + w.readframes(w.getnframes())
    with wave.open(str(HERE / "voice.wav"), "wb") as o:
        o.setparams(params)
        o.writeframes(frames)
    (HERE / "timeline.json").write_text(json.dumps(lines, indent=1))
    return lines


def video(work: Path, music: Path | None = None):
    """No voiceover (owner, 2026-11-29): 5 beats of 6 s per panel + the 2 s end card; optional music."""
    import assemble as A
    top = [(HERE / f"top{i}.png", 6.0) for i in range(1, 6)]
    bot = [(HERE / f"bot{i}.png", 6.0) for i in range(1, 6)]
    r = A.assemble(top, bot, work / "animatic.mp4", panel_seconds=30.0, music=music)
    print("built", r["out"], r["seconds"], "s")


if __name__ == "__main__":
    if sys.argv[1] == "voice":
        for ln in voice():
            print(ln)
    else:
        video(Path(sys.argv[2]), Path(sys.argv[3]) if len(sys.argv) > 3 else None)
