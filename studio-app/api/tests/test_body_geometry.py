"""Body measurements per body style (characters.BODY_GEOMETRY): the actions aim hands with them, so they must match what each body
really draws. The classic row is Video 1's (anim.py v6) and never changes. Needs pycairo; no network, no spend."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False


def actor(body_style):
    from oddstudio.code_engine import characters as C
    from oddstudio.code_engine.actions import ActorState
    from oddstudio.code_engine.rig import BODY0, FACE0
    from oddstudio.code_engine.timeline import Rig
    spec = C.resolve({"spec_version": 1, "body_style": body_style, "body": {"height": 1.08}})
    return ActorState("a", Rig(x=500.0, tool=0.0, bub=0.0, **BODY0, **FACE0), 500.0, spec)


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class BodyGeometryTests(unittest.TestCase):
    def test_the_classic_row_is_video1s_numbers(self):
        from oddstudio.code_engine import actions as A
        from oddstudio.code_engine.characters import BODY_GEOMETRY
        self.assertEqual(BODY_GEOMETRY["classic"], {"shoulder_dx": 14.0, "shoulder_dy": 8.0, "rest_dx": 58.0, "rest_hs": 51.0,
                                                    "rest_c": 8.0, "head_scale": 1.0})
        a = actor("classic")
        hs = a.spec["body"]["height"]
        self.assertEqual(A.shoulder_y(a), A.hip_y(a) - 105 * hs + 8)                 # the formula before the table, exactly
        self.assertEqual(A.hand_rest(a, "l"), (500.0 - 58, A.hip_y(a) + 51 * hs + 8))
        self.assertEqual(A.head_k(a), 1.0)

    def _drawn_arms(self, a):
        """The shoulder and rest-hand points draw_char_line really uses (captured from its line() calls)."""
        from oddstudio.code_engine import characters as C
        from oddstudio.code_engine.rig import pose
        calls = []
        real = C.line
        C.line = lambda c, pts, w=7: (calls.append(pts), real(c, pts, w))
        try:
            s = cairo.ImageSurface(cairo.FORMAT_RGB24, 1080, 1000)
            C.draw_char_line(cairo.Context(s), pose(a.rig, 0.0, []), a.spec, 0.0)
        finally:
            C.line = real
        arms = [pts for pts in calls if len(pts) == 3 and pts[0][1] < C.FLOOR - 200]
        return arms                                                                   # [left arm, right arm]: shoulder, elbow, hand

    def test_the_line_row_matches_what_the_line_body_draws(self):
        from oddstudio.code_engine import actions as A
        a = actor("line")
        left, right = self._drawn_arms(a)
        self.assertAlmostEqual(left[0][1], A.shoulder_y(a), places=6)
        self.assertAlmostEqual(right[0][1], A.shoulder_y(a), places=6)
        for side, arm in (("l", left), ("r", right)):                                 # standing hands hang where hand_rest says
            rx, ry = A.hand_rest(a, side)
            self.assertAlmostEqual(arm[2][0], rx, delta=0.5, msg=side)
            self.assertAlmostEqual(arm[2][1], ry, delta=0.5, msg=side)

    def test_hands_aimed_at_the_face_land_on_the_lower_half_of_the_drawn_head(self):
        """think (chin), eat and drink (mouth), cry (cheek): the hand or the object ends inside the head's lower half on both bodies."""
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.rig import R
        cases = [("think", [], "hand"), ("cry", [], "hand"),
                 ("eat", [{"id": "s", "prop": "sandwich", "at": 420}], "object"),
                 ("drink", [{"id": "m", "prop": "mug", "at": 420}], "object")]
        for lock in ("default", None):                                               # line body, classic body
            for action, items, what in cases:
                st = {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": "office",
                      "characters": {"pat": {"spec_version": 1, "name": "Pat", "hair": {"type": "short", "colour": "#222222"}}},
                      "panels": [{"id": "main", "label": None, "cast": ["pat"], "scene": {"items": items}}],
                      "beats": [{"beat": 1, "seconds": 5, "steps": {"main": [{"who": "pat", "action": action, "emotion": "calm"}]}}],
                      "style_lock": lock}
                res = compile_story(st)
                self.assertEqual(res["flags"], [], (lock, action))
                p = res["scene"]["panels"][0]
                rig, spec = p["actors"][0]["rig"], p["actors"][0]["spec"]
                from oddstudio.code_engine.characters import geometry
                k = geometry(spec)["head_scale"]
                hs = spec["body"]["height"]
                # the moment the hand or object is at the face: the middle of the action
                t = 2.4 if action != "think" else 1.5
                v = rig(t)
                hip = 800 - 132 * hs + v["crouch"] * 60 * hs
                head = (v["x"], hip - 105 * hs - 80 + v["hdy"])
                if what == "hand":
                    pt = (v["hrx"], v["hry"])
                else:
                    o = p["objects"][0]["rig"](t)
                    pt = (o["bx"], o["by"])
                dy = pt[1] - head[1]
                self.assertGreater(dy, 0.25 * R * k, (lock, action, dy))                # below the eyes
                self.assertLess(dy, 1.35 * R * k, (lock, action, dy))                   # at the chin at most, not at the chest
                self.assertLess(abs(pt[0] - head[0]), 1.0 * R * k + 20, (lock, action))


    def test_think_props_the_chin_on_a_closed_hand_and_opens_it_again(self):
        from oddstudio.code_engine.compiler import compile_story
        from oddstudio.code_engine.rig import HAND_POSES
        st = {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": "office",
              "characters": {"pat": {"spec_version": 1, "name": "Pat", "hair": {"type": "short", "colour": "#222222"}}},
              "panels": [{"id": "main", "label": None, "cast": ["pat"], "scene": {"items": []}}],
              "beats": [{"beat": 1, "seconds": 3, "steps": {"main": [{"who": "pat", "action": "think", "emotion": "calm"}]}}]}
        rig = compile_story(st)["scene"]["panels"][0]["actors"][0]["rig"]
        self.assertEqual(HAND_POSES[round(rig.T["hpr"](1.5))], "fist")
        self.assertEqual(HAND_POSES[round(rig.T["hpr"](3.0))], "open")

if __name__ == "__main__":
    unittest.main()
