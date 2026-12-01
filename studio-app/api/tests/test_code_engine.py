"""Code engine (code_engine/ + the `code` engine provider). Rendering tests need pycairo (CI installs it; the worker
image has it); they are skipped where cairo is missing. No network, no spend."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import engines as E  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures"

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False


def req(**kw):
    base = dict(engine="code-engine", mode="code", prompt=json.dumps({"story": "video1_perfectionist", "set": "B"}),
                duration_s=32, resolution="1080p", aspect_ratio="9:16")
    base.update(kw)
    return E.Request(**base)


class ProviderTests(unittest.TestCase):
    def test_code_provider_is_free_enabled_and_needs_no_key_or_approval(self):
        a = E.get("code-engine")
        self.assertEqual((a.provider, a.terms.commercial), ("code", "yes"))
        self.assertEqual(E.enabled(a), (True, "on"))
        self.assertEqual(E.estimate_cost(req()).usd, 0.0)
        with self.assertRaisesRegex(E.EngineRefused, "121 s outside 1-120 s"):
            E.estimate_cost(req(duration_s=121))
        with self.assertRaisesRegex(E.EngineRefused, "480p not supported"):
            E.estimate_cost(req(resolution="480p"))


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class CastAndSetTests(unittest.TestCase):
    """M1: characters as specs (presets are shortcuts), the prop registry and the set library."""

    def test_character_spec_v1_fills_defaults_and_accepts_words(self):
        from oddstudio.code_engine.characters import check
        full, flags = check({"spec_version": 1, "body": {"width": "broad", "height": "tall"}, "top": {"colour": "teal"},
                             "hair": {"type": "curly", "colour": "blonde"}, "bottom": {"type": "skirt", "colour": "#112233"}})
        self.assertEqual(flags, [])
        self.assertEqual((full["body"]["width"], full["body"]["height"], full["top"]["colour"]), (1.2, 1.1, "#2A9D8F"))
        self.assertEqual((full["headgear"]["type"], full["skin_tone"]), ("none", "#FFFFFF"))

    def test_unsupported_features_are_flagged_not_guessed(self):
        from oddstudio.code_engine.characters import check
        full, flags = check({"spec_version": 1, "hair": {"type": "mohawk"}, "headgear": {"type": "crown"},
                             "top": {"colour": "sparkly"}, "accessories": ["cape"], "signature_prop": "guitar",
                             "body": {"width": 3}, "wings": True})
        self.assertIsNone(full)
        text = " | ".join(f["message"] for f in flags)
        for bit in ("mohawk", "crown", "sparkly", "cape", "guitar", "outside 0.6-1.6", "'wings' not supported"):
            self.assertIn(bit, text)
        self.assertTrue(check({"spec_version": 2})[1])

    def test_prop_registry(self):
        from oddstudio.code_engine.props import PROPS, Prop, get_prop, hand_tool_by_code, register
        self.assertEqual({"block", "box", "tape_measure", "spirit_level"} - set(PROPS), set())
        self.assertEqual(hand_tool_by_code(2).id, "spirit_level")
        self.assertEqual(get_prop("block").rest_y, 777)
        with self.assertRaises(ValueError):
            register(Prop("block", "dup", "object"))
        with self.assertRaises(KeyError):
            get_prop("piano")

    def test_set_library_ids_aliases_previews_and_image_sets(self):
        import cairo
        from oddstudio.code_engine.sets import SETS, list_sets, preview_png, register_image_set, set_id
        for sid in ("construction_sunset", "cosy_workshop", "modern_studio", "plain"):
            self.assertIn(sid, SETS)
        self.assertEqual((set_id("B"), set_id("sunset-site"), set_id("studio")), ("construction_sunset",) * 2 + ("modern_studio",))
        with self.assertRaises(KeyError):
            set_id("Z")
        with tempfile.TemporaryDirectory() as d:
            prev = preview_png("cosy_workshop", Path(d) / "p.png", 270)
            self.assertEqual(cairo.ImageSurface.create_from_png(prev).get_width(), 270)
            img = cairo.ImageSurface(cairo.FORMAT_RGB24, 64, 48)
            cx = cairo.Context(img)
            cx.set_source_rgb(0.2, 0.5, 0.8)
            cx.paint()
            img.write_to_png(str(Path(d) / "bg.png"))
            register_image_set("test_bg", str(Path(d) / "bg.png"), "Test", 700)
            self.assertEqual([s for s in list_sets() if s["id"] == "test_bg"][0]["type"], "image")
            out = preview_png("test_bg", Path(d) / "q.png", 108)
            q = cairo.ImageSurface.create_from_png(out)
            mid = (q.get_height() // 2) * q.get_stride() + (q.get_width() // 2) * 4
            self.assertEqual(bytes(q.get_data())[mid + 2], 51)   # BGRA: red channel of the uploaded picture
            with self.assertRaises(ValueError):
                register_image_set("plain", str(Path(d) / "bg.png"))
            SETS.pop("test_bg")


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RenderTests(unittest.TestCase):
    def test_three_frames_have_the_right_size_and_are_not_blank(self):
        from oddstudio.code_engine.scene import frame
        from oddstudio.code_engine.stories import load
        scene = load("video1_perfectionist", "construction_sunset")
        for t in (1.0, 15.0, 31.0):
            s = frame(scene, t)
            self.assertEqual((s.get_width(), s.get_height()), (1080, 1920))
            data = bytes(s.get_data())
            sample = data[:: 4 * 997]
            self.assertGreater(len(set(sample)), 20, f"frame at {t} s looks blank")

    def test_layouts_single_side_and_three_stacked(self):
        from oddstudio.code_engine.characters import resolve
        from oddstudio.code_engine.scene import frame, panel_rects
        a_spec = resolve({"spec_version": 1, "headgear": {"type": "cap", "colour": "brown"}, "top": {"colour": "green"}})
        b_spec = resolve({"spec_version": 1, "hair": {"type": "messy", "colour": "dark brown"}, "skin_tone": "#8D5524"})
        from oddstudio.code_engine.timeline import Rig
        from oddstudio.code_engine.rig import BODY0, FACE0
        self.assertEqual(panel_rects({"type": "stack"}, 3, 1080, 1920), [(0, 0, 1080, 640), (0, 640, 1080, 640), (0, 1280, 1080, 640)])
        self.assertEqual(panel_rects({"type": "side"}, 2, 1080, 1920), [(0, 0, 540, 1920), (540, 0, 540, 1920)])
        self.assertEqual(panel_rects({"type": "single"}, 1, 1080, 1920), [(0, 0, 1080, 1920)])

        def panel(i, sid):
            return {"id": f"p{i}", "set": sid, "label": {"text": "TOP" if i == 1 else "BOTTOM"} if i else None, "camera": {"x": 420},
                    "actors": [{"id": "a", "spec": a_spec, "rig": Rig(x=420.0, **BODY0, **FACE0)},
                               {"id": "b", "spec": b_spec, "rig": Rig(x=620.0, **BODY0, **FACE0)}],
                    "objects": []}
        for layout, n in (("single", 1), ("side", 2), ("stack", 3)):
            sc = {"fps": 24, "seconds": 2, "size": [1080, 1920], "layout": {"type": layout},
                  "panels": [panel(i, s) for i, s in zip(range(n), ("modern_studio", "cosy_workshop", "plain"))],
                  "end_card": None}
            s = frame(sc, 0.5)
            self.assertGreater(len(set(bytes(s.get_data())[:: 4 * 991])), 15, layout)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_compiled_story_renders_a_low_res_draft(self):
        from oddstudio.code_engine.render import load_scene, render_video
        story = json.loads((FIX / "story_moving_day.json").read_text())
        with tempfile.TemporaryDirectory() as d:
            r = render_video(load_scene({"story_json": story}), Path(d) / "draft.mp4", seconds=1.5, scale=1 / 3)
            self.assertEqual((r["width"], r["height"], r["frames"]), (360, 640, 36))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_two_second_smoke_render_through_the_engine_layer(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rec = E.generate(req(duration_s=2), ctx={"out": d / "smoke.mp4", "log": lambda s: None},
                             ceilings=E.Ceilings(10, 20), folder=d / "rec")
            self.assertEqual((rec["status"], rec["estimated_usd"], rec["actual_usd"]), ("done", 0.0, 0.0))
            out = Path(rec["output"])
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                                    "-of", "json", str(out)], capture_output=True, text=True, check=True)
            info = json.loads(probe.stdout)
            self.assertEqual((info["streams"][0]["width"], info["streams"][0]["height"]), (1080, 1920))
            self.assertAlmostEqual(float(info["format"]["duration"]), 2.0, delta=0.1)
            # music: a 5 s tone is trimmed to the video and faded out
            tone = d / "tone.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=5", str(tone)], check=True)
            from oddstudio.code_engine.music import add_music
            r = add_music(out, d / "music.mp4", tone)
            self.assertAlmostEqual(r["seconds"], 2.0, delta=0.1)


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class CompilerTests(unittest.TestCase):
    """M2: story JSON -> scene. Video 1 and a deliberately different story compile with the same code."""

    def load(self, name):
        if name == "video1":
            from oddstudio.code_engine import compiler
            return json.loads((Path(compiler.__file__).parent / "stories" / "json" / "video1_perfectionist.json").read_text())
        return json.loads((FIX / name).read_text())

    def test_video1_json_compiles_and_builds_the_wall(self):
        from oddstudio.code_engine.compiler import compile_story
        res = compile_story(self.load("video1"))
        self.assertEqual(res["flags"], [])
        sc = res["scene"]
        self.assertEqual((sc["seconds"], len(sc["panels"]), sc["end_card"]["start"]), (32.0, 2, 30.0))
        bottom = sc["panels"][1]
        placed = [o for o in bottom["objects"] if o["holds"] and o["holds"][-1][2] < 1e8]
        self.assertEqual(len(placed), 9)      # the consistent builder builds the whole wall
        top = sc["panels"][0]
        self.assertEqual(sum(1 for o in top["objects"] if o["holds"]), 2)   # the perfectionist touches two blocks
        self.assertTrue(any(k[1] == 1.0 for k in top["actors"][0]["rig"].T["tool"].k))   # the tape measure comes out
        self.assertTrue(any(k[1] == 2.0 for k in top["actors"][0]["rig"].T["tool"].k))   # and the spirit level

    def test_a_different_story_single_panel_two_characters_boxes(self):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.scene import frame
        res = compile_story(self.load("story_moving_day.json"))
        self.assertEqual(res["flags"], [])
        sc = res["scene"]
        self.assertEqual((sc["seconds"], sc["layout"]["type"], len(sc["panels"][0]["actors"]), sc["end_card"]),
                         (16.0, "single", 2, None))
        self.assertEqual({o["prop"] for o in sc["panels"][0]["objects"]}, {"box"})
        for t in (1.0, 6.0, 14.0):
            s = frame(sc, t)
            self.assertEqual((s.get_width(), s.get_height()), (1080, 1920))

    def test_unknown_action_emotion_set_and_style_are_flagged(self):
        from oddstudio.code_engine.compiler import compile_story
        st = self.load("story_moving_day.json")
        st["set"] = "moon_base"
        st["style"] = "cutout_ai"
        st["beats"][0]["steps"]["room"][0]["action"] = "juggle"
        st["beats"][1]["steps"]["room"][0]["emotion"] = "ecstatic"
        res = compile_story(st)
        kinds = {f["kind"] for f in res["flags"]}
        self.assertIsNone(res["scene"])
        # cutout_ai carries the stickman style lock, so this clothed cast is also off the lock (style_lock flags)
        self.assertEqual(kinds - {"style_lock"}, {"unknown_set", "unsupported_style", "new_action_needed", "unknown_emotion"})
        self.assertTrue(any("new action needed: 'juggle'" in f["message"] for f in res["flags"]))

    def test_compact_two_panel_form_is_normalised(self):
        from oddstudio.code_engine.compiler import compile_story
        spec = {"spec_version": 1, "hair": {"type": "short", "colour": "black"}}       # on the stickman lock: identity details only
        st = {"title": "Saver vs spender", "top_label": "SAVER", "bottom_label": "SPENDER", "set": "plain",
              "characters": {"top": spec, "bottom": dict(spec, hair={"type": "messy", "colour": "black"})},
              "beats": [{"beat": 1, "seconds": 4, "top": {"action": "nod, idle", "emotion": "calm"},
                         "bottom": {"action": "shrug", "emotion": "happy"}},
                        {"beat": 2, "seconds": 3, "top": {"action": "proud_pose", "emotion": "proud"},
                         "bottom": {"action": "slump", "emotion": "tired"}}],
              "end_card": "Save first. Spend later."}
        res = compile_story(st)
        self.assertEqual(res["flags"], [])
        self.assertEqual([p["label"]["text"] for p in res["scene"]["panels"]], ["SAVER", "SPENDER"])
        self.assertEqual(len(res["scene"]["end_card"]["lines"]), 2)
        self.assertEqual([s["action"] for s in res["plan"] if s["panel"] == "top"][:2], ["nod", "idle"])

    def test_impossible_steps_are_flagged(self):
        from oddstudio.code_engine.compiler import compile_story
        st = self.load("story_moving_day.json")
        st["beats"][0]["steps"]["room"].insert(0, {"who": "leo", "action": "place", "emotion": "calm"})
        res = compile_story(st)
        self.assertTrue(any(f["kind"] == "action_error" and "not holding" in f["message"] for f in res["flags"]))
        st = self.load("story_moving_day.json")
        st["beats"][0]["seconds"] = 0.5
        self.assertTrue(any(f["kind"] == "timing" for f in compile_story(st)["flags"]))


if __name__ == "__main__":
    unittest.main()
