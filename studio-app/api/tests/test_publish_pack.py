"""Publishing packs: a finished project's two cuts; per platform its own text, cover, approval and download. Nothing posts."""
import io
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from helpers import Env

GOOD = {"title": "Consistency beats perfection", "title_options": ["Just start"], "caption": "Two builders, one wall.", "cta": "Follow for more.",
        "hashtags": ["#habits"], "tags": ["habits", "focus"], "pinned_comment": "Which one are you?", "thumbnail_text": "Just start",
        "ai_disclosure": "no", "made_for_kids": False}


def video(size="180x320", seconds=2) -> bytes:
    d = Path(tempfile.mkdtemp())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s={size}:r=12:d={seconds}", "-pix_fmt", "yuv420p", str(d / "v.mp4")], check=True)
    return (d / "v.mp4").read_bytes()


class RulesTests(unittest.TestCase):
    def test_the_six_platforms_of_the_spec_each_with_its_cut_and_rules(self):
        from oddstudio import publish_pack as P
        by = {p["id"]: p for p in P.platforms()}
        self.assertEqual({k: v["cut"] for k, v in by.items()}, {"youtube_shorts": "tall", "youtube_long": "wide", "tiktok": "tall", "instagram_reels": "tall",
                                                              "facebook_reels": "tall", "facebook_video": "wide"})
        self.assertEqual([by[x]["title"] > 0 for x in ("youtube_long", "tiktok", "instagram_reels", "facebook_video")], [True, False, False, True])
        self.assertEqual(P.caption_of({**P.EMPTY, **GOOD}), "Two builders, one wall.\n\nFollow for more.\n\n#habits")
        for spec in by.values():
            self.assertTrue(spec["checklist"], spec["id"])
            self.assertEqual(P.problems(spec, {**P.EMPTY, **GOOD}), [], spec["id"])
        six = {**P.EMPTY, **GOOD, "hashtags": [f"#t{i}" for i in range(6)]}
        self.assertTrue(all(P.problems(s, six) for s in by.values()))


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg needed")
class PublishPackTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("FFMPEG", shutil.which("ffmpeg"))
        os.environ.setdefault("FFPROBE", shutil.which("ffprobe"))
        self.env = Env().login()
        self.c = self.env.client
        self.addCleanup(self.env.close)

    def add(self, data=None, name="video1_shorts.mp4", ctype="video/mp4", pack=None):
        q = f"?name={name}" + (f"&pack={pack}" if pack else "")
        return self.c.put(f"/api/publish-packs/import{q}", content=video() if data is None else data, headers={"Content-Type": ctype})

    def by(self, body):
        return {p["id"]: p for p in body["platforms"]}

    def test_one_pack_holds_both_cuts_and_each_platform_is_approved_on_its_own(self):
        r = self.add()
        self.assertEqual(r.status_code, 200, r.text)
        p = r.json()
        self.assertEqual((p["name"], sorted(p["videos"])), ("video1 shorts", ["tall"]))
        url = f"/api/publish-packs/{p['id']}"
        self.assertIn("the wide (16:9) video", self.by(p)["youtube_long"]["missing"])
        self.assertEqual(self.c.post(f"{url}/platforms/youtube_long/cover", json={"at": 1}).status_code, 409)
        self.assertEqual(sorted(self.add(video("320x180"), pack=p["id"]).json()["videos"]), ["tall", "wide"])

        tt = f"{url}/platforms/tiktok"
        r = self.c.post(f"{tt}/approve")
        self.assertEqual(r.status_code, 409)
        self.assertIn("AI-content", r.json()["detail"])                          # never answered for the owner
        self.c.put(tt, json=GOOD)
        still = self.by(self.c.post(f"{tt}/cover", json={"at": 99}).json())["tiktok"]    # past the end: the last moment
        self.assertLess(still["cover_at"], 2.0)
        self.assertEqual(self.c.get(still["cover_url"]).content[:2], b"\xff\xd8")
        self.assertEqual(self.c.get(f"{tt}/download").status_code, 409)
        done = self.by(self.c.post(f"{tt}/approve").json())
        self.assertEqual([k for k, v in done.items() if v["approved"]], ["tiktok"])
        z = zipfile.ZipFile(io.BytesIO(self.c.get(f"{tt}/download").content))
        self.assertEqual(sorted(z.namelist()), ["cover.jpg", "post.txt", "video.mp4"])
        text = z.read("post.txt").decode()
        self.assertIn("== CAPTION ==\nTwo builders, one wall.\n\nFollow for more.\n\n#habits", text)
        self.assertIn("== IS IT AI CONTENT? ==\nNo", text)
        self.assertIn("[ ] Under More options", text)
        self.assertNotIn("TITLE", text)                                          # TikTok has no title
        self.assertTrue(self.by(self.c.put(tt, json=GOOD).json())["tiktok"]["approved"])           # the same text keeps the approval
        self.assertFalse(self.by(self.c.put(tt, json={**GOOD, "caption": "Other"}).json())["tiktok"]["approved"])
        self.c.put(tt, json=GOOD)
        self.c.post(f"{tt}/approve")
        replaced = self.by(self.add(pack=p["id"]).json())["tiktok"]               # a new tall video: cover and approval start again
        self.assertEqual((replaced["approved"], replaced["cover_url"]), (False, ""))

    def test_limits_block_approval_in_plain_words(self):
        p = self.add().json()
        url = f"/api/publish-packs/{p['id']}/platforms/youtube_shorts"
        bad = {**GOOD, "title": "x" * 101, "hashtags": ["#a", "#b", "#c", "d"], "thumbnail_text": "one two three four five"}
        self.assertEqual(len(self.by(self.c.put(url, json=bad).json())["youtube_shorts"]["problems"]), 3)
        self.c.post(f"{url}/cover", json={"at": 1})
        self.assertEqual(self.c.post(f"{url}/approve").status_code, 409)
        self.assertEqual(self.c.put(url, json={**GOOD, "publish": True}).status_code, 422)
        self.assertEqual(self.c.put(f"/api/publish-packs/{p['id']}/platforms/myspace", json=GOOD).status_code, 404)

    def test_only_videos_are_accepted_and_nothing_here_can_post(self):
        self.assertEqual(self.add(b"hello", ctype="text/plain").status_code, 415)
        self.assertEqual(self.add(b"not a video").status_code, 422)
        self.assertEqual(self.add(b"").status_code, 422)
        self.assertEqual(self.c.post("/api/publish-packs/from-project/1").status_code, 409)
        from oddstudio.publish_pack import router
        self.assertFalse([r.path for r in router.routes if r.path.endswith(("/publish", "/post"))])


if __name__ == "__main__":
    unittest.main()
