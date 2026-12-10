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


if __name__ == "__main__":
    unittest.main()
