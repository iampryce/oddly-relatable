"""The editor's timeline, checked on what FFmpeg actually produced: picture colour, sound level and duration."""
import subprocess
from unittest import mock

from oddstudio import voice
from oddstudio.media import probe
from oddstudio.models import Asset, Job, Project, Render, TimelineRevision
from oddstudio.storage import storage

from .helpers import StudioTest
from .test_workflow import tone_voice

COLOURS = {"red": (255, 0, 0), "blue": (0, 0, 255)}


def two_colour_clip(path):
    """4 s of silent video: red for the first two seconds, blue for the last two."""
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=360x640:r=30:d=2", "-f", "lavfi",
                    "-i", "color=c=blue:s=360x640:r=30:d=2", "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def colour(video, at):
    """The colour in the middle of the picture at a moment."""
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{at}", "-i", str(video), "-frames:v", "1", "-vf",
                          "crop=20:20:(iw-20)/2:ih/5,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return min(COLOURS, key=lambda name: sum((a - b) ** 2 for a, b in zip(COLOURS[name], raw)))


def loud(video, start, seconds=0.3) -> bool:
    out = subprocess.run(["ffmpeg", "-ss", f"{start}", "-t", f"{seconds}", "-i", str(video), "-vn", "-af", "volumedetect",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    return float(out.split("max_volume:")[1].split("dB")[0]) > -40


class Timeline(StudioTest):
    def setUp(self):
        super().setUp()
        self.api = self.client()
        self.pid = self.api.post("/api/stories", json={"title": "edit me"}).json()["id"]
        r = self.api.put("/api/media/upload", params={"title": "c", "basis": "own", "confirm": "true", "project_id": self.pid},
                         content=two_colour_clip(self.tmp / "c.mp4").read_bytes())
        self.asset = r.json()["id"]
        scenes = [{"asset_id": self.asset, "start": 0, "end": 2, "narration": "one two"},
                  {"asset_id": self.asset, "start": 2, "end": 4, "narration": ""}]
        self.assertEqual(self.api.put(f"/api/stories/{self.pid}/script", json={"scenes": scenes}).status_code, 200)
        self.api.put(f"/api/stories/{self.pid}/edit", json={"captions": False, "fit": "crop"})

    def view(self):
        return self.api.get(f"/api/stories/{self.pid}/timeline").json()

    def save(self, clips, revision=None, muted=()):
        revision = self.view()["revision"] if revision is None else revision
        return self.api.put(f"/api/stories/{self.pid}/timeline", json={"revision": revision, "clips": clips, "muted": list(muted)})

    def clip(self, cid, start, end, scene=None):
        return {"id": cid, "asset_id": self.asset, "in": start, "out": end, "scene": scene}

    def voiced(self):
        self.api.post(f"/api/stories/{self.pid}/script/approve", json={"version": 1})
        with mock.patch.dict(voice.PROVIDERS, {"piper": tone_voice}):       # a 1.5 s tone stands in for speech
            self.api.post(f"/api/stories/{self.pid}/voiceover")
            self.run_jobs()

    def render(self, kind="render"):
        path = "render" if kind == "render" else "timeline/preview"
        r = self.api.post(f"/api/stories/{self.pid}/{path}")
        self.assertEqual(r.status_code, 200, r.text)
        jobs = self.run_jobs()
        self.assertEqual([j.status for j in jobs], ["done"], [j.error for j in jobs])
        self.db.expire_all()
        if kind == "render":
            return storage().local_path(self.db.query(Render).order_by(Render.id.desc()).first().video_key)
        return storage().local_path(self.db.query(Job).filter_by(kind="preview").order_by(Job.id.desc()).first().result["video_key"])

    def test_the_timeline_starts_as_the_script_describes_and_survives_a_reload(self):
        first = self.view()
        self.assertEqual((first["revision"], [(c["in"], c["out"]) for c in first["clips"]], first["total"]), (0, [(0, 2), (2, 4)], 4))
        saved = self.save([self.clip("b", 2.5, 3.5, 1), self.clip("a", 0, 1, 0)])
        self.assertEqual(saved.status_code, 200, saved.text)
        again = self.view()                                           # a new request: what was stored
        self.assertEqual((again["revision"], [c["id"] for c in again["clips"]], again["total"]), (1, ["b", "a"], 2))
        self.assertEqual(self.db.query(TimelineRevision).count(), 1)

    def test_an_older_edit_cannot_overwrite_a_newer_one_and_bad_clips_are_refused(self):
        self.assertEqual(self.save([self.clip("a", 0, 1)], revision=0).status_code, 200)
        self.assertEqual(self.save([self.clip("b", 0, 1)], revision=0).status_code, 409)
        self.assertEqual([c["id"] for c in self.view()["clips"]], ["a"])
        for bad in ([self.clip("a", 1, 1.1)], [self.clip("a", 0, 1), self.clip("a", 1, 2)], [{**self.clip("a", 0, 1), "asset_id": 999}]):
            self.assertEqual(self.save(bad).status_code, 409, bad)

    def test_reorder_trim_split_and_delete_change_the_rendered_video(self):
        source = probe(storage().local_path(self.db.query(Asset).one().storage_key))
        self.voiced()
        # split the first scene at 1.5 s, delete the piece after it, put the blue scene first and trim it to 1 s
        self.save([self.clip("b", 2.5, 3.5, 1), self.clip("a1", 0, 1.5, 0), self.clip("a2", 1.5, 2, 0)])
        video = self.render()
        self.assertAlmostEqual(probe(video)["duration"], 1 + 1.5 + 0.5 + 2.0, delta=0.15)
        self.assertEqual((colour(video, 0.5), colour(video, 1.8)), ("blue", "red"))
        self.save([self.clip("b", 2.5, 3.5, 1), self.clip("a1", 0, 1.5, 0)])
        video = self.render()
        self.assertAlmostEqual(probe(video)["duration"], 1 + 1.5 + 2.0, delta=0.15)
        # the file that was edited is untouched
        self.assertEqual(probe(storage().local_path(self.db.query(Asset).one().storage_key)), source)

    def test_narration_starts_with_its_scene_and_never_changes_a_clip(self):
        self.voiced()                      # the only line is 1.5 s, for scene 1
        self.save([self.clip("b", 2, 4, 1), self.clip("a", 0, 0.6, 0), self.clip("c", 2, 3)])
        view = self.view()
        self.assertEqual((view["total"], view["lines"][0]["start"], view["problems"]), (3.6, 2.0, []))
        video = self.render()
        self.assertAlmostEqual(probe(video)["duration"], 3.6 + 2.0, delta=0.15)      # not stretched to fit the voice
        self.assertFalse(loud(video, 0.5))                                           # nothing before its scene
        self.assertTrue(loud(video, 2.2))
        self.assertTrue(loud(video, 3.0))                                            # carries on over the next clip
        self.assertEqual(colour(video, 2.8), "blue")

    def test_a_line_that_does_not_fit_stops_the_final_render_but_not_the_preview(self):
        self.voiced()
        self.save([self.clip("a", 0, 0.5, 0)])
        refused = self.api.post(f"/api/stories/{self.pid}/render")
        self.assertEqual(refused.status_code, 409)
        self.assertIn("past the end", refused.text)
        video = self.render("preview")
        self.assertAlmostEqual(probe(video)["duration"], 0.5 + 2.0, delta=0.15)
        self.save([self.clip("a", 0, 0.5, 0)], muted=[0])                            # leaving the line out is a choice
        self.assertEqual(self.view()["problems"], [])

    def test_each_clip_can_be_full_screen_or_framed_and_a_video_can_have_no_voice(self):
        wide = self.tmp / "wide.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=640x360:r=30:d=2", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(wide)], check=True)
        aid = self.api.put("/api/media/upload", params={"title": "w", "basis": "own", "confirm": "true", "project_id": self.pid},
                           content=wide.read_bytes()).json()["id"]
        clips = [{"id": "full", "asset_id": aid, "in": 0, "out": 1, "scene": 0, "fit": "crop"},
                 {"id": "framed", "asset_id": aid, "in": 0, "out": 1, "scene": None, "fit": "blur"}]
        self.api.post(f"/api/stories/{self.pid}/script/approve", json={"version": 1})
        r = self.api.put(f"/api/stories/{self.pid}/timeline", json={"revision": 0, "clips": clips, "muted": [0], "captions": False})
        self.assertFalse(r.json()["needs_voice"])
        video = self.render()                                    # no voiceover was made, and none is needed
        self.assertFalse(loud(video, 0.3))
        # above the middle of a wide picture: the picture itself when full screen, a darkened blur of it when framed
        red = lambda at: subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1", "-vf",
                                         "crop=20:20:(iw-20)/2:ih/5,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                        capture_output=True, check=True).stdout[0]
        self.assertGreater(red(0.5), red(1.5) + 10)

    def test_a_preview_is_small_works_without_approval_and_cannot_be_published(self):
        video = self.render("preview")
        info = probe(video)
        self.assertEqual((info["width"], info["height"]), (540, 960))
        self.assertAlmostEqual(info["duration"], 4 + 2.0, delta=0.15)
        self.assertEqual(self.db.query(Render).count(), 0)
        self.assertTrue(self.view()["preview"]["current"])
        self.save([self.clip("a", 0, 1, 0)])
        self.assertFalse(self.view()["preview"]["current"])

    def test_editing_after_a_render_makes_it_out_of_date(self):
        self.voiced()
        self.render()
        rendered = self.db.query(Render).one()
        self.assertTrue(self.view()["render"]["current"])
        self.save([self.clip("a", 0, 2, 0)])
        self.assertFalse(self.view()["render"]["current"])
        self.assertEqual(self.api.post(f"/api/stories/{self.pid}/render/approve", json={"render_id": rendered.id}).status_code, 409)
        self.db.expire_all()
        self.assertNotEqual(self.db.get(Project, self.pid).status, "awaiting_final_approval")

    def test_revoked_footage_cannot_be_previewed(self):
        self.api.post(f"/api/assets/{self.asset}/revoke", json={"reason": "creator withdrew permission"})
        self.api.post(f"/api/stories/{self.pid}/timeline/preview")
        job = self.run_jobs()[0]
        self.assertEqual(job.status, "failed")
        self.assertIn("revoked", job.error)
