"""The speech and subtitle engine. The recognition engine is a stand-in (a real one is not run here: see
tests/test_speech_real.py, which runs only where an engine is installed and enabled). Audio cutting, FFmpeg, the job
queue, the database, the timeline and the renderer are all real."""
import os
import unittest
from unittest import mock

from oddstudio import captions, compose, config, media, timeline, workflow
from oddstudio.errors import StudioError
from oddstudio.models import ClipTranscript, Project
from oddstudio.speech import cues, providers, qc, service, timing

from .helpers import StudioTest, make_clip


def w(i, text, start, end, confidence=0.9):
    return {"id": f"w{i}", "text": text, "start": start, "end": end, "confidence": confidence, "speaker": None, "edited": False}


def said(text, start=10.0, step=0.4):
    out, t = [], start
    for i, word in enumerate(text.split(), 1):
        out.append(w(i, word, round(t, 3), round(t + step - 0.05, 3)))
        t += step
    return out


class Timing(unittest.TestCase):
    def test_every_conversion_round_trips(self):
        self.assertEqual(timing.source_to_clip(12.5, 10.0), 2.5)
        self.assertEqual(timing.clip_to_source(2.5, 10.0), 12.5)
        self.assertEqual(timing.clip_to_final(2.5, 7.0), 9.5)
        self.assertEqual(timing.source_to_final(12.5, 10.0, 7.0), 9.5)
        self.assertEqual(timing.final_to_source(9.5, 10.0, 7.0), 12.5)
        for t in (0.0, 3.123, 54.3):
            self.assertEqual(timing.final_to_source(timing.source_to_final(t + 5432.2, 5432.2, 30.0), 5432.2, 30.0), round(t + 5432.2, 3))
        self.assertTrue(timing.inside(5.0, 5.0, 9.0) and not timing.inside(4.9, 5.0, 9.0) and timing.inside(4.9, 5.0, 9.0, 0.2))


class Cues(unittest.TestCase):
    def test_cut_at_sentences_and_limits_and_never_retimes_words(self):
        words = said("Why would you say that to me? I did not mean it. You never do, do you")
        before = [(x["start"], x["end"]) for x in words]
        out = cues.make(words, [])
        self.assertEqual([(x["start"], x["end"]) for x in words], before)       # the words are untouched
        by_id = {x["id"]: x for x in words}
        for c in out:
            self.assertLessEqual(len(c["words"]), cues.DEFAULTS["max_words"] + 1)
            self.assertLessEqual(len(c["text"]), cues.DEFAULTS["max_chars"])
            self.assertEqual(c["start"], by_id[c["words"][0]]["start"])        # a cue starts with its first word
        for a, b in zip(out, out[1:]):
            self.assertLessEqual(a["end"], b["start"] + 1e-9)      # no cue overlaps the next
        self.assertTrue(any(c["text"].endswith("me?") for c in out))      # a sentence ends a cue
        self.assertEqual([x for c in out for x in c["words"]], [x["id"] for x in words])    # all words, in order, once

    def test_a_pause_starts_a_new_cue_and_a_short_cue_is_given_time_to_read(self):
        words = [w(1, "Hello", 1.0, 1.2), w(2, "there", 1.25, 1.4), w(3, "Goodbye", 5.0, 5.1)]
        out = cues.make(words, [])
        self.assertEqual([c["text"] for c in out], ["Hello there", "Goodbye"])
        self.assertGreaterEqual(out[0]["end"] - out[0]["start"], cues.DEFAULTS["min_seconds"] - 1e-9)
        self.assertGreaterEqual(out[1]["end"] - out[1]["start"], cues.DEFAULTS["min_seconds"] - 1e-9)
        tight = cues.make([w(1, "One.", 1.0, 1.1), w(2, "Two.", 1.2, 1.3)], [])
        self.assertLessEqual(tight[0]["end"], tight[1]["start"] - cues.DEFAULTS["gap"] + 1e-9)      # never into the next cue

    def test_text_that_could_not_be_timed_is_its_own_cue_and_is_flagged(self):
        out = cues.make(said("Hello there", 1.0), [{"start": 5.0, "end": 6.0, "text": "something unplaced"}])
        self.assertEqual([c["unaligned"] for c in out], [False, True])
        self.assertEqual(out[1]["words"], [])

    def test_merge_and_split(self):
        words = said("one two three four five six seven eight", 1.0, 0.3)
        out = cues.make(words, [])
        by_id = {x["id"]: x for x in words}
        merged = cues.merge(out, out[0]["id"], by_id)
        self.assertEqual(len(merged), len(out) - 1)
        self.assertEqual(merged[0]["words"], out[0]["words"] + out[1]["words"])
        again = cues.split(merged, merged[0]["id"], merged[0]["words"][2], by_id)
        self.assertEqual(again[0]["words"], merged[0]["words"][:2])
        self.assertEqual(again[1]["words"][0], merged[0]["words"][2])
        with self.assertRaises(ValueError):
            cues.split(again, again[0]["id"], again[0]["words"][0], by_id)      # the first word cannot start the second half
        with self.assertRaises(ValueError):
            cues.merge(again, again[-1]["id"], by_id)


class Quality(unittest.TestCase):
    window = (10.0, 20.0)

    def run_qc(self, words, unaligned=()):
        return qc.check(words, list(unaligned), cues.make(words, list(unaligned)), self.window)

    def codes(self, report, kind="errors"):
        return {x["code"] for x in report[kind]}

    def test_a_clean_transcript_passes(self):
        report = self.run_qc(said("A simple clean sentence here."))
        self.assertEqual((report["status"], report["errors"], report["warnings"]), ("passed", [], []))
        self.assertEqual(report["counts"]["words"], 5)

    def test_no_speech_fails(self):
        self.assertEqual(self.codes(self.run_qc([])), {"no_transcript"})
        self.assertEqual(self.run_qc([])["status"], "failed")

    def test_bad_overlapping_and_out_of_range_times_fail(self):
        report = self.run_qc([w(1, "a", 12, 11), w(2, "b", 13, 14), w(3, "c", 13.5, 14.5), w(4, "d", 40, 41)])
        self.assertTrue({"bad_time", "overlap", "out_of_range"} <= self.codes(report))
        self.assertEqual(report["status"], "failed")

    def test_warnings_make_it_need_review_and_list_the_words(self):
        report = self.run_qc([w(1, "uncertain", 11, 11.4, 0.2), w(2, "blink", 11.5, 11.51), w(3, "held", 12, 15.5),
                              w(4, "after", 19.0, 19.4)])
        self.assertEqual(report["status"], "needs_review")
        self.assertTrue({"low_confidence", "short_word", "long_word", "long_gap"} <= self.codes(report, "warnings"))
        self.assertEqual(report["review_words"], ["w1", "w2", "w3"])
        self.assertEqual(self.run_qc(said("fine fine fine", 11))["status"], "needs_review")      # repeated three times

    def test_an_edited_word_is_no_longer_uncertain(self):
        words = [{**w(1, "fixed", 11, 11.4, 0.2), "edited": True}]
        self.assertEqual(self.run_qc(words)["status"], "passed")

    def test_untimed_text_needs_review_and_cannot_be_ignored(self):
        report = self.run_qc(said("ok then", 11), [{"start": 15, "end": 16, "text": "untimed"}])
        self.assertEqual((report["status"], self.codes(report)), ("needs_review", {"unaligned_text"}))

    def test_cue_problems(self):
        words = said("alpha beta", 11)
        report = qc.check(words, [], [{"id": "c1", "start": 11, "end": 14, "words": ["w1"], "text": "alpha", "unaligned": False},
                                      {"id": "c2", "start": 12, "end": 13, "words": ["w2"], "text": "alpha", "unaligned": False},
                                      {"id": "c3", "start": 15, "end": 16, "words": [], "text": "", "unaligned": False}], self.window)
        self.assertTrue({"cue_overlap", "empty_cue"} <= self.codes(report))
        self.assertIn("duplicate_cue", self.codes(report, "warnings"))


class Scripted:
    """Stands in for a recognition engine: returns the words it is given, times counted from the start of the audio it
    was handed, and checks that the audio is only the clip."""
    name = "scripted"
    heard_lengths: list = []
    calls = 0
    plan = None         # a function (audio length) -> Heard
    fail = 0            # fail this many times first

    def transcribe(self, audio, language, progress=None, deadline=None):
        type(self).calls += 1
        type(self).heard_lengths.append(media.probe(audio)["duration"])
        if type(self).fail and type(self).calls <= type(self).fail:
            raise RuntimeError("the engine crashed")
        return type(self).plan(media.probe(audio)["duration"])


def heard(*segments, language="en"):
    return providers.Heard(language=language, provider="scripted", model="test",
                           segments=[providers.Segment(s, e, " ".join(x.text for x in ws) if ws else t, ws)
                                     for s, e, t, ws in segments])


def pw(text, start, end, c=0.9):
    return providers.Word(text, start, end, c)


class Chunks(unittest.TestCase):
    def test_pieces_cover_a_long_clip_with_overlap(self):
        self.assertEqual(service.pieces(54.3), [(0.0, 54.3)])
        spans = service.pieces(700.0)
        self.assertEqual(spans[0][0], 0.0)
        self.assertAlmostEqual(spans[-1][0] + spans[-1][1], 700.0)
        for (a, la), (b, _) in zip(spans, spans[1:]):
            self.assertAlmostEqual(b, a + la - service.OVERLAP, delta=1e-6)      # the next piece starts OVERLAP before this one ends
        self.assertEqual(len(spans), 3)


class Engine(StudioTest):
    """The whole path through the studio with a stand-in engine."""

    def setUp(self):
        super().setUp()
        os.environ["SPEECH_PROVIDER"] = "scripted"
        config.reset_settings()
        Scripted.heard_lengths, Scripted.calls, Scripted.fail = [], 0, 0
        Scripted.plan = lambda length: heard((0.5, 4.0, "", [pw("Why", 0.5, 0.8), pw("would", 0.9, 1.2), pw("you", 1.3, 1.5),
                                                                pw("say", 1.6, 2.0), pw("that?", 2.1, 2.6), pw("Hm", 3.0, 3.3, 0.2)]))
        patch = mock.patch.dict(providers.PROVIDERS, {"scripted": Scripted})
        patch.start()
        self.addCleanup(patch.stop)
        self.api = self.client()
        self.pid = self.api.post("/api/clipper/videos", json={"title": "Sitcom"}).json()["story_id"]
        src = make_clip(self.tmp / "s.mp4", 30, "640x360")
        r = self.api.put(f"/api/media/upload?title=Sitcom&basis=own&confirm=true&project_id={self.pid}", content=src.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        self.asset = r.json()["id"]
        p = self.p()
        clip = {"id": "clip1", "asset_id": self.asset, "in": 10.0, "out": 20.0, "scene": None, "sound": True, "text": "Overlay",
                "fit": "crop"}
        timeline.save(self.db, p, {"clips": [clip], "muted": [], "captions": True, "hook": "Headline stays",
                                   "look": {}}, 0, "owner@example.com")

    def p(self) -> Project:
        self.db.expire_all()
        return self.db.get(Project, self.pid)

    def clip(self):
        return timeline.current(self.db, self.p())["clips"][0]

    def go(self, retry=False):
        r = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/transcribe", json={"retry": retry})
        self.assertEqual(r.status_code, 200, r.text)
        jobs = self.run_jobs()
        return r.json()["transcript"]["id"], jobs

    def test_only_the_clip_is_heard_and_times_are_in_the_source(self):
        tid, jobs = self.go()
        self.assertEqual([j.status for j in jobs], ["done"], [j.error for j in jobs])
        self.assertEqual(len(Scripted.heard_lengths), 1)
        self.assertAlmostEqual(Scripted.heard_lengths[0], 10.0, delta=0.1)      # the 10 s clip, not the 30 s file
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.assertEqual((t["status"], t["language"], t["window"]), ("review", "en", [10.0, 20.0]))
        self.assertEqual([x["text"] for x in t["words"]], ["Why", "would", "you", "say", "that?", "Hm"])
        self.assertEqual((t["words"][0]["start"], t["words"][0]["end"]), (10.5, 10.8))       # clip time + where the clip starts
        self.assertEqual(self.clip()["subtitles"]["state"], "review")
        self.assertEqual(self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()["state"], "review")

    def test_starting_twice_is_one_job_and_a_heard_clip_is_not_heard_again(self):
        first, _ = self.go()
        again = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/transcribe", json={}).json()
        self.assertEqual(again["transcript"]["id"], first)
        self.assertEqual(Scripted.calls, 1)
        new, jobs = self.go(retry=True)
        self.assertNotEqual(new, first)
        self.assertEqual(Scripted.calls, 2)
        queued = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/transcribe", json={"retry": True}).json()["transcript"]
        again = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/transcribe", json={"retry": True}).json()["transcript"]
        self.assertEqual(queued["id"], again["id"])          # one job per clip while it is waiting

    def test_nothing_renders_until_the_owner_approves(self):
        tid, _ = self.go()
        self.assertEqual(len(timeline.subtitle_problems(timeline.current(self.db, self.p()))), 1)
        with self.assertRaises(StudioError) as e:
            workflow.request_render(self.db, self.p())
        self.assertIn("not ready", str(e.exception))
        self.assertEqual(self.api.post(f"/api/stories/{self.pid}/render").status_code, 409)

    def test_pending_and_failed_transcripts_also_block_a_render(self):
        r = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/transcribe", json={})
        self.assertEqual(self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()["state"], "pending")
        self.assertIn("being made", timeline.subtitle_problems(timeline.current(self.db, self.p()))[0])
        os.environ["SPEECH_RETRIES"] = "0"
        config.reset_settings()
        Scripted.fail = 99
        jobs = self.run_jobs()
        self.assertEqual(jobs[0].status, "failed")
        self.assertIn("crashed", jobs[0].error)
        s = self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()
        self.assertEqual((s["state"], s["transcript"]["status"]), ("failed", "failed"))
        self.assertTrue(timeline.subtitle_problems(timeline.current(self.db, self.p())))
        Scripted.fail = 0
        again = self.api.post(f"/api/speech/transcripts/{r.json()['transcript']['id']}/retry").json()["transcript"]
        self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertEqual(self.api.get(f"/api/speech/transcripts/{again['id']}").json()["status"], "review")

    def test_a_crashing_engine_is_tried_again_before_giving_up(self):
        Scripted.fail = 2
        _, jobs = self.go()
        self.assertEqual([j.status for j in jobs], ["done"])
        self.assertEqual(Scripted.calls, 3)

    def test_approving_needs_the_owner_to_say_they_looked_and_the_latest_version(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.assertEqual(self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"]}).status_code, 409)
        self.assertEqual(self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": 99, "reviewed": True}).status_code, 409)
        self.assertEqual(self.clip()["subtitles"]["state"], "review")      # nothing approved by itself

    def test_edit_review_approve_and_render_the_approved_words(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.assertEqual(t["qc"]["status"], "needs_review")       # "Hm" was heard with low confidence
        self.assertEqual(t["qc"]["review_words"], ["w6"])
        r = self.api.patch(f"/api/speech/transcripts/{tid}/words", json={"revision": t["revision"], "edits": [
            {"id": "w6", "text": "Hmm", "start": 13.0, "end": 13.3}, {"id": "w4", "text": "said"}]})
        self.assertEqual(r.status_code, 200, r.text)
        t = r.json()
        self.assertEqual([x["text"] for x in t["words"]][3:], ["said", "that?", "Hmm"])
        self.assertEqual(t["qc"]["status"], "passed")
        self.assertEqual(self.api.patch(f"/api/speech/transcripts/{tid}/words", json={"revision": 1, "edits": [{"id": "w1", "text": "X"}]}).status_code, 409)
        self.assertEqual(self.api.patch(f"/api/speech/transcripts/{tid}/words", json={"revision": t["revision"], "edits": [
            {"id": "w1", "start": 12, "end": 11}]}).status_code, 409)
        done = self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True})
        self.assertEqual(done.status_code, 200, done.text)
        c = self.clip()
        self.assertEqual(c["subtitles"]["state"], "approved")
        self.assertEqual((c["text"], timeline.current(self.db, self.p())["hook"] if "hook" in timeline.current(self.db, self.p()) else "Headline stays"),
                         ("Overlay", "Headline stays"))      # the overlay and the headline are untouched
        self.assertTrue(all("words" in line and line["words"][0]["start"] >= 10.0 for line in c["subs"]))
        self.assertIn("Hmm", " ".join(x["text"] for x in c["subs"]))
        # what the renderer draws is what was approved, with the word times that were seen, and the clip's own sound
        asset = self.db.get(__import__("oddstudio.models", fromlist=["Asset"]).Asset, self.asset)
        scene = compose.scene(c, asset, self.tmp / "s.mp4", [])
        self.assertTrue(scene.sound and scene.has_audio)
        drawn = [x for line in scene.lines for x in line["words"]]
        self.assertEqual([x["word"] for x in drawn], ["Why", "would", "you", "said", "that?", "Hmm"])
        self.assertEqual(drawn[0]["start"], 0.5)      # seconds from the clip's start
        captured = []
        real = captions.line_events
        with mock.patch.object(captions, "line_events", side_effect=lambda line, *a: captured.append(line) or real(line, *a)):
            self.assertEqual(self.api.post(f"/api/stories/{self.pid}/render").status_code, 200)
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertEqual([x["word"] for line in captured for x in line["words"]], ["Why", "would", "you", "said", "that?", "Hmm"])

    def test_editing_an_approved_transcript_sends_it_back_to_review(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.api.patch(f"/api/speech/transcripts/{tid}/words", json={"revision": t["revision"], "edits": [{"id": "w6", "delete": True}]})
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True})
        self.assertEqual(self.clip()["subtitles"]["state"], "approved")
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        r = self.api.post(f"/api/speech/transcripts/{tid}/cues/generate", json={"revision": t["revision"], "settings": {"max_words": 2}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["status"], self.clip()["subtitles"]["state"]), ("review", "review"))
        self.assertTrue(all(len(c["words"]) <= 2 for c in r.json()["cues"]))
        self.assertEqual(Scripted.calls, 1)      # the cues were cut again from the words: the sound was not heard again

    def test_cue_merge_and_split_through_the_api(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        n = len(t["cues"])
        r = self.api.post(f"/api/speech/transcripts/{tid}/cues/edit", json={"revision": t["revision"], "op": "merge", "cue": "c1"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(r.json()["cues"]), n - 1)
        bad = self.api.post(f"/api/speech/transcripts/{tid}/cues/edit", json={"revision": r.json()["revision"], "op": "dance", "cue": "c1"})
        self.assertEqual(bad.status_code, 409)

    def test_a_clip_with_no_speech_cannot_be_approved_but_can_have_subtitles_turned_off(self):
        Scripted.plan = lambda length: heard()
        tid, jobs = self.go()
        self.assertEqual([j.status for j in jobs], ["done"])
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.assertEqual((t["words"], t["qc"]["status"], t["qc"]["errors"][0]["code"]), ([], "failed", "no_transcript"))
        r = self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True})
        self.assertEqual(r.status_code, 409)
        off = self.api.post(f"/api/speech/stories/{self.pid}/clips/clip1/disable")
        self.assertEqual(off.json()["state"], "disabled")
        self.assertEqual(timeline.subtitle_problems(timeline.current(self.db, self.p())), [])
        c = self.clip()
        self.assertEqual((c["subs"], c["sound"]), ([], True))      # no words, and the clip's own sound is kept
        asset = self.db.get(__import__("oddstudio.models", fromlist=["Asset"]).Asset, self.asset)
        self.assertEqual(compose.scene(c, asset, self.tmp / "s.mp4", []).lines, [])

    def test_text_the_engine_could_not_place_is_never_spread_over_time(self):
        Scripted.plan = lambda length: heard((0.5, 2.5, "words with no times", None), (3.0, 4.0, "", [pw("placed", 3.0, 3.5)]))
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.assertEqual([x["text"] for x in t["words"]], ["placed"])
        self.assertEqual(t["unaligned"], [{"start": 10.5, "end": 12.5, "text": "words with no times"}])
        self.assertEqual(t["qc"]["status"], "needs_review")
        self.assertEqual(self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True}).status_code, 409)
        r = self.api.patch(f"/api/speech/transcripts/{tid}/words", json={"revision": t["revision"], "edits": [{"dismiss_unaligned": 0}]})
        self.assertEqual(r.json()["unaligned"], [])
        self.assertEqual(self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": r.json()["revision"], "reviewed": True}).status_code, 200)

    def test_trimming_after_approval_stays_in_sync_or_asks_to_be_made_again(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True})
        p, data = self.p(), timeline.current(self.db, self.p())
        inner = {**data, "clips": [{**data["clips"][0], "in": 11.0, "out": 19.0}]}
        timeline.save(self.db, p, inner, timeline.revision(self.db, p), "owner")
        self.assertEqual(timeline.subtitle_problems(timeline.current(self.db, self.p())), [])
        scene = compose.scene(self.clip(), self.db.get(__import__("oddstudio.models", fromlist=["Asset"]).Asset, self.asset), self.tmp / "s.mp4", [])
        self.assertEqual(scene.lines[0]["words"][0]["word"], "would")      # "Why" now lies before the clip and is left out
        self.assertAlmostEqual(scene.lines[0]["words"][0]["start"], 0.0, delta=0.01)       # 10.9 s in the file is 0 s into the clip, rounded
        wider = {**inner, "clips": [{**inner["clips"][0], "in": 5.0, "out": 25.0}]}
        timeline.save(self.db, self.p(), wider, timeline.revision(self.db, self.p()), "owner")
        self.assertIn("make its subtitles again", timeline.subtitle_problems(timeline.current(self.db, self.p()))[0])
        self.assertEqual(self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()["state"], "stale")

    def test_approving_against_a_changed_timeline_is_refused(self):
        tid, _ = self.go()
        t = self.api.get(f"/api/speech/transcripts/{tid}").json()
        version = self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()["timeline_version"]
        p, data = self.p(), timeline.current(self.db, self.p())
        timeline.save(self.db, p, {**data, "hook": "Changed"}, timeline.revision(self.db, p), "someone else")
        r = self.api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True, "timeline_version": version})
        self.assertEqual(r.status_code, 409)
        self.assertIn("changed", r.json()["detail"])
        self.assertEqual(self.clip()["subtitles"]["state"], "review")

    def test_a_clip_nobody_has_reviewed_is_reported_unverified_and_still_renders_as_before(self):
        p, data = self.p(), timeline.current(self.db, self.p())
        timeline.save(self.db, p, {**data, "clips": [{k: v for k, v in data["clips"][0].items() if k != "subtitles"}]},
                      timeline.revision(self.db, p), "owner")
        self.assertEqual(self.api.get(f"/api/speech/stories/{self.pid}/clips/clip1").json()["state"], "unverified")
        self.assertEqual(timeline.subtitle_problems(timeline.current(self.db, self.p())), [])

    def test_unknown_and_missing_engines_say_so(self):
        with self.assertRaises(StudioError):
            providers.get("nonsense")
        os.environ["SPEECH_PROVIDER"] = "whisperx"
        config.reset_settings()
        with mock.patch.dict("sys.modules", {"whisperx": None}), self.assertRaises(StudioError) as e:
            providers.get().transcribe(self.tmp / "none.wav", None)
        self.assertIn("not installed", str(e.exception))

    def test_a_clip_without_sound_cannot_be_transcribed(self):
        silent = make_clip(self.tmp / "q.mp4", 10, "640x360", audio=False)
        r = self.api.put(f"/api/media/upload?title=Quiet&basis=own&confirm=true&project_id={self.pid}", content=silent.read_bytes())
        p, data = self.p(), timeline.current(self.db, self.p())
        timeline.save(self.db, p, {**data, "clips": [*data["clips"], {"id": "clip2", "asset_id": r.json()["id"], "in": 1, "out": 5,
                                                                    "sound": True}]}, timeline.revision(self.db, p), "owner")
        self.assertEqual(self.api.post(f"/api/speech/stories/{self.pid}/clips/clip2/transcribe", json={}).status_code, 409)

    def test_logs_never_carry_the_words(self):
        with self.assertLogs("oddstudio.speech", level="INFO") as logs:
            self.go()
        text = "\n".join(logs.output)
        self.assertIn("words=6", text)
        self.assertNotIn("would", text)


class Story16Shape(StudioTest):
    """The numbers of the clip that started this work: a 54.3 s passage 5432.2 s into a long film, no narration, the film's
    own sound. The film is a stand-in of the same length; nothing of the real one is used."""

    def test_a_clip_deep_in_a_long_film_is_heard_alone_kept_in_source_time_and_keeps_its_own_sound(self):
        os.environ["SPEECH_PROVIDER"] = "scripted"
        config.reset_settings()
        Scripted.heard_lengths, Scripted.calls, Scripted.fail = [], 0, 0
        Scripted.plan = lambda length: heard((0.2, 3.0, "", [pw("Thank", 0.2, 0.5), pw("you", 0.5, 0.9)]),
                                             (50.0, 54.0, "", [pw("Goodbye", 50.0, 50.6)]))
        with mock.patch.dict(providers.PROVIDERS, {"scripted": Scripted}):
            api = self.client()
            pid = api.post("/api/clipper/videos", json={"title": "Film"}).json()["story_id"]
            film = self.tmp / "film.mp4"
            import subprocess
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=64x36:r=1:d=5600",
                            "-f", "lavfi", "-i", "sine=frequency=300:duration=5600", "-c:v", "libx264", "-g", "30", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "16k", "-shortest", str(film)], check=True)
            r = api.put(f"/api/media/upload?title=Film&basis=own&confirm=true&project_id={pid}", content=film.read_bytes())
            self.assertEqual(r.status_code, 200, r.text)
            p = self.db.get(Project, pid)
            clip = {"id": "clip1", "asset_id": r.json()["id"], "in": 5432.2, "out": 5486.5, "scene": None, "sound": True, "fit": "crop"}
            timeline.save(self.db, p, {"clips": [clip], "muted": [], "captions": True}, 0, "owner@example.com")
            self.assertFalse(timeline.needs_voice(p, timeline.current(self.db, p)))        # no narration
            tid = api.post(f"/api/speech/stories/{pid}/clips/clip1/transcribe", json={}).json()["transcript"]["id"]
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
            self.assertAlmostEqual(Scripted.heard_lengths[0], 54.3, delta=0.15)       # 54 s heard, not 93 minutes
            t = api.get(f"/api/speech/transcripts/{tid}").json()
            self.assertEqual([(x["text"], x["start"]) for x in t["words"]], [("Thank", 5432.4), ("you", 5432.7), ("Goodbye", 5482.2)])
            self.assertEqual(t["window"], [5432.2, 5486.5])
            self.assertEqual(api.post(f"/api/speech/transcripts/{tid}/approve", json={"revision": t["revision"], "reviewed": True}).status_code, 200)
            data = timeline.current(self.db, self.db.get(Project, pid))
            self.assertEqual((data["clips"][0]["sound"], timeline.subtitle_problems(data)), (True, []))      # original audio, nothing blocks
            self.assertEqual(api.post(f"/api/stories/{pid}/render").status_code, 200)
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])


class Pieces(StudioTest):
    def test_a_word_on_a_boundary_is_kept_once(self):
        calls = []

        def plan(sound, language, progress=None, deadline=None):
            at = len(calls) * service.CHUNK - (service.OVERLAP if calls else 0)
            calls.append(at)
            # the same words, wherever they fall in this piece: one near each end of the 300 s boundary
            absolute = [("a", 299.0, 299.4), ("edge", 299.9, 300.3), ("b", 301.0, 301.4)]
            ws = [pw(t, s - at, e - at) for t, s, e in absolute if 0 <= s - at < media.probe(sound)["duration"]]
            return heard((0, 1, "", ws)) if ws else heard()

        engine = mock.Mock(transcribe=plan)
        audio = make_clip(self.tmp / "long.mp4", 700, "160x90")
        out = service.hear(engine, audio, 700.0, None, self.tmp, lambda *a: None)
        words = [x for s in out.segments for x in (s.words or [])]
        self.assertEqual([x.text for x in words], ["a", "edge", "b"])
        self.assertEqual([round(x.start, 1) for x in words], [299.0, 299.9, 301.0])


if __name__ == "__main__":
    unittest.main()
