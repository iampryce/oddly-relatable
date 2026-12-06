"""AI shots step 2: shot list schema and flags, the itemised price, the approval gate, the run job (keyframes -> pause
-> clips -> ffmpeg preview), resuming a stored WaveSpeed task without submitting again, no automatic retry of a failed
paid step, the tools-off refusal and the export (music at about -15 LUFS, thumbnail, caption). No network and no
spend: WaveSpeed's submit/poll/download, its uploads and the reference downloads are all replaced by stubs, and the
fake keyframes and clips are made by ffmpeg here."""
import copy
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    HAVE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
except Exception:
    HAVE = False

KF, CLIP = "wavespeed-seedream-5.5-edit", "wavespeed-wan-3.0-image"
SHEET = "https://cdn.test/sheet.png"
PREV = "https://cdn.test/prev-keyframe.png"


def panel(seconds=2, refs=(SHEET, PREV), reuse=None, last=None):
    kf = {"prompt": "one full-frame scene, same characters, neutral faces", "reference_urls": list(refs)}
    if reuse:
        kf = {"reuse_url": reuse}
    return {"keyframe": kf, "clip": {"prompt": "static camera, he saws, she steadies the plank", "seconds": seconds,
                                     "resolution": "720p", "last_image_url": last, "seed": None}}


def single_list(**kw):
    sl = {"version": 1, "title": "Build together", "layout": "single", "seconds_per_clip_max": 5,
          "shots": [{"id": "b1", "panels": [panel(5, reuse="https://cdn.test/accepted.png")], "caption": "Day one"}],
          "music": {"track_id": None}, "end_card": {"style": "channel"}}
    sl.update(kw)
    return sl


def stack_list():
    return {"version": 1, "title": "Build together", "layout": "stack2", "seconds_per_clip_max": 5,
            "shots": [{"id": "b1", "stacked_keyframe": False, "caption": "Day one",
                       "panels": [panel(2), panel(2, reuse="https://cdn.test/accepted.png")]},
                      {"id": "b2", "stacked_keyframe": True, "caption": "", "panels": [panel(2)]}],
            "music": {"track_id": None}, "end_card": {"style": "channel"}}


class SchemaAndPriceTests(unittest.TestCase):
    """Pure data: no database, no ffmpeg."""

    def setUp(self):
        self.env = {k: os.environ.get(k) for k in ("ODD_ENGINE_RUN_CEILING_USD",)}

    def tearDown(self):
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def flags(self, sl):
        from oddstudio import ai_shots as A
        return [f["where"] + ": " + f["message"] for f in A.validate(sl)]

    def test_valid_lists_have_no_flags(self):
        self.assertEqual(self.flags(single_list()), [])
        self.assertEqual(self.flags(stack_list()), [])

    def test_every_rule_is_a_flag_not_a_guess(self):
        cases = []
        sl = single_list(); sl["extra"] = 1; cases.append((sl, "unknown field 'extra'"))
        sl = single_list(version=2); cases.append((sl, "version must be 1"))
        sl = single_list(layout="grid"); cases.append((sl, "layout must be one of"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5, refs=()); cases.append((sl, "give 1 to 10 reference"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5, refs=[SHEET] * 11); cases.append((sl, "give 1 to 10 reference"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["seconds"] = 1; cases.append((sl, "whole number from 2 to 30"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["seconds"] = 31; cases.append((sl, "whole number from 2 to 30"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["seconds"] = 2.5; cases.append((sl, "whole number from 2 to 30"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["seconds"] = 6; cases.append((sl, "longer than seconds_per_clip_max"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["resolution"] = "4k"; cases.append((sl, "clip resolution must be"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5); sl["shots"][0]["panels"][0]["keyframe"]["resolution"] = "2k"
        cases.append((sl, "keyframe resolution must be 1k or 1.5k"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["generate_audio"] = True; cases.append((sl, "unknown field 'generate_audio'"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5); del sl["shots"][0]["panels"][0]["keyframe"]["prompt"]
        cases.append((sl, "keyframe prompt is missing"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["prompt"] = " "; cases.append((sl, "clip prompt is missing"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5, refs=["ftp://x/a.png"]); cases.append((sl, "must be an https link"))
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5, reuse="http://x/a.png"); cases.append((sl, "reuse_url must be an https"))
        sl = single_list(); sl["shots"][0]["panels"][0]["clip"]["last_image_url"] = "x.png"; cases.append((sl, "last_image_url must be"))
        sl = single_list(); sl["shots"].append(copy.deepcopy(sl["shots"][0])); cases.append((sl, "used twice"))
        sl = single_list(); sl["shots"][0]["panels"].append(panel(5)); cases.append((sl, "single layout needs exactly 1 panel"))
        sl = stack_list(); sl["shots"][0]["panels"].pop(); cases.append((sl, "stack2 layout needs exactly 2 panel"))
        sl = stack_list(); sl["shots"][1]["panels"].append(panel(2)); cases.append((sl, "stacked keyframe has exactly 1 panel"))
        sl = single_list(); sl["shots"][0]["stacked_keyframe"] = True; cases.append((sl, "only applies to the stack2 layout"))
        sl = stack_list(); sl["shots"][0]["panels"][1]["clip"]["seconds"] = 3; cases.append((sl, "same clip seconds"))
        sl = single_list(end_card={"style": "fancy"}); cases.append((sl, "end card style must be"))
        sl = single_list(music={"track_id": "x"}); cases.append((sl, "track_id must be"))
        sl = single_list(shots=[]); cases.append((sl, "add at least one shot"))
        for sl, want in cases:
            got = self.flags(sl)
            self.assertTrue(any(want in g for g in got), f"expected {want!r} in {got}")

    def test_prices(self):
        from oddstudio import ai_shots as A
        self.assertAlmostEqual(A.estimate_shot_list(single_list())["usd"], 0.50)       # reused keyframe + 5 s 720p
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(5)
        est = A.estimate_shot_list(sl)
        self.assertAlmostEqual(est["usd"], 0.536)                                       # 2-ref keyframe + clip
        self.assertEqual((est["keyframes_usd"], est["clips_usd"]), (0.036, 0.5))
        self.assertIn("about 10% lower", est["text"])
        two = single_list(layout="stack2"); two["shots"][0]["panels"] = [panel(5), panel(5)]
        self.assertAlmostEqual(A.estimate_shot_list(two)["usd"], 1.072)                 # two panels, two of each
        st = single_list(layout="stack2"); st["shots"][0]["panels"] = [panel(5)]; st["shots"][0]["stacked_keyframe"] = True
        self.assertAlmostEqual(A.estimate_shot_list(st)["usd"], 0.536)                  # one stacked keyframe, one clip
        self.assertEqual([i["panel"] for i in A.estimate_shot_list(st)["items"]], [-1, -1])
        self.assertEqual(A.plan(st)[0]["request"]["aspect_ratio"], "9:16")
        self.assertEqual(A.plan(two)[0]["request"]["aspect_ratio"], "1:1")
        with self.assertRaisesRegex(ValueError, "problems"):
            A.estimate_shot_list(single_list(version=3))

    def test_run_ceiling_marks_an_over_budget_list(self):
        from oddstudio import ai_shots as A
        os.environ["ODD_ENGINE_RUN_CEILING_USD"] = "1"
        sl = single_list(layout="stack2"); sl["shots"][0]["panels"] = [panel(5), panel(5)]
        est = A.estimate_shot_list(sl)
        self.assertTrue(est["over_ceiling"])
        self.assertEqual(est["ceiling_usd"], 1.0)


def make_png(dst: Path, size=(512, 512), colour=(200, 180, 150)):
    from PIL import Image
    Image.new("RGB", size, colour).save(dst)


def make_clip(dst: Path, seconds: int, aspect: str):
    w, h = {"9:16": (360, 640), "1:1": (480, 480)}[aspect]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x2040a0:s={w}x{h}:d={seconds}:r=24",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dst)], check=True)


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "default=nw=1", str(path)], capture_output=True, text=True, check=True).stdout
    d = {"streams": re.findall(r"codec_type=(\w+)", out), "duration": float(re.search(r"duration=([\d.]+)", out).group(1))}
    m = re.search(r"width=(\d+)\s+height=(\d+)", out)
    d["size"] = (int(m.group(1)), int(m.group(2))) if m else None
    return d


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class RunTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ("WAVESPEED_API_KEY", "ODD_ENGINES_ENABLED", "ODD_ENGINE_RUN_CEILING_USD")}
        os.environ["WAVESPEED_API_KEY"] = "test-key"
        os.environ["ODD_ENGINES_ENABLED"] = f"{KF},{CLIP}"
        self.env = Env().login()
        self.c = self.env.client
        from oddstudio import ai_shots_job as J, wavespeed
        self.calls, self.resumed, self.fetched = [], [], []
        self.fail_clips = False
        wavespeed.set_test_upload(lambda p: f"https://up.test/{p.name}")
        wavespeed.set_test_run(self.fake_run)
        wavespeed.set_test_resume(self.fake_resume)
        J.set_test_fetch(self.fake_fetch)

    def tearDown(self):
        from oddstudio import ai_shots_job as J, wavespeed
        wavespeed.set_test_upload(None)
        wavespeed.set_test_run(None)
        wavespeed.set_test_resume(None)
        J.set_test_fetch(None)
        self.env.close()
        for k, v in self.saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    # stubs ---------------------------------------------------------------
    def fake_run(self, endpoint, body, out):
        self.calls.append((endpoint, body))
        n = len(self.calls)
        if endpoint.startswith("bytedance/"):
            make_png(Path(out), (576, 1024) if body["aspect_ratio"] == "9:16" else (512, 512))
        else:
            if self.fail_clips:
                raise RuntimeError("WaveSpeed: task failed")
            make_clip(Path(out), body["duration"], body["aspect_ratio"])
        return {"id": f"task{n}", "outputs": [f"https://cdn.test/out{n}"]}

    def fake_resume(self, task_id, out):
        self.resumed.append(task_id)
        make_png(Path(out))
        return {"id": task_id, "outputs": [f"https://cdn.test/{task_id}"]}

    def fake_fetch(self, url, dst):
        self.fetched.append(url)
        make_png(Path(dst))

    # helpers --------------------------------------------------------------
    def create(self, sl):
        r = self.c.post("/api/ai-shots/runs", json={"shot_list": sl})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def approve_and_start(self, sl):
        run = self.create(sl)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{run['id']}/approve", json={"usd": run["estimate_usd"]}).status_code, 200)
        r = self.c.post(f"/api/ai-shots/runs/{run['id']}/start")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def get(self, rid):
        return self.c.get(f"/api/ai-shots/runs/{rid}").json()

    def local(self, key: str) -> Path:
        from oddstudio.storage import storage
        dst = self.env.tmp / "dl" / Path(key).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        return storage().get_to_file(key, dst)

    # tests ----------------------------------------------------------------
    def test_create_shows_flags_or_the_price(self):
        bad = self.create(single_list(version=7))
        self.assertEqual(bad["status"], "draft")
        self.assertIn("version must be 1", bad["flags"][0]["message"])
        self.assertEqual(bad["status_text"], "Waiting for you: fix the shot list")
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{bad['id']}/approve", json={"usd": 0}).status_code, 422)
        good = self.create(single_list())
        self.assertEqual((good["status"], good["estimate_usd"]), ("estimated", 0.5))
        self.assertEqual(good["status_text"], "Waiting for you: approve $0.50")
        long = single_list(); long["shots"][0]["caption"] = "a caption far too long to fit on one line of the pill " * 2
        self.assertIn("too long", self.create(long)["flags"][0]["message"])
        missing = self.create(single_list(music={"track_id": 999}))
        self.assertIn("not in the Music library", missing["flags"][0]["message"])

    def test_approval_gate(self):
        run = self.create(single_list())
        rid = run["id"]
        self.assertIn("approve the price first", self.c.post(f"/api/ai-shots/runs/{rid}/start").json()["detail"].lower())
        r = self.c.post(f"/api/ai-shots/runs/{rid}/approve", json={"usd": 0.45})
        self.assertEqual(r.status_code, 409)
        self.assertIn("the price is $0.500", r.json()["detail"])
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/approve", json={"usd": 0.5}).status_code, 200)
        edited = single_list(); edited["shots"][0]["caption"] = "Day two"
        self.assertEqual(self.c.put(f"/api/ai-shots/runs/{rid}/shot-list", json={"shot_list": edited}).status_code, 200)
        after = self.get(rid)
        self.assertFalse(after["approved"])                                          # the edit voided the approval
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/start").status_code, 409)
        self.assertEqual(self.env.run_jobs(), [])
        self.assertEqual(self.calls, [])
        # a stale approval stored directly (hash of the old list) is refused by the job as well
        from oddstudio.db import new_session
        from oddstudio.models import AiShotRun
        from oddstudio.queue import enqueue
        with new_session() as s:
            row = s.get(AiShotRun, rid)
            row.approved_usd, row.approved_hash, row.approved_at = 0.5, "0" * 64, row.created_at
            enqueue(s, "ai_shots_render", payload={"run_id": rid, "phase": "keyframes"})
            s.commit()
        ran = self.env.run_jobs()
        self.assertEqual(ran[0][1], "failed")
        self.assertIn("changed after the approval", ran[0][2])
        self.assertEqual(self.calls, [])

    def test_run_ceiling_blocks_approval(self):
        os.environ["ODD_ENGINE_RUN_CEILING_USD"] = "0.4"
        run = self.create(single_list())
        r = self.c.post(f"/api/ai-shots/runs/{run['id']}/approve", json={"usd": 0.5})
        self.assertEqual(r.status_code, 422)
        self.assertIn("above the per-run limit", r.json()["detail"])

    def test_tools_off_refuses_with_the_plain_message(self):
        os.environ["ODD_ENGINES_ENABLED"] = ""
        run = self.create(single_list())
        self.assertTrue(run["tools_off"])
        self.c.post(f"/api/ai-shots/runs/{run['id']}/approve", json={"usd": 0.5})
        r = self.c.post(f"/api/ai-shots/runs/{run['id']}/start")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["detail"], "This needs the picture and clip tools switched on. That's a server setting: "
                                             "ask for them to be enabled.")
        self.assertEqual(self.calls, [])

    def test_resume_a_stored_task_never_resubmits(self):
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(2)
        run = self.create(sl)
        rid = run["id"]
        self.c.post(f"/api/ai-shots/runs/{rid}/approve", json={"usd": run["estimate_usd"]})
        from oddstudio import ai_shots_job as J
        from oddstudio.db import new_session
        from oddstudio.models import AiShotRun
        with new_session() as s:                       # the worker had sent the keyframe, stored its id, then stopped
            row = s.get(AiShotRun, rid)
            kf = J.ensure_steps(s, row)[0]
            kf.status, kf.prediction_id = "submitted", "task-before-restart"
            s.commit()
        self.c.post(f"/api/ai-shots/runs/{rid}/start")
        self.env.run_jobs()
        self.assertEqual(self.resumed, ["task-before-restart"])
        self.assertEqual(self.calls, [])                # nothing submitted again
        v = self.get(rid)
        self.assertEqual((v["status"], v["steps"][0]["status"]), ("keyframes_ready", "done"))

    def test_approval_changed_while_a_job_runs_stops_the_next_send(self):
        run = self.create(stack_list())
        rid = run["id"]
        self.c.post(f"/api/ai-shots/runs/{rid}/approve", json={"usd": run["estimate_usd"]})
        from oddstudio.db import new_session
        from oddstudio.models import AiShotRun
        real = self.fake_run

        def revoke_after_first(endpoint, body, out):          # the approval is withdrawn in the database mid-job
            r = real(endpoint, body, out)
            with new_session() as s:
                row = s.get(AiShotRun, rid)
                row.approved_at, row.approved_usd = None, None
                s.commit()
            return r
        from oddstudio import wavespeed
        wavespeed.set_test_run(revoke_after_first)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/start").status_code, 200)
        self.env.run_jobs()
        self.assertEqual(len(self.calls), 1)                  # the second paid keyframe was never sent
        v = self.get(rid)
        self.assertEqual(v["status"], "failed")
        self.assertIn("approve the price first", v["error"])
        self.assertIn("not sent", v["error"])

    def test_failed_clip_is_not_retried_by_itself(self):
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(2)
        run = self.approve_and_start(sl)
        rid = run["id"]
        self.env.run_jobs()
        self.assertEqual(self.get(rid)["status"], "keyframes_ready")
        self.fail_clips = True
        self.c.post(f"/api/ai-shots/runs/{rid}/continue")
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "failed")
        self.assertIn("Retry it ($0.20)", v["error"])
        n = len(self.calls)
        self.c.post(f"/api/ai-shots/runs/{rid}/start")          # start again: the failed clip still needs its own approval
        self.env.run_jobs()
        self.assertEqual(len(self.calls), n)
        self.assertEqual(self.get(rid)["status"], "failed")
        clip = [s for s in self.get(rid)["steps"] if s["kind"] == "clip"][0]
        price = self.c.get(f"/api/ai-shots/runs/{rid}/steps/{clip['id']}/retry").json()
        self.assertEqual(price["usd"], 0.2)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/steps/{clip['id']}/retry", json={"usd": 0.1}).status_code, 409)
        self.fail_clips = False
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/steps/{clip['id']}/retry", json={"usd": 0.2}).status_code, 200)
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "ready")
        self.assertEqual([s["tries"] for s in v["steps"] if s["kind"] == "clip"], [2])

    def test_remake_a_picture_before_continue_needs_its_price(self):
        sl = single_list(); sl["shots"][0]["panels"][0] = panel(2)
        rid = self.approve_and_start(sl)["id"]
        self.env.run_jobs()
        kf = self.get(rid)["steps"][0]
        self.assertEqual(self.c.get(f"/api/ai-shots/runs/{rid}/steps/{kf['id']}/retry").json()["usd"], 0.036)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/steps/{kf['id']}/retry", json={"usd": 0}).status_code, 409)
        r = self.c.post(f"/api/ai-shots/runs/{rid}/steps/{kf['id']}/retry", json={"usd": 0.036, "prompt": "level brows, small flat mouth"})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.calls[1][1]["prompt"], "level brows, small flat mouth")
        self.assertEqual(self.get(rid)["status"], "keyframes_ready")   # back to waiting: Continue is still the owner's

    def test_end_to_end_two_panels_and_stacked(self):
        from oddstudio import engines as E
        from oddstudio.config import get_settings
        from oddstudio.db import new_session
        from oddstudio.models import MusicTrack, now
        from oddstudio.storage import storage
        tone = self.env.tmp / "tone.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=20", str(tone)], check=True)
        storage().put_file("music/tone.mp3", tone, "audio/mpeg")
        with new_session() as s:
            t = MusicTrack(title="Tone", source="owned", licence_url="https://licence.test/tone", platforms=["youtube"],
                           moods=["calm"], storage_key="music/tone.mp3", duration=20.0, loudness={"short_term": [-20.0] * 21},
                           created_at=now(), updated_at=now())
            s.add(t)
            s.commit()
            tid = t.id
        sl = stack_list(); sl["music"] = {"track_id": tid}
        run = self.approve_and_start(sl)
        rid = run["id"]
        self.assertAlmostEqual(run["estimate_usd"], 0.036 + 0.2 + 0.2 + 0.036 + 0.2)
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "keyframes_ready")
        self.assertEqual([c[0] for c in self.calls], ["bytedance/seedream-v5.5/edit"] * 2)   # 2 made, 1 reused, no clip yet
        self.assertIn("https://cdn.test/accepted.png", self.fetched)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/final-approve").status_code, 409)
        self.c.post(f"/api/ai-shots/runs/{rid}/continue")
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "ready", v["error"])
        clips = [b for e, b in self.calls if e == "alibaba/wan-3.0/image-to-video"]
        self.assertEqual(len(clips), 3)
        self.assertTrue(all(b["generate_audio"] is False for b in clips))
        self.assertEqual(sorted(b["aspect_ratio"] for b in clips), ["1:1", "1:1", "9:16"])
        with new_session() as s:
            from oddstudio.models import AiShotRun
            row = s.get(AiShotRun, rid)
            prev = self.local(row.preview_key)
        p = probe(prev)
        self.assertEqual(p["size"], (1080, 1920))
        self.assertAlmostEqual(p["duration"], 2 + 2 + 2, delta=0.15)                    # two shots + the end card
        self.assertNotIn("audio", p["streams"])
        # the caption is burned in on shot 1 (white pill over the blue clip), not on shot 2
        def white_rows(t):
            png = self.env.tmp / f"f{t}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(prev), "-frames:v", "1", str(png)], check=True)
            from PIL import Image
            with Image.open(png) as im:
                band = im.convert("RGB").crop((0, int(1920 * 0.80) - 130, 1080, int(1920 * 0.80))).tobytes()
            return sum(1 for i in range(0, len(band), 3) if min(band[i:i + 3]) > 230)
        self.assertGreater(white_rows(1.0), 5000)
        self.assertLess(white_rows(3.0), 100)
        # every paid step is in the generation records
        recs = [r for r in E.read_records(Path(get_settings().work_dir) / "engine-records") if r["status"] == "done"]
        self.assertEqual(sorted(r["engine"] for r in recs), sorted([KF, KF, CLIP, CLIP, CLIP]))
        self.assertTrue(all(r["estimated_usd"] > 0 and r["params"]["prompt"] for r in recs))
        # final approval -> export with music, thumbnail and caption
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/export").status_code, 409)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/final-approve").status_code, 200)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/export").status_code, 200)
        ran = self.env.run_jobs()
        self.assertEqual(ran[-1][:2], ("ai_shots_export", "succeeded"), ran)
        v = self.get(rid)
        self.assertEqual((v["status"], v["status_text"]), ("exported", "Ready to post"))
        with new_session() as s:
            row = s.get(AiShotRun, rid)
            final, thumb = self.local(row.final_key), self.local(row.thumbnail_key)
            from oddstudio.models import MusicUsage
            self.assertEqual([(u.track_id, u.short_id) for u in s.query(MusicUsage)], [(tid, -rid)])
        f = probe(final)
        self.assertEqual((f["size"], "audio" in f["streams"]), ((1080, 1920), True))
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(final), "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True)
        lufs = float(re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)[-1])
        self.assertAlmostEqual(lufs, -15.0, delta=2.0)
        from PIL import Image
        with Image.open(thumb) as im:
            self.assertEqual(im.size, (1080, 1920))
        self.assertIn("Build together", v["caption"])
        self.assertEqual(self.c.get(f"/api/ai-shots/runs/{rid}/files/final", follow_redirects=False).status_code, 307)

    def test_archive_and_soft_delete(self):
        rid = self.create(single_list())["id"]
        self.c.post(f"/api/ai-shots/runs/{rid}/archive")
        self.assertEqual([r["id"] for r in self.c.get("/api/ai-shots/runs").json()], [])
        self.assertEqual([r["id"] for r in self.c.get("/api/ai-shots/runs?archived=1").json()], [rid])
        self.c.delete(f"/api/ai-shots/runs/{rid}")
        self.assertEqual(self.c.get(f"/api/ai-shots/runs/{rid}").status_code, 404)
        from oddstudio.db import new_session
        from oddstudio.models import AiShotRun
        with new_session() as s:
            self.assertIsNotNone(s.get(AiShotRun, rid))                                # hidden, never removed


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class ThumbnailRefactorTests(unittest.TestCase):
    def test_draw_hook_matches_the_old_thumbnail_drawing(self):
        """thumbnail() = frame + draw_hook(): the same pixels as drawing the hook onto the frame directly."""
        from oddstudio.code_engine.render import load_scene
        from oddstudio.code_engine.scene import draw_hook, frame, thumbnail
        sc = load_scene({"story": "video1_perfectionist"})
        a = bytes(thumbnail(sc, sc["seconds"] - 2.0, "Perfect is the enemy").get_data())
        b = bytes(draw_hook(frame(sc, sc["seconds"] - 2.0), "Perfect is the enemy").get_data())
        self.assertEqual(a, b)
        self.assertEqual(bytes(thumbnail(sc, 1.0, "").get_data()), bytes(frame(sc, 1.0).get_data()))


if __name__ == "__main__":
    unittest.main()
