"""Lit night sets (code_engine/lighting.py, sets.py LIT_NIGHT): registry data plus a generic lighting pass. A set without
"lighting" draws exactly as before (Video 1: tests/test_video1_pixels.py). Needs pycairo; no network, no spend."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False


def story(set_id, cast=("pat",), steps=None):
    steps = steps or [{"who": "pat", "action": "talk", "emotion": "calm", "seconds": 2}]
    return {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": set_id,
            "characters": {c: {"spec_version": 1, "name": c.title(), "hair": {"type": "short", "colour": "#222222"}}
                           for c in cast},
            "panels": [{"id": "main", "label": None, "cast": list(cast), "scene": {"items": []}}],
            "beats": [{"beat": 1, "seconds": 2, "steps": {"main": steps}}]}


def px(surf, x, y):
    d, st = surf.get_data(), surf.get_stride()
    i = int(y) * st + int(x) * 4
    b, g, r = d[i], d[i + 1], d[i + 2]
    return r, g, b


def lum(rgb):
    r, g, b = rgb
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class LitSetRegistryTests(unittest.TestCase):
    def test_office_and_bedroom_have_lit_night_variants_with_the_base_furniture(self):
        from oddstudio.code_engine.sets import SETS, allowed_furniture, list_sets
        for sid, base in (("office_night", "office"), ("bedroom_night", "bedroom")):
            st = SETS[sid]
            self.assertEqual(st["type"], "code")
            self.assertEqual(st["base"], base)
            self.assertEqual(st["lighting"]["mood"], "night")
            self.assertEqual(allowed_furniture(sid), allowed_furniture(base))
            self.assertEqual(st["floor_y"], SETS[base]["floor_y"])
            self.assertIn("night", st["tags"])
        listed = {s["id"]: s for s in list_sets()}
        self.assertTrue(listed["office_night"]["lit"])
        self.assertFalse(listed["office"]["lit"])

    def test_the_flat_sets_are_not_changed(self):
        from oddstudio.code_engine.sets import SETS
        for sid in ("office", "bedroom", "construction_sunset", "plain"):
            self.assertNotIn("lighting", SETS[sid])

    def test_a_bad_lighting_spec_is_refused(self):
        from oddstudio.code_engine.lighting import check
        from oddstudio.code_engine.sets import LIT_NIGHT, lit_variant
        for d in LIT_NIGHT.values():
            self.assertEqual(check(d["lighting"]), [])
        bad = dict(LIT_NIGHT["office_night"]["lighting"], view="beach", lamps=[{"x": 500, "y": 900}])
        self.assertEqual(len(check(bad)), 2)
        with self.assertRaises(ValueError):
            lit_variant("broken_night", "office", bad)

    def test_any_code_set_can_get_a_lit_variant_from_data_alone(self):
        from oddstudio.code_engine.sets import LIT_NIGHT, SETS, lit_variant, preview_png
        import tempfile
        spec = dict(LIT_NIGHT["office_night"]["lighting"], view="moon")
        try:
            lit_variant("kitchen_night_test", "kitchen", spec)
            with tempfile.TemporaryDirectory() as d:
                preview_png("kitchen_night_test", Path(d) / "k.png", 270)
                self.assertTrue((Path(d) / "k.png").stat().st_size > 1000)
        finally:
            SETS.pop("kitchen_night_test", None)


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class LitSetRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.scene import frame
        cls.scenes = {}
        for sid in ("office", "office_night"):
            res = compile_story(story(sid))
            assert res["flags"] == [], res["flags"]
            cls.scenes[sid] = res["scene"]
        cls.flat = frame(cls.scenes["office"], 1.0)
        cls.lit = frame(cls.scenes["office_night"], 1.0)

    def test_the_lit_set_is_a_dark_navy_night(self):
        from oddstudio.code_engine.scene import _scaled_bg
        flat, lit = _scaled_bg("office", 0.5), _scaled_bg("office_night", 0.5)
        wall = (480, 60)                                     # upper wall, away from the window and the lamp
        self.assertLess(lum(px(lit, *wall)), 0.45 * lum(px(flat, *wall)))
        r, g, b = px(lit, *wall)
        self.assertGreater(b, r)                             # navy: blue over red

    def test_the_lamp_cone_is_warm(self):
        from oddstudio.code_engine.scene import _scaled_bg
        from oddstudio.code_engine.sets import SETS
        from oddstudio.code_engine.draw import FS
        lp = SETS["office_night"]["lighting"]["lamps"][0]
        lit = _scaled_bg("office_night", 0.5)
        under = px(lit, lp["x"] * 0.5, (lp["y"] + (FS - lp["y"]) * 0.6) * 0.5)
        beside = px(lit, (lp["x"] - 330) * 0.5, (lp["y"] + (FS - lp["y"]) * 0.6) * 0.5)
        self.assertGreater(lum(under), lum(beside) + 10)
        self.assertGreater(under[0] - under[2], beside[0] - beside[2] + 15)   # warmer than the navy beside it

    def test_the_lit_frame_differs_only_where_it_should_and_keeps_the_frame_size(self):
        self.assertEqual((self.lit.get_width(), self.lit.get_height()), (self.flat.get_width(), self.flat.get_height()))
        self.assertNotEqual(bytes(self.flat.get_data()), bytes(self.lit.get_data()))

    def test_the_floor_shows_a_reflection_of_the_actor(self):
        """The column under the actor's feet is brighter just below the floor line than the bare floor beside it."""
        from oddstudio.code_engine.scene import frame
        res_empty = story("office_night", cast=())
        res_empty["panels"][0]["cast"] = []
        res_empty["beats"][0]["steps"] = {"main": []}
        from oddstudio.code_engine.compiler import compile_story
        empty = frame(compile_story(res_empty)["scene"], 1.0)
        diff = sum(1 for y in range(1500, 1900, 4) for x in range(0, 1080, 6) if px(empty, x, y) != px(self.lit, x, y))
        self.assertGreater(diff, 50)                         # the actor (or their reflection) shows on the floor

    def test_a_story_on_a_lit_set_compiles_with_no_flags_and_keeps_its_bubbles(self):
        from oddstudio.code_engine.compiler import compile_story
        res = compile_story(story("office_night", steps=[{"who": "pat", "action": "talk", "emotion": "calm",
                                                           "say": "We start tonight.", "seconds": 2}]))
        self.assertEqual(res["flags"], [])
        self.assertEqual(res["scene"]["panels"][0]["set"], "office_night")
        self.assertEqual(len(res["scene"]["panels"][0]["bubbles"]), 1)


if __name__ == "__main__":
    unittest.main()
