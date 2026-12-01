"""Cut-out expression heads (code_engine/heads.py, cast/<id>/manifest.json): a character's heads are data, they are keyed to a
transparent background, scaled by their anchors, and blend straight from one expression to the next. No network, no spend."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

CAST = Path(__file__).resolve().parents[1] / "oddstudio" / "code_engine" / "cast"


def story_for(manifest, steps, seconds=6, heads="cap"):
    return {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": "plain",
            "characters": {"cap": dict(manifest["spec"], heads=heads)}, "panels": [{"id": "m", "label": None, "cast": ["cap"]}],
            "beats": [{"beat": 1, "seconds": seconds, "steps": {"m": steps}}]}


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class HeadTests(unittest.TestCase):
    def manifest(self):
        return json.loads((CAST / "cap" / "manifest.json").read_text())

    def test_the_cap_manifest_has_the_eight_locked_expressions_with_matching_anchors(self):
        from oddstudio.code_engine import heads, style_lock
        m = heads.load("cap")
        lock = style_lock.load("stickman")
        self.assertEqual(list(m["heads"]), style_lock.expressions(lock))
        diams = [m["anchors"][e]["diam"] for e in m["heads"]]
        self.assertLess(max(diams) - min(diams), 40)                                     # the same head size in every image
        for e, f in m["heads"].items():
            self.assertTrue((CAST / "cap" / f).is_file(), e)
        feats = style_lock.features(style_lock.apply_defaults(m["spec"], lock), lock)
        self.assertEqual(feats, ["headgear"])                                            # one identity detail: the cap

    def test_the_images_are_transparent_outside_the_head(self):
        s = cairo.ImageSurface.create_from_png(str(CAST / "cap" / "calm.png"))
        data = bytes(s.get_data())
        self.assertEqual(data[3], 0)                                                     # the top-left pixel is transparent
        mid = (s.get_height() // 2) * s.get_stride() + (s.get_width() // 2) * 4
        self.assertGreater(data[mid + 3], 200)                                           # the face is opaque

    def test_emotions_map_to_heads_and_change_with_a_hard_cut(self):
        from oddstudio.code_engine.compiler import compile_story
        res = compile_story(story_for(self.manifest(), [{"who": "cap", "action": "idle", "emotion": "unsure", "seconds": 2},
                                                        {"who": "cap", "action": "idle", "emotion": "happy", "seconds": 2}]))
        self.assertEqual(res["flags"], [])
        a = res["scene"]["panels"][0]["actors"][0]
        h = a["spec"]["heads"]
        self.assertEqual(h["order"], ["calm", "happy", "sad", "angry", "surprised", "tired", "unsure", "proud"])
        self.assertEqual(h["emotion_index"]["tired"], h["expr_index"]["tired"])
        seen = set()
        for i in range(200):
            P = a["rig"](i * 0.03)
            self.assertEqual(round(P["ex_a"]), round(P["ex_b"]))                  # never two faces at once: a hard cut
            self.assertEqual(P["exmix"], 1.0)
            seen.add(round(P["ex_b"]))
        # unsure -> happy goes straight there: no angry / surprised / sad head flashes in between
        self.assertTrue(seen <= {h["expr_index"]["calm"], h["expr_index"]["unsure"], h["expr_index"]["happy"]}, seen)

    def test_a_head_image_is_drawn_on_the_body_and_a_missing_manifest_is_flagged(self):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.scene import frame
        story = story_for(self.manifest(), [{"who": "cap", "action": "idle", "emotion": "happy"}], seconds=3)
        res = compile_story(story)
        self.assertEqual(res["flags"], [])
        data = bytes(frame(res["scene"], 1.5).get_data())
        self.assertGreater(len(set(data[:: 4 * 499])), 20)
        bad = copy.deepcopy(story)
        bad["characters"]["cap"]["heads"] = "nobody"
        self.assertTrue(any("no head manifest" in x["message"] for x in compile_story(bad)["flags"]))


if __name__ == "__main__":
    unittest.main()
