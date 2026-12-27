"""The whole production path with real FFmpeg: import with a rights record -> script -> voice -> render -> approve ->
publish. Only the voice and YouTube are stand-ins (no paid calls, nothing is uploaded)."""
import subprocess
from pathlib import Path
from unittest import mock

from oddstudio import voice, workflow, youtube
from oddstudio.models import Project, Publication, Render, RightsRecord
from oddstudio.media import probe
from oddstudio.storage import storage

from .helpers import StudioTest, make_clip


def tone_voice(db, text, cfg, out, project_id):
    wav = out.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=500:duration=1.5", str(wav)], check=True)
    return wav, voice.spread_words(text, 1.5)


class Workflow(StudioTest):
    def upload(self, api, path, **params):
        params = {"title": "Clip", "basis": "own", "confirm": "true", **params}
        return api.put("/api/media/upload", params=params, content=path.read_bytes())

    def test_sign_in_is_required(self):
        api = self.client(signed_in=False)
        for method, path in [("get", "/api/stories"), ("get", "/api/settings"), ("put", "/api/media/upload?title=a&basis=own")]:
            self.assertEqual(getattr(api, method)(path).status_code, 401, path)
        self.assertEqual(api.get("/api/health").status_code, 200)

    def test_uploads_need_a_reason_to_use_the_file(self):
        api = self.client()
        clip = make_clip(self.tmp / "c.mp4", 2)
        self.assertEqual(self.upload(api, clip, confirm="false").status_code, 409)
        self.assertEqual(self.upload(api, clip, basis="permission").status_code, 409)
        self.assertEqual(self.upload(api, clip, basis="licensed", license_name="CC BY-NC", source_url="https://x.test").status_code, 409)
        junk = self.tmp / "junk.mp4"
        junk.write_text("not a video")
        self.assertEqual(self.upload(api, junk).status_code, 409)
        r = self.upload(api, clip, basis="permission", creator="Sam", source_url="https://x.test/v",
                        evidence="Sam agreed by email on 2026-12-01 to editing and monetised use.")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Sam", r.json()["rights"]["attribution"])
        self.assertTrue(r.json()["rights"]["commercial_use"])

    def test_stock_site_licences_can_be_imported_by_hand(self):
        api = self.client()
        clip = make_clip(self.tmp / "p.mp4", 2)
        pexels = dict(basis="licensed", license_name="Pexels License", creator="Ann", source_url="https://www.pexels.com/video/a-dog-123/")
        r = self.upload(api, clip, **pexels)
        self.assertEqual(r.status_code, 200, r.text)
        rights = r.json()["rights"]
        self.assertEqual((rights["status"], rights["license_name"], rights["commercial_use"], rights["modification"]), ("licensed", "Pexels License", True, True))
        self.assertIn("Do not redistribute the clip unaltered", rights["restrictions"])       # the studio's own rules for Pexels clips
        self.assertEqual(rights["license_url"], "https://www.pexels.com/license/")
        px = self.upload(api, clip, basis="licensed", license_name="Pixabay Content License", source_url="https://pixabay.com/videos/x-1/")
        self.assertEqual(px.status_code, 200, px.text)
        # the ticked box is still needed, and the link must be on the site the licence belongs to
        self.assertEqual(self.upload(api, clip, **pexels, confirm="false").status_code, 409)
        for link in ("https://pixabay.com/videos/x-1/", "https://evilpexels.com/v", "https://pexels.com.evil.test/v", "https://example.com/pexels.com", "pexels.com/v", ""):
            r = self.upload(api, clip, **{**pexels, "source_url": link})
            self.assertEqual(r.status_code, 409, link)
        self.assertEqual(self.upload(api, clip, **{**pexels, "license_name": "pexels license"}).status_code, 409)     # exact names only

    def test_a_video_posted_by_hand_can_be_marked_published_and_unmarked(self):
        from oddstudio.models import Publication
        api = self.client()
        pid = api.post("/api/stories", json={"prompt": "posted by hand"}).json()["id"]
        self.assertEqual(api.post(f"/api/stories/{pid}/published", json={}).status_code, 409)       # nothing made yet
        p = workflow.project(self.db, pid)
        self.db.add(Render(project_id=pid, script_version=p.script_version, video_key="v.mp4", duration=5.0))
        self.db.commit()
        self.assertEqual(api.post(f"/api/stories/{pid}/published", json={"link": "ftp://x"}).status_code, 409)
        r = api.post(f"/api/stories/{pid}/published", json={"link": "https://www.youtube.com/shorts/dQw4w9WgXcQ?feature=share"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["video_id"], "dQw4w9WgXcQ")
        story = api.get(f"/api/stories/{pid}").json()
        self.assertEqual(story["status"], "published")
        self.assertTrue(story["publications"][0]["approved_by"].endswith("(by hand)"))
        self.assertEqual(api.post(f"/api/stories/{pid}/published", json={}).status_code, 409)         # not twice
        self.assertEqual(api.delete(f"/api/stories/{pid}/published/{r.json()['id']}").status_code, 200)
        self.assertNotEqual(api.get(f"/api/stories/{pid}").json()["status"], "published")
        # a link from another site, or none, is noted as posted without a watch link
        other = api.post(f"/api/stories/{pid}/published", json={"link": "https://www.tiktok.com/@a/video/1"}).json()
        self.assertEqual(other["video_id"], "manual")
        # a real upload is never removed through this
        real = Publication(project_id=pid, render_id=self.db.query(Render).one().id, status="published", video_id="abc", approved_by="owner")
        self.db.add(real)
        self.db.commit()
        self.assertEqual(api.delete(f"/api/stories/{pid}/published/{real.id}").status_code, 409)
        for link, want in [("https://youtu.be/dQw4w9WgXcQ", "dQw4w9WgXcQ"), ("https://youtube.com/watch?v=dQw4w9WgXcQ&t=5", "dQw4w9WgXcQ"),
                           ("https://m.youtube.com/live/dQw4w9WgXcQ", "dQw4w9WgXcQ"), ("https://youtube.com/watch?v=short", ""),
                           ("https://evil.test/youtu.be/dQw4w9WgXcQ", ""), ("", "")]:
            self.assertEqual(workflow.youtube_id(link), want, link)

    def test_full_production(self):
        api = self.client()
        pid = api.post("/api/stories", json={"prompt": "a small kindness"}).json()["id"]
        clip = make_clip(self.tmp / "c.mp4", 4)
        asset = self.upload(api, clip, project_id=pid, basis="licensed", creator="Ann", license_name="CC BY 4.0",
                            license_url="https://creativecommons.org/licenses/by/4.0/", source_url="https://x.test/v").json()
        music = self.upload(api, make_clip(self.tmp / "m.mp4", 2), kind="music").json()

        self.assertEqual(api.post(f"/api/stories/{pid}/voiceover").status_code, 409)     # no script yet
        api.post(f"/api/stories/{pid}/script/outline")
        script = api.get(f"/api/stories/{pid}").json()["script"]
        script["scenes"] = [
            {"asset_id": asset["id"], "start": 0, "end": 2, "narration": "Somebody stopped {to} help.", "transition": "fade"},
            {"asset_id": asset["id"], "start": 2, "end": 4, "narration": "It was a small thing.", "fit": "crop"}]
        self.assertEqual(api.put(f"/api/stories/{pid}/script", json=script).status_code, 200)
        version = api.get(f"/api/stories/{pid}").json()["script_version"]
        self.assertEqual(api.post(f"/api/stories/{pid}/script/approve", json={"version": version - 1}).status_code, 409)
        self.assertEqual(api.post(f"/api/stories/{pid}/script/approve", json={"version": version}).status_code, 200)
        api.put(f"/api/stories/{pid}/edit", json={"music_asset_id": music["id"]})

        with mock.patch.dict(voice.PROVIDERS, {"piper": tone_voice}):
            api.post(f"/api/stories/{pid}/voiceover")
            self.assertEqual(api.post(f"/api/stories/{pid}/render").status_code, 409)   # voiceover not made yet
            jobs = self.run_jobs()
            api.post(f"/api/stories/{pid}/render")
            jobs += self.run_jobs()
        self.assertEqual([j.status for j in jobs], ["done", "done"], [j.error for j in jobs])
        render = self.db.query(Render).one()
        info = probe(storage().local_path(render.video_key))
        self.assertEqual((info["width"], info["height"], info["has_audio"]), (1080, 1920, True))
        self.assertAlmostEqual(info["duration"], 2 + 2 + 2.0, delta=0.2)   # the chosen windows and the outro
        self.assertIn("Ann", render.credits)
        self.assertEqual(self.db.get(Project, pid).status, "awaiting_final_approval")

        publish = {"render_id": render.id, "privacy": "private", "confirm": True}
        with mock.patch.object(youtube, "configured", return_value=True):
            self.assertEqual(api.post(f"/api/stories/{pid}/publish", json=publish).status_code, 409)   # not approved
            api.post(f"/api/stories/{pid}/render/approve", json={"render_id": render.id})
            api.post(f"/api/stories/{pid}/youtube/draft")
            self.run_jobs()
            meta = api.get(f"/api/stories/{pid}").json()["youtube"]
            self.assertIn("Ann", meta["description"])
            self.assertEqual(api.put(f"/api/stories/{pid}/youtube", json={**meta, "description": "no credit"}).status_code, 409)
            self.assertEqual(api.post(f"/api/stories/{pid}/publish", json={**publish, "confirm": False}).status_code, 409)
            with mock.patch.object(youtube, "upload_video", return_value="vid123") as up:
                self.assertEqual(api.post(f"/api/stories/{pid}/publish", json=publish).status_code, 200)
                self.run_jobs()
                self.assertEqual(api.post(f"/api/stories/{pid}/publish", json=publish).status_code, 409)  # never twice
            self.assertEqual(up.call_count, 1)
        self.assertEqual(self.db.query(Publication).one().video_id, "vid123")

    def test_narration_free_script_can_be_approved_and_rendered_with_original_audio(self):
        api = self.client()
        pid = api.post("/api/stories", json={"title": "Narration-free workflow"}).json()["id"]
        clip = make_clip(self.tmp / "silent.mp4", 3)
        asset = self.upload(api, clip, project_id=pid).json()
        api.put(f"/api/stories/{pid}/script", json={"title": "No voiceover", "scenes": [
            {"asset_id": asset["id"], "start": 0, "end": 3, "narration": ""}
        ]})
        version = api.get(f"/api/stories/{pid}").json()["script_version"]
        approved = api.post(f"/api/stories/{pid}/script/approve", json={"version": version})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(api.post(f"/api/stories/{pid}/voiceover").status_code, 409)
        queued = api.post(f"/api/stories/{pid}/render")
        self.assertEqual(queued.status_code, 200, queued.text)
        jobs = self.run_jobs()
        self.assertEqual([j.status for j in jobs], ["done"], [j.error for j in jobs])
        project = self.db.get(Project, pid)
        self.assertFalse((project.voiceover or {}).get("script_version") == version)
        self.assertEqual(project.status, "awaiting_final_approval")

    def test_a_voiceover_that_fails_midway_keeps_what_was_already_made(self):
        api = self.client()
        pid = api.post("/api/stories", json={"title": "t"}).json()["id"]
        aid = self.upload(api, make_clip(self.tmp / "c.mp4", 4), project_id=pid).json()["id"]
        scenes = [{"asset_id": aid, "start": 0, "end": 1, "narration": n} for n in ("one", "two", "three")]
        api.put(f"/api/stories/{pid}/script", json={"scenes": scenes})
        api.post(f"/api/stories/{pid}/script/approve", json={"version": 1})
        made = []

        def flaky(db, text, cfg, out, project_id):
            if text == "three":
                raise RuntimeError("provider down")
            made.append(text)
            return tone_voice(db, text, cfg, out, project_id)

        with mock.patch.dict(voice.PROVIDERS, {"piper": flaky}):
            api.post(f"/api/stories/{pid}/voiceover")
            self.run_jobs()
            self.assertEqual(len(self.db.get(Project, pid).voiceover["clips"]), 2)
            api.post(f"/api/stories/{pid}/voiceover")
            self.run_jobs()
        self.assertEqual(made, ["one", "two"])      # nothing was made twice

    def test_revoked_rights_block_rendering(self):
        api = self.client()
        pid = api.post("/api/stories", json={"title": "t"}).json()["id"]
        aid = self.upload(api, make_clip(self.tmp / "c.mp4", 3), project_id=pid).json()["id"]
        api.post(f"/api/assets/{aid}/revoke", json={"reason": "creator withdrew permission"})
        with self.assertRaises(Exception):
            workflow.require_usable(self.db, aid)
        self.assertEqual(self.db.query(RightsRecord).count(), 2)      # the history is kept

    def test_unapprovable_candidates(self):
        api = self.client()
        project = workflow.create_project(self.db, "t", "p")
        from oddstudio.models import Candidate
        from oddstudio import rights
        c = Candidate(project_id=project.id, provider="internet_archive", external_id="x", source_url="u", title="t",
                      rights=rights.assess("internet_archive", "", "https://creativecommons.org/licenses/by-nc/4.0/"))
        y = Candidate(project_id=project.id, provider="youtube", external_id="y", source_url="u", title="t",
                      rights=rights.assess("youtube", "creativeCommon"))
        self.db.add_all([c, y])
        self.db.commit()
        # A licence that does not allow reuse is a warning, not a block: the owner decides. A site that forbids downloading still cannot be.
        self.assertEqual(api.post(f"/api/candidates/{y.id}/approve", json={"checked_source": True}).status_code, 409)
        self.assertEqual(api.post(f"/api/candidates/{c.id}/approve", json={"checked_source": False}).status_code, 200)

    def test_interrupted_job_becomes_retryable(self):
        from oddstudio.queue import enqueue, claim, recover
        job = enqueue(self.db, "metadata")
        claim(self.db, job.id)
        recover(self.db)
        self.assertEqual(job.status, "failed")
