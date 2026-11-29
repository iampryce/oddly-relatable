"""Animatic (free): kit stills timed to the REAL voiceover (vo/timing.json), assembled with assemble().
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


def video(work: Path):
    import assemble as A
    lines = json.loads((HERE / "timeline.json").read_text())
    durs = [lines[i + 1][0] - lines[i][0] for i in range(5)]           # clip i lasts until line i+1 starts
    panel_s = lines[5][0]                                              # the end card starts with line 6
    hold = round(lines[5][1] - lines[5][0] + 0.6, 3)
    top = [(HERE / f"top{i}.png", d) for i, d in enumerate(durs, 1)]
    bot = [(HERE / f"bot{i}.png", d) for i, d in enumerate(durs, 1)]
    r = A.assemble(top, bot, work / "animatic.mp4", panel_seconds=panel_s, hold_s=hold, voice=HERE / "voice.wav",
                   words=A.words_from_lines([tuple(x) for x in lines]), workdir=work)
    print("built", r["out"], r["seconds"], "s; clip lengths", [round(d, 2) for d in durs])


if __name__ == "__main__":
    if sys.argv[1] == "voice":
        for ln in voice():
            print(ln)
    else:
        video(Path(sys.argv[2]))
