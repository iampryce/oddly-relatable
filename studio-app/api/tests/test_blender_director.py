"""The Blender director stage (motion stage): the action registry matches the engine's, the story compiler (no bpy) gets durations, slots, grabs and
releases right, and the job / queue routing works. Nothing here needs bpy or any paid provider."""
import json
import unittest
from pathlib import Path

from helpers import Env

FIX = Path(__file__).resolve().parent / "fixtures" / "blender_director" / "sample_story.json"


def story(beats, panels=None, scene=None):
    return {"panels": panels or [{"id": "p", "scene": scene or {"piles": [{"id": "pile", "prop": "block", "count": 9, "at": "left"}],
                                                                 "slots": [{"id": "wall", "prop": "block", "cols": 2, "rows": 2, "at": "right"}]}}],
            "beats": beats}


def step(who, action, **kw):
    return {"who": who, "action": action, "emotion": kw.pop("emotion", "calm"), **kw}


class RegistryTests(unittest.TestCase):
    def test_every_action_of_the_code_engine_has_a_blender_version_and_nothing_extra(self):
        """A new action added to oddstudio/code_engine/actions*.py fails CI here until its Blender version exists in blender_director/engine.py."""
        from oddstudio.code_engine import actions, actions_everyday  # noqa: F401  (the everyday actions register themselves)
        from oddstudio.blender_director import engine
        missing = sorted(set(actions.ACTIONS) - set(engine.ACT))
        self.assertEqual(missing, [], f"actions without a Blender version: {missing}: add @action(...) for each to blender_director/engine.py")
        self.assertEqual(sorted(set(engine.ACT) - set(actions.ACTIONS)), [])             # and the Blender stage does not invent actions the story compiler rejects
        for name in engine.ACT:
            d, mn, face = engine.DEF[name]
            self.assertTrue(d >= mn > 0, name)                                           # a default duration is never under its minimum

    def test_every_emotion_of_the_code_engine_is_known_to_the_blender_stage(self):
        from oddstudio.code_engine import actions
        from oddstudio.blender_director import engine
        self.assertEqual(sorted(set(actions.EMOTIONS) - set(engine.EM)), [])


class CompilerTests(unittest.TestCase):
    def build(self, st, actor="a", panel="p"):
        from oddstudio.blender_director import director
        return director.build(st, panel, actor)

    def test_a_beat_is_shared_out_by_default_durations_and_a_fixed_second_is_kept(self):
        from oddstudio.blender_director import engine
        st = story([{"beat": 1, "seconds": 6, "steps": {"p": [step("a", "pick_up", target="pile"), step("a", "carry", target="wall")]}}])
        tl, plan, T, _ = self.build(st)
        d1, d2 = engine.default_dur("pick_up"), engine.default_dur("carry")
        self.assertAlmostEqual(plan[0]["dur"], 6 * d1 / (d1 + d2), delta=0.01)             # the beat's 6 s split in proportion to the defaults
        self.assertAlmostEqual(plan[1]["dur"], 6 * d2 / (d1 + d2), delta=0.01)
        self.assertAlmostEqual(plan[0]["dur"] + plan[1]["dur"], 6.0, delta=0.02)
        self.assertEqual((plan[0]["t0"], round(plan[1]["t0"], 2)), (0.0, round(plan[0]["dur"], 2)))
        st = story([{"beat": 1, "seconds": 6, "steps": {"p": [step("a", "pick_up", target="pile", seconds=2.0), step("a", "carry", target="wall")]}}])
        _, plan, _, _ = self.build(st)
        self.assertEqual(plan[0]["dur"], 2.0)                                              # an explicit duration wins
        self.assertAlmostEqual(plan[1]["dur"], 4.0, delta=0.01)                            # the free step gets the rest

    def test_no_step_is_shorter_than_its_actions_minimum_and_beats_run_one_after_another(self):
        from oddstudio.blender_director import engine
        st = story([{"beat": 1, "seconds": 1.0, "steps": {"p": [step("a", "pick_up", target="pile"), step("a", "carry", target="wall"), step("a", "idle")]}},
                    {"beat": 2, "seconds": 2.0, "steps": {"p": [step("a", "idle")]}}])
        _, plan, T, _ = self.build(st)
        for p in plan:
            self.assertGreaterEqual(p["dur"], engine.DEF[p["action"]][1] - 1e-6, p)       # a crowded beat is lengthened, never squeezed under the minimum
        b2 = [p for p in plan if p["beat"] == 2][0]
        self.assertGreaterEqual(b2["t0"], 1.0)                                             # beat 2 starts no earlier than beat 1's seconds
        self.assertGreaterEqual(T, 3.0 - 1e-6)                                             # the total is at least the sum of the beats

    def test_slots_fill_right_to_left_row_by_row_and_each_release_carries_its_integer_row_and_column(self):
        steps = []
        for _ in range(4):
            steps += [step("a", "pick_up", target="pile"), step("a", "place", target="wall")]
        st = story([{"beat": 1, "seconds": 20, "steps": {"p": steps}}])
        tl, plan, _, tg = self.build(st)
        rel = [e for e in tl.events if e["type"] == "release"]
        self.assertEqual([(e["slot"], e["col"]) for e in rel], [(0, 1), (1, 0), (2, 1), (3, 0)])      # a 2x2 wall: right to left, bottom row first
        self.assertEqual([e["dst"] for e in rel], ["wall"] * 4)
        self.assertEqual([e["row"] for e in rel], [0, 0, 1, 1])                                       # the INTEGER wall row (0 = bottom), one block of height per row
        self.assertTrue(all(isinstance(e["row"], int) for e in rel))
        grabs = [e for e in tl.events if e["type"] == "grab"]
        self.assertEqual(len(grabs), 4)
        self.assertEqual({(g["obj"], g["src"]) for g in grabs}, {("block", "pile")})               # the object and the pile it came from
        for g, r in zip(grabs, rel):
            self.assertLess(g["t"], r["t"])                                                         # every grab happens before its release
        ts = [e["t"] for e in tl.events]
        self.assertEqual(ts, sorted(ts))

    def test_each_placement_walks_to_its_column_and_a_pile_may_override_its_x(self):
        from oddstudio.blender_director import engine
        sc = {"piles": [{"id": "pile", "prop": "block", "at": "left", "x": -0.28}],
              "slots": [{"id": "wall", "prop": "block", "cols": 3, "rows": 3, "at": "right", "colstep": 0.2, "x0off": -0.1}]}
        steps = []
        for _ in range(3):
            steps += [step("a", "pick_up", target="pile"), step("a", "place", target="wall")]
        tl, plan, _, tg = self.build(story([{"beat": 1, "seconds": 18, "steps": {"p": steps}}], scene=sc))
        self.assertEqual(tg["pile"]["x"], -0.28)                                                     # the pile's own x wins over its anchor
        self.assertEqual(tl.ch["x"][0][1], -0.28)                                                    # he starts at the first pile
        x0 = engine.anchor_x("right") - 0.1
        rel = [e for e in tl.events if e["type"] == "release"]
        for e in rel:
            self.assertAlmostEqual(tl.val("x", e["t"]), x0 + e["col"] * 0.2, places=2)             # he stands at x0 + col * colstep when he lets go
        self.assertEqual([e["col"] for e in rel], [2, 1, 0])                                         # columns fill right to left

    def test_the_row_pose_table_gives_about_one_block_of_height_per_row_and_clamps(self):
        from oddstudio.blender_director import engine
        self.assertEqual(engine.row_pose(0), (35, 49.4, 20, 26))
        self.assertEqual(engine.row_pose(5), (110, -4, 18, 0))
        self.assertEqual(engine.row_pose(99), engine.row_pose(5))                                    # clamped above ...
        self.assertEqual(engine.row_pose(-3), engine.row_pose(0))                                    # ... and below
        arms = [engine.row_pose(r)[0] for r in range(6)]
        self.assertEqual(arms, sorted(arms))                                                         # a higher row is a higher reach
        mid = engine.row_pose(0.5)
        self.assertAlmostEqual(mid[0], (35 + 44) / 2)                                                # linear between rows
        self.assertEqual([engine.row_pose(r)[3] for r in range(6)], [26, 0, 0, 0, 0, 0])             # only the bottom row crouches
        self.assertEqual((engine.CARRY["aL"], engine.CARRY["aR"], engine.CARRY["eL"], engine.CARRY["eR"], engine.CARRY["bend"]), (34, 34, 42, 42, -2))   # both forearms out in front

    def test_the_bottom_row_is_placed_crouching_and_a_higher_row_standing_and_he_squares_up_to_the_wall(self):
        sc = {"piles": [{"id": "pile", "prop": "block", "at": "left"}], "slots": [{"id": "wall", "prop": "block", "cols": 1, "rows": 3, "at": "right"}]}
        steps = []
        for _ in range(3):
            steps += [step("a", "pick_up", target="pile"), step("a", "place", target="wall")]
        tl, plan, _, _ = self.build(story([{"beat": 1, "seconds": 18, "steps": {"p": steps}}], scene=sc))
        rel = [e for e in tl.events if e["type"] == "release"]
        self.assertEqual([e["row"] for e in rel], [0, 1, 2])
        self.assertGreater(tl.val("hip", rel[0]["t"]), 20)                                            # row 0: crouch(26)
        self.assertLess(tl.val("hip", rel[2]["t"]), 5)                                                # row 2: standing
        self.assertNotEqual(tl.val("yaw", rel[0]["t"]), 0)                                            # squared up to the wall (turned toward it)

    def test_tools_and_nudges_default_to_the_slot_he_placed_last_and_their_events_carry_its_row_and_column(self):
        steps = [step("a", "pick_up", target="pile"), step("a", "place", target="wall"), step("a", "pick_up", target="pile"), step("a", "place", target="wall"),
                 step("a", "measure_tape"), step("a", "spirit_level"), step("a", "nudge")]
        tl, plan, _, _ = self.build(story([{"beat": 1, "seconds": 24, "steps": {"p": steps}}]))
        last = [e for e in tl.events if e["type"] == "release"][-1]
        tools = [e for e in tl.events if e["type"] == "tool_on"]
        self.assertEqual([t["tool"] for t in tools], ["tape", "level"])
        for t in tools:
            self.assertEqual((t["row"], t["col"]), (last["row"], last["col"]), t)                     # no target: the block he just placed
        nud = [e for e in tl.events if e["type"] == "nudge"]
        self.assertEqual(len(nud), 1)
        self.assertEqual((nud[0]["row"], nud[0]["col"]), (last["row"], last["col"]))
        tl2, _, _, _ = self.build(story([{"beat": 1, "seconds": 5, "steps": {"p": [step("a", "measure_tape")]}}]))
        t2 = [e for e in tl2.events if e["type"] == "tool_on"][0]
        self.assertIsNone(t2["row"])                                                                  # nothing placed yet and no target: no row

    def test_two_actors_have_their_own_timelines_but_share_the_slot_counter_per_run(self):
        st = story([{"beat": 1, "seconds": 8, "steps": {"p": [step("a", "pick_up", target="pile"), step("a", "place", target="wall"),
                                                              step("b", "pick_up", target="pile"), step("b", "place", target="wall")]}}])
        tl_a, plan_a, _, _ = self.build(st, "a")
        tl_b, plan_b, _, _ = self.build(st, "b")
        self.assertEqual([p["action"] for p in plan_a], ["pick_up", "place"])
        self.assertEqual([p["action"] for p in plan_b], ["pick_up", "place"])
        self.assertEqual([e["slot"] for e in tl_a.events if e["type"] == "release"], [0])
        self.assertEqual([e["slot"] for e in tl_b.events if e["type"] == "release"], [0])          # each actor is compiled on its own (its own run)

    def test_tools_switch_on_and_off_around_the_action_and_emotion_changes_amplitude(self):
        st = story([{"beat": 1, "seconds": 3, "steps": {"p": [step("a", "measure_tape", target="wall")]}}])
        tl, plan, _, _ = self.build(st)
        on = [e for e in tl.events if e["type"] == "tool_on"]
        off = [e for e in tl.events if e["type"] == "tool_off"]
        self.assertEqual((len(on), len(off), on[0]["tool"], off[0]["tool"]), (1, 1, "tape", "tape"))
        self.assertLess(on[0]["t"], off[0]["t"])
        self.assertAlmostEqual(off[0]["t"], plan[0]["dur"], delta=0.05)
        from oddstudio.blender_director import engine
        self.assertLess(engine.EM["tired"]["amp"], engine.EM["calm"]["amp"])
        self.assertGreater(engine.EM["frustrated"]["amp"], engine.EM["calm"]["amp"])

    def test_an_unknown_action_is_refused_by_name(self):
        st = story([{"beat": 1, "seconds": 2, "steps": {"p": [step("a", "moonwalk")]}}])
        with self.assertRaises(SystemExit) as c:
            self.build(st)
        self.assertIn("moonwalk", str(c.exception))

    def test_the_sample_story_compiles_for_every_actor_in_every_panel(self):
        from oddstudio.blender_director import director, pipeline
        sample = json.loads(FIX.read_text())
        runs = pipeline.jobs_for(sample)
        self.assertEqual({(r["panel"], r["actor"]) for r in runs}, {("top", "perf"), ("bottom", "cons")})
        total = sum(b["seconds"] for b in sample["beats"])
        for r in runs:
            tl, plan, T, tg = director.build(sample, r["panel"], r["actor"])
            self.assertGreaterEqual(T, total - 1e-6)
            self.assertTrue(plan)
            kinds = {e["type"] for e in tl.events}
            self.assertTrue(kinds <= {"grab", "release", "tool_on", "tool_off", "nudge"}, kinds)


class PipelineTests(unittest.TestCase):
    def test_jobs_for_lists_each_actor_of_each_panel_once_in_story_order(self):
        from oddstudio.blender_director import pipeline
        st = {"panels": [{"id": "x"}, {"id": "y"}, {"id": "z"}],
              "beats": [{"beat": 1, "seconds": 3, "steps": {"x": [step("a", "idle")], "y": [step("b", "idle"), step("a", "idle")]}},
                        {"beat": 2, "seconds": 2, "steps": {"x": [step("a", "wave")]}}]}
        got = [(j["panel"], j["actor"], j["steps"]) for j in pipeline.jobs_for(st)]
        self.assertEqual(got, [("x", "a", 2), ("y", "b", 1), ("y", "a", 1)])                  # panel z has no actor: no run

    def test_rendering_without_bpy_stops_with_a_plain_message_and_never_calls_a_provider(self):
        from oddstudio.blender_director import pipeline
        if pipeline.have_bpy():
            self.skipTest("bpy is installed here")
        with self.assertRaises(RuntimeError) as c:
            pipeline.render_actor(Path("/nonexistent.json"), "p", "a", Path("/tmp/x"))
        self.assertIn("blender worker", str(c.exception))


class QueueTests(unittest.TestCase):
    def test_blender_jobs_have_their_own_queue_and_the_default_worker_never_sees_them(self):
        from oddstudio import queue
        self.assertEqual(queue.queue_key("blender_director"), queue.QUEUE_NAMES["blender"])
        self.assertNotEqual(queue.queue_key("blender_director"), queue.QUEUE_KEY)
        self.assertEqual(queue.queue_key("code_render"), queue.QUEUE_KEY)
        self.assertEqual(queue.queue_key(None), queue.QUEUE_KEY)

    def test_announce_pushes_a_blender_job_to_the_blender_queue_and_recover_only_touches_its_own_queue(self):
        from oddstudio import queue
        pushed = []

        class FakeRedis:
            def lpush(self, key, val):
                pushed.append((key, val))
        orig = queue.redis_client
        queue.redis_client = lambda: FakeRedis()
        env = Env()
        try:
            queue.announce(5, "blender_director")
            queue.announce(6, "code_render")
            queue.announce(7)
            self.assertEqual(pushed, [(queue.QUEUE_NAMES["blender"], 5), (queue.QUEUE_KEY, 6), (queue.QUEUE_KEY, 7)])
            from oddstudio.db import new_session
            from oddstudio.models import Job
            with new_session() as db:
                a = Job(kind="blender_director", payload={}, status="queued")
                b = Job(kind="code_render", payload={}, status="queued")
                db.add_all([a, b])
                db.commit()
                ia, ib = a.id, b.id
                pushed.clear()
                n = queue.recover(db, queue.QUEUE_NAMES["blender"])
            self.assertEqual((n, pushed), (1, [(queue.QUEUE_NAMES["blender"], ia)]))         # the blender worker re-announces only the blender job
            with new_session() as db:
                pushed.clear()
                self.assertEqual(queue.recover(db, queue.QUEUE_KEY), 1)
            self.assertEqual(pushed, [(queue.QUEUE_KEY, ib)])
        finally:
            queue.redis_client = orig
            env.close()


class JobTests(unittest.TestCase):
    def setUp(self):
        self.env = Env().login()
        self.c = self.env.client

    def tearDown(self):
        self.env.close()

    def test_a_plan_only_run_compiles_every_actor_stores_plan_json_and_costs_nothing(self):
        sample = json.loads(FIX.read_text())
        r = self.c.post("/api/explainer/blender-director/runs", json={"story": sample, "render": False})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["cost_usd"], len(r.json()["runs"])), (0.0, 2))
        self.env.run_jobs(["blender_director"])
        st = self.c.get(f"/api/explainer/blender-director/runs/{r.json()['job']}").json()
        self.assertEqual(st["status"], "succeeded", st)
        self.assertEqual({(x["panel"], x["actor"]) for x in st["runs"]}, {("top", "perf"), ("bottom", "cons")})
        for x in st["runs"]:
            self.assertFalse(x["rendered"])
            self.assertTrue(x["duration"] >= 30 and x["events"] > 0, x)
            self.assertIn("plan", x["assets"])
            self.assertEqual(self.c.get(x["assets"]["plan"]).status_code, 200)
        plan = self.c.get(st["runs"][0]["assets"]["plan"]).json()
        self.assertTrue(any(e["type"] == "grab" for e in plan["events"]) and any(e["type"] == "release" for e in plan["events"]))

    def test_a_story_that_cannot_be_acted_is_refused_at_once_with_its_reason(self):
        bad = story([{"beat": 1, "seconds": 2, "steps": {"p": [step("a", "moonwalk")]}}])
        r = self.c.post("/api/explainer/blender-director/runs", json={"story": bad, "render": False})
        self.assertEqual(r.status_code, 422)
        self.assertIn("moonwalk", r.json()["detail"])
        r = self.c.post("/api/explainer/blender-director/runs", json={"story": {"panels": [{"id": "p"}], "beats": []}})
        self.assertEqual(r.status_code, 422)

    def test_a_render_run_without_bpy_fails_in_the_job_with_a_plain_message(self):
        from oddstudio.blender_director import pipeline
        if pipeline.have_bpy():
            self.skipTest("bpy is installed here")
        sample = json.loads(FIX.read_text())
        r = self.c.post("/api/explainer/blender-director/runs", json={"story": sample, "render": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["blender_director"])
        st = self.c.get(f"/api/explainer/blender-director/runs/{r.json()['job']}").json()
        self.assertEqual(st["status"], "failed")
        self.assertIn("blender worker", st["error"])

    def test_the_stage_is_behind_the_sign_in(self):
        from fastapi.testclient import TestClient
        from oddstudio.main import app
        self.assertEqual(TestClient(app).post("/api/explainer/blender-director/runs", json={"story": {}}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
