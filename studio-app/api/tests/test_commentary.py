"""Commentary on a film: short excerpts only, with the owner's narration over them, checked on a real render."""
from unittest import mock

from oddstudio import voice
from oddstudio.media import probe
from oddstudio.models import Render, RightsRecord
from oddstudio.storage import storage

from .helpers import StudioTest
from .test_moments import film
from .test_timeline import loud
from .test_workflow import tone_voice


class Commentary(StudioTest):
    def test_excerpts_are_short_narrated_and_rendered_with_words_and_a_quoted_line(self):
        api = self.client()
        pid = api.post("/api/stories", json={"title": "my take"}).json()["id"]
        r = api.put("/api/media/upload", params={"title": "A Film", "basis": "commentary", "confirm": "true", "project_id": pid},
                    content=film(self.tmp / "f.mp4").read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        aid = r.json()["id"]
        record = self.db.query(RightsRecord).one()
        self.assertEqual((record.status, record.commercial_use), ("commentary", False))

        long = [{"asset_id": aid, "start": 0, "end": 12, "narration": ""}]
        api.put(f"/api/stories/{pid}/script", json={"scenes": long})
        problems = " ".join(api.get(f"/api/stories/{pid}/timeline").json()["problems"])
        self.assertIn("Keep each excerpt to 8 s", problems)
        self.assertIn("needs your commentary", problems)
        api.post(f"/api/stories/{pid}/script/approve", json={"version": 1})
        self.assertEqual(api.post(f"/api/stories/{pid}/render").status_code, 409)

        scenes = [{"asset_id": aid, "start": 0, "end": 2, "narration": "he has no time left", "text": "TEN SECONDS"},
                  {"asset_id": aid, "start": 21, "end": 22.5, "narration": "", "sound": True}]
        api.put(f"/api/stories/{pid}/script", json={"scenes": scenes})
        timeline = api.get(f"/api/stories/{pid}/timeline").json()
        self.assertEqual(timeline["problems"], [])
        self.assertEqual([(c["text"], c["sound"]) for c in timeline["clips"]], [("TEN SECONDS", False), ("", True)])
        api.post(f"/api/stories/{pid}/script/approve", json={"version": 2})
        with mock.patch.dict(voice.PROVIDERS, {"piper": tone_voice}):
            api.post(f"/api/stories/{pid}/voiceover")
            self.run_jobs()
        self.assertEqual(api.post(f"/api/stories/{pid}/render").status_code, 200)
        job = self.run_jobs()[-1]
        self.assertEqual(job.status, "done", job.error)
        out = storage().get_to_file(self.db.query(Render).one().video_key, self.tmp / "out.mp4")
        self.assertGreaterEqual(probe(out)["duration"], 3.4)
        self.assertTrue(loud(out, 2.6))     # the quoted line is heard where nothing is narrated
        self.assertIn("for commentary: A Film", self.db.query(Render).one().credits)
