"""What the soundtrack contains, not just how loud it is: laughter, applause and cheering, screaming and shouting, crying, and
impacts (explosions, gunfire). A small free model (YAMNet, see models/README.md) runs on the server, so it costs nothing.

Output of `analyse` is stored with the video's other signals as {"step": 0.48, "laughter": [0..100, ...], ...}: one whole number
(a percentage) for every 0.48 s of sound. It points at moments; it does not decide that they are good."""
from __future__ import annotations

import csv
import subprocess
import threading
from pathlib import Path

import numpy as np

MODELS = Path(__file__).parent / "models"
RATE = 16000
HOP = 7680                      # the model scores a 0.96 s window every 0.48 s
WINDOW = 15360
STEP = HOP / RATE               # 0.48
CHUNK_SECONDS = 300             # audio is read this much at a time, so a long film does not sit in memory

GROUPS = {
    "laughter": ["Laughter", "Baby laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"],
    "applause": ["Applause", "Clapping", "Cheering"],
    "shouting": ["Shout", "Yell", "Screaming", "Whoop", "Children shouting"],
    "crying": ["Crying, sobbing", "Whimper", "Baby cry, infant cry"],
    "impact": ["Explosion", "Gunshot, gunfire", "Machine gun", "Boom"],
}
LABELS = {"laughter": "laughter", "applause": "applause or cheering", "shouting": "shouting or screaming",
          "crying": "crying", "impact": "an explosion or gunshots"}

_lock = threading.Lock()
_loaded: tuple | None = None


def _model():
    global _loaded
    with _lock:
        if _loaded is None:
            import onnxruntime as ort
            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            session = ort.InferenceSession(str(MODELS / "yamnet.onnx"), options, providers=["CPUExecutionProvider"])
            with open(MODELS / "yamnet_class_map.csv", newline="") as f:
                names = {row["display_name"]: int(row["index"]) for row in csv.DictReader(f)}
            groups = {g: [names[n] for n in members if n in names] for g, members in GROUPS.items()}
            if not all(groups.values()):
                raise RuntimeError("the sound class list does not match the model")
            _loaded = (session, groups)
        return _loaded


def classify(wave: np.ndarray) -> dict[str, np.ndarray]:
    """Scores (0..1) per group for every window of a 16 kHz mono signal."""
    session, groups = _model()
    if len(wave) < WINDOW:
        return {g: np.zeros(0) for g in groups}
    scores = session.run(None, {"waveform": wave.astype(np.float32)})[0]
    return {g: scores[:, idx].max(axis=1) for g, idx in groups.items()}


def analyse(src: Path, say=None) -> dict:
    """Decode the file's sound in pieces and classify it. A file with no sound gives empty lists."""
    out: dict[str, list[int]] = {g: [] for g in GROUPS}
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    buffer, done = np.zeros(0, dtype=np.float32), 0.0
    try:
        while True:
            raw = proc.stdout.read(CHUNK_SECONDS * RATE * 4)
            if raw:
                buffer = np.concatenate([buffer, np.frombuffer(raw[:len(raw) // 4 * 4], dtype=np.float32)])
            if len(buffer) < WINDOW:
                if not raw:
                    break
                continue
            frames = (len(buffer) - WINDOW) // HOP + 1
            used = (frames - 1) * HOP + WINDOW
            scores = classify(buffer[:used])
            for g, s in scores.items():
                out[g] += [int(round(float(v) * 100)) for v in s]
            buffer = buffer[frames * HOP:]          # the next window starts where this one stopped, so none are lost or repeated
            done += frames * STEP
            if say:
                say(f"Listening for laughter and reactions ({int(done // 60)} min done)", None)
            if not raw:
                break
    finally:
        proc.stdout.close()
        proc.kill()
        proc.wait()
    return {"step": round(STEP, 2), **out}


def ranges(audio: dict, kind: str, *, minimum: float = 0.4, gap: float = 1.0) -> list[dict]:
    """Stretches where `kind` is at least `minimum` strong, close ones joined: [{start, end, strength}] in seconds."""
    series, step = audio.get(kind) or [], audio.get("step", STEP)
    found, start, peak, last = [], None, 0, 0.0
    for i, v in enumerate(series):
        t = i * step
        if v >= minimum * 100:
            if start is not None and t - last > gap:
                found.append({"start": round(start, 1), "end": round(last + 0.96, 1), "strength": peak / 100})
                start, peak = None, 0
            if start is None:
                start = t
            peak, last = max(peak, v), t
    if start is not None:
        found.append({"start": round(start, 1), "end": round(last + 0.96, 1), "strength": peak / 100})
    return found


def strongest(audio: dict, kind: str, start: float, end: float) -> tuple[float, float]:
    """(strength 0..1, when) of the loudest `kind` between two times."""
    series, step = audio.get(kind) or [], audio.get("step", STEP)
    a, b = int(start / step), max(int(end / step) + 1, int(start / step) + 1)
    part = series[a:b]
    if not part:
        return 0.0, start
    best = max(range(len(part)), key=part.__getitem__)
    return part[best] / 100, (a + best) * step
