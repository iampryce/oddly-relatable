"""Kit studio without Blender: the story and what it may name, the layouts, projects, versions, renders, their queues and the API.
The frames themselves are built by the Blender image (checked against the reference videos, docs/KIT-PIPELINE.md)."""
import copy
import importlib.util
import json
import unittest
from pathlib import Path
from unittest import mock

from helpers import Env


def load(name):
    from oddstudio.kit_video import kit_dir
    spec = importlib.util.spec_from_file_location(f"kit_{name}", kit_dir() / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def story():
    from oddstudio.kit_video import sample_story
    return sample_story()


class KitStoryTests(unittest.TestCase):
    def test_video_1_names_only_files_the_kit_has_and_acts_for_35_seconds(self):
        build, engine, s = load("build"), load("engine"), story()
        self.assertEqual(build.check(s), [("top", "perf"), ("bottom", "cons")])
        self.assertEqual(sum(b["seconds"] for b in s["beats"]), 35)
        self.assertTrue((build.KIT / s["kit"]["music"]["file"]).is_file())
        for _, actor in build.check(s):
            used = {st["action"] for b in s["beats"] for steps in b["steps"].values() for st in steps if st["who"] == actor}
            self.assertEqual([a for a in used if a not in engine.ACT], [])

    def test_a_story_cannot_name_a_path_or_an_unknown_file(self):
        build = load("build")
        for edit in (lambda s: s["kit"].update(master="/etc/passwd"), lambda s: s["kit"]["brand"].update(logo="../kit/badge_cons.png"),
                     lambda s: s["kit"]["actors"]["perf"].update(badge="nothing.png"), lambda s: s["panels"][0].update(cast=["../x"]),
                     lambda s: s["kit"]["music"].update(file="/tmp/a.mp3"), lambda s: s["panels"].pop(), lambda s: s["panels"][1].update(cast=["perf"])):
            s = copy.deepcopy(story())
            edit(s)
            with self.assertRaises(RuntimeError):
                build.check(s)

    def test_the_build_logs_only_from_the_callers_thread(self):
        """The worker's log writes to the database, whose session must not be used from the build's own threads."""
        import tempfile
        import threading
        build = load("build")
        ran, logged = [], []
        build.run = lambda cmd, env=None, what="": ran.append(threading.current_thread() is threading.main_thread()) or ""
        d = Path(tempfile.mkdtemp())
        (d / "story.json").write_text(json.dumps(story()))
        build.direct(d / "story.json", d / "work", log=lambda s: logged.append((s, threading.current_thread() is threading.main_thread())))
        self.assertEqual(logged, [("director: perf", True), ("director: cons", True)])
        self.assertEqual(ran, [False, False])                                    # while the two directors really run side by side

    def test_both_layouts_fill_their_frame_and_their_previews_have_even_sizes(self):
        import json
        from oddstudio.kit_video import kit_dir
        f = json.loads((kit_dir() / "formats.json").read_text())
        self.assertEqual((f["landscape"]["width"], f["landscape"]["height"], f["landscape"]["panel_w"] * 2), (1920, 1080, 1920))
        self.assertEqual((f["shorts"]["width"], f["shorts"]["height"], f["shorts"]["panel_h"] * 2), (1080, 1920, 1920))
        for name, F in f.items():
            k = F["preview_scale"]
            for side in ("width", "height", "panel_w", "panel_h"):
                self.assertEqual(round(F[side] * k) % 2, 0, (name, side))
            self.assertLessEqual(F["panel_h"] * k, 500, name)


class KitApiTests(unittest.TestCase):
    def setUp(self):
        self.env = Env().login()
        self.c = self.env.client
        self.addCleanup(self.env.close)

    def make(self, **body):
        r = self.c.post("/api/kit/projects", json={"preset": "none", **body})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def fake_build(self, calls):
        from oddstudio import kit_video
        real = kit_video.kit_build_module()

        def build(story_path, fmt, out, work, music=None, log=print, skip_draw=False, preview=False):
            calls.append((fmt, preview, music))
            log("drawing")
            Path(out).write_bytes(b"video")
            return {"format": fmt, "preview": preview, "build_seconds": 51.0}
        real.build = build
        return mock.patch.object(kit_video, "kit_build_module", lambda: real)

    def test_a_new_project_starts_from_video_1_as_version_1(self):
        p = self.make()
        self.assertEqual((p["title"], p["version"], p["seconds"], p["beats"], p["set"]), ("Perfectionist vs Consistency", 1, 35, 5, "construction_sunset"))
        self.assertEqual([x["id"] for x in self.c.get("/api/kit/projects").json()["projects"]], [p["id"]])
        bad = story()
        bad["kit"]["master"] = "../../secrets"
        r = self.c.post("/api/kit/projects", json={"story": bad})
        self.assertEqual(r.status_code, 422)
        self.assertIn("no file called", r.json()["detail"])
        self.assertEqual(self.c.get("/api/kit/projects/999").status_code, 404)

    def test_a_new_story_defaults_to_a_different_preset_than_the_channels_last(self):
        def new(**body):
            r = self.c.post("/api/kit/projects", json=body)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()
        self.assertEqual(self.c.get("/api/kit/presets").json()["next"], "quiet_pride")
        used = [new()["preset"] for _ in range(6)]
        self.assertEqual(used, ["quiet_pride", "nervous", "heavy_tired", "bouncy_joy", "quiet_pride", "nervous"])
        self.assertEqual([a for a, b in zip(used, used[1:]) if a == b], [])
        self.assertEqual(new(channel_id=7)["preset"], "quiet_pride")                        # each channel has its own turn
        self.assertEqual(new(preset="bouncy_joy")["preset"], "bouncy_joy")                  # the owner may choose
        self.assertEqual(new()["preset"], "quiet_pride")                                    # and the next turn follows the choice
        self.assertEqual(new(preset="none")["preset"], "")                                  # as Video 1
        self.assertEqual(new()["preset"], "nervous")                                        # an "as is" video does not reset the turn
        self.assertEqual(new(story=story())["preset"], "")                                  # a story you send keeps its own look
        self.assertEqual(self.c.post("/api/kit/projects", json={"preset": "angry"}).status_code, 422)
        heavy = new(preset="heavy_tired")["story"]["kit"]["actors"]
        self.assertEqual((heavy["perf"]["style"], heavy["perf"]["torso"], heavy["cons"]["torso"], heavy["perf"]["badge"]), ("round", 1.2, 1.5, "badge_perf.png"))
        self.assertNotEqual(heavy["perf"]["look"]["shirt"], heavy["cons"]["look"]["shirt"])
        build = load("build")
        self.assertNotIn("cap", build.variant(heavy["perf"]))                               # the old cap setting must not recolour new hair
        self.assertEqual(build.variant(story()["kit"]["actors"]["perf"])["cap"], "light")
        from oddstudio.kit_video import with_preset, presets
        for x in presets():
            build.check(with_preset(story(), x["id"]))

    def test_nothing_in_the_kit_or_the_packs_can_post_or_call_a_provider(self):
        import ast
        from oddstudio import kit_video, publish_pack
        for mod in (kit_video, publish_pack):
            tree = ast.parse(Path(mod.__file__).read_text())
            names = {n for x in ast.walk(tree) if isinstance(x, ast.ImportFrom) for n in [x.module or ""] + [a.name for a in x.names]}
            names |= {a.name for x in ast.walk(tree) if isinstance(x, ast.Import) for a in x.names}
            self.assertEqual(names & {"providers", "youtube", "httpx", "requests", "openai", "anthropic", "runpod", "fal"}, set(), mod.__name__)
        for path in Path(kit_video.kit_dir()).glob("*.py"):
            self.assertNotRegex(path.read_text(), r"(?m)^\s*(import|from)\s+(httpx|requests|urllib|openai|anthropic)", path.name)
        routes = [r.path for r in kit_video.router.routes + publish_pack.router.routes]
        self.assertEqual([r for r in routes if r.rstrip("/").split("/")[-1] in ("publish", "post", "upload")], [])

    def test_a_preview_has_its_own_queue_and_a_final_needs_a_finished_preview(self):
        from oddstudio import queue
        self.assertEqual(queue.queue_key("kit_preview"), queue.QUEUE_NAMES["preview"])
        self.assertEqual(queue.queue_key("kit_final"), queue.QUEUE_NAMES["blender"])
        p = self.make()
        url = f"/api/kit/projects/{p['id']}"
        self.assertEqual(self.c.post(f"{url}/render", json={"kind": "final"}).status_code, 409)
        r = self.c.post(f"{url}/render", json={"kind": "preview"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([(x["format"], x["status"], x["url"]) for x in r.json()["renders"]], [("landscape", "queued", "")])
        self.assertEqual(self.c.post(f"{url}/render", json={"kind": "preview"}).status_code, 409)          # the same one is already being made
        calls = []
        with self.fake_build(calls):
            self.env.run_jobs()
        [done] = self.c.get(f"{url}/jobs").json()["renders"]
        self.assertEqual((done["status"], done["build_seconds"], done["step"], calls), ("done", 51.0, "drawing", [("landscape", True, None)]))
        self.assertEqual(self.c.get(done["url"]).content, b"video")
        final = self.c.post(f"{url}/render", json={"kind": "final"}).json()["renders"]
        self.assertEqual([x["format"] for x in final], ["landscape", "shorts"])
        calls.clear()
        with self.fake_build(calls):
            self.env.run_jobs()
        self.assertEqual([c[:2] for c in calls], [("landscape", False), ("shorts", False)])
        self.assertEqual(len(self.c.get(f"{url}/artifacts").json()["artifacts"]), 3)

    def test_characters_acting_and_brief_make_a_new_version_and_the_old_one_stays(self):
        p = self.make()
        url = f"/api/kit/projects/{p['id']}"
        k = p["story"]["kit"]["actors"]
        same = {"characters": {a: {"torso": k[a]["torso"], "shirt": k[a]["look"]["shirt"]} for a in k}}
        self.assertEqual(self.c.put(f"{url}/look", json=same).json()["version"], 1)          # nothing changed: no new version, nothing added
        act = {"ex": 1.5, "anticip": 1, "squash": 0.8, "lag": 1, "breath": 1, "sway": 1, "hop_at": "proud_pose", "hop": 46}
        body = {"characters": {"cons": {"style": "round", "hair": {"style": "spiky", "colour": [62, 40, 30]}, "head_scale": 0.8, "torso": 1.5,
                                        "shirt": [226, 150, 62], "skin": [244, 200, 160], "acting": act}},
                "brief": {"emotion": "bouncy joy", "exaggeration": "high", "story": ""}}
        r = self.c.put(f"{url}/look", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        v2 = r.json()
        cons = v2["story"]["kit"]["actors"]["cons"]
        self.assertEqual((v2["version"], cons["style"], cons["acting"]["ex"], cons["look"]["shirt"], cons["badge"]), (2, "round", 1.5, [226, 150, 62], "badge_cons.png"))
        self.assertEqual(v2["story"]["kit"]["brief"], {"emotion": "bouncy joy", "exaggeration": "high"})
        self.assertEqual(v2["story"]["kit"]["actors"]["perf"], p["story"]["kit"]["actors"]["perf"])     # the other character is untouched
        from oddstudio.db import new_session
        from oddstudio.kit_video import version_of
        with new_session() as db:
            self.assertNotIn("style", version_of(db, p["id"], 1).story["kit"]["actors"]["cons"])
        for bad in ({"cons": {"style": "square"}}, {"cons": {"torso": 9}}, {"cons": {"hair": {"style": "mohawk", "colour": [1, 2, 3]}}},
                    {"cons": {"acting": {"ex": 5}}}, {"cons": {"acting": {"speed": 1}}}, {"nobody": {}}, {"cons": {"shoe": [1, 2]}}):
            self.assertEqual(self.c.put(f"{url}/look", json={"characters": bad}).status_code, 422, bad)
        self.assertEqual(self.c.put(f"{url}/look", json={"characters": {}, "brief": {"colour": "x"}}).status_code, 422)

    def test_the_build_runs_the_acting_layer_and_new_heads_only_when_the_story_asks(self):
        import tempfile
        build = load("build")
        ran = []
        build.run = lambda cmd, env=None, what="": ran.append((Path(str(cmd[1])).name, [str(c) for c in cmd[2:]])) or ""
        work = Path(tempfile.mkdtemp())
        self.assertEqual(build.perform("cons", {}, work / "full_cons", work, print), work / "full_cons")
        self.assertEqual(build.appearance("cons", {}, work, print), {"HEADS": "heads_fl", "STYLE": "stick", "HS": "1.0"})
        self.assertEqual(ran, [])
        look = {"acting": {"ex": 1.2}, "hair": {"style": "bob", "colour": [10, 20, 30]}, "style": "round", "skin": [1, 2, 3], "head_scale": 0.8}
        self.assertEqual(build.perform("cons", look, work / "full_cons", work, lambda s: None), work / "acted_cons")
        env = build.appearance("cons", look, work, lambda s: None)
        self.assertEqual((env["STYLE"], env["HS"], env["SKIN"], Path(env["HEADS"]).name), ("round", "0.8", "1,2,3", "heads_cons_bob_10-20-30"))
        self.assertEqual([n for n, _ in ran], ["acting.py", "make_heads.py"])
        self.assertEqual(ran[1][1][1:], ["bob", "10,20,30"])

    def test_a_failed_render_says_why_and_bad_requests_are_refused(self):
        p = self.make()
        url = f"/api/kit/projects/{p['id']}/render"
        for body, code in (({"kind": "movie"}, 422), ({"formats": ["square"]}, 422), ({"version": 7}, 404), ({"music_track_id": 999}, 422)):
            self.assertEqual(self.c.post(url, json=body).status_code, code, body)
        self.c.post(url, json={})
        from oddstudio import kit_video
        real = kit_video.kit_build_module()
        real.build = mock.Mock(side_effect=RuntimeError("drawing perf failed: no such file"))
        with mock.patch.object(kit_video, "kit_build_module", lambda: real):
            self.env.run_jobs()
        [r] = self.c.get(f"/api/kit/projects/{p['id']}/jobs").json()["renders"]
        self.assertEqual(r["status"], "failed")
        self.assertIn("drawing perf failed", r["error"])


if __name__ == "__main__":
    unittest.main()
