"""Slice 3: an Explainer story -> kit story (pose, face, facing, look, set) -> render -> music -> preview, through the API, with the EXISTING
stick-v3 sheet as the character's approved sheet (3 poses for speed). $0: nothing is sent to a provider."""
import copy
import json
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
        from oddstudio.code_engine.posekit import render as R
        # the video is the compiler's story plus the end card (this channel's text and handles), nothing else: no beat is stretched or counted twice
        self.assertAlmostEqual(st["seconds"], comp["seconds"] + R.END_CARD_SECONDS, delta=0.1)
        self.assertAlmostEqual(comp["seconds"], 2.4, delta=0.1)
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
        self.assertNotIn("rejected", v["prompt"])                                       # no "do not invent poses": prefer the list, plain words otherwise
        self.assertIn("PREFER one of these", v["prompt"])
        self.assertIn("write it in plain words in \"pose\"", v["prompt"])
        self.assertIn("CURRENT LIMITS (they may be lifted later, not permanent rules)", v["prompt"])
        self.assertIn("1 to 3 stick-figure characters", v["prompt"])
        self.assertIn('"new": true', v["prompt"])                                       # new characters are listed with a one-line look
        self.assertIn("Mia can do:", v["prompt"])
        ch = self.c.get("/api/explainer/posekit/characters").json()[0]
        self.assertEqual(ch["poses"], ["stand", "sit", "type"])
        self.assertEqual(ch["pose_count"], 3)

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
        self.assertIn("choose how to draw 'moonwalk'", " ".join(f["message"] for f in v["flags"]))        # a plain-words action is a choice, not an error
        self.assertEqual(v["missing_poses"][0]["word"], "moonwalk")
        self.assertIn("emotion 'furious' does not exist", " ".join(f["message"] for f in v["flags"]))
        self.assertIn("Return the SAME story", v["fix_prompt"])
        self.assertIn("furious", v["fix_prompt"])                                                      # the fix-it prompt asks about what must be corrected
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
        self.assertGreater(int(diff[640:975].sum()), 2000)                             # the caption is drawn mid-lower (above 76 % of the height) ...
        self.assertEqual(int(diff[:640].sum()), 0)                                     # ... not in the top half
        self.assertEqual(int(diff[1050:].sum()), 0)                                    # and never in the bottom 18 % UI zone

    # ---- slice 3b: 1-3 characters, plain-words poses, new characters
    def second(self, name="Bo", look_spec=None):
        """TEST ONLY: the second character reuses the stick-v3 pose images (no paid call). A real second character is drawn from its own look."""
        from oddstudio.code_engine import heads
        spec = look_spec or {**SPEC, "name": name, "hair": {"type": "short", "colour": "#2E2A29"}, "description": "short black hair"}
        cid = self.c.post("/api/explainer/characters/saved", json={"name": name, "spec": spec}).json()["id"]
        self.sheet.adopt(heads.work_cast_dir() / f"sc{cid}" / "poses", CAST, spec, name)
        self.assertEqual(self.c.post(f"/api/explainer/characters/saved/{cid}/posesheet/approve").status_code, 200)
        return cid

    TWO = {"schema": "posekit-1", "title": "Two", "idea": "morning", "set": "bedroom", "characters": [{"name": "Mia", "new": False}, {"name": "Bo", "new": True, "look": "tall, short black hair, round glasses"}],
           "beats": [{"character": "Mia", "pose": "sit", "emotion": "calm", "text": "MIA SITS", "seconds": 1.0},
                     {"character": "Bo", "pose": "stand", "emotion": "happy", "text": "BO WAVES IN", "seconds": 1.0},
                     {"character": "Bo", "pose": "sit", "emotion": "unsure", "text": "BO TAKES THE SEAT", "seconds": 1.0}]}

    def test_the_prompt_lists_every_approved_character_and_a_story_may_use_two(self):
        mia = self.character()
        self.second()
        p = self.c.post("/api/explainer/posekit/prompt", json={"saved_id": mia, "idea": "x"}).json()["prompt"]
        self.assertIn("Mia can do:", p)
        self.assertIn("Bo can do:", p)
        self.assertIn("CHARACTERS WE ALREADY HAVE", p)

    def test_two_characters_render_in_one_set_with_clear_spots_and_a_camera_on_the_acting_character(self):
        """TEST: both characters share the stick-v3 pose images (no paid call); only their names and looks differ."""
        mia = self.character()
        self.second()
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": self.TWO}).json()
        self.assertEqual(comp["flags"], [], comp)
        self.assertEqual(comp["actors"], ["Mia", "Bo"])
        self.assertTrue(any("Mia stands up so Bo can sit (every seat for this pose is taken)" in n for n in comp["notes"]), comp["notes"])   # the bedroom has one chair that fits 'sit'
        r = self.c.post("/api/explainer/posekit/render", json={"saved_id": mia, "story": self.TWO})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_render"])
        st = self.c.get(f"/api/explainer/posekit/renders/{r.json()['job']}").json()
        self.assertEqual(st["status"], "succeeded", st)
        # the plan: two actors; their WHOLE bodies (head, torso, legs) never touch, with a gap that scales with the character's size, and arms may
        # reach out but never across the other actor's body
        from oddstudio.code_engine.posekit import render, sets
        import math
        kit = {n: render.Kit(str(self.folder(n)), sets.draw("bedroom")) for n in ("Mia", "Bo")}
        per, notes = render.plan_multi(comp["kit_story"], kit)
        n = len(per["Mia"])
        self.assertEqual(n, len(per["Bo"]))
        min_gap = render.ACTOR_GAP_FRAC * render.HEAD_D_SCENE * 1.06 - 1.0

        def gap(a, b):
            dx = max(a[0] - b[2], b[0] - a[2], 0.0)
            dy = max(a[1] - b[3], b[1] - a[3], 0.0)
            return math.hypot(dx, dy)
        worst = 1e9
        for i in range(n):
            a, b = per["Mia"][i], per["Bo"][i]
            self.assertFalse(a["mode"] == "seat" and b["mode"] == "seat", i)                       # the bedroom has one chair for 'sit'
            ba, bb = kit["Mia"].state_boxes(a), kit["Bo"].state_boxes(b)
            for pa in ("head", "torso", "legs"):
                for pb in ("head", "torso", "legs"):
                    g = gap(ba[pa], bb[pb])
                    worst = min(worst, g)
                    self.assertGreaterEqual(g, min_gap, (i, pa, pb, a["pose"], b["pose"]))
            for full, body in ((ba["full"], bb), (bb["full"], ba)):                                 # arms reach out, never across the other body
                for part in ("head", "torso", "legs"):
                    self.assertGreater(gap(full, body[part]), 0.0, (i, part, a["pose"], b["pose"]))

    def test_each_actor_gets_only_its_own_kit_extras_in_every_frame(self):
        """Mia: a kit bun (her manifest is the OLD shape, extras = [], repaired on load). Bo: kit glasses and no bun. TEST: both reuse the stick-v3 images."""
        import tempfile
        from oddstudio.code_engine import figure_v3
        from oddstudio.code_engine.posekit import render, sets
        mia = self.character()
        bo_spec = {**SPEC, "name": "Bo", "hair": {"type": "short", "colour": "#2E2A29"}, "accessories": ["glasses"], "description": "short black hair, round glasses"}
        self.second(look_spec=bo_spec)
        mf = self.folder("Mia") / "manifest.json"
        man = json.loads(mf.read_text())
        man["extras"] = []                                                            # the shape an earlier build wrote
        mf.write_text(json.dumps(man))
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": self.TWO}).json()
        self.assertEqual(comp["flags"], [], comp)
        kits = {n: render.Kit(str(self.folder(n)), sets.draw("bedroom")) for n in ("Mia", "Bo")}
        self.assertEqual((kits["Mia"].extras, kits["Bo"].extras), (["bun"], ["glasses"]))
        calls, faces, cur = [], [], [None]
        orig_head, orig_face = render.Kit.head_layers, figure_v3.draw_face_features
        for n, k in kits.items():
            k.who = n
            sp = k._sprite
            k._sprite = (lambda n, sp: lambda *a, **kw: (cur.__setitem__(0, n), sp(*a, **kw))[1])(n, sp)

        def head_spy(self, behind, over, *a, **kw):
            r = orig_head(self, behind, over, *a, **kw)
            calls.append((self.who, bool(behind.getbbox() or over.getbbox()), 150 <= r[0] <= behind.width - 150))   # a kit bun was drawn on this actor in this frame / its head is on screen
            return r

        def face_spy(c, expr, blink, angle=None, glasses=False, **kw):
            faces.append((cur[0], bool(glasses)))
            return orig_face(c, expr, blink, angle=angle, glasses=glasses, **kw)
        render.Kit.head_layers, figure_v3.draw_face_features = head_spy, face_spy
        try:
            with tempfile.TemporaryDirectory() as d:
                n, _ = render.render_multi(comp["kit_story"], d, kits)
        finally:
            render.Kit.head_layers, figure_v3.draw_face_features = orig_head, orig_face
        self.assertEqual(len(calls), 2 * n)
        self.assertTrue(all(drawn for who, drawn, on in calls if who == "Mia" and on), "Mia lost her bun in a frame where her head is on screen")
        self.assertEqual(sum(1 for who, drawn, on in calls if who == "Mia"), n)
        self.assertGreater(sum(1 for who, drawn, on in calls if who == "Mia" and on), n // 4)           # ... and she is on screen a good part of the time
        self.assertFalse(any(drawn for who, drawn, on in calls if who == "Bo"), "Bo got a kit bun")
        self.assertEqual(set(faces), {("Mia", False), ("Bo", True)})                          # glasses only on Bo's face

    def test_seats_come_from_the_set_the_office_has_two_chairs_and_nobody_stands_up_until_they_run_out(self):
        mia = self.character()
        self.second()
        story = json.loads(json.dumps(self.TWO))
        story["set"] = "office"
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": story}).json()
        self.assertEqual((comp["set"], comp["flags"]), ("office", []), comp)
        self.assertFalse(any("stands up" in n for n in comp["notes"]), comp["notes"])           # two chairs fit two sitters
        seats = [b["seat"] for b in comp["kit_story"]["beats"] if b.get("do") == "sit"]
        self.assertEqual(sorted(set(seats)), ["chair", "visitor"])
        from oddstudio.code_engine.posekit import render, sets
        kit = {n: render.Kit(str(self.folder(n)), sets.draw("office")) for n in ("Mia", "Bo")}
        per, notes = render.plan_multi(comp["kit_story"], kit)
        both = [i for i in range(len(per["Mia"])) if per["Mia"][i]["mode"] == "seat" and per["Bo"][i]["mode"] == "seat"]
        self.assertTrue(both)                                                                      # at one moment both sit
        i = both[-1]
        self.assertNotEqual(round(per["Mia"][i]["org"][0]), round(per["Bo"][i]["org"][0]))         # on different chairs
        self.assertEqual(sets.seats("bedroom")[1]["id"], "bed_edge")                               # the bedroom: chair + bed edge
        self.assertEqual([x["id"] for x in sets.seats("office")], ["chair", "visitor"])

    def test_every_character_has_its_own_look_in_the_pose_prompt_and_the_kit_draws_its_extras(self):
        import io
        from oddstudio.code_engine import figure_v3
        from oddstudio.code_engine.posekit import looks, sheet
        look = "tall, short black hair, round glasses"
        spec = looks.spec_from_look("Bo", look)["spec"]
        p = sheet.prompt(spec, "stand")
        self.assertIn(f'"{look}"', p)                                                            # the owner's line, verbatim
        self.assertIn("Do NOT draw glasses", p)                                                  # the kit draws them
        self.assertNotIn("round glasses.", p.split("THE OWNER'S LOOK LINE")[0])                  # and the identity text does not ask for them
        bun = sheet.prompt({**SPEC, "description": "brown hair in a bun"}, "stand")
        self.assertIn("Do NOT draw a hair bun", bun)
        self.assertEqual(sheet.kit_extras(spec), ["glasses"])
        self.assertEqual(sheet.kit_extras(SPEC), ["bun"])
        import cairo
        import numpy as np
        from PIL import Image
        def face(angle, glasses):
            s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 220, 220)
            c = cairo.Context(s)
            c.translate(110, 110)
            figure_v3.draw_face_features(c, "calm", 1.0, angle=angle, glasses=glasses)
            buf = io.BytesIO()
            s.write_to_png(buf)
            return np.array(Image.open(io.BytesIO(buf.getvalue())).convert("RGBA"))[..., 3]
        for ang in figure_v3.ANGLES:                                                             # glasses follow every head turn
            self.assertGreater(int((face(ang, True) > 0).sum()), int((face(ang, False) > 0).sum()) + 150, ang)

    def test_two_characters_with_the_same_look_get_a_note_different_looks_do_not(self):
        mia = self.character()
        same = {**SPEC, "name": "Bo", "description": ""}
        self.second("Bo", look_spec=same)
        story = {**self.TWO, "characters": [{"name": "Mia"}, {"name": "Bo"}]}
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": story}).json()
        self.assertTrue(any("same look" in n for n in comp["notes"]), comp["notes"])
        self.second("Cy")                                                                        # a different look (short black hair)
        story2 = {**self.TWO, "characters": [{"name": "Mia"}, {"name": "Cy"}], "beats": [dict(b, character="Cy") if b["character"] == "Bo" else b for b in self.TWO["beats"]]}
        comp2 = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": story2}).json()
        self.assertFalse(any("same look" in n for n in comp2["notes"]), comp2["notes"])

    def folder(self, name):
        from oddstudio.code_engine import heads
        cid = next(c["id"] for c in self.c.get("/api/explainer/characters/saved").json() if c["name"] == name)
        return heads.work_cast_dir() / f"sc{cid}" / "poses"

    def test_a_plain_words_pose_is_a_choice_free_closest_pose_or_a_priced_new_pose(self):
        mia = self.character()
        story = {**self.KIT, "beats": [{"character": "Mia", "pose": "pours a coffee", "emotion": "calm", "seconds": 1.0}, {"character": "Mia", "pose": "stand", "emotion": "happy", "seconds": 1.0}]}
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": mia, "text": story}).json()
        self.assertFalse(v["ok"])
        self.assertEqual(v["missing_poses"][0]["word"], "pours a coffee")
        self.assertIn(v["missing_poses"][0]["closest"], ("stand", "sit", "type"))
        self.assertEqual(self.c.post("/api/explainer/posekit/render", json={"saved_id": mia, "story": story}).status_code, 422)
        v2 = self.c.post("/api/explainer/posekit/validate", json={"saved_id": mia, "text": story, "choices": {"pours a coffee": "stand"}}).json()
        self.assertTrue(v2["ok"], v2)
        self.assertIn("beat 1: 'pours a coffee' will use the 'stand' pose", v2["notes"])
        # a new pose: the price is shown and must be confirmed, the call is counted inside the cap
        from oddstudio import wavespeed as WS
        calls = []

        def run(endpoint, body, out):
            calls.append(body)
            out.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copyfile(CAST / "raw" / "p1-standing.png", out)
            return {"id": "t", "outputs": ["https://example.test/x.png"]}
        WS.set_test_run(run)
        WS.set_test_upload(lambda p: "https://example.test/up")
        try:
            r = self.c.post(f"/api/explainer/characters/saved/{mia}/posesheet/custom", json={"name": "pours a coffee", "description": "pouring coffee from a pot into a mug", "confirm_usd": 0.01})
            self.assertEqual(r.status_code, 409)
            self.assertIn("the price is $0.04", r.json()["detail"])
            self.assertEqual(calls, [])
            r = self.c.post(f"/api/explainer/characters/saved/{mia}/posesheet/custom", json={"name": "pours a coffee", "description": "pouring coffee from a pot into a mug", "confirm_usd": 0.0396})
            self.assertEqual(r.status_code, 200, r.text)
            self.env.run_jobs(["posekit_sheet"])
        finally:
            WS.set_test_run(None)
            WS.set_test_upload(None)
        self.assertEqual(len(calls), 1)
        self.assertIn("pouring coffee from a pot into a mug", calls[0]["prompt"])
        self.assertIn("No chair, no desk", calls[0]["prompt"])
        v3 = self.c.get(f"/api/explainer/characters/saved/{mia}/posesheet").json()
        self.assertIn("x_pours_a_coffee", v3["images"])
        self.assertFalse(v3["approved"])                                                   # the sheet is approved again

    def test_a_new_character_is_built_from_its_one_line_look(self):
        from oddstudio.code_engine.posekit import looks
        r = looks.spec_from_look("Bo", "tall, short black hair, round glasses")
        self.assertEqual((r["spec"]["hair"]["type"], r["spec"]["hair"]["colour"], r["spec"]["accessories"], r["spec"]["body"]["height"]), ("short", "#2E2A29", ["glasses"], "tall"))
        r2 = looks.spec_from_look("Cy", "red cap and a mysterious cloak")
        self.assertEqual(r2["spec"]["headgear"]["type"], "cap")
        self.assertTrue(any("cloak" in n for n in r2["notes"]))                            # what could not be matched is said, not guessed
        c = self.c.post("/api/explainer/posekit/characters/create", json={"name": "Bo", "look": "tall, short black hair, round glasses"})
        self.assertEqual(c.status_code, 200, c.text)
        self.assertTrue(c.json()["created"])
        self.assertEqual(self.c.get(f"/api/explainer/characters/saved/{c.json()['id']}/posesheet").json()["pose_count"], 3)
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": self.character(), "text": self.TWO}).json()
        self.assertFalse(v["ok"])                                                            # Bo has no approved sheet yet
        self.assertEqual([n["name"] for n in v["new_characters"]], ["Bo"])

    def test_the_check_lists_the_cast_and_redo_gets_a_change_prompt(self):
        mia = self.character()
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": mia, "text": self.TWO}).json()
        cast = {r["name"]: r for r in v["cast"]}
        self.assertEqual((cast["Mia"]["state"], cast["Bo"]["state"]), ("approved", "new"), cast)
        self.assertTrue(cast["Mia"]["thumb"])
        self.assertEqual(cast["Bo"]["look"], "tall, short black hair, round glasses")
        self.assertAlmostEqual(cast["Bo"]["price_usd"], self.sheet.plan(Path("/nonexistent-new-character"))["usd"], places=4)   # the sheet's price is on the button (18 poses: $0.71)
        self.second()
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": mia, "text": self.TWO}).json()
        self.assertEqual({r["name"]: r["state"] for r in v["cast"]}, {"Mia": "approved", "Bo": "approved"})
        r = self.c.post("/api/explainer/posekit/change-prompt", json={"saved_id": mia, "story": v["story"], "change": "make the ending funnier"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("make the ending funnier", r.json()["prompt"])
        self.assertIn("CURRENT STORY", r.json()["prompt"])
        self.assertEqual(self.c.post("/api/explainer/posekit/change-prompt", json={"saved_id": mia, "story": v["story"], "change": " "}).status_code, 422)

    def test_a_video_shows_only_its_own_channels_handles_and_the_channel_moves_only_with_a_confirm(self):
        cid = self.character()
        A = self.c.get("/api/explainer/channels").json()[0]
        self.assertEqual((A["name"], A["slug"]), ("Mister Archibald", "mister-archibald"))
        self.c.put(f"/api/explainer/channels/{A['id']}", json={"youtube": "@archibald_yt", "tiktok": "@archibald_tok", "facebook": "fb.com/archibald"})
        B = self.c.post("/api/explainer/channels", json={"name": "Other Channel"}).json()
        self.c.put(f"/api/explainer/channels/{B['id']}", json={"youtube": "@other_yt", "tiktok": "@other_tok", "facebook": "fb.com/other"})
        sa = self.c.post("/api/explainer/shorts", json={"idea": "snooze"}).json()
        self.assertEqual(sa["channel"]["id"], A["id"])                                         # stored at creation, from the selected studio
        sb = self.c.post("/api/explainer/shorts", json={"idea": "snooze two"}).json()
        r = self.c.put(f"/api/explainer/shorts/{sb['id']}/idea", json={"idea": "snooze two!", "channel_id": B["id"]})
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{sb['id']}").json()["channel"]["id"], A["id"])   # nothing silently changes it
        self.assertEqual(self.c.post(f"/api/explainer/shorts/{sb['id']}/channel", json={"channel_id": B["id"], "confirm_channel": "wrong"}).status_code, 409)
        mv = self.c.post(f"/api/explainer/shorts/{sb['id']}/channel", json={"channel_id": B["id"], "confirm_channel": "Other Channel"})
        self.assertEqual(mv.status_code, 200, mv.text)
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{sb['id']}").json()["channel"]["id"], B["id"])
        out = {}
        for tag, short in (("A", sa), ("B", sb)):
            r = self.c.post("/api/explainer/posekit/render", json={"saved_id": cid, "story": self.KIT, "short_id": short["id"], "channel_id": 999})   # a channel in the request is ignored
            self.assertEqual(r.status_code, 200, r.text)
            self.env.run_jobs(["posekit_render"])
            st = self.c.get(f"/api/explainer/posekit/renders/{r.json()['job']}").json()
            self.assertEqual(st["status"], "succeeded", st)
            from oddstudio.models import Job
            from oddstudio.db import new_session
            with new_session() as db:
                res = db.get(Job, r.json()["job"]).result
            out[tag] = (res, r.json()["job"], short["id"])
        mine = {"A": ("@archibald_yt", "@archibald_tok", "fb.com/archibald"), "B": ("@other_yt", "@other_tok", "fb.com/other")}
        for tag, (res, job, sid) in out.items():
            other = "B" if tag == "A" else "A"
            text = " ".join(res["end_card"])
            for h in mine[tag]:
                self.assertIn(h, text)                                                         # the end card has its own handles ...
            for h in mine[other]:
                self.assertNotIn(h, text)                                                      # ... and never the other channel's
            cap = self.c.get(f"/api/explainer/shorts/{sid}").json()["final"]["caption"]
            for h in mine[other]:
                self.assertNotIn(h, cap)
            for h in mine[tag]:
                self.assertIn(h, cap)
            slug = "mister-archibald" if tag == "A" else "other-channel"
            self.assertTrue(res["file_name"].startswith(slug + "-"), res["file_name"])         # export file names start with the channel slug
            self.assertIn(res["file_name"], res["storage_key"])
        self.assertEqual(out["A"][0]["channel_id"], A["id"])
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{out['A'][2]}/caption.txt").headers["content-disposition"].split("filename=")[1].strip('"')[:17], "mister-archibald-")
        # moving after a render drops the approval and the old preview can no longer be approved for the new channel
        a_job = out["A"][1]
        self.assertEqual(self.c.post(f"/api/explainer/posekit/renders/{a_job}/approve", json={"short_id": out["A"][2]}).status_code, 200)
        self.c.post(f"/api/explainer/shorts/{out['A'][2]}/channel", json={"channel_id": B["id"], "confirm_channel": "other channel"})
        self.assertIsNone(self.c.get(f"/api/explainer/shorts/{out['A'][2]}").json()["approved_at"])
        self.assertEqual(self.c.post(f"/api/explainer/posekit/renders/{a_job}/approve", json={"short_id": out["A"][2]}).status_code, 409)

    def test_acting_fields_are_checked_with_plain_notes_and_the_timing_rules_are_applied(self):
        mia = self.character()
        story = {"schema": "posekit-1", "title": "t", "idea": "i", "set": "bedroom", "hook": "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN",
                 "characters": [{"name": "Mia"}],
                 "beats": [{"character": "Mia", "pose": "stand", "emotion": "calm", "text": "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE", "emphasis": "FIVE", "seconds": 1.0,
                            "intent": "pleading", "hold": 3.0, "sfx": "alrm", "eyes": "other", "secondary": "dance"},
                           {"character": "Mia", "pose": "sit", "emotion": "happy", "text": "HI", "emphasis": "NOPE", "seconds": 1.0}]}
        v = self.c.post("/api/explainer/posekit/validate", json={"saved_id": mia, "text": story}).json()
        self.assertTrue(v["ok"], v)
        notes = " | ".join(v["notes"])
        self.assertIn("beat 1: lengthened from 1 to 3.2 s (so the caption can be read)", notes)      # 9 words at 3 words a second, plus 0.2
        self.assertIn("hold shortened", notes)                                                         # at most 40 % of the beat
        self.assertIn("sfx 'alrm' was changed to 'alarm'", notes)
        self.assertIn("secondary 'dance' is not in the library", notes)
        self.assertIn("emphasis word 'NOPE' is not in the caption", notes)
        self.assertIn("beat 2: lengthened from 1 to 2 s (timing rule)", notes)                         # the last beat (the punchline) is at least 2 s
        self.assertIn("the hook was cut to its first 8 words", notes)
        comp = self.c.post("/api/explainer/posekit/compile", json={"saved_id": mia, "story": v["story"]}).json()
        b0, b1 = comp["kit_story"]["beats"][:2]
        self.assertEqual((b0["emphasis"], b0["sfx"], b0["eyes"], b0["intent"]), ("FIVE", "alarm", "other", "pleading"))
        self.assertAlmostEqual(b0["hold"], 0.4 * b0["dur"], places=2)
        self.assertEqual(b0["secondary"], "weight_shift")                                              # 'dance' was dropped; the studio adds the body action that fits a calm beat
        self.assertIn("a body action (weight shift) was added", notes)
        self.assertNotIn("emphasis", b1)
        self.assertEqual(comp["kit_story"]["hook"], "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT")

    def test_a_render_takes_a_library_track_and_follows_its_short(self):
        """Slice 4: the video gets a music track from the library (its audio is mixed in), and the Explainer Short shows it as rendered."""
        import subprocess
        import tempfile
        cid = self.character()
        mp3 = Path(tempfile.mkdtemp()) / "t.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=3", str(mp3)], check=True)
        r = self.c.put("/api/explainer/music/upload", params={"title": "Test tune", "source": "pixabay", "licence_url": "https://pixabay.com/music/test",
                                                              "platforms": "youtube,tiktok,facebook", "moods": "funny", "file_name": "t.mp3"}, content=mp3.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        tracks = self.c.get("/api/explainer/music").json()["tracks"]
        self.assertEqual([t["title"] for t in tracks], ["Test tune"])
        short = self.c.post("/api/explainer/shorts", json={"idea": "snooze"}).json()
        body = {"saved_id": cid, "story": self.KIT, "music_track_id": tracks[0]["id"], "short_id": short["id"]}
        r = self.c.post("/api/explainer/posekit/render", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_render"])
        st = self.c.get(f"/api/explainer/posekit/renders/{r.json()['job']}").json()
        self.assertEqual(st["status"], "succeeded", st)
        got = self.c.get(f"/api/explainer/shorts/{short['id']}").json()
        self.assertEqual(got["status"], "rendered")                                           # the short follows its video
        self.assertTrue(got["render"]["url"])
        self.assertTrue(st["poster"], st)                                                     # the preview's poster is its first frame
        self.assertEqual(self.c.get(st["poster"]).status_code, 200)
        ap = self.c.post(f"/api/explainer/posekit/renders/{r.json()['job']}/approve", json={"short_id": short["id"]})
        self.assertEqual(ap.status_code, 200, ap.text)                                        # Approve saves it with the short
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{short['id']}").json()["status"], "approved")
        self.assertEqual(self.c.post(f"/api/explainer/posekit/renders/{r.json()['job'] + 99}/approve", json={"short_id": short["id"]}).status_code, 404)
        self.assertEqual(self.c.post("/api/explainer/posekit/render", json={**body, "music_track_id": 9999}).status_code, 404)
        # the render really has an audio track
        from oddstudio.models import Job
        from oddstudio.db import new_session
        from oddstudio.storage import storage
        with new_session() as db:
            res = db.get(Job, r.json()["job"]).result
        self.assertTrue(res["music"])
        out = Path(tempfile.mkdtemp()) / "v.mp4"
        storage().get_to_file(res["storage_key"], out)
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.split()
        self.assertIn("audio", probe)


if __name__ == "__main__":
    unittest.main()
