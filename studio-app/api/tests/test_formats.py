"""Content formats: an original video is planned, illustrated with the owner's own files and rendered without any
footage research; a documentary still needs real, rights-checked footage."""
import subprocess
from unittest import mock

from oddstudio import voice, workflow
from oddstudio.agents import writer
from oddstudio.errors import StudioError
from oddstudio.media import probe
from oddstudio.models import Project, Render
from oddstudio.storage import storage

from .helpers import StudioTest
from .test_workflow import tone_voice

LINE = "A goose walks into the bank and politely asks to see the manager about some bread"


class Formats(StudioTest):
    def new(self, api, **body):
        r = api.post("/api/stories", json={"prompt": "a goose at the bank", **body})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_choices_are_checked(self):
        api = self.client()
        self.assertEqual(self.new(api)["content_format"], "documentary")
        for bad in ({"content_format": "horror"}, {"aspect": "4:3"}, {"target_seconds": 500}):
            self.assertEqual(api.post("/api/stories", json={"prompt": "x", **bad}).status_code, 409, bad)
        listed = api.get("/api/formats").json()
        self.assertEqual(len(listed["formats"]), 6)

    def test_original_video_from_storyboard_to_wide_render(self):
        api = self.client()
        p = self.new(api, content_format="comedy", channel="Kids Animation", aspect="16:9", target_seconds=20)
        self.assertEqual((p["channel"], p["original"], p["status"]), ("Kids Animation", True, "created"))
        pid = p["id"]
        brief = writer.brief(self.db, self.db.get(Project, pid))         # no footage needed
        self.assertEqual(brief["format"], "Comedy")

        board = {"scenes": [{"visual": "a goose at the counter", "narration": LINE}]}
        self.assertEqual(api.put(f"/api/stories/{pid}/script", json=board).status_code, 200)
        self.assertEqual(api.get(f"/api/stories/{pid}").json()["status"], "awaiting_visuals")
        refused = api.post(f"/api/stories/{pid}/script/approve", json={"version": 1})
        self.assertEqual(refused.status_code, 409)
        self.assertIn("picture or video", refused.text)

        picture = self.tmp / "goose.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=801x601:d=1",
                        "-frames:v", "1", str(picture)], check=True)
        r = api.put("/api/media/upload", params={"title": "Goose", "basis": "own", "confirm": "true", "project_id": pid},
                    content=picture.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        asset = r.json()
        self.assertEqual((asset["origin"], asset["kind"]), ("original", "footage"))
        self.assertAlmostEqual(asset["duration"], 15, delta=0.2)

        board["scenes"][0].update(asset_id=asset["id"], start=0, end=4)
        api.put(f"/api/stories/{pid}/script", json=board)
        self.assertEqual(api.post(f"/api/stories/{pid}/script/approve", json={"version": 2}).status_code, 200)
        with mock.patch.dict(voice.PROVIDERS, {"piper": tone_voice}):
            api.post(f"/api/stories/{pid}/voiceover")
            jobs = self.run_jobs()
            api.post(f"/api/stories/{pid}/render")
            jobs += self.run_jobs()
        self.assertEqual([j.status for j in jobs], ["done", "done"], [j.error for j in jobs])
        info = probe(storage().local_path(self.db.query(Render).one().video_key))
        self.assertEqual((info["width"], info["height"]), (1920, 1080))

    def test_documentary_still_needs_real_footage(self):
        api = self.client()
        pid = self.new(api)["id"]
        with self.assertRaises(StudioError):
            writer.brief(self.db, self.db.get(Project, pid))
        r = api.put(f"/api/stories/{pid}/script", json={"scenes": [{"visual": "a flood", "narration": "x"}]})
        self.assertEqual(r.status_code, 409)

    def test_a_copied_script_is_refused(self):
        api = self.client()
        board = {"scenes": [{"visual": "v", "narration": LINE}]}
        first, second = (self.new(api, content_format="comedy")["id"] for _ in range(2))
        self.assertEqual(api.put(f"/api/stories/{first}/script", json=board).status_code, 200)
        r = api.put(f"/api/stories/{second}/script", json=board)
        self.assertEqual(r.status_code, 409)
        self.assertIn("almost the same", r.text)
        with self.assertRaises(StudioError):
            workflow.create_project(self.db, "x", content_format="nope")
