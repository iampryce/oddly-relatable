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

    def make(self):
        r = self.c.post("/api/kit/projects", json={})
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
