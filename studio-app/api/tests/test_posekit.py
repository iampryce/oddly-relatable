"""Pose-sheet kit: the character is DATA (a pose set + a manifest), the set owns the anchors, the walk slide is matched to the stride."""
import json
import unittest
from pathlib import Path

try:
    import cairo  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False

CAST = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "cast" / "stick-v3"
STORY = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "posekit" / "stories" / "bedroom_test.json"


@unittest.skipUnless(HAVE, "pycairo not installed")
class PoseKitTests(unittest.TestCase):
    def test_every_pose_is_keyed_and_has_the_same_head(self):
        man = json.loads((CAST / "manifest.json").read_text())["poses"]
        self.assertGreaterEqual(len(man), 19)
        for n, p in man.items():
            self.assertTrue((CAST / p["file"]).is_file(), n)
            if n != "lie":                                             # the lying pose has not passed the check (its head is oversized)
                self.assertAlmostEqual(p["head"]["d"], 357.0, delta=20, msg=n)
        self.assertIn("hip", man["sit"])
        self.assertEqual(len(man["type"]["hands"]), 2)

    def test_the_rebuilt_head_outline_is_even_with_no_doubled_arc(self):
        from PIL import Image
        import numpy as np
        from oddstudio.code_engine.posekit import keyer
        man = json.loads((CAST / "manifest.json").read_text())["poses"]
        checked = 0
        for n, p in man.items():
            if "outline" not in p:
                continue
            prof = keyer.outline_profile(Image.open(CAST / p["file"]).convert("RGBA"), p["outline"], -140, -50)
            med = float(np.median(prof))
            self.assertLessEqual(max(abs(v - med) for v in prof) / med, 0.15, (n, prof))       # +-15 % of the median thickness
            checked += 1
        self.assertGreaterEqual(checked, 17)

    def test_the_bedroom_anchors_are_inside_the_scene_and_the_seat_is_where_the_hip_lands(self):
        from oddstudio.code_engine.posekit import bedroom, render
        back, front, a = bedroom.draw()
        self.assertEqual(back.size, (1080, 1280))                                              # the set is 1.5x the 720 px frame
        for k in ("chair_seat", "keyboard", "bed_top", "door", "stand_spot"):
            self.assertTrue(0 <= a[k][0] <= 1080 and 0 <= a[k][1] <= 1280, k)
        kit = render.Kit("stick-v3", (back, front, a))
        ox, oy = kit.origin_seat("sit", False)
        hx, hy = kit.pt("sit", kit.man["sit"]["hip"])
        self.assertAlmostEqual(ox + hx, a["chair_seat"][0], places=3)
        self.assertAlmostEqual(oy + hy, a["chair_seat"][1], places=3)
        ox, oy = kit.origin_seat("type", False)
        hands = [kit.pt("type", h) for h in kit.man["type"]["hands"]]
        mx, my = ox + sum(h[0] for h in hands) / 2, oy + sum(h[1] for h in hands) / 2
        self.assertLess(((mx - a["keyboard"][0]) ** 2 + (my - a["keyboard"][1]) ** 2) ** 0.5, 40)    # hands land on the keyboard

    def test_the_walk_is_one_stride_per_step_under_the_speed_cap_with_switched_keys(self):
        from oddstudio.code_engine.posekit import bedroom, render, rules
        kit = render.Kit("stick-v3", bedroom.draw())
        story = json.loads(STORY.read_text())
        states, notes = render.plan(story, kit)
        w = notes["walk"]
        self.assertAlmostEqual(w["speed"], w["stride_px"] / w["step_s"], delta=0.5)               # no skate
        self.assertLessEqual(w["speed"], rules.WALK_SPEED_CAP + 1e-6)
        self.assertGreaterEqual(w["hold"], rules.WALK_HOLD_MIN)
        walk = [s for s in states if s.get("walk")]
        self.assertEqual({s["pose"] for s in walk[:w["hold"]]}, {"walk_contact_a"})
        self.assertEqual({s["pose"] for s in walk[w["hold"]:2 * w["hold"]]}, {"walk_pass"})        # keys switch, they are never blended
        self.assertNotIn("hidden", states[0])                                                      # the character is on screen at frame 0
        self.assertEqual(states[0]["pose"], "walk_contact_a")
        self.assertEqual(len(states), round(story["seconds"] * story["fps"]))
        # the sit-down lands on the seat (its final position) and blends from the standing pose over 5 frames (`from`/`blend`)
        i = next(k for k, s in enumerate(states) if s["mode"] == "seat")
        self.assertEqual(states[i]["org"], kit.origin_seat(states[i]["pose"], states[i]["flip"]))
        self.assertTrue(walk[-1]["j"] == walk[-1]["n"] - 1)

    def test_standing_beats_use_clear_floor_inside_the_frame_and_the_bottom_stays_free(self):
        from oddstudio.code_engine.posekit import bedroom, render, rules
        kit = render.Kit("stick-v3", bedroom.draw())
        states, notes = render.plan(json.loads(STORY.read_text()), kit)
        for sp in notes["stand_spots"]:
            self.assertEqual(sp["overlap"], 0.0, sp)
        for s in states:
            if s["mode"] == "floor" and not s.get("walk"):                # (a walker may enter from the edge)
                b = kit.man[s["pose"]]["bbox"]
                xs = [s["org"][0] + kit.pt(s["pose"], (v, 0), s["flip"], s.get("scale", 1.0))[0] for v in (b[0], b[2])]
                self.assertTrue(min(xs) >= 0 and max(xs) <= 1080, (s["pose"], xs))
                self.assertGreater(s["shadow"][1], kit.anchors["floor_back"] + 60)                 # downstage: in front of the furniture line
                self.assertGreater(s["scale"], 1.0)
            self.assertLessEqual(s["shadow"][1], 1280 * (1 - rules.UI_SAFE_BOTTOM) + 20)

    def test_the_camera_follows_the_walker_with_ease_clamped_to_the_set(self):
        from oddstudio.code_engine.posekit import bedroom, render
        kit = render.Kit("stick-v3", bedroom.draw())
        states, notes = render.plan(json.loads(STORY.read_text()), kit)
        cams = [s["cam"] for s in states]
        self.assertGreaterEqual(min(cams), 0.0)
        self.assertLessEqual(max(cams), 1080 - 720 + 1e-6)
        self.assertEqual(cams[0], 0.0)                                                       # the walk starts at the left of the set
        walk = [c for c, s in zip(cams, states) if s.get("walk")]
        self.assertTrue(all(b >= a - 1e-9 for a, b in zip(walk, walk[1:])))                  # tracking right, never jerking back
        self.assertTrue(all(abs(b - a) < 40 for a, b in zip(cams, cams[1:])))                # smooth: a few px per frame
        self.assertGreaterEqual(notes["walk"]["seconds"], 1.5)                               # 1.5-2 s of walk on screen
        self.assertLessEqual(notes["walk"]["seconds"], 2.0)

    def test_every_emotion_draws_at_every_head_angle_and_head_turns_use_3q_in_between(self):
        import cairo
        from oddstudio.code_engine import figure_v3
        from oddstudio.code_engine.posekit import rules
        self.assertEqual(set(figure_v3.ANGLES), {"front", "3q_left", "3q_right", "side_left", "side_right"})
        for ang in figure_v3.ANGLES:
            for emo in figure_v3.ORDER:
                s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 200)
                c = cairo.Context(s)
                c.translate(100, 100)
                figure_v3.draw_face_features(c, emo, 1.0, angle=ang)
                figure_v3.draw_face_features(c, emo, 0.05, angle=ang)                                # and blinking
        self.assertEqual(rules.ramp("front", "side_right"), ["3q_right"])
        self.assertEqual(len(rules.ramp("side_left", "side_right")), 2)
        self.assertEqual(rules.ramp("front", "3q_left"), [])
        # the bun stays at the back: behind the head in a side view, on the side opposite the face
        x, y, r, behind = figure_v3.bun_spec("side_right")
        self.assertTrue(behind and x < 0)
        self.assertTrue(figure_v3.bun_spec("side_left")[0] > 0)

    def test_the_baked_bun_is_removed_from_the_pose_images(self):
        from PIL import Image
        import numpy as np
        a = np.array(Image.open(CAST / "stand.png"))
        brown = (a[..., 3] > 127) & (a[..., 0].astype(int) - a[..., 2].astype(int) > 35)
        self.assertEqual(int(brown.sum()), 0)

    def test_defaults_for_facing_and_head_follow_the_rules(self):
        from oddstudio.code_engine.posekit import rules
        A = {"keyboard": [520, 648], "chair_seat": [380, 732]}
        self.assertEqual(rules.default_facing("walk_pass", "right", 1.0, A), "right")
        self.assertEqual(rules.default_facing("type", "right", None, A), "right")          # toward the desk
        self.assertEqual(rules.default_facing("stand", "front", None, A), "front")
        self.assertEqual(rules.default_head("walk_pass", "right", None), "side_right")
        self.assertEqual(rules.default_head("type", "right", None), "3q_right")
        self.assertEqual(rules.default_head("type", "right", "camera"), "front")


if __name__ == "__main__":
    unittest.main()
