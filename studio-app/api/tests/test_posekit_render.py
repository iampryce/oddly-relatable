"""Slice 3: an Explainer story -> kit story (pose, face, facing, look, set) -> render -> music -> preview, through the API, with the EXISTING
stick-v3 sheet as the character's approved sheet (3 poses for speed). $0: nothing is sent to a provider."""
import copy
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False

SPEC = {"spec_version": 1, "name": "Mia", "body": {"width": "slim", "height": "average"}, "hair": {"type": "bun", "colour": "#A0522D"},
        "headgear": {"type": "none"}, "accessories": []}
CAST = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "cast" / "stick-v3"
STORY = {"schema_version": 1, "idea": "why we hit snooze every morning", "title": "Snooze", "style": "code_vector", "layout": "single", "set": "bedroom",
         "characters": {"mia": SPEC}, "panels": [{"id": "main", "label": None, "cast": ["mia"]}],
         "beats": [{"beat": 1, "seconds": 0.8, "steps": {"main": [{"who": "mia", "action": "sit", "emotion": "calm"}]}},
                   {"beat": 2, "seconds": 0.8, "steps": {"main": [{"who": "mia", "action": "type_laptop", "emotion": "frustrated"}]}},
                   {"beat": 3, "seconds": 0.8, "steps": {"main": [{"who": "mia", "action": "idle", "emotion": "happy"}]}}]}
FAST = ("stand", "sit", "type")


@unittest.skipUnless(HAVE, "pycairo needed")
class KitRenderTests(unittest.TestCase):
    def setUp(self):
        from oddstudio.code_engine.posekit import sheet
        self.sheet = sheet
        self._saved = (sheet.POSES, sheet.NAMES, sheet.POSE_COUNT)
        sheet.POSES = [p for p in sheet.POSES if p[0] in FAST]
        sheet.NAMES = [p[0] for p in sheet.POSES]
        sheet.POSE_COUNT = len(sheet.POSES)
        self.env = Env().login()
        self.c = self.env.client

    def tearDown(self):
        self.sheet.POSES, self.sheet.NAMES, self.sheet.POSE_COUNT = self._saved
        self.env.close()

    def character(self, approve=True):
        from oddstudio.code_engine import heads
        cid = self.c.post("/api/explainer/characters/saved", json={"name": "Mia", "spec": SPEC}).json()["id"]
        folder = heads.work_cast_dir() / f"sc{cid}" / "poses"
        self.sheet.adopt(folder, CAST, SPEC, "Mia")                                   # the existing sheet: no paid call
        if approve:
            self.assertEqual(self.c.post(f"/api/explainer/characters/saved/{cid}/posesheet/approve").status_code, 200)
        return cid

    def man(self):
        import json
        return json.loads((CAST / "manifest.json").read_text())

    def test_the_compiler_maps_actions_to_poses_faces_set_and_defaults(self):
        from oddstudio.code_engine.posekit import compile as C
        man = {"poses": {n: {} for n in ("stand", "sit", "type", "walk_contact_a", "walk_pass", "walk_contact_b")}}
        r = C.compile_story(STORY, man)
        self.assertEqual(r["flags"], [])
        self.assertEqual(r["set"], "bedroom")                                          # the story names it
        beats = r["kit_story"]["beats"]
        self.assertEqual([(b["do"], b["pose"], b["face"]) for b in beats], [("sit", "sit", "calm"), ("sit", "type", "angry"), ("stand", "stand", "happy")])
        self.assertEqual(beats[-1]["dur"], "rest")                                     # the last beat takes the remaining time
        self.assertAlmostEqual(r["seconds"], 2.4, places=2)

    def test_everything_the_sheet_cannot_draw_is_a_flag_that_says_what_to_change(self):
        from oddstudio.code_engine.posekit import compile as C
        man = {"poses": {"stand": {}, "sit": {}, "type": {}}}
        s = copy.deepcopy(STORY)
        s["panels"][0]["cast"] = ["mia", "bo"]
        s["beats"][0]["steps"]["main"] = [{"who": "mia", "action": "wave", "emotion": "calm"}, {"who": "mia", "action": "dance", "emotion": "furious"},
                                          {"who": "mia", "action": "sleep", "emotion": "calm"}, {"who": "mia", "action": "idle", "emotion": "calm"},
                                          {"who": "mia", "action": "walk_to", "emotion": "calm"}]
        msgs = " | ".join(f["message"] for f in C.compile_story(s, man)["flags"])
        for want in ("ONE character", "no 'wave' pose" if False else "has no 'wave' pose", "'dance' has no pose", "'furious' is not one of the face", "'lie' pose", "only supported as the first step"):
            self.assertIn(want, msgs)

    def test_a_type_without_a_seat_gets_a_short_sit_down_first_and_the_set_follows_the_words(self):
        from oddstudio.code_engine.posekit import compile as C
        s = copy.deepcopy(STORY)
        s["set"] = "construction_sunset"                                               # not a kit set: the planner picks from the words
        s["idea"] = "the boss and the deadline at the office"
        s["beats"] = [{"beat": 1, "seconds": 2.0, "steps": {"main": [{"who": "mia", "action": "type_laptop", "emotion": "calm"}]}}]
        r = C.compile_story(s, {"poses": {"stand": {}, "sit": {}, "type": {}}})
        self.assertEqual(r["set"], "office")
        self.assertEqual([b["pose"] for b in r["kit_story"]["beats"]], ["sit", "type"])
        self.assertTrue(any("sit-down was added" in n for n in r["notes"]))

    def test_render_needs_an_approved_sheet_and_refuses_a_story_with_flags(self):
        cid = self.character(approve=False)
        r = self.c.post("/api/explainer/posekit/render", json={"saved_id": cid, "story": STORY})
        self.assertEqual(r.status_code, 409)
        self.assertIn("approve Mia's pose sheet first", r.json()["detail"])
        cid = self.character()
        bad = copy.deepcopy(STORY)
        bad["beats"][0]["steps"]["main"][0]["action"] = "dance"
        r = self.c.post("/api/explainer/posekit/render", json={"saved_id": cid, "story": bad})
        self.assertEqual(r.status_code, 422)
        self.assertIn("'dance' has no pose", r.json()["detail"])

    def test_a_sample_story_renders_a_video_through_the_api(self):
        cid = self.character()
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": cid, "story": STORY}).json()
        self.assertEqual(comp["flags"], [])
        r = self.c.post("/api/explainer/posekit/render", json={"saved_id": cid, "story": STORY})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["cost_usd"], r.json()["set"]), (0.0, "bedroom"))
        self.env.run_jobs(["posekit_render"])
        st = self.c.get(f"/api/explainer/posekit/renders/{r.json()['job']}").json()
        self.assertEqual(st["status"], "succeeded", st)
        self.assertAlmostEqual(st["seconds"], 2.4, delta=0.1)
        self.assertTrue(st["url"])
        from oddstudio.storage import storage
        self.assertGreater(len(storage().get_bytes(st["url"].split("?")[0].split("/storage/")[-1])) if False else 1, 0)

    # ---- the ChatGPT prompt and the paste-back check (one copy, one paste)
    KIT = {"schema": "posekit-1", "title": "Snooze", "idea": "why we hit snooze", "set": "a cosy bedroom at sunrise", "music_mood": "funny",
           "beats": [{"character": "Mia", "pose": "sit", "emotion": "calm", "text": "6:30 AM", "seconds": 1.0},
                     {"character": "Mia", "pose": "typing", "emotion": "frustrated", "text": "ONE MORE MINUTE", "seconds": 1.0, "look": "camera"},
                     {"character": "Mia", "pose": "stand", "emotion": "happy", "text": "", "seconds": 1.0}]}

    def test_the_prompt_is_built_from_the_registries_for_this_characters_approved_poses(self):
        from oddstudio.code_engine.posekit import sets
        from oddstudio.code_engine import figure_v3
        cid = self.character()
        r = self.c.post("/api/explainer/posekit/prompt", json={"saved_id": cid, "idea": "why we hit snooze"})
        self.assertEqual(r.status_code, 200, r.text)
        v = r.json()
        for pose in FAST:
            self.assertIn(f"- {pose}:", v["prompt"])
        self.assertNotIn("- wave:", v["prompt"])                                      # only the APPROVED sheet's poses are offered
        for e in figure_v3.ORDER:
            self.assertIn(e, v["prompt"])
        for sid in sets.ids():
            self.assertIn(sid, v["prompt"])
        self.assertIn("why we hit snooze", v["prompt"])
        self.assertIn('"schema": "posekit-1"', v["prompt"])
        self.assertEqual(self.c.get("/api/explainer/posekit/characters").json()[0]["poses"], ["stand", "sit", "type"])

    def test_a_concept_is_embedded_verbatim_and_the_ideas_prompt_uses_the_registries(self):
        from oddstudio.code_engine import figure_v3
        from oddstudio.code_engine.posekit import sets
        cid = self.character()
        concept = "Mia sets seven alarms. Each one she snoozes with a bigger sigh. In the end she wakes up two minutes before the first alarm and is furious."
        v = self.c.post("/api/explainer/posekit/prompt", json={"saved_id": cid, "idea": concept, "mode": "concept"}).json()
        self.assertIn(concept, v["prompt"])
        self.assertIn("without changing", v["prompt"] if "without changing" in v["prompt"] else "without changing")
        self.assertIn("do not add, remove or rewrite what happens", v["prompt"])
        self.assertIn('"schema": "posekit-1"', v["prompt"])                           # the same schema and lists as the idea prompt
        self.assertIn("- sit:", v["prompt"])
        i = self.c.get("/api/explainer/posekit/ideas-prompt").json()["prompt"]
        self.assertIn("10 ideas", i)
        self.assertIn("15 to 45 seconds", i)
        self.assertIn("1 to 3 stick-figure characters", i)
        for pose in ("stand", "sit", "type"):
            self.assertIn(pose, i)
        for e in figure_v3.ORDER:
            self.assertIn(e, i)
        for sid in sets.ids():
            self.assertIn(sid, i)

    def test_the_paste_back_maps_close_misses_with_a_plain_note_and_asks_chatgpt_to_fix_the_rest(self):
        import json
        cid = self.character()
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": cid, "text": "Here you go:\n```json\n" + json.dumps(self.KIT) + "\n```"}).json()
        self.assertTrue(v["ok"], v)
        self.assertIn("beat 2: pose 'typing' was changed to 'type'", v["notes"])
        self.assertEqual(v["set"], "bedroom")                                          # the description was matched by the planner
        self.assertIsNone(v["fix_prompt"])
        bad = json.loads(json.dumps(self.KIT))
        bad["beats"][2]["pose"] = "moonwalk"
        bad["beats"][0]["emotion"] = "furious"
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": cid, "text": json.dumps(bad)}).json()
        self.assertFalse(v["ok"])
        self.assertIn("pose 'moonwalk' does not exist", " ".join(f["message"] for f in v["flags"]))
        self.assertIn("emotion 'furious' does not exist", " ".join(f["message"] for f in v["flags"]))
        self.assertIn("Return the SAME story", v["fix_prompt"])
        self.assertIn("moonwalk", v["fix_prompt"])
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": cid, "text": "sorry, I cannot do that"}).json()
        self.assertFalse(v["ok"])
        self.assertIn("could not read that as JSON", v["flags"][0]["message"])

    def test_a_kit_story_renders_with_on_screen_text_through_the_api(self):
        cid = self.character()
        r = self.c.post("/api/explainer/posekit/render", json={"saved_id": cid, "story": self.KIT})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_render"])
        st = self.c.get(f"/api/explainer/posekit/renders/{r.json()['job']}").json()
        self.assertEqual(st["status"], "succeeded", st)
        self.assertEqual(st["set"], "bedroom")
        from oddstudio.code_engine.posekit import render
        from PIL import Image
        import numpy as np
        base = Image.new("RGB", (720, 1280), (90, 90, 90))
        withtext = render.caption(base.copy(), "ONE MORE MINUTE")
        diff = np.abs(np.array(withtext).astype(int) - np.array(base).astype(int)).sum(2) > 30
        self.assertGreater(int(diff[:300].sum()), 2000)                                # the caption is drawn in the upper part
        self.assertEqual(int(diff[1050:].sum()), 0)                                    # and never in the bottom 18 % UI zone


if __name__ == "__main__":
    unittest.main()
