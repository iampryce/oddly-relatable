"""FFmpeg refuses an expression tree deeper than 100 levels (MAX_DEPTH in libavutil/eval.c, in the newer builds the server
runs). The crop of a long clip with many shots used to be one "a+b+c+..." chain, one level per piece, and the render failed
with "Invalid argument" (story 38: 83 s, 29 shots). These tests measure the depth the way eval.c counts it and check that the
shallow expressions give the same values as the old ones."""
import math
import re
import unittest

from oddstudio import emoji, ffexpr, render

TOKEN = re.compile(r"\s*(\d+\.?\d*(?:[eE][-+]?\d+)?|[A-Za-z_]\w*|[()+\-*/^,])")


def depth(text: str) -> int:
    """The depth eval.c gives a parsed expression: one level per operator node and per function call."""
    tokens, i = TOKEN.findall(text), [0]

    def peek():
        return tokens[i[0]] if i[0] < len(tokens) else None

    def eat():
        i[0] += 1
        return tokens[i[0] - 1]

    def sub():
        d = term()
        while peek() in ("+", "-"):
            eat()
            d = max(d, term()) + 1
        return d

    def term():
        d = primary()
        while peek() in ("*", "/"):
            eat()
            d = max(d, primary()) + 1
        return d

    def primary():
        t = eat()
        if t in ("+", "-"):
            return primary() + 1
        if t == "(":
            d = sub()
            assert eat() == ")"
            return d
        if re.match(r"[A-Za-z_]", t) and peek() == "(":
            eat()
            ds = [sub()]
            while peek() == ",":
                eat()
                ds.append(sub())
            assert eat() == ")"
            return max(ds) + 1
        return 0

    d = sub()
    assert i[0] == len(tokens)
    return d


def value(text: str, t: float) -> float:
    """Evaluate an FFmpeg expression in Python (only the functions these helpers use)."""
    names = {"t": t, "gte": lambda a, b: float(a >= b), "lt": lambda a, b: float(a < b),
             "between": lambda x, a, b: float(a <= x <= b), "max": max, "min": min, "iw": 2541.0}
    return eval(text, {"__builtins__": {}}, names)  # noqa: S307 (test-only, built from our own numbers)


def crop_x(graph: str) -> str:
    return re.search(r"crop=\d+:\d+:'(.*)':\(ih", graph).group(1)


def path(pieces: int, length: float = 83.0):
    edges = [length * i / pieces for i in range(pieces + 1)]
    return [(round(edges[i], 3), round(edges[i + 1], 3), 0.2 + 0.6 * ((i * 37) % 11) / 11, 0.2 + 0.6 * ((i * 53) % 13) / 13)
            for i in range(pieces)]


class ShallowTest(unittest.TestCase):
    def test_total_pairs_up(self):
        self.assertEqual(ffexpr.total(["a", "b", "c", "d", "e"]), "(((a+b)+(c+d))+e)")
        self.assertEqual(ffexpr.total(["a"]), "a")
        self.assertEqual(ffexpr.total([]), "0")
        self.assertEqual(ffexpr.total([], empty=""), "")

    def test_long_crop_path_stays_far_below_ffmpegs_limit(self):
        for pieces in (12, 120, 464, 4800):       # 4800 = MAX_SHOTS x MAX_KEYS, the most a framing can hold
            expr = crop_x(render.moving(1080, 1080, path(pieces)))
            self.assertLess(depth(expr), 40, pieces)

    def test_crop_path_gives_the_same_positions(self):
        plan = path(30, 6.0)
        expr = crop_x(render.moving(1080, 1080, plan))
        for t in [i * 0.05 for i in range(121)]:
            want = next(x0 + (x1 - x0) * (t - a) / max(b - a, 0.001) for a, b, x0, x1 in plan if a <= t < b or b == 6.0 == t)
            self.assertAlmostEqual(value(expr, t), max(0, min(2541 - 1080, want * 2541 - 540)), delta=0.05)

    def test_steps_match_the_old_nested_ifs(self):
        track = [(i * 0.5, round(0.1 + 0.08 * (i % 10), 3)) for i in range(300)]
        expr = ffexpr.steps(track[0][1], track[1:])
        self.assertLess(depth(expr), 40)
        for t in [i * 0.13 for i in range(1200)]:
            want = track[0][1]
            for at, v in track[1:]:
                if t >= at:
                    want = v
            self.assertTrue(math.isclose(value(expr, t), want, abs_tol=1e-9), t)

    def test_face_track_position_is_shallow(self):
        track = [(i * 0.25, 0.1 + 0.08 * (i % 10)) for i in range(400)]
        expr = render.position(0.5, 1080, track).strip("'")
        self.assertLess(depth(expr), 40)

    def test_emoji_times_are_shallow(self):
        overlay = emoji.Overlay(png="e.png", x=0, y=0, width=10, height=10, times=[(i, i + 0.5) for i in range(300)])
        _, graph = emoji.overlay_graph([overlay], 1, "v", "o")
        when = re.search(r"enable='(.*)':format", graph).group(1)
        self.assertLess(depth(when), 40)


if __name__ == "__main__":
    unittest.main()
