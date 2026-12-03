"""The kit video pipeline (studio-app/kit + oddstudio/kit_video.py) without Blender: the story and what it may name, the layouts, the job's
queue and the API. The frames themselves are built by the blender worker (checked against the reference videos, docs/KIT-PIPELINE.md)."""
import copy
import importlib.util
import json
import unittest

from helpers import Env


def load(name):
    from oddstudio.kit_video import kit_dir
    spec = importlib.util.spec_from_file_location(f"kit_{name}", kit_dir() / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class KitStoryTests(unittest.TestCase):
    def story(self):
        from oddstudio.kit_video import SAMPLE, kit_dir
        return json.loads((kit_dir() / SAMPLE).read_text())

    def test_video_1_names_only_files_the_kit_has_and_acts_for_35_seconds(self):
        build, engine = load("build"), load("engine")
        story = self.story()
        self.assertEqual(build.check(story), [("top", "perf"), ("bottom", "cons")])
        self.assertEqual(sum(b["seconds"] for b in story["beats"]), 35)
        self.assertTrue((build.KIT / story["kit"]["music"]["file"]).is_file())
        for _, actor in build.check(story):
            used = {st["action"] for b in story["beats"] for steps in b["steps"].values() for st in steps if st["who"] == actor}
            self.assertEqual([a for a in used if a not in engine.ACT], [])

    def test_a_story_cannot_name_a_path_or_an_unknown_file(self):
        build = load("build")
        for edit in (lambda s: s["kit"].update(master="/etc/passwd"), lambda s: s["kit"]["brand"].update(logo="../kit/badge_cons.png"),
                     lambda s: s["kit"]["actors"]["perf"].update(badge="nothing.png"), lambda s: s["panels"][0].update(cast=["../x"]), lambda s: s["kit"]["music"].update(file="/tmp/a.mp3"),
                     lambda s: s["panels"].pop(), lambda s: s["panels"][1].update(cast=["perf"])):
            story = copy.deepcopy(self.story())
            edit(story)
            with self.assertRaises(RuntimeError):
                build.check(story)

    def test_both_layouts_fill_their_frame(self):
        from oddstudio.kit_video import kit_dir
        f = json.loads((kit_dir() / "formats.json").read_text())
        self.assertEqual((f["landscape"]["width"], f["landscape"]["height"], f["landscape"]["panel_w"] * 2), (1920, 1080, 1920))
        self.assertEqual((f["shorts"]["width"], f["shorts"]["height"], f["shorts"]["panel_h"] * 2), (1080, 1920, 1920))

    def test_a_run_is_queued_for_the_blender_worker_and_bad_requests_say_why(self):
        from oddstudio import queue
        from oddstudio.models import Job
        self.assertEqual(queue.queue_key("kit_build"), queue.QUEUE_NAMES["blender"])
        env = Env().login()
        self.addCleanup(env.close)
        c = env.client
        self.assertEqual(c.get("/api/explainer/kit/sample").json()["formats"], ["landscape", "shorts"])
        r = c.post("/api/explainer/kit/runs", json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["formats"], r.json()["cost_usd"]), (["landscape", "shorts"], 0.0))
        from oddstudio.db import new_session
        with new_session() as db:
            job = db.get(Job, r.json()["job"])
            self.assertEqual((job.kind, job.status, job.payload["story"]["title"]), ("kit_build", "queued", "Perfectionist vs Consistency"))
        self.assertEqual(c.get(f"/api/explainer/kit/runs/{r.json()['job']}").json()["outputs"], {})
        self.assertEqual(c.post("/api/explainer/kit/runs", json={"formats": ["square"]}).status_code, 422)
        self.assertEqual(c.post("/api/explainer/kit/runs", json={"music_track_id": 999}).status_code, 422)
        story = self.story()
        story["kit"]["master"] = "../../secrets"
        bad = c.post("/api/explainer/kit/runs", json={"story": story})
        self.assertEqual(bad.status_code, 422)
        self.assertIn("no file called", bad.json()["detail"])
        self.assertEqual(c.get("/api/explainer/kit/runs/999999").status_code, 404)


if __name__ == "__main__":
    unittest.main()
