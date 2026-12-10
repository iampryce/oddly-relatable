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


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class FaceOverlayTests(unittest.TestCase):
    """The face moments no head image shows (closed eyes, tears, an open mouth) are drawn in code over the head (owner 2026-12-10)."""

    def heads(self):
        from oddstudio.code_engine import heads as H, style_lock
        return H, H.attach({"heads": "cap"}, style_lock.load("stickman"))["heads"]

    def draw(self, P, expr="calm"):
        import cairo
        H, h = self.heads()
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 240)
        c = cairo.Context(s)
        c.translate(120, 120)
        H._paint(c, h, expr, 1.0)
        H.draw_face_overlays(c, P, H.face_features(h, expr))
        return s

    def changed(self, a, b, box):
        """How many pixels differ between two drawings inside a head-unit box (x0, y0, x1, y1) around the origin at 120, 120."""
        x0, y0, x1, y1 = (round(120 + v) for v in box)
        da, db, st = bytes(a.get_data()), bytes(b.get_data()), a.get_stride()
        return sum(da[y * st + x * 4: y * st + x * 4 + 4] != db[y * st + x * 4: y * st + x * 4 + 4]
                   for y in range(max(0, y0), min(240, y1)) for x in range(max(0, x0), min(240, x1)))

    def test_every_cap_head_has_two_eyes_and_a_mouth_where_a_face_has_them(self):
        from oddstudio.code_engine.rig import R
        H, h = self.heads()
        for e in h["order"]:
            f = H.face_features(h, e)
            self.assertTrue(f["found"], e)
            left, right = f["eyes"]
            self.assertLess(left["x"], right["x"], e)
            for eye in f["eyes"]:
                self.assertLess(abs(eye["y"]), 0.3 * R, e)
                self.assertLess(eye["rx"], 0.5 * R, e)                    # an eye, not the head outline
            self.assertGreater(f["mouth"]["y"], max(left["y"], right["y"]) + 0.3 * R, e)

    def test_nothing_is_drawn_over_the_head_while_the_face_is_neutral(self):
        plain = self.draw({"eye": 1.0, "mo": 0.0, "tear": 0.0})
        H, h = self.heads()
        import cairo
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 240)
        c = cairo.Context(s)
        c.translate(120, 120)
        H._paint(c, h, "calm", 1.0)
        self.assertEqual(bytes(plain.get_data()), bytes(s.get_data()))

    def test_closed_eyes_tears_and_an_open_mouth_are_drawn_where_the_features_are(self):
        H, h = self.heads()
        f = H.face_features(h, "calm")
        base = self.draw({"eye": 1.0, "mo": 0.0, "tear": 0.0})
        m = f["mouth"]
        mouth_box = (m["x"] - m["rx"], m["y"] - m["ry"], m["x"] + m["rx"], m["y"] + m["ry"] + 20)
        for side in f["eyes"]:
            eye_box = (side["x"] - side["rx"], side["y"] - side["ry"], side["x"] + side["rx"], side["y"] + side["ry"])
            self.assertGreater(self.changed(base, self.draw({"eye": 0.0, "mo": 0.0, "tear": 0.0}), eye_box), 100)
            below = (side["x"] - 8, side["y"] + side["ry"], side["x"] + 8, side["y"] + side["ry"] + 50)
            self.assertGreater(self.changed(base, self.draw({"eye": 1.0, "mo": 0.0, "tear": 0.9}), below), 60)
        self.assertGreater(self.changed(base, self.draw({"eye": 1.0, "mo": 0.45, "tear": 0.0}), mouth_box), 100)
        self.assertEqual(self.changed(base, self.draw({"eye": 1.0, "mo": 0.45, "tear": 0.0}), (-70, -40, 70, 0)), 0)   # eyes untouched

    def test_talk_moves_the_mouth_of_an_image_head_in_a_render(self):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.scene import frame
        man = json.loads((CAST / "cap" / "manifest.json").read_text())
        res = compile_story(story_for(man, [{"who": "cap", "action": "talk", "emotion": "calm", "seconds": 3}], seconds=3))
        self.assertEqual(res["flags"], [])
        rig = res["scene"]["panels"][0]["actors"][0]["rig"]
        t_open = next(t / 100 for t in range(30, 300) if rig.T["mo"](t / 100) > 0.35)
        t_shut = next(t / 100 for t in range(int(t_open * 100), 300) if rig.T["mo"](t / 100) < 0.02)
        self.assertNotEqual(bytes(frame(res["scene"], t_open).get_data()), bytes(frame(res["scene"], t_shut).get_data()))


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class GenericityTests(unittest.TestCase):
    """A new character is DATA: a manifest and 8 images (made by the dashboard's Faces flow), no code. Every character in cast/ obeys the
    same rules, and the two-character story renders with both."""

    def test_every_character_in_the_cast_folder_is_valid_under_the_lock(self):
        from oddstudio.code_engine import heads, style_lock
        from oddstudio.code_engine.compiler import compile_story
        lock = style_lock.load("stickman")
        names = sorted(p.name for p in CAST.iterdir() if (p / "manifest.json").is_file() and "heads" in json.loads((p / "manifest.json").read_text()))
        self.assertGreaterEqual(len(names), 2)                                   # cap and the second character
        for n in names:
            m = heads.load(n)
            self.assertEqual(list(m["heads"]), style_lock.expressions(lock), n)
            self.assertEqual(style_lock.check(style_lock.apply_defaults(m["spec"], lock), lock), [], n)
            diams = [m["anchors"][e]["diam"] for e in m["heads"]]
            self.assertLess(max(diams) - min(diams), 60, n)                      # one head size across the 8 images
            for f in m["heads"].values():
                self.assertTrue((CAST / n / f).is_file(), (n, f))

    def test_the_two_character_story_compiles_and_both_use_hard_cuts_and_the_same_framing_rules(self):
        from oddstudio.code_engine.compiler import compile_story
        story = json.loads((Path(__file__).resolve().parent / "fixtures" / "ideas" / "cap_and_quinn.json").read_text())
        res = compile_story(story)
        self.assertEqual(res["flags"], [], res["flags"])
        panel = res["scene"]["panels"][0]
        self.assertEqual(sorted(a["id"] for a in panel["actors"]), ["cap", "quinn"])
        for a in panel["actors"]:
            self.assertEqual((a["spec"]["body_style"], a["spec"]["blush"], a["spec"]["skin_tone"]), ("line", False, "#FFFFFF"))
            self.assertEqual(len(a["spec"]["heads"]["order"]), 8)
            for i in range(240):
                P = a["rig"](i * 0.03)
                self.assertEqual(round(P["ex_a"]), round(P["ex_b"]))             # hard cuts, never two faces
        from oddstudio.code_engine import autoframe
        from oddstudio.code_engine.scene import panel_rects
        r = panel_rects(res["scene"]["layout"], 1, 1080, 1920)[0]
        self.assertEqual(autoframe.crop_report(panel, r[2], r[3], res["scene"]["seconds"]), [])
        self.assertIn("track", panel["camera"])                                  # the camera follows the action


if __name__ == "__main__":
    unittest.main()
