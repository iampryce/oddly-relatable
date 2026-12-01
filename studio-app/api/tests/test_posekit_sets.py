"""The kit's set library: every set follows one anchors contract, the planner picks the nearest set, a story can name its set, and the
renderer plans the same story on every set. No paid calls."""
import json
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False

STORY = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "posekit" / "stories" / "bedroom_test.json"


@unittest.skipUnless(HAVE, "pycairo needed")
class SetLibraryTests(unittest.TestCase):
    def test_every_set_follows_the_anchors_contract(self):
        from oddstudio.code_engine.posekit import sets
        self.assertGreaterEqual(len(sets.ids()), 2)
        for sid in sets.ids():
            back, front, a = sets.draw(sid)
            self.assertEqual(sets.validate(a), [], sid)
            self.assertEqual(back.size, front.size)
            self.assertEqual(back.size, tuple(a["size"]))
            self.assertGreaterEqual(back.width, 1.4 * 720)

    def test_the_contract_catches_a_bad_set(self):
        from oddstudio.code_engine.posekit import bedroom, sets
        a = dict(bedroom.ANCHORS)
        a["stand_spot"] = [100.0, 1200.0]
        self.assertIn("the stand spot is inside the UI-safe bottom zone", sets.validate(a))
        del a["keyboard"]
        self.assertIn("missing anchor keyboard", sets.validate(a))

    def test_the_planner_picks_the_nearest_set_and_a_named_set_wins(self):
        from oddstudio.code_engine.posekit import sets
        self.assertEqual(sets.pick("why we hit snooze every morning in bed")["set"], "bedroom")
        self.assertEqual(sets.pick("the boss, the deadline and the Monday meeting at the office")["set"], "office")
        self.assertEqual(sets.pick("a story about nothing in particular")["set"], sets.DEFAULT)         # no match: the default
        self.assertEqual(sets.pick("morning in bed", wanted="office")["set"], "office")                  # the story's own set wins
        self.assertEqual(sets.pick("", wanted="kitchen")["set"], sets.DEFAULT)                          # not a kit set: nearest / default

    def test_the_same_story_plans_on_every_set_with_standing_spots_clear_and_the_seat_snapped(self):
        from oddstudio.code_engine.posekit import render, sets
        story = json.loads(STORY.read_text())
        for sid in sets.ids():
            kit = render.Kit("stick-v3", sets.draw(sid))
            states, notes = render.plan(story, kit)
            self.assertEqual(len(states), 360, sid)
            for sp in notes["stand_spots"]:
                self.assertEqual(sp["overlap"], 0.0, (sid, sp))
            seat = next(s for s in states if s["mode"] == "seat")
            hx, hy = kit.pt(seat["pose"], kit.man[seat["pose"]]["hip"], seat["flip"])
            self.assertAlmostEqual(seat["org"][0] + hx, kit.anchors["chair_seat"][0], places=3)

    def test_the_api_lists_the_sets_picks_and_previews(self):
        env = Env().login()
        try:
            c = env.client
            r = c.get("/api/explainer/posekit/sets")
            self.assertEqual(r.status_code, 200)
            ids = [s["id"] for s in r.json()]
            self.assertEqual(sorted(ids), ["bedroom", "office"])
            self.assertEqual(c.post("/api/explainer/posekit/sets/pick", json={"text": "the quarterly meeting with the boss"}).json()["set"], "office")
            png = c.get("/api/explainer/posekit/sets/office.png")
            self.assertEqual((png.status_code, png.headers["content-type"]), (200, "image/png"))
            self.assertEqual(c.get("/api/explainer/posekit/sets/nope.png").status_code, 404)
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
