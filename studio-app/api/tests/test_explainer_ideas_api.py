"""The Explainer Shorts flow with the three review ideas, through the same API calls the dashboard makes (what the owner
clicks): new short from an idea -> the ChatGPT prompt -> paste the answer (inside a code fence, with text around it) ->
review (no flags) -> stills -> render -> Try music -> use a track -> approve -> export. The stories are test fixtures
(tests/fixtures/ideas), not built-in content. Needs pycairo and ffmpeg (CI installs both). No network, no paid calls."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    HAVE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
except Exception:
    HAVE = False

IDEAS = Path(__file__).resolve().parent / "fixtures" / "ideas"
CASES = [("saving_vs_spending.json", "people who save vs people who spend"),
         ("early_riser_vs_snoozer.json", "early riser vs snoozer"),
         ("scrolling_vs_studying.json", "scrolling vs studying")]


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration", "-of", "json",
                          str(path)], capture_output=True, text=True, check=True)
    d = json.loads(out.stdout)
    return d["streams"][0]["width"], d["streams"][0]["height"], float(d["format"]["duration"])


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class IdeaFlowTests(unittest.TestCase):
    def setUp(self):
        self.env = Env().login()
        self.c = self.env.client

    def tearDown(self):
        self.env.close()

    def fetch_probe(self, url):
        r = self.c.get(url)
        self.assertEqual(r.status_code, 200)
        f = Path(tempfile.mkdtemp()) / "v.mp4"
        f.write_bytes(r.content)
        return probe(f)

    def tone(self, seconds=30):
        f = Path(tempfile.mkdtemp()) / "tone.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}", str(f)],
                       check=True)
        return f.read_bytes()

    def run_flow(self, fixture, idea, full):
        story = json.loads((IDEAS / fixture).read_text())
        short = self.c.post("/api/explainer/shorts", json={"idea": idea}).json()
        sid = short["id"]
        # the prompt the owner copies: every registry entry is in it
        cat = self.c.get("/api/explainer/catalog").json()
        for a in cat["actions"]:
            self.assertIn(f"- {a['name']}:", short["prompt"], a["name"])
        for p in cat["props"]:
            self.assertIn(f'"{p["id"]}"', short["prompt"], p["id"])
        for s in cat["sets"]:
            self.assertIn(f'"{s["id"]}"', short["prompt"], s["id"])
        # paste ChatGPT's answer the way it comes: chatty text around a fenced block
        text = "Sure! Here is the story:\n```json\n" + json.dumps(story, indent=1) + "\n```\nHope it helps."
        v = self.c.put(f"/api/explainer/shorts/{sid}/story", json={"text": text}).json()
        self.assertEqual(v["flags"], [], v["flags"])
        self.assertEqual((v["status"], v["style"]), ("story", "code_vector"))
        self.assertEqual(len(v["beats"]), len(story["beats"]))
        stills = self.c.post(f"/api/explainer/shorts/{sid}/stills").json()["stills"]
        self.assertEqual(len(stills), len(story["beats"]) + (1 if story.get("end_card") else 0))   # one per beat + the end card
        for st in stills:
            r = self.c.get(st["url"])
            self.assertEqual((r.status_code, r.headers["content-type"]), (200, "image/png"))
            self.assertGreater(len(r.content), 20000)
        if not full:
            return v
        self.c.post(f"/api/explainer/shorts/{sid}/render")
        ran = self.env.run_jobs(["code_render"])
        self.assertEqual(ran[0][1], "succeeded", ran)
        v = self.c.get(f"/api/explainer/shorts/{sid}").json()
        self.assertEqual(v["status"], "rendered")
        w, h, dur = self.fetch_probe(v["render"]["url"])
        self.assertEqual((w, h), (1080, 1920))
        self.assertAlmostEqual(dur, v["seconds"], delta=0.2)
        # Try music, use a track, approve, export
        up = "/api/explainer/music/upload?source=pixabay&licence_url=https://pixabay.com/music/x&platforms=youtube,tiktok,facebook"
        t = self.c.put(up + f"&title=Tone&moods={story['music_mood']}", content=self.tone(30)).json()
        picks = self.c.get(f"/api/explainer/shorts/{sid}/music/suggest").json()["picks"]
        self.assertEqual(picks[0]["id"], t["id"])
        self.c.put(f"/api/explainer/shorts/{sid}/music", json={"track_id": t["id"]})
        self.assertEqual(self.c.post(f"/api/explainer/shorts/{sid}/approve").json()["status"], "approved")
        self.c.post(f"/api/explainer/shorts/{sid}/export")
        ran = self.env.run_jobs(["explainer_export"])
        self.assertEqual(ran[0][1], "succeeded", ran)
        v = self.c.get(f"/api/explainer/shorts/{sid}").json()
        self.assertEqual(v["status"], "exported")
        self.assertTrue(v["final"]["url"] and v["final"]["thumbnail"])
        w, h, dur = self.fetch_probe(v["final"]["url"])
        self.assertEqual((w, h), (1080, 1920))
        self.assertAlmostEqual(dur, v["seconds"], delta=0.2)
        thumb = self.c.get(v["final"]["thumbnail"])
        self.assertEqual((thumb.status_code, thumb.headers["content-type"]), (200, "image/jpeg" if "jpeg" in thumb.headers["content-type"] else "image/png"))
        self.assertIn(story["caption"]["text"], v["final"]["caption"])
        return v

    def test_all_three_ideas_paste_review_and_stills(self):
        for fixture, idea in CASES:
            with self.subTest(fixture):
                self.run_flow(fixture, idea, full=False)

    def test_one_idea_end_to_end_to_the_export(self):
        v = self.run_flow("early_riser_vs_snoozer.json", "early riser vs snoozer", full=True)
        self.assertEqual(v["seconds"], 22.0)


if __name__ == "__main__":
    unittest.main()
