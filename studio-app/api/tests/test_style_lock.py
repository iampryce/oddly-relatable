"""Style locks: data files (code_engine/style_locks/*.json) read by a generic validator and prompt builder. A new lock is a new
JSON file, never code; the cutout_ai style's characters and every art prompt follow the stickman lock. No network, no spend."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

GOOD = {"spec_version": 1, "name": "Ada", "skin_tone": "#FFFFFF", "hair": {"type": "bun", "colour": "#222222"},
        "top": {"colour": "#FFFFFF"}, "bottom": {"type": "none"}, "hands": {"colour": "#FFFFFF"}, "shoes": {"colour": "#111111"},
        "body_style": "line", "blush": False}


def sl():
    from oddstudio.code_engine import style_lock
    return style_lock


class LockTests(unittest.TestCase):
    def test_the_stickman_lock_loads_and_names_the_master(self):
        lock = sl().load("stickman")
        self.assertEqual(lock["id"], "stickman")
        self.assertTrue(sl().master_path(lock).is_file())            # the style master image sits next to the lock
        self.assertIn("stickman", sl().ids())
        with self.assertRaises(KeyError):
            sl().load("nope")

    def test_a_conforming_character_passes_and_a_bare_one_is_filled_in(self):
        lock = sl().load("stickman")
        self.assertEqual(sl().check(GOOD, lock), [])
        bare = sl().apply_defaults({"name": "Bo", "hair": {"type": "short"}}, lock)
        self.assertEqual(bare["skin_tone"], "#FFFFFF")
        self.assertEqual(bare["bottom"]["type"], "none")
        self.assertEqual((bare["body_style"], bare["blush"]), ("line", False))
        self.assertEqual(sl().check(bare, lock), [])

    def test_clothes_trousers_skin_and_feature_count_are_flagged(self):
        lock = sl().load("stickman")
        def flags(**over):
            spec = json.loads(json.dumps(GOOD))
            for k, v in over.items():
                spec[k] = v
            return sl().check(spec, lock)
        self.assertIn("top.colour", flags(top={"colour": "#FFD24A"})[0]["field"])
        self.assertIn("bottom.type", flags(bottom={"type": "trousers"})[0]["field"])
        self.assertIn("skin_tone", flags(skin_tone="#F1C9A5")[0]["field"])
        self.assertIn("hands.colour", flags(hands={"colour": "#111111"})[0]["field"])
        three = flags(headgear={"type": "cap"}, accessories=["glasses"])           # hair + headgear + glasses
        self.assertIn("1 to 2 distinguishing features", three[0]["message"])
        none = flags(hair={"type": "none"})
        self.assertIn("this one has 0", none[0]["message"])
        self.assertEqual(flags(headgear={"type": "cap"}), [])                      # hair + one headwear = 2: fine
        self.assertEqual(sl().features({**GOOD, "accessories": ["pencil"]}, lock), ["hair", "accessory"])

    def test_one_accent_colour_is_allowed_on_the_identity_item(self):
        lock = sl().load("stickman")
        cap = {**GOOD, "hair": {"type": "none"}, "headgear": {"type": "cap", "colour": "#C9A227"}}
        self.assertEqual(sl().check(cap, lock), [])                                     # one accent: a tan cap
        two = {**GOOD, "hair": {"type": "short", "colour": "#D2691E"}, "headgear": {"type": "cap", "colour": "#C9A227"}}
        self.assertIn("accent colour", " ".join(f["message"] for f in sl().check(two, lock)))
        black_hair = {**GOOD, "headgear": {"type": "cap", "colour": "#C9A227"}}          # black hair is neutral
        self.assertEqual(sl().check(black_hair, lock), [])

    def test_a_new_lock_is_a_new_file_with_no_code_change(self):
        kids = {"id": "kids", "label": "Kids", "fixed": {"head": "a round bright head", "body": "a chunky body",
                                                           "limbs": "thick limbs", "hands": "mittens", "feet": "boots",
                                                           "shadow": "a shadow"},
                "spec_rules": [{"field": "skin_tone", "one_of": ["#FFD7B5", "#8D5524"]}],
                "prompt": {"style": "Bright.", "negative": "No scary.", "full_body": "BODY {body}. {character} {style} {negative}",
                           "head": "{expression} {head}"}}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "kids.json").write_text(json.dumps(kids))
            lock = sl().load("kids", Path(d))
            self.assertEqual(sl().check({"skin_tone": "#FFD7B5"}, lock), [])
            self.assertTrue(sl().check({"skin_tone": "#00FF00"}, lock))
            self.assertEqual(sl().prompt(lock, "full_body", character="Kid."), "BODY a chunky body. Kid. Bright. No scary.")


class PromptTests(unittest.TestCase):
    def test_the_head_prompt_comes_from_the_lock_and_forbids_a_body(self):
        lock = sl().load("stickman")
        h = sl().prompt(lock, "head", character="IDENTITY: a cap.", expression="angry")
        for word in ("'angry' expression", "NO blush", "Draw ONLY the head", "same size and position", "IDENTITY: a cap.",
                     "Do NOT draw: a body, torso, arms, legs, trousers, pants, jeans, sleeves, clothing, blush"):
            self.assertIn(word, h)
        self.assertNotIn("{", h)
        self.assertTrue(lock["fixed"]["hands"].startswith("small open hook hands"))        # as the master draws them (2026-12-10)

    def test_the_art_test_prompts_come_from_the_lock(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("art_test_tool2", Path(__file__).resolve().parents[1] / "oddstudio" / "art_test.py")
        art_test = importlib.util.module_from_spec(spec)
        sys.modules["art_test_tool2"] = art_test
        spec.loader.exec_module(art_test)
        self.assertEqual(art_test.head_prompt("calm"), sl().prompt(sl().load("stickman"), "head", character=art_test.CHARACTER, expression="calm"))
        self.assertEqual(len(art_test.EXPRESSIONS), 8)

    def test_every_expression_serves_real_emotions_and_every_emotion_has_a_head(self):
        from oddstudio.code_engine import actions
        lock = sl().load("stickman")
        for expr, emotions in lock["expressions"].items():
            for e in emotions:
                self.assertIn(e, actions.EMOTIONS, (expr, e))
        for e in actions.EMOTIONS:
            self.assertIsNotNone(sl().emotion_for(lock, e), e)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class CompilerTests(unittest.TestCase):
    def story(self, **char):
        spec = {"spec_version": 1, "name": "Ada", "hair": {"type": "bun", "colour": "#222222"}}
        spec.update(char)
        return {"schema_version": 1, "idea": "t", "title": "t", "style": "cutout_ai", "layout": "single", "set": "plain",
                "characters": {"ada": spec}, "panels": [{"id": "main", "label": None, "cast": ["ada"]}],
                "beats": [{"beat": 1, "seconds": 3, "steps": {"main": [{"who": "ada", "action": "idle"}]}}]}

    def kinds(self, s):
        from oddstudio.code_engine.compiler import compile_story
        return {f["kind"] for f in compile_story(s)["flags"]}

    def test_both_styles_carry_the_stickman_lock(self):
        from oddstudio.code_engine import styles
        self.assertEqual(styles.lock_for("cutout_ai"), "stickman")
        self.assertEqual(styles.lock_for("code_vector"), "stickman")

    def test_cutout_characters_are_checked_against_the_lock(self):
        self.assertNotIn("style_lock", self.kinds(self.story()))                         # a bare character is filled in: on-style
        self.assertIn("style_lock", self.kinds(self.story(bottom={"type": "trousers", "colour": "#2B3A67"})))
        self.assertIn("style_lock", self.kinds(self.story(top={"colour": "#FFD24A"})))
        self.assertIn("style_lock", self.kinds(self.story(headgear={"type": "cap"}, accessories=["glasses"])))

    def test_code_vector_is_locked_too_and_a_story_can_opt_out(self):
        s = self.story(bottom={"type": "trousers", "colour": "#2B3A67"})
        s["style"] = "code_vector"
        self.assertIn("style_lock", self.kinds(s))                  # locked like cutout_ai
        s["style_lock"] = None                                      # Video 1's own files opt out until it is remade
        self.assertNotIn("style_lock", self.kinds(s))

    def test_locked_characters_get_the_line_body_and_no_blush(self):
        from oddstudio.code_engine.compiler import compile_story
        s = self.story()
        s["style"] = "code_vector"
        res = compile_story(s)
        self.assertEqual(res["flags"], [])
        spec = res["scene"]["panels"][0]["actors"][0]["spec"]
        self.assertEqual((spec["body_style"], spec["blush"], spec["skin_tone"]), ("line", False, "#FFFFFF"))


if __name__ == "__main__":
    unittest.main()
