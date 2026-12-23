"""Shot-by-shot reframing: fitting a wide picture into a square or tall one by choosing, for every shot, where the crop sits.

The video is always filled (no blur, no bars) and never zoomed past what the shape needs: the crop is the full height of the
picture, so it can only move sideways. What it cannot do is show more than one square's worth of a wide picture (a 1140 x 480 film
shows 42% of its width in a square). So for each shot the planner looks for the best place for that narrow window:

  1. Shots: where the picture cuts (FFmpeg's scene detection).
  2. Subjects: every face (YuNet, a small CPU model bundled in models/) and how much of the picture is moving, in pictures
     taken several times a second.
  3. Position: the window position that keeps the most important faces whole (a face cut by the window's edge counts against
     it), and, in shots with a lot of movement, keeps the movement in view.
  4. Movement: inside a shot the window holds still until the subject has drifted, then glides (at a limited speed) and settles.
     It never moves at a cut: a new shot gets its own position.

The result is a proposal the owner inspects shot by shot, adjusts, and approves. Nothing here is specific to one video.
"""
from __future__ import annotations

import math
import re
import statistics
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import media
from .errors import StudioError

MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
VERSION = 1
STATES = ("proposed", "approved")
STEP = 0.005                # candidate window positions, as a share of the picture's width
PAD = 0.3                   # a face counts with this much (of its width) of hair, ears and chin room on each side
MAX_SHOTS, MAX_KEYS = 300, 16


@dataclass
class Settings:
    fps: float = 6.0            # pictures looked at per second
    min_shot: float = 0.4       # a shorter piece between two cuts is not a shot of its own
    priority: str = "balanced"  # "faces": follow faces only; "action": follow movement first; "balanced"
    speed: float = 0.5          # the window may travel this share of its own width per second
    steady: float = 1.5         # how much a move costs against what it gains: higher holds still more and moves less often
    min_face: float = 0.04      # faces shorter than this share of the picture's height are ignored

    @staticmethod
    def clean(values: dict | None) -> "Settings":
        s, v = Settings(), values or {}
        if not isinstance(v, dict):
            raise StudioError("framing settings must be an object")
        bounds = {"fps": (1.0, 10.0), "min_shot": (0.1, 3.0), "speed": (0.05, 1.5), "steady": (0.0, 10.0),
                  "min_face": (0.0, 0.3)}
        for key, (low, high) in bounds.items():
            if key in v:
                try:
                    number = float(v[key])
                except (TypeError, ValueError):
                    raise StudioError(f"framing {key} must be a number")
                if not low <= number <= high:
                    raise StudioError(f"framing {key} must be between {low} and {high}")
                setattr(s, key, number)
        if "priority" in v:
            if v["priority"] not in ("faces", "action", "balanced"):
                raise StudioError("framing priority must be faces, action or balanced")
            s.priority = v["priority"]
        return s

    def dump(self) -> dict:
        return {k: getattr(self, k) for k in ("fps", "min_shot", "priority", "speed", "steady", "min_face")}


def window_share(source: tuple[int, int], out: tuple[int, int]) -> float:
    """How much of the picture's width a crop of the output's shape (at the picture's full height) shows."""
    (sw, sh), (ow, oh) = source, out
    return min(1.0, (ow / oh) * sh / sw)


# ---- seeing ---------------------------------------------------------------------------------------------------------

def shot_changes(video: Path, start: float, end: float) -> list[float]:
    """Times (seconds of the file) where the picture cuts."""
    p = media.ffmpeg("-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", *media.SAFE, "-i", str(video), "-an", "-vf",
                     "scale=320:-2,select='gt(scene,0.25)',showinfo", "-f", "null", "-", timeout=1800)
    return [round(start + float(t), 2) for t in re.findall(r"pts_time:([0-9.]+)", p.stderr)]


class Faces:
    """YuNet through OpenCV. Boxes come back as shares of the picture: (x, y, width, height, confidence)."""

    def __init__(self, threshold: float = 0.6):
        import cv2
        if not MODEL.is_file():
            raise StudioError("the face model is missing from this installation")
        self.cv2, self.threshold, self.net, self.size = cv2, threshold, None, None

    def find(self, image) -> list[tuple[float, float, float, float, float]]:
        h, w = image.shape[:2]
        if self.net is None or self.size != (w, h):
            self.net = self.cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), self.threshold, 0.3, 5000)
            self.size = (w, h)
        _, found = self.net.detect(image)
        return [] if found is None else [(float(f[0]) / w, float(f[1]) / h, float(f[2]) / w, float(f[3]) / h, float(f[14]))
                                          for f in found if f[2] > 0 and f[3] > 0]


def look(video: Path, start: float, end: float, work: Path, settings: Settings, say=lambda m, p=None: None) -> list[dict]:
    """What is in the picture, `fps` times a second: {t, faces, energy, cols}. `energy` is how much of the picture moved since the
    last look and `cols` where, across the width; both are None for the first picture after a cut."""
    import cv2
    media.ffmpeg("-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", *media.SAFE, "-i", str(video), "-an", "-vf",
                 f"fps={settings.fps},scale=960:-2", "-q:v", "3", str(work / "f%05d.jpg"), timeout=1800)
    files = sorted(work.glob("f*.jpg"))
    if not files:
        raise StudioError("no pictures could be read from that video")
    finder, samples, before, tint = Faces(), [], None, None
    for i, path in enumerate(files):
        image = cv2.imread(str(path))
        faces = [f for f in finder.find(image) if f[3] >= settings.min_face]
        gray = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(image, (240, max(int(240 * image.shape[0] / image.shape[1]), 8))), cv2.COLOR_BGR2GRAY), (5, 5), 0)
        energy, cols = None, None
        if before is not None:
            moved = cv2.absdiff(gray, before) > 22
            energy = float(moved.mean())
            if energy < 0.6:        # more than that is a cut or a camera swing, not people moving
                mass = moved.sum(axis=0).astype(float)
                total = mass.sum()
                if total > 0:
                    bins = [float(mass[int(k * len(mass) / 48):int((k + 1) * len(mass) / 48)].sum()) / total for k in range(48)]
                    cols = bins
            else:
                energy = None
        colour = cv2.calcHist([cv2.resize(image, (96, 40))], [0, 1, 2], None, [6, 6, 6], [0, 256, 0, 256, 0, 256])
        cv2.normalize(colour, colour)
        cut = tint is not None and cv2.compareHist(tint, colour, cv2.HISTCMP_CORREL) < 0.55      # the colours of the whole picture changed
        before, tint = gray, colour
        samples.append({"t": round(start + i / settings.fps, 3), "faces": faces, "energy": energy, "cols": cols, "cut": bool(cut)})
        if i % 20 == 0:
            say(f"Looking at the picture: {i} of {len(files)}", 10 + int(60 * i / len(files)))
    return samples


# ---- deciding -------------------------------------------------------------------------------------------------------

def _gains(settings: Settings, activity: float) -> tuple[float, float]:
    if settings.priority == "faces":
        return 1.0, 0.0
    return (1.0, 1.2 * activity) if settings.priority == "balanced" else (0.5, 3.0 * activity)


def positions(share: float) -> list[float]:
    """Where the window's centre may be: from its left edge at the picture's left to its right edge at the right."""
    if share >= 0.999:
        return [0.5]
    steps = max(int(round((1 - share) / 0.01)), 1)
    return [share / 2 + (1 - share) * k / steps for k in range(steps + 1)]


def score_positions(faces: list, cols: list | None, activity: float, share: float, settings: Settings, centres: list[float]) -> list[float]:
    """How well each window position suits one picture. A face kept whole earns its weight (bigger and surer faces more); one
    cut by the window's edge costs more than leaving it out; the most important face, when it fits, must not be cut; and in
    a moving shot the movement in view earns a little."""
    face_gain, motion_gain = _gains(settings, activity)
    main = max(faces, key=lambda f: f[4] * (0.3 + 4 * f[3])) if faces else None
    values = []
    for centre in centres:
        left, right = centre - share / 2, centre + share / 2
        value = 0.0
        for face in faces:
            x, y, w, h, score = face
            low, high = x - PAD * w, x + (1 + PAD) * w
            inside = max(0.0, min(high, right) - max(low, left)) / (high - low)
            weight = score * (0.3 + 4 * h) * face_gain
            if inside >= 0.999:
                value += weight * (1 - 0.2 * min(abs(centre - (x + w / 2)) / (share / 2), 1.0))      # kept whole; better nearer the middle
            elif inside > 0:
                value -= (4.0 if face is main and high - low <= share else 1.5) * weight
        if cols and motion_gain:
            value += motion_gain * sum(cols[b] for b in range(48) if left <= (b + 0.5) / 48 < right)
        values.append(value)
    return values


def solve(grid: list[list[float]], times: list[float], centres: list[float], share: float, settings: Settings) -> list[float]:
    """The best path through a shot, all of it at once: the sequence of positions with the greatest total score once every
    move is charged for, and no move faster than the speed limit. Because the whole shot is known, the window sets off early."""
    n, k = len(grid), len(centres)
    if n == 0:
        return []
    gap = centres[1] - centres[0] if k > 1 else 1.0
    best, back = list(grid[0]), []
    for t in range(1, n):
        reach = max(int(settings.speed * share * (times[t] - times[t - 1]) / gap), 1)
        now, came = [], []
        for i in range(k):
            top, at = -1e18, i
            for j in range(max(0, i - reach), min(k, i + reach + 1)):
                c = best[j] - settings.steady * abs(centres[i] - centres[j])
                if c > top + 1e-12:
                    top, at = c, j
            now.append(top + grid[t][i])
            came.append(at)
        best = now
        back.append(came)
    i = max(range(k), key=best.__getitem__)
    path = [i]
    for came in reversed(back):
        i = came[i]
        path.append(i)
    return [centres[i] for i in reversed(path)]


def _simplify(path: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    """Fewest points that stay within `tolerance` of the path (Ramer-Douglas-Peucker on the sideways position)."""
    if len(path) <= 2:
        return path
    (t0, x0), (t1, x1) = path[0], path[-1]
    worst, at = 0.0, 0
    for i in range(1, len(path) - 1):
        t, x = path[i]
        line = x0 + (x1 - x0) * (t - t0) / ((t1 - t0) or 1)
        if abs(x - line) > worst:
            worst, at = abs(x - line), i
    if worst <= tolerance:
        return [path[0], path[-1]]
    return _simplify(path[:at + 1], tolerance)[:-1] + _simplify(path[at:], tolerance)


def shots_of(cuts: list[float], start: float, end: float, least: float) -> list[tuple[float, float]]:
    edges = [start]
    for c in sorted(cuts):
        if edges[-1] + least <= c <= end - least:
            edges.append(c)
    edges.append(end)
    return list(zip(edges, edges[1:]))


def plan(samples: list[dict], cuts: list[float], start: float, end: float, share: float, settings: Settings) -> list[dict]:
    """The framing of every shot between `start` and `end` (seconds of the file)."""
    # a picture that is almost entirely different from the one before is a cut, even where scene detection missed it
    cuts = sorted({*cuts, *(round(s["t"] - 0.5 / settings.fps, 3) for s in samples[1:] if s.get("cut") or (s["energy"] is None and s["cols"] is None))})
    typical = [s["energy"] for s in samples if s["energy"] is not None]
    quiet = statistics.median(typical) if typical else 0.0
    out, carried = [], 0.5
    for a, b in shots_of(cuts, start, end, settings.min_shot):
        inside = [s for s in samples if a - 1e-6 <= s["t"] < b - 1e-6]
        grid, energies = [], []
        centres = positions(share)
        for s in inside:
            energy = s["energy"]
            activity = 0.0 if energy is None else min(max((energy - quiet - 0.02) / 0.10, 0.0), 1.0)
            grid.append(score_positions(s["faces"], s["cols"], activity, share, settings, centres))
            if energy is not None:
                energies.append(activity)
        targets = grid
        shot = {"start": round(a, 3), "end": round(b, 3), "manual": False}
        if not targets:
            keys = [[round(a, 3), round(carried, 4)], [round(b, 3), round(carried, 4)]]
            shot.update(faces=0, fit=1.0, clipped=0, note="Too short to look at: kept where the last shot was.", action=False)
        else:
            if share >= 0.999:
                keys = [[round(a, 3), 0.5], [round(b, 3), 0.5]]
            else:
                path = solve(grid, [s["t"] for s in inside], centres, share, settings)
                keys = [[round(t, 3), round(c, 4)] for t, c in _simplify([(s["t"], c) for s, c in zip(inside, path)], 0.012)]
                keys[0][0], keys[-1][0] = round(a, 3), round(b, 3)
                if keys[-1][0] <= keys[0][0] or len(keys) < 2:
                    keys = [[round(a, 3), keys[0][1]], [round(b, 3), keys[0][1]]]
            keys = _calm(keys, inside, share, a, b)
            many, fit, cut = _evaluate(inside, keys, share)
            action = bool(energies) and statistics.fmean(energies) > 0.35 and settings.priority != "faces"
            shot.update(faces=many, fit=round(fit, 2), clipped=cut, action=action, note=_note(many, fit, cut, action, keys, share))
        shot["keys"] = keys
        out.append(shot)
        carried = keys[-1][1]
    return out[:MAX_SHOTS]


def _calm(keys: list, samples: list[dict], share: float, a: float, b: float) -> list:
    """A drift too small to see is not worth a moving picture: hold still instead, as long as that cuts no more faces."""
    centres = [c for _, c in keys]
    if len(keys) <= 2 or max(centres) - min(centres) >= 0.05:
        return keys
    still = [[round(a, 3), round(statistics.median(centres), 4)], [round(b, 3), round(statistics.median(centres), 4)]]
    return still if _evaluate(samples, still, share)[2] <= _evaluate(samples, keys, share)[2] else keys


def centre_at(keys: list, t: float) -> float:
    for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            return c0 + (c1 - c0) * (t - t0) / ((t1 - t0) or 1)
    return keys[0][1] if t < keys[0][0] else keys[-1][1]


def _evaluate(samples: list[dict], keys: list, share: float) -> tuple[int, float, int]:
    """What the chosen path really shows: (most faces seen at once, the share of the faces' weight kept whole, how many
    pictures had a face cut by the window's edge)."""
    most, weight, kept, cut = 0, 0.0, 0.0, 0
    for s in samples:
        c = centre_at(keys, s["t"])
        low, high = c - share / 2, c + share / 2
        most = max(most, len(s["faces"]))
        clipped = False
        biggest = max((f[4] * (0.3 + 4 * f[3]) for f in s["faces"]), default=0.0)
        for x, y, w, h, score in s["faces"]:
            a, b = x - PAD * w, x + (1 + PAD) * w
            part = max(0.0, min(b, high) - max(a, low)) / (b - a)
            wt = score * (0.3 + 4 * h)
            weight += wt
            if part >= 0.999 or share >= 0.999:
                kept += wt
            elif part > 0 and wt >= 0.4 * biggest:      # a small face at the edge, far behind, is not a defect worth reporting
                clipped = True
        cut += clipped
    return most, (kept / weight if weight else 1.0), cut


def _note(faces: int, fit: float, cut: int, action: bool, keys: list, share: float) -> str:
    if not faces and not action:
        return "Nothing to follow in this shot: centred."
    parts = []
    if faces:
        parts.append(f"{faces} face{'s' if faces != 1 else ''} seen")
        if fit < 0.97:
            parts.append(f"{round(fit * 100)}% of the faces' weight fits a {round(share * 100)}%-wide window; the biggest are kept whole")
    if action:
        parts.append("lots of movement: following the action")
    if len(keys) > 2:
        parts.append("the window glides with the subject")
    if cut:
        parts.append(f"a face touches the window's edge in {cut} of the pictures looked at")
    return "; ".join(parts) + "."


# ---- the stored proposal --------------------------------------------------------------------------------------------

def proposal(shots: list[dict], span: list, share: float, settings: Settings, source: tuple[int, int]) -> dict:
    return {"version": VERSION, "state": "proposed", "span": span, "window": round(share, 4), "source": list(source),
            "settings": settings.dump(), "shots": shots}


def _number(value, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        return None
    return float(value)


def clean(value) -> dict | None:
    """What a timeline may keep of a clip's framing: nothing it cannot draw."""
    if not isinstance(value, dict) or value.get("version") != VERSION or value.get("state") not in STATES:
        return None
    span, window = value.get("span"), _number(value.get("window"), 0.01, 1.0)
    if not (isinstance(span, list) and len(span) == 3 and window is not None):
        return None
    start, end, asset = _number(span[0], 0, 1e7), _number(span[1], 0, 1e7), span[2]
    if start is None or end is None or end <= start or not isinstance(asset, int) or isinstance(asset, bool):
        return None
    shots = []
    for s in (value.get("shots") or [])[:MAX_SHOTS]:
        try:
            a, b = _number(s["start"], 0, 1e7), _number(s["end"], 0, 1e7)
            keys = [[_number(t, 0, 1e7), _number(c, 0, 1)] for t, c in s["keys"][:MAX_KEYS]]
        except (KeyError, TypeError, ValueError):
            return None
        if a is None or b is None or b <= a or not keys or any(t is None or c is None for t, c in keys):
            return None
        keys.sort()
        shots.append({"start": round(a, 3), "end": round(b, 3), "keys": [[round(t, 3), round(c, 4)] for t, c in keys],
                      "manual": bool(s.get("manual")), "faces": int(_number(s.get("faces"), 0, 99) or 0),
                      "fit": round(_number(s.get("fit"), 0, 1) or 0.0, 2), "clipped": int(_number(s.get("clipped"), 0, 9999) or 0), "action": bool(s.get("action")),
                      "note": str(s.get("note") or "")[:300]})
    if not shots:
        return None
    shots.sort(key=lambda s: s["start"])
    out = {"version": VERSION, "state": value["state"], "span": [round(start, 3), round(end, 3), asset], "window": round(window, 4),
           "shots": shots}
    if isinstance(value.get("source"), list) and len(value["source"]) == 2:
        out["source"] = [int(x) for x in value["source"] if isinstance(x, (int, float)) and not isinstance(x, bool)][:2]
    if isinstance(value.get("settings"), dict):
        out["settings"] = Settings.clean(value["settings"]).dump()
    for k in ("approved_by", "approved_at"):
        if isinstance(value.get(k), str):
            out[k] = value[k][:60]
    before = clean({k: v for k, v in value["previous"].items() if k != "previous"}) if isinstance(value.get("previous"), dict) else None
    if before:
        out["previous"] = before         # the framing this one replaced, so it can be brought back
    return out


def status(clip: dict) -> str:
    """none, proposed, approved, or stale (the clip now reaches outside what was looked at)."""
    r = clip.get("reframe")
    if not r:
        return "none"
    low, high, asset = r["span"]
    if asset != clip["asset_id"] or clip["in"] < low - 0.05 or clip["out"] > high + 0.05:
        return "stale"
    return r["state"]


def problems(data: dict) -> list[str]:
    """What stops a render because of framing. A clip never framed this way is not asked anything."""
    out = []
    for n, c in enumerate(data.get("clips", []), 1):
        s = status(c)
        if s == "proposed":
            out.append(f"Clip {n}: check and approve its framing (Framing page) before rendering.")
        elif s == "stale":
            out.append(f"Clip {n}: it now reaches outside the part that was framed. Work out its framing again.")
    return out


def path_of(clip: dict) -> list | None:
    """The crop path the render AND every preview use for a clip: None when it has no framing to follow. The one place that
    decides it, so the picture shown while editing cannot differ from the finished file."""
    if status(clip) not in ("proposed", "approved"):
        return None
    return segments(clip["reframe"], clip["in"], clip["out"])


def segments(r: dict, clip_in: float, clip_out: float) -> list[tuple[float, float, float, float]]:
    """The crop path as [(from, to, centre at from, centre at to)] in seconds from the clip's start, covering all of it. Inside a
    shot the centre is a straight line between its points; at a cut it jumps."""
    out: list[tuple[float, float, float, float]] = []
    length = round(clip_out - clip_in, 3)
    shots = [s for s in r["shots"] if s["end"] > clip_in and s["start"] < clip_out]
    for i, s in enumerate(shots):
        a = 0.0 if i == 0 else max(s["start"] - clip_in, 0.0)
        b = length if i == len(shots) - 1 else min(s["end"] - clip_in, length)
        keys = [(t - clip_in, c) for t, c in s["keys"]]
        for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
            lo, hi = max(t0, a), min(t1, b)
            if hi - lo < 1e-3:
                continue
            at = lambda t: c0 + (c1 - c0) * (t - t0) / ((t1 - t0) or 1)       # noqa: E731
            out.append((round(lo, 3), round(hi, 3), round(at(lo), 4), round(at(hi), 4)))
        if keys[0][0] > a + 1e-3:
            out.append((round(a, 3), round(min(keys[0][0], b), 3), keys[0][1], keys[0][1]))
        if keys[-1][0] < b - 1e-3:
            out.append((round(max(keys[-1][0], a), 3), round(b, 3), keys[-1][1], keys[-1][1]))
    out.sort()
    # close any gap by holding the neighbour, so every frame has a position
    closed, at, last = [], 0.0, 0.5
    for a, b, x0, x1 in out:
        if a > at + 1e-3:
            closed.append((round(at, 3), a, last, x0))
        closed.append((a, b, x0, x1))
        at, last = b, x1
    if at < length - 1e-3:
        closed.append((round(at, 3), length, last, last))
    return closed or [(0.0, length, 0.5, 0.5)]


# ---- running it -----------------------------------------------------------------------------------------------------

def analyse(video: Path, source: tuple[int, int], out: tuple[int, int], start: float, end: float, asset_id: int,
            settings: Settings, say=lambda m, p=None: None) -> dict:
    """A framing proposal for the part of a film between `start` and `end`."""
    if end - start < 0.5:
        raise StudioError("that clip is too short to frame")
    share = window_share(source, out)
    with tempfile.TemporaryDirectory() as tmp:
        say("Finding where the picture cuts", 5)
        cuts = shot_changes(video, start, end)
        samples = look(video, start, end, Path(tmp), settings, say)
    say("Choosing the framing of each shot", 80)
    return proposal(plan(samples, cuts, start, end, share, settings), [round(start, 3), round(end, 3), asset_id], share, settings, source)


def preview(video: Path, at: float, centre: float, share: float, size: int = 480) -> bytes:
    """One picture of a decision: the whole frame with the window outlined and the faces boxed, beside what the window shows."""
    import cv2
    import numpy as np
    with tempfile.TemporaryDirectory() as tmp:
        frame = media.frame(video, at, Path(tmp) / "f.jpg", 1140)
        image = cv2.imread(str(frame))
    h, w = image.shape[:2]
    faces = Faces().find(image)
    left = int(round(min(max(centre - share / 2, 0.0), 1 - share) * w))
    width = min(int(round(share * w)), w)
    shown = image.copy()
    dim = (shown * 0.35).astype(np.uint8)
    dim[:, left:left + width] = shown[:, left:left + width]
    for x, y, fw, fh, _ in faces:
        cv2.rectangle(dim, (int(x * w), int(y * h)), (int((x + fw) * w), int((y + fh) * h)), (80, 220, 80), 2)
    cv2.rectangle(dim, (left, 1), (left + width - 1, h - 2), (255, 255, 255), 3)
    crop = image[:, left:left + width]
    top = cv2.resize(dim, (size * 2, int(h * size * 2 / w)))
    bottom = cv2.resize(crop, (max(int(round(size * crop.shape[1] / max(h, 1))), 1), size))
    canvas = np.zeros((top.shape[0] + 8 + bottom.shape[0], max(top.shape[1], bottom.shape[1]), 3), np.uint8)
    canvas[:top.shape[0], :top.shape[1]] = top
    canvas[top.shape[0] + 8:, :bottom.shape[1]] = bottom
    ok, data = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return data.tobytes()
