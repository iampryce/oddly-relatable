"""Format overlays (code_engine/overlays.py and the compiler fields that feed them): speech bubbles. Every overlay is an optional
story field; a story without it compiles to the same scene as before (Video 1: tests/test_video1_pixels.py). Needs pycairo; no
network, no spend."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False


def person(name, **over):
    return dict({"spec_version": 1, "name": name, "hair": {"type": "short", "colour": "#222222"}}, **over)


def story(steps, cast=("pat",), panels=None, beats=None, layout="single", secs=4, items=()):
    """A story: one panel "main" with `steps` in one beat, or explicit panels and beats."""
    panels = panels or [{"id": "main", "label": None, "cast": list(cast), "scene": {"items": list(items)}}]
    beats = beats or [{"beat": 1, "seconds": secs, "steps": {"main": steps}}]
    chars = {c: person(c.title()) for p in panels for c in p["cast"]}
    return {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": layout, "set": "office",
            "characters": chars, "panels": panels, "beats": beats}


def say(text, who="pat", action="talk", **kw):
    return dict({"who": who, "action": action, "emotion": "calm", "say": text}, **kw)


def compile_(s):
    from oddstudio.code_engine.compiler import compile_story
    return compile_story(s)


def pixels(surf, box):
    """The RGB bytes of a frame-pixel box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    d, st = bytes(surf.get_data()), surf.get_stride()
    return b"".join(d[y * st + x0 * 4: y * st + x1 * 4] for y in range(y0, y1))


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class SpeechBubbleTests(unittest.TestCase):
    def test_a_say_becomes_a_bubble_for_as_long_as_its_step_runs(self):
        res = compile_(story([say("We start Monday.", seconds=2), {"who": "pat", "action": "think", "emotion": "calm", "seconds": 2}]))
        self.assertEqual(res["flags"], [])
        b = res["scene"]["panels"][0]["bubbles"]
        self.assertEqual([(x["who"], x["text"]) for x in b], [("pat", "We start Monday.")])
        self.assertAlmostEqual(b[0]["t0"], 0.0)
        self.assertAlmostEqual(b[0]["t1"], 2.0, places=2)

    def test_a_long_or_empty_line_is_flagged_and_never_cut(self):
        for bad in ("one two three four five six seven eight nine", "", 42, "x" * 60):
            f = compile_(story([say(bad)]))["flags"]
            self.assertIn("speech bubble", " ".join(x["message"] for x in f), bad)

    def test_a_story_without_say_has_no_bubbles_key(self):
        res = compile_(story([{"who": "pat", "action": "talk", "emotion": "calm"}]))
        self.assertNotIn("bubbles", res["scene"]["panels"][0])

    def test_the_bubble_stays_inside_the_panel_below_the_label_and_points_at_the_head(self):
        from oddstudio.code_engine.overlays import bubble_layout, BUBBLE_MARGIN
        rect = (0, 960, 1080, 960)
        for hx in (60, 300, 540, 820, 1040):                       # speaker anywhere across the panel
            for htop in (1000, 1150, 1400):                         # head near the top: no room above, the bubble goes beside
                head = (hx, htop + 110, 80, htop)
                lay = bubble_layout("A short line that may wrap onto two lines", head, rect, keep_top=1070, font_size=38)
                bx, by, bw, bh = lay["box"]
                self.assertGreaterEqual(bx, BUBBLE_MARGIN - 0.5)
                self.assertLessEqual(bx + bw, 1080 - BUBBLE_MARGIN + 0.5)
                self.assertGreaterEqual(by, 1070, (hx, htop))      # below the panel label
                self.assertLessEqual(by + bh, 1920 - BUBBLE_MARGIN + 0.5)
                tip = lay["tail"][2]
                self.assertLess(abs(tip[0] - hx), 2 * 80, (hx, htop))
                self.assertLess(abs(tip[1] - (htop + 110)), 2 * 110, (hx, htop))
                if lay["side"] == "above":
                    self.assertLessEqual(by + bh, htop)              # never over the head

    def test_the_bubble_is_drawn_over_the_panel_while_the_step_runs(self):
        from oddstudio.code_engine.scene import frame
        s = story([say("Plan first.", seconds=2), {"who": "pat", "action": "idle", "emotion": "calm", "seconds": 2}])
        res = compile_(s)
        with_bubble, after = frame(res["scene"], 1.0), frame(res["scene"], 3.0)
        plain = compile_(story([{"who": "pat", "action": "talk", "emotion": "calm", "seconds": 2},
                                {"who": "pat", "action": "idle", "emotion": "calm", "seconds": 2}]))
        self.assertNotEqual(bytes(with_bubble.get_data()), bytes(frame(plain["scene"], 1.0).get_data()))   # the bubble is there
        self.assertEqual(bytes(after.get_data()), bytes(frame(plain["scene"], 3.0).get_data()))            # and gone after the step

    def test_in_two_stacked_panels_each_bubble_stays_in_its_own_panel(self):
        from oddstudio.code_engine.scene import frame
        panels = [{"id": "top", "label": "PLANNING", "cast": ["pat"]}, {"id": "bottom", "label": "EXECUTION", "cast": ["bob"]}]
        beats = [{"beat": 1, "seconds": 3, "steps": {"top": [say("Let me plan.")], "bottom": [say("Let's go!", who="bob")]}}]
        res = compile_(story(None, panels=panels, beats=beats, layout="stack"))
        self.assertEqual(res["flags"], [])
        quiet = compile_(story(None, panels=panels, layout="stack", beats=[{"beat": 1, "seconds": 3, "steps": {
            "top": [{"who": "pat", "action": "talk", "emotion": "calm"}], "bottom": [{"who": "bob", "action": "talk", "emotion": "calm"}]}}]))
        a, b = frame(res["scene"], 1.5), frame(quiet["scene"], 1.5)
        self.assertNotEqual(pixels(a, (0, 0, 1080, 955)), pixels(b, (0, 0, 1080, 955)))
        self.assertNotEqual(pixels(a, (0, 965, 1080, 1920)), pixels(b, (0, 965, 1080, 1920)))
        self.assertEqual(pixels(a, (0, 956, 1080, 964)), pixels(b, (0, 956, 1080, 964)))   # nothing crosses the divider

    def test_the_prompt_tells_chatgpt_about_say(self):
        from oddstudio.code_engine import explainer
        class NoDb:
            def get(self, *a):
                return None
        self.assertIn('"say"', explainer.build_prompt(NoDb(), "x"))



@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class BeatLabelTests(unittest.TestCase):
    def two_beats(self, label2, label1=None, panel_label=None):
        panels = [{"id": "main", "label": panel_label, "cast": ["pat"]}]
        b1 = {"beat": 1, "seconds": 2, "steps": {"main": [{"who": "pat", "action": "idle", "emotion": "calm"}]}}
        if label1 is not None:
            b1["label"] = label1
        b2 = {"beat": 2, "seconds": 2, "label": label2, "steps": {"main": [{"who": "pat", "action": "idle", "emotion": "calm"}]}}
        return story(None, panels=panels, beats=[b1, b2])

    def test_the_pill_changes_at_the_beats_start_with_a_hard_cut(self):
        from oddstudio.code_engine.scene import label_at
        res = compile_(self.two_beats("DAY 2", label1="DAY 1"))
        self.assertEqual(res["flags"], [])
        p = res["scene"]["panels"][0]
        self.assertEqual([(x["text"], x["t0"]) for x in p["labels"]], [("DAY 1", 0.0), ("DAY 2", 2.0)])
        self.assertEqual(label_at(p, 1.99)["text"], "DAY 1")
        self.assertEqual(label_at(p, 2.0)["text"], "DAY 2")

    def test_a_panel_without_a_first_label_shows_none_until_the_beat(self):
        from oddstudio.code_engine.scene import label_at
        p = compile_(self.two_beats({"main": "MON, MAR 3 6:02 PM"}))["scene"]["panels"][0]
        self.assertIsNone(label_at(p, 1.0))
        self.assertEqual(label_at(p, 3.0)["text"], "MON, MAR 3 6:02 PM")

    def test_bad_labels_are_flagged(self):
        for bad in ("x" * 40, "", 7, {"nope": "DAY 2"}):
            f = compile_(self.two_beats(bad))["flags"]
            self.assertTrue(f, bad)
            self.assertIn("label", f[0]["where"], bad)

    def test_the_pill_is_drawn_and_changes_in_the_frame(self):
        from oddstudio.code_engine.scene import frame
        sc = compile_(self.two_beats("DAY 2", label1="DAY 1"))["scene"]
        top = (300, 30, 780, 120)
        a, b = pixels(frame(sc, 1.0), top), pixels(frame(sc, 3.0), top)
        self.assertNotEqual(a, b)
        none = compile_(self.two_beats({"main": "DAY 2"}))["scene"]
        self.assertNotEqual(pixels(frame(none, 3.0), top), pixels(frame(none, 1.0), top))

    def test_stories_without_beat_labels_have_no_labels_key(self):
        p = compile_(story([{"who": "pat", "action": "idle", "emotion": "calm"}]))["scene"]["panels"][0]
        self.assertNotIn("labels", p)


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class CaptionBarTests(unittest.TestCase):
    def stacked(self, n, bars, allow=True):
        ids = ["one", "two", "three"][:n]
        panels = [{"id": pid, "label": None, "cast": [f"c{i}"]} for i, pid in enumerate(ids)]
        beats = [{"beat": 1, "seconds": 3, "steps": {pid: [{"who": f"c{i}", "action": "idle", "emotion": "calm"}]
                                                     for i, pid in enumerate(ids)}}]
        s = story(None, panels=panels, beats=beats, layout="stack")
        s["layout"] = {"type": "stack", "bars": bars, **({"allow_more_panels": True} if allow else {})}
        return s

    def test_three_panels_and_two_bars_fill_the_frame_exactly(self):
        from oddstudio.code_engine.scene import bar_rects, panel_rects
        res = compile_(self.stacked(3, [{"after": "one", "text": "1 WEEK LATER"}, {"after": "two", "text": "1 YEAR LATER"}]))
        self.assertEqual(res["flags"], [])
        lay = res["scene"]["layout"]
        rects, bars = panel_rects(lay, 3, 1080, 1920), bar_rects(lay, 3, 1080, 1920)
        spans = sorted([(r[1], r[1] + r[3]) for r in rects] + [(b[1], b[1] + b[3]) for b in bars])
        self.assertEqual(spans[0][0], 0)
        self.assertEqual(spans[-1][1], 1920)
        for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
            self.assertEqual(a1, b0)                                          # no gap, no overlap
        self.assertEqual([b[4] for b in bars], ["1 WEEK LATER", "1 YEAR LATER"])
        self.assertLessEqual(max(r[3] for r in rects) - min(r[3] for r in rects), 1)

    def test_two_panels_with_a_bar_draw_it_and_frame_the_actors_in_the_smaller_panels(self):
        from oddstudio.code_engine.scene import bar_rects, frame
        res = compile_(self.stacked(2, [{"after": "one", "text": "6 MONTHS LATER"}], allow=False))
        self.assertEqual(res["flags"], [])                                    # autoframe fitted both panels (no crop flag)
        sc = res["scene"]
        (bx, by, bw, bh, _t), = bar_rects(sc["layout"], 2, 1080, 1920)
        img = frame(sc, 1.0)
        row = pixels(img, (20, by + 4, 60, by + 5))
        self.assertEqual(set(row[i:i + 3] for i in range(0, len(row), 4)), {bytes([0x14, 0x0F, 0x0B])})   # the dark bar (BGRx)
        self.assertNotEqual(pixels(img, (300, by + 30, 780, by + bh - 30)), row[:4] * 480 * (bh - 60))     # with its text

    def test_bad_bars_are_flagged(self):
        for bars in ([{"after": "two", "text": "X"}], [{"after": "one", "text": ""}], [{"after": "one", "text": "x" * 40}],
                     [{"after": "one", "text": "A"}, {"after": "one", "text": "B"}], "6 MONTHS LATER"):
            f = compile_(self.stacked(2, bars, allow=False))["flags"]
            self.assertTrue(f, bars)
            self.assertEqual(f[0]["where"], "layout.bars", bars)
        s = story([{"who": "pat", "action": "idle", "emotion": "calm"}])
        s["layout"] = {"type": "single", "bars": [{"after": "main", "text": "X"}]}
        self.assertTrue(compile_(s)["flags"])

    def test_no_bars_no_key(self):
        res = compile_(self.stacked(2, None, allow=False) | {"layout": "stack"})
        self.assertNotIn("bars", res["scene"]["layout"])

if __name__ == "__main__":
    unittest.main()
