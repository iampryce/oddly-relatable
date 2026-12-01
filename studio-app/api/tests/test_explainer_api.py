"""Explainer Shorts API end to end (what the dashboard drives): idea -> prompt -> pasted story -> flags -> stills ->
render job -> music library (upload with licence rules) -> Try music -> approve -> export job. Needs pycairo and ffmpeg
(CI installs both); skipped otherwise. No network, no paid calls."""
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

FIX = Path(__file__).resolve().parent / "fixtures"


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class ExplainerFlowTests(unittest.TestCase):
    def setUp(self):
        self.env = Env().login()
        self.c = self.env.client

    def tearDown(self):
        self.env.close()

    def tone(self, seconds=40):
        d = Path(tempfile.mkdtemp())
        f = d / "tone.mp3"
        # quiet start, loud end: the auto offset should put the loud part on the last beat
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}",
                        "-af", f"volume='if(lt(t,{seconds - 10}),0.05,0.9)':eval=frame", str(f)], check=True)
        return f.read_bytes()

    def test_catalog_and_prompt_template(self):
        cat = self.c.get("/api/explainer/catalog").json()
        self.assertIn("pick_up", [a["name"] for a in cat["actions"]])
        self.assertIn("construction_sunset", [s["id"] for s in cat["sets"]])
        self.assertEqual([s["id"] for s in cat["styles"]], ["code_vector", "cutout_ai", "ai_video"])
        r = self.c.get("/api/explainer/sets/modern_studio/preview.png")
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "image/png"))
        t = self.c.get("/api/explainer/prompt-template").json()
        self.assertIn("<<IDEA>>", t["template"])
        self.assertEqual(self.c.put("/api/explainer/prompt-template", json={"template": "no idea here"}).status_code, 422)
        self.assertEqual(self.c.put("/api/explainer/prompt-template", json={"template": "Write about <<IDEA>>."}).status_code, 200)
        s = self.c.post("/api/explainer/shorts", json={"idea": "savers vs spenders"}).json()
        self.assertEqual(s["prompt"], "Write about savers vs spenders.")

    def test_character_preview_and_saved_characters(self):
        spec = {"spec_version": 1, "hair": {"type": "bun", "colour": "black"}, "signature_prop": "box"}
        r = self.c.post("/api/explainer/characters/preview", json={"spec": spec, "set": "cosy_workshop", "emotion": "happy"})
        self.assertEqual((r.status_code, r.headers["content-type"]), (200, "image/png"))
        # the stickman style lock: clothes are refused with the reason, the cap master character draws with its expression heads
        clothed = self.c.post("/api/explainer/characters/check", json={"spec": dict(spec, top={"colour": "teal"})}).json()
        self.assertIn("style lock", clothed["flags"][0]["message"])
        self.assertEqual(self.c.post("/api/explainer/characters/preview", json={"spec": dict(spec, top={"colour": "teal"})}).status_code, 422)
        cap = self.c.post("/api/explainer/characters/preview", json={"spec": {"spec_version": 1, "headgear": {"type": "cap", "colour": "#D6A534"},
                                                                          "heads": "cap"}, "emotion": "happy"})
        self.assertEqual((cap.status_code, cap.headers["content-type"]), (200, "image/png"))
        bad = self.c.post("/api/explainer/characters/check", json={"spec": {"hair": {"type": "mohawk"}}}).json()
        self.assertIsNone(bad["spec"])
        self.assertIn("mohawk", bad["flags"][0]["message"])
        self.assertEqual(self.c.post("/api/explainer/characters/saved", json={"name": "x", "spec": {"hair": {"type": "mohawk"}}}).status_code, 422)
        saved = self.c.post("/api/explainer/characters/saved", json={"name": "Bun lady", "spec": spec}).json()
        self.assertEqual(self.c.get("/api/explainer/characters/saved").json()[0]["name"], "Bun lady")
        self.assertTrue(self.c.delete(f"/api/explainer/characters/saved/{saved['id']}").json()["ok"])

    def test_image_set_upload(self):
        d = Path(tempfile.mkdtemp())
        png = d / "bg.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x336699:s=800x600", "-frames:v", "1",
                        str(png)], check=True)
        r = self.c.put("/api/explainer/sets/upload?label=Night%20kitchen&floor_y=800", content=png.read_bytes(),
                       headers={"Content-Type": "image/png"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["id"], "night_kitchen")
        self.assertIn("night_kitchen", [s["id"] for s in self.c.get("/api/explainer/catalog").json()["sets"]])
        self.assertEqual(self.c.put("/api/explainer/sets/night_kitchen/floor", json={"floor_y": 700}).json()["floor_y"], 700)
        self.assertEqual(self.c.put("/api/explainer/sets/upload?label=x", content=b"not an image").status_code, 400)
        self.assertEqual(self.c.put("/api/explainer/sets/upload?label=x", content=b"#EXTM3U\nfile:///etc/passwd").status_code, 400)

    def test_story_size_limits(self):
        s = self.c.post("/api/explainer/shorts", json={"idea": "too big"}).json()
        story = json.loads((FIX / "story_moving_day.json").read_text())
        story["panels"][0]["scene"]["piles"][0]["count"] = 5000
        v = self.c.put(f"/api/explainer/shorts/{s['id']}/story", json={"story": story}).json()
        self.assertTrue(any("a pile holds" in f["message"] for f in v["flags"]))

    def test_music_licence_rules(self):
        up = "/api/explainer/music/upload"
        bad = self.c.put(f"{up}?title=T&source=pixabay&licence_url=&platforms=", content=self.tone(5))
        self.assertEqual(bad.status_code, 422)
        self.assertIn("licence page link", bad.json()["detail"])
        self.assertIn("platforms", bad.json()["detail"])
        yt = self.c.put(f"{up}?title=T&source=youtube_audio_library&licence_url=https://studio.youtube.com&platforms=tiktok",
                        content=self.tone(5))
        self.assertIn("always allowed on YouTube", yt.json()["detail"])
        ok = self.c.put(f"{up}?title=Calm%20one&source=youtube_audio_library&licence_url=https://studio.youtube.com"
                        f"&platforms=youtube&moods=calm&file_name=a.mp3", content=self.tone(12))
        self.assertEqual(ok.status_code, 200, ok.text)
        t = ok.json()
        self.assertEqual((t["risk"], t["platforms"], round(t["duration"])), ("low", ["youtube"], 12))
        self.assertEqual(len(t["waveform"]), 240)
        self.assertEqual(self.c.put(f"/api/explainer/music/{t['id']}", json={"claimed": True}).json()["claimed"], True)
        # a playlist pretending to be audio never reaches ffmpeg
        pl = self.c.put(f"{up}?title=P&source=owned&licence_url=https://x.example&platforms=youtube",
                        content=b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n")
        self.assertEqual(pl.status_code, 400)
        self.assertIn("not an audio file", pl.json()["detail"])

    def test_full_flow_idea_to_export(self):
        s = self.c.post("/api/explainer/shorts", json={"idea": "Moving day: one over-plans, one just carries"}).json()
        self.assertIn("Moving day", s["prompt"])
        self.assertIn('"spec_version": 1', s["prompt"])           # the prompt asks ChatGPT for character specs
        sid = s["id"]
        self.assertFalse(s["openai_key"])
        # a pasted answer with text and a code fence around the JSON
        story = json.loads((FIX / "story_moving_day.json").read_text())
        story["music_mood"] = "inspiring"
        story["thumbnail"] = {"hook": "Plan or carry?"}
        story["caption"] = {"text": "Moving day, two ways.", "hashtags": ["moving", "#planning"]}
        bad = dict(story, beats=[dict(story["beats"][0], steps={"room": [{"who": "leo", "action": "juggle"}]})])
        v = self.c.put(f"/api/explainer/shorts/{sid}/story", json={"text": "Here you go:\n```json\n" + json.dumps(bad) + "\n```"}).json()
        self.assertEqual(v["flags"][0]["kind"], "new_action_needed")
        self.assertEqual(self.c.post(f"/api/explainer/shorts/{sid}/render").status_code, 422)
        v = self.c.put(f"/api/explainer/shorts/{sid}/story", json={"story": story}).json()
        self.assertEqual(v["flags"], [])
        self.assertEqual((v["seconds"], len(v["beats"]), v["style"]), (16.0, 3, "code_vector"))
        st = self.c.post(f"/api/explainer/shorts/{sid}/stills").json()["stills"]
        self.assertEqual(len(st), 3)
        self.assertEqual(self.c.get(st[0]["url"]).headers["content-type"], "image/png")
        # render (worker job, run in-process)
        v = self.c.post(f"/api/explainer/shorts/{sid}/render").json()
        self.assertEqual(v["status"], "rendering")
        ran = self.env.run_jobs(["code_render"])
        self.assertEqual(ran[0][1], "succeeded", ran)
        v = self.c.get(f"/api/explainer/shorts/{sid}").json()
        self.assertEqual(v["status"], "rendered")
        self.assertTrue(v["render"]["url"])
        # music: two tracks; Try music picks the mood match first
        up = "/api/explainer/music/upload?source=pixabay&licence_url=https://pixabay.com/music/x&platforms=youtube,tiktok,facebook"
        t1 = self.c.put(up + "&title=Rise&moods=inspiring&content_id=true", content=self.tone(40)).json()
        t2 = self.c.put(up + "&title=Chill&moods=calm", content=self.tone(20)).json()
        sug = self.c.get(f"/api/explainer/shorts/{sid}/music/suggest").json()
        self.assertEqual([p["id"] for p in sug["picks"]][:2], [t1["id"], t2["id"]])
        self.assertEqual(sug["picks"][0]["risk"], "medium")
        pv = self.c.post(f"/api/explainer/shorts/{sid}/music/preview/{t1['id']}").json()
        self.assertGreater(pv["offset"], 10.0)           # the loud end of the track lands on the last beat
        self.assertEqual(self.c.get(pv["url"]).headers["content-type"], "video/mp4")
        self.c.put(f"/api/explainer/shorts/{sid}/music", json={"track_id": t1["id"]})
        self.assertEqual(self.c.post(f"/api/explainer/shorts/{sid}/export").status_code, 409)   # approve first
        v = self.c.post(f"/api/explainer/shorts/{sid}/approve").json()
        self.assertEqual(v["status"], "approved")
        self.c.post(f"/api/explainer/shorts/{sid}/export")
        ran = self.env.run_jobs(["explainer_export"])
        self.assertEqual(ran[0][1], "succeeded", ran)
        v = self.c.get(f"/api/explainer/shorts/{sid}").json()
        self.assertEqual(v["status"], "exported")
        self.assertTrue(v["final"]["url"] and v["final"]["thumbnail"])
        self.assertEqual(v["final"]["caption"], "Moving day, two ways.\n\n#moving #planning")
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{sid}/caption.txt").text, v["final"]["caption"])
        # the used track is not suggested for the next short; a claimed track never is
        s2 = self.c.post("/api/explainer/shorts", json={"idea": "another idea"}).json()
        self.c.put(f"/api/explainer/shorts/{s2['id']}/story", json={"story": story})
        self.c.put(f"/api/explainer/music/{t2['id']}", json={"claimed": True})
        self.assertEqual(self.c.get(f"/api/explainer/shorts/{s2['id']}/music/suggest").json()["picks"], [])
        # a story edit after the render needs a new render before approval
        story["title"] = "Changed"
        self.c.put(f"/api/explainer/shorts/{sid}/story", json={"story": story})
        self.assertTrue(self.c.get(f"/api/explainer/shorts/{sid}").json()["render"]["stale"])
        self.assertEqual(self.c.post(f"/api/explainer/shorts/{sid}/approve").status_code, 409)


if __name__ == "__main__":
    unittest.main()
