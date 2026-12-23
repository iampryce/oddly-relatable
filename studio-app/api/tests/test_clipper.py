"""The Movie & Entertainment Clipper: finding videos, analysing long ones in resumable parts, suggesting moments,
and making clips with their own captions. Speech recognition, faces and the sources are stood in for; FFmpeg is real."""
from unittest import mock

from oddstudio import captions, clipper, clips, detect, media, providers, render, timeline, workflow
from oddstudio.errors import StudioError
from oddstudio.models import Asset, Candidate, Job, Project, Render
from oddstudio.providers import Hit
from oddstudio.providers.archive import runtime_seconds
from oddstudio.storage import storage

from .helpers import StudioTest, make_clip


def talk(lines, start=1.0, gap=0.9):
    """Words for sentences of about 4 s each, one after another."""
    words, t = [], start
    for line in lines:
        parts = line.split()
        for w in parts:
            words.append({"word": w, "start": round(t, 2), "end": round(t + 4 / len(parts) - 0.02, 2)})
            t += 4 / len(parts)
        t += gap
    return words


PLAIN = "We walked to the shop and bought some bread."
LINES = [PLAIN] * 6 + ["Why would you lie to me?", "You never listen, how dare you!", "Shut up, this is your fault!"] + [PLAIN] * 8 \
    + ["I love you and I want to marry you."] * 2 + [PLAIN] * 6
SIGNALS = {"loud": [-30.0] * 300, "loud_step": 0.5, "motion": [1.0] * 150, "cuts": []}


class Detecting(StudioTest):
    def test_moments_start_and_end_on_sentences_and_do_not_repeat(self):
        sentences = clips.sentences(talk(LINES))
        found = detect.find(sentences, SIGNALS, 125)
        self.assertTrue(found)
        starts, ends = {s["start"] for s in sentences}, {s["end"] for s in sentences}
        for m in found:
            self.assertIn(m["start"], starts)
            self.assertIn(m["end"], ends)
            self.assertTrue(15 <= m["end"] - m["start"] <= 90, m)
        for a in found:
            for b in found:
                if a is not b:
                    self.assertLessEqual(detect.overlap((a["start"], a["end"]), (b["start"], b["end"])), detect.OVERLAP)
        row = next(m for m in found if "Shut up" in m["transcript"])
        self.assertEqual(row["kind"], "argument")
        self.assertIn("“", row["reason"])

    def test_a_chosen_length_and_what_is_already_taken_are_respected(self):
        sentences = clips.sentences(talk(LINES))
        first = detect.find(sentences, SIGNALS, 125, lengths=((20, 30),), each=2)
        more = detect.find(sentences, SIGNALS, 125, lengths=((20, 30),), each=2, taken=[(m["start"], m["end"]) for m in first])
        for m in first + more:
            self.assertTrue(20 <= m["end"] - m["start"] <= 30)
        self.assertFalse({m["start"] for m in first} & {m["start"] for m in more})

    def test_rapid_talk_over_quick_cuts_is_not_called_action(self):
        sentences = clips.sentences(talk(["Get me the desk now."] * 60, gap=0.1))
        for s in sentences:
            s["end"] = s["start"] + 1.5
        signals = {"loud": [-30.0] * 600, "loud_step": 0.5, "motion": [1.0] * 100 + [20.0] * 200, "cuts": [float(t) for t in range(300)]}
        found = detect.find(sentences, signals, 250)
        self.assertTrue(found)
        self.assertNotIn("action", [m["kind"] for m in found])

    def test_action_without_words_is_found_from_picture_and_sound(self):
        signals = {"loud": [-35.0] * 80 + [-12.0] * 40 + [-35.0] * 80, "loud_step": 0.5,
                   "motion": [1.0] * 40 + [30.0] * 20 + [1.0] * 40, "cuts": [float(t) for t in range(40, 60)]}
        found = detect.find([], signals, 100, lengths=((15, 30),))
        best = max(found, key=lambda m: m["score"])
        self.assertIn(best["kind"], ("action", "reaction"))
        self.assertLess(best["start"], 50)
        self.assertGreater(best["end"], 45)
        self.assertEqual(best["transcript"], "")


class Looks(StudioTest):
    def test_only_safe_looks_and_subtitles_are_kept(self):
        kept = timeline.looks({"top": {"font": "Comic", "size": 999, "color": "red", "position": -1},
                               "subtitles": {"font": "serif", "highlight": "#00ff00"}, "volume": 9})
        self.assertEqual(kept["top"], {"size": 140, "position": 0.02})      # only what was chosen, and only if safe
        self.assertEqual(captions.look("top", kept["top"]), {"font": "sans", "size": 140, "color": "#FFFFFF", "position": 0.02})
        self.assertEqual((kept["subtitles"]["font"], kept["subtitles"]["highlight"], kept["volume"]), ("serif", "#00FF00", 2.0))
        self.assertEqual(timeline.looks("nonsense"), {})
        self.assertEqual(timeline.subtitles(None, 1), None)
        self.assertEqual(timeline.subtitles([], 1), [])
        with self.assertRaisesRegex(StudioError, "ends before"):
            timeline.subtitles([{"start": 3, "end": 3, "text": "x"}], 1)
        with self.assertRaisesRegex(StudioError, "without"):
            timeline.subtitles([{"start": 3}], 1)

    def test_subtitle_lines_never_overlap(self):
        words = [{"word": w, "start": a, "end": b} for w, a, b in
                 (("it", 1.0, 1.02), ("my", 1.02, 1.4), ("fault", 1.4, 2.0), ("did", 1.9, 2.3))]
        times = [line.split(",")[1:3] for line in captions.caption_events(words, 0, 3).splitlines()]
        for (_, end), (start, _) in zip(times, times[1:]):
            self.assertLessEqual(end, start)

    def test_the_styles_reach_the_subtitle_file(self):
        head = captions.header(1080, 1920, {"top": {"font": "serif", "size": 90, "color": "#FF0000", "position": 0.2}})
        label = next(x for x in head.splitlines() if x.startswith("Style: Label"))
        self.assertIn("DejaVu Serif,90,&H0000FF", label)
        self.assertIn(",8,70,70,384,", label)
        self.assertIn("Style: Caption,DejaVu Sans,82", head)       # untouched when not chosen
        out = captions.caption_events([{"word": "hi", "start": 0, "end": 1}], 0, 3, {"highlight": "#00FF00"})
        self.assertIn(r"{\c&H00FF00&}HI", out)

    def test_edited_subtitles_keep_heard_times_until_the_wording_changes(self):
        heard = talk(["one two three four"], start=10)
        same = captions.edited_words({"start": 10, "end": 14, "text": "one two three four"}, heard)
        self.assertEqual(same, heard)
        new = captions.edited_words({"start": 11, "end": 13, "text": "something else"}, heard)
        self.assertEqual([w["word"] for w in new], ["something", "else"])
        self.assertEqual((new[0]["start"], new[-1]["end"]), (11, 13))


class Parts(StudioTest):
    """A long video is heard in parts; a retry keeps the parts already done."""

    def test_a_failed_part_is_the_only_one_done_again(self):
        api, p = self.client(), clipper.new_source(self.db, "long")
        clip = make_clip(self.tmp / "l.mp4", 24, "320x180")
        asset_id = api.put(f"/api/media/upload?title=Long&basis=own&confirm=true&project_id={p.id}", content=clip.read_bytes()).json()["id"]
        asset = clips.source(self.db, asset_id)
        calls = []

        def heard(path, words=False, progress=None):
            calls.append(media.probe(path)["duration"])
            if len(calls) == 2:
                return {"available": False, "segments": [], "error": "out of memory"}
            # one word early in the part, and one in the overlap that the next part will hear too
            return {"available": True, "segments": [{"words": [{"word": "a", "start": 1.0, "end": 1.4},
                                                               {"word": "late", "start": 10.5, "end": 10.9}]}]}

        with mock.patch.object(clips, "PART", 10), mock.patch.object(clips, "SPILL", 2), mock.patch.object(media, "transcribe", heard):
            with self.assertRaisesRegex(StudioError, "out of memory"):
                clips.transcribe(self.db, asset, lambda *a: None)
            self.assertEqual(asset.analysis["speech_parts"], [0])
            clips.transcribe(self.db, asset, lambda *a: None)
        self.assertEqual(len(calls), 4)          # part 1, part 2 failed, then parts 2 and 3
        self.assertEqual(max(calls[:3]), 12.0)
        self.assertNotIn("speech_parts", asset.analysis)
        times = [w["start"] for w in clips.read(asset)]
        self.assertEqual(times, [1.0, 11.0, 21.0, 30.5])      # the overlap is dropped except from the last part


class Studio(StudioTest):
    def video(self, api, seconds=40):
        pid = api.post("/api/clipper/videos", json={"title": "Sitcom"}).json()["story_id"]
        src = make_clip(self.tmp / "s.mp4", seconds, "1280x720")
        r = api.put(f"/api/media/upload?title=Sitcom&basis=own&confirm=true&project_id={pid}", content=src.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        return pid

    def test_a_video_can_be_added_without_a_licence_and_the_record_says_so(self):
        api = self.client()
        pid = api.post("/api/clipper/videos", json={"title": "Mine"}).json()["story_id"]
        src = make_clip(self.tmp / "n.mp4", 6).read_bytes()
        r = api.put(f"/api/media/upload?title=Mine&basis=unrecorded&project_id={pid}", content=src)
        self.assertEqual(r.status_code, 200, r.text)
        rights = r.json()["rights"]
        self.assertEqual((rights["status"], rights["commercial_use"]), ("unrecorded", False))
        workflow.require_usable(self.db, r.json()["id"])
        self.assertEqual(api.put("/api/media/upload?title=S&basis=unrecorded&kind=music", content=src).status_code, 409)

    def test_deleting_a_video_removes_its_clips_and_files(self):
        api = self.client()
        pid = self.analysed(api)
        first = api.get(f"/api/clipper/videos/{pid}").json()["suggestions"][0]
        with mock.patch.object(clips, "faces_in", return_value=[]):
            one, two = [self.clip(pid, start=first["start"], end=first["end"])["story_id"] for _ in range(2)]
            self.run_jobs()
        asset = clipper.video_of(self.db, self.db.get(Project, pid))
        asset_id, source = asset.id, storage().local_path(asset.storage_key)
        rendered = [storage().local_path(r.video_key) for r in self.db.query(Render)]
        self.assertTrue(source.exists() and len(rendered) == 2 and all(f.exists() for f in rendered))
        self.assertEqual(api.delete(f"/api/clipper/clips/{one}").status_code, 200)
        self.assertEqual((source.exists(), sum(f.exists() for f in rendered)), (True, 1))
        self.assertEqual(api.delete(f"/api/clipper/videos/{pid}").status_code, 200)
        self.db.expire_all()
        self.assertEqual((self.db.get(Project, pid), self.db.get(Project, two), self.db.get(Asset, asset_id)), (None, None, None))
        self.assertFalse(source.exists() or any(f.exists() for f in rendered))
        self.assertEqual(api.get("/api/clipper/library").json()["videos"], [])

    def clip(self, pid, **wanted):
        """A clip cut and rendered straight away, as the Claude connector does."""
        asset = clipper.video_of(self.db, self.db.get(Project, pid))
        return clips.make(self.db, self.db.get(Project, pid), asset.id, [{"aspect": "1:1", **wanted}], "owner@example.com")[0]

    def words(self):
        said = talk(["Why would you say that to me?", "I did not mean it.", "You never do, do you?", "Listen to me.",
                     "I was not expecting that answer.", "Well now you have it."])
        return mock.patch.object(media, "transcribe", return_value={"available": True, "segments": [{"words": said}]})

    def analysed(self, api):
        pid = self.video(api)
        with self.words():
            self.assertEqual(api.post(f"/api/clipper/videos/{pid}/analyse").status_code, 200)
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        return pid

    def test_upload_analyse_suggest_make_edit_and_reopen(self):
        api = self.client()
        pid = self.analysed(api)
        page = api.get(f"/api/clipper/videos/{pid}").json()
        self.assertEqual((page["state"], page["transcript"]), ("ready", "ready"))
        first = page["suggestions"][0]
        for k in ("start", "end", "title", "description", "reason", "transcript", "kind"):
            self.assertIn(k, first)
        self.assertEqual(len(page["sentences"]), 6)

        api.put("/api/clipper/templates", json={"templates": [{"name": "Yellow", "text": "Not angry.", "size": 60,
                                                              "color": "#FFFF00", "position": 0.1}]})
        moment = f"/api/clipper/videos/{pid}/suggestions/{first['id']}"
        api.post(moment, json={"status": "kept", "caption": "When she says she's not angry.", "hook": "Wait for it",
                               "template": "Yellow"})
        with mock.patch.object(clips, "faces_in", return_value=[]):
            r = api.post(f"{moment}/edit", json={"aspect": "9:16"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        cid = r.json()["story_id"]
        self.assertEqual(api.post(f"/api/stories/{cid}/render").status_code, 200)       # rendering is its own step
        self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertFalse(self.db.get(Project, cid).edit["thumbnail_title"])     # no title drawn over the captions
        story = api.get(f"/api/stories/{cid}").json()
        out = self.tmp / "out.mp4"
        out.write_bytes(api.get(story["render"]["url"]).content)
        info = media.probe(out)
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        codecs = media.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(out)]).stdout.split()
        self.assertEqual(sorted(codecs), ["aac", "h264"])
        # the video is exactly the timeline: no end card added
        self.assertAlmostEqual(info["duration"], first["end"] - first["start"], delta=0.15)

        view = api.get(f"/api/stories/{cid}/timeline").json()
        self.assertEqual((view["hook"], view["look"]["top"]["color"]), ("Wait for it", "#FFFF00"))
        lines = api.get(f"/api/clipper/stories/{cid}/subtitles?clip=clip1").json()
        self.assertTrue(lines["lines"])
        self.assertFalse(lines["edited"])

        lines["lines"][0]["text"] = "Edited words here"
        clip = {k: v for k, v in view["clips"][0].items() if k not in ("start", "length")}
        saved = api.put(f"/api/stories/{cid}/timeline", json={
            "revision": view["revision"], "clips": [{**clip, "out": clip["out"] - 1, "subs": lines["lines"]}],
            "captions": True, "look": {**view["look"], "volume": 0.5}, "hook": view["hook"]})
        self.assertEqual(saved.status_code, 200, saved.text)
        said = []
        real = captions.line_events      # an edited line is drawn as written, not regrouped
        with mock.patch.object(captions, "line_events", side_effect=lambda line, *a: said.extend(line["words"]) or real(line, *a)):
            api.post(f"/api/stories/{cid}/render")
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertEqual([w["word"] for w in said[:3]], ["Edited", "words", "here"])

        # changing the shape makes the old render out of date, and the next one has the new shape
        self.assertEqual(api.patch(f"/api/stories/{cid}/settings", json={"aspect": "1:1"}).status_code, 200)     # from the reel
        self.assertTrue(api.get(f"/api/clipper/videos/{pid}").json()["made"][0]["out_of_date"])

        # reopening: the suggestions are still there and nothing is heard again
        with mock.patch.object(media, "transcribe", side_effect=AssertionError("transcribed again")):
            api.post(f"/api/clipper/videos/{pid}/analyse")
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        again = api.get(f"/api/clipper/videos/{pid}").json()
        self.assertEqual(next(s for s in again["suggestions"] if s["id"] == first["id"])["story_id"], cid)

        lib = api.get("/api/clipper/library").json()["videos"]
        self.assertEqual((lib[0]["story_id"], lib[0]["transcript"], lib[0]["clips"][0]["story_id"]), (pid, "ready", cid))
        # the holding story stays out of "My videos"; the clip is in it
        self.assertEqual([s["id"] for s in api.get("/api/stories").json()], [cid])

    def test_a_clip_can_be_square_and_its_framing_follows_a_change_of_shape(self):
        api = self.client()
        pid = self.analysed(api)
        first = api.get(f"/api/clipper/videos/{pid}").json()["suggestions"][0]
        moment = f"/api/clipper/videos/{pid}/suggestions/{first['id']}"
        api.post(moment, json={"status": "kept", "caption": ""})
        self.assertEqual(api.post(f"{moment}/edit", json={"aspect": "4:3"}).status_code, 409)
        with mock.patch.object(clips, "faces_in", return_value=[(0.7, 0.1)]):
            cid = self.clip(pid, start=first["start"], end=first["end"])["story_id"]
            self.assertEqual([j.status for j in self.run_jobs()], ["done", "done"])
        story = api.get(f"/api/stories/{cid}").json()
        out = self.tmp / "sq.mp4"
        out.write_bytes(api.get(story["render"]["url"]).content)
        # the file is reel-sized: a square picture in the middle, black above and below
        self.assertEqual((story["aspect"], media.probe(out)["width"], media.probe(out)["height"]), ("1:1", 1080, 1920))

        def brightest(y, height):
            raw = self.tmp / "band.gray"
            media.ffmpeg("-ss", "1", "-i", str(out), "-frames:v", "1", "-vf", f"crop=1080:{height}:0:{y},format=gray", "-f", "rawvideo", str(raw))
            return max(raw.read_bytes())

        self.assertLess(brightest(0, 420), 40)          # no caption was chosen, so the top band is plain black
        self.assertLess(brightest(1500, 420), 40)
        self.assertGreater(brightest(420, 1080), 150)
        square = api.get(f"/api/stories/{cid}/timeline").json()["clips"][0]["focus"]
        self.assertAlmostEqual(square, clips.focus_for(0.7, 1280, 720, (1080, 1080)), places=2)
        api.patch(f"/api/stories/{cid}/settings", json={"aspect": "9:16"})
        tall = api.get(f"/api/stories/{cid}/timeline").json()["clips"][0]["focus"]
        self.assertAlmostEqual(tall, clips.focus_for(0.7, 1280, 720), places=2)

    def test_the_top_caption_of_a_square_stays_on_the_black_above_the_picture(self):
        src = make_clip(self.tmp / "b.mp4", 6, "1280x720")
        long = "When your boss says we need to talk and you already know it is about the thing."
        for n, look in enumerate(({}, {"top": {"size": 140, "position": 0.85}})):      # no choice can push it onto the picture
            work = self.tmp / f"c{n}"
            work.mkdir()
            out, _ = render.assemble([render.Scene(source=src, start=0, end=5, has_audio=True, fit="crop", text=long)], work,
                                     fit="crop", original_volume=1.0, looks=look, size=(1080, 1080), canvas=(1080, 1920))

            def rows(at, y, height):
                raw = work / "r.gray"
                media.ffmpeg("-ss", str(at), "-i", str(out), "-frames:v", "1", "-vf", f"crop=1080:{height}:0:{y},format=gray",
                             "-f", "rawvideo", str(raw))
                return max(raw.read_bytes())

            for at in (0.2, 4.8):                       # there from the first moment to the last
                self.assertGreater(rows(at, 100, 320), 200)
            self.assertLess(rows(2, 0, 20), 40)         # and it fits: nothing runs off the top
            self.assertLess(rows(2, 1500, 420), 40)

    def test_more_moments_dismissing_and_claudes_own(self):
        api = self.client()
        pid = self.analysed(api)
        before = api.get(f"/api/clipper/videos/{pid}").json()["suggestions"]
        self.assertEqual(api.post(f"/api/clipper/videos/{pid}/more", json={"shortest": 5, "longest": 12}).status_code, 200)
        self.assertEqual(api.post(f"/api/clipper/videos/{pid}/more", json={"shortest": 50, "longest": 20}).status_code, 409)
        api.post(f"/api/clipper/videos/{pid}/suggestions/{before[0]['id']}", json={"status": "rejected"})
        now_ = api.get(f"/api/clipper/videos/{pid}").json()["suggestions"]          # still there, marked, not offered again
        self.assertEqual([s["status"] for s in now_ if s["id"] == before[0]["id"]], ["rejected"])
        p = self.db.get(Project, pid)
        asset = clipper.video_of(self.db, p)
        added = clipper.suggest(self.db, asset, [{"start": 1, "end": 11, "kind": "argument", "title": "A row", "reason": "it escalates"}])
        self.assertEqual(added[0]["source"], "claude")
        with self.assertRaisesRegex(StudioError, "between 5 and 90"):
            clipper.suggest(self.db, asset, [{"start": 1, "end": 2}])

    def test_a_moment_listed_twice_is_listed_once_and_a_clip_says_where_it_was_cut(self):
        api = self.client()
        pid = self.analysed(api)
        asset = clipper.video_of(self.db, self.db.get(Project, pid))
        listed = clipper.read_suggestions(asset)
        before = len(listed)
        same = clipper.suggest(self.db, asset, [{"start": listed[0]["start"], "end": listed[0]["end"], "title": "The same moment again"}])
        self.assertEqual((same, len(clipper.read_suggestions(asset))), ([], before))      # already listed: not listed twice
        with mock.patch.object(clips, "faces_in", return_value=[]):
            cut = self.clip(pid, start=1.5, end=11.3, title="OK")
            exact = self.clip(pid, start=1.5, end=11.3, title="Sorry, but", exact=True)
        self.assertEqual(cut["requested"], [1.5, 11.3])
        self.assertTrue(cut.get("moved") and "exact" in cut["note"])
        self.assertTrue(len(cut["title"].split()) > 2 and cut["title"].startswith("OK"))           # not just "OK"
        self.assertEqual((exact["start"], exact["end"], "moved" in exact), (1.5, 11.3, False))

    def test_new_clips_start_with_the_owners_saved_style_and_the_channels_branding(self):
        from oddstudio import branding_service, options
        api = self.client()
        pid = self.analysed(api)
        options.put(self.db, "clip_style", {"top": {"size": 72, "outline": 0, "band_gap": 48}, "subtitles": {"size": 68, "position": 0.62, "outline": 8, "bogus": 1}})
        origin = self.db.get(Project, pid)
        origin.channel = origin.channel or "main"
        self.db.commit()
        branding_service.set_default(self.db, origin.channel, branding_service.create(self.db, "House", "", {}).id)
        with mock.patch.object(clips, "faces_in", return_value=[]):
            made = self.clip(pid, start=1.5, end=11.3, exact=True, look={"subtitles": {"size": 60}})
        look = timeline.current(self.db, self.db.get(Project, made["story_id"]))["look"]
        self.assertEqual((look["top"]["size"], look["top"]["band_gap"], look["subtitles"]["position"], look["subtitles"]["outline"]), (72, 48, 0.62, 8))
        self.assertEqual(look["subtitles"]["size"], 60)                                    # what the clip asks for wins
        self.assertTrue((self.db.get(Project, made["story_id"]).branding or {}).get("snapshot"))       # the channel's kit is on it

    def test_a_broken_file_fails_the_job_and_can_be_retried(self):
        api = self.client()
        pid = self.video(api, 12)
        with mock.patch.object(media, "transcribe", return_value={"available": False, "segments": [], "error": "model missing"}):
            api.post(f"/api/clipper/videos/{pid}/analyse")
            self.assertEqual([j.status for j in self.run_jobs()], ["failed"])
        page = api.get(f"/api/clipper/videos/{pid}").json()
        self.assertEqual(page["state"], "failed")
        self.assertIn("model missing", page["job"]["error"])
        with self.words():
            api.post(f"/api/jobs/{page['job']['id']}/retry")
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertEqual(api.get(f"/api/clipper/videos/{pid}").json()["state"], "ready")

    def test_templates_can_be_edited(self):
        api = self.client()
        self.assertEqual(len(api.get("/api/clipper/templates").json()["templates"]), 5)
        mine = [{"name": "Mine", "text": "Look at this", "size": 500, "color": "#00ff00"}]
        self.assertEqual(api.put("/api/clipper/templates", json={"templates": mine}).status_code, 200)
        kept = api.get("/api/clipper/templates").json()["templates"]
        self.assertEqual((len(kept), kept[0]["size"], kept[0]["color"]), (1, 140, "#00FF00"))


    def test_top_headline_uses_top_band_and_stays_for_entire_video(self):
        src = make_clip(self.tmp / "headline.mp4", 6, "1280x720")
        work = self.tmp / "headline"
        work.mkdir()
        with mock.patch.object(captions, "event", wraps=captions.event) as event:
            render.assemble([render.Scene(source=src, start=0, end=5, has_audio=True, fit="crop")], work,
                            fit="crop", original_volume=1.0, hook="Women always have the worst timing",
                            size=(1080, 1080), canvas=(1080, 1920))
        start, end = next(c.args[:2] for c in event.call_args_list if c.args[2] == "Label")
        self.assertEqual(start, 0)
        self.assertGreaterEqual(end, 5.0)       # to the last frame of the file


class Finding(StudioTest):
    def hit(self, provider="internet_archive", licence="http://creativecommons.org/publicdomain/mark/1.0/", title="Old Comedy"):
        return Hit(provider=provider, external_id="old1", title=title, source_url="https://archive.org/details/old1",
                   license_url=licence, duration=3600)

    def test_search_keeps_every_result_and_saving_keeps_it(self):
        api = self.client()
        with mock.patch.object(providers.ALL["internet_archive"], "search_long", return_value=[self.hit(licence="")]), \
                mock.patch.object(providers.ALL["wikimedia"], "search_long", side_effect=StudioError("too busy")), \
                mock.patch.object(providers.ALL["dailymotion"], "search_long", return_value=[]):
            r = api.post("/api/clipper/search", json={"text": "comedy", "category": "sitcom", "scene": "funny_argument"}).json()
        self.assertEqual(r["query"], "comedy sitcom episode funny argument")
        self.assertEqual(r["errors"], {"wikimedia": "too busy"})
        self.assertIn("YouTube (discovery only)", r["not_set_up"])
        found = r["results"][0]
        self.assertTrue(found["acquisition"]["blocked"])
        api.post(f"/api/clipper/found/{found['id']}/save", json={"keep": True})
        self.assertEqual(api.get("/api/clipper/library").json()["saved"][0]["id"], found["id"])
        blocked = api.post(f"/api/clipper/found/{found['id']}/import", json={"checked_source": True})
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(self.db.query(Project).count(), 0)
        self.assertEqual(api.post("/api/clipper/search", json={}).status_code, 409)

    def test_importing_an_open_video_downloads_then_analyses(self):
        api = self.client()
        c = clipper.remember(self.db, self.hit(), "saved")
        self.db.commit()
        self.assertEqual(api.post(f"/api/clipper/found/{c.id}/import", json={}).status_code, 409)
        source = make_clip(self.tmp / "d.mp4", 8)

        def fetch(http, hit, dst, limit, progress=None):
            dst.write_bytes(source.read_bytes())
            return hit

        r = api.post(f"/api/clipper/found/{c.id}/import", json={"checked_source": True})
        self.assertEqual(r.status_code, 200, r.text)
        with mock.patch.object(providers.ALL["internet_archive"], "acquire", side_effect=fetch), \
                mock.patch.object(media, "transcribe", return_value={"available": True, "segments": []}):
            self.assertEqual([(j.kind, j.status) for j in self.run_jobs()], [("acquire", "done"), ("moments", "done")])
        page = api.get(f"/api/clipper/videos/{r.json()['story_id']}").json()
        self.assertEqual((page["state"], page["sentences"]), ("ready", []))
        self.assertEqual(self.db.query(Candidate).get(c.id).project_id, r.json()["story_id"])

    def test_addresses(self):
        api = self.client()
        yt = api.post("/api/clipper/url", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()
        self.assertEqual((yt["provider"], yt["downloads"], yt["acquisition"]["blocked"]), ("youtube", False, True))
        meta = {"metadata": {"title": "Film", "licenseurl": "http://creativecommons.org/publicdomain/mark/1.0/"},
                "files": [{"name": "a.mp4", "length": "5400"}]}
        with mock.patch("oddstudio.net.get_json", return_value=meta):
            film = api.post("/api/clipper/url", json={"url": "https://archive.org/details/film_1"}).json()
        self.assertEqual((film["title"], film["duration"], film["acquisition"]["blocked"]), ("Film", 5400, False))
        for bad in ("https://example.com/video.mp4", "http://169.254.169.254/x", "file:///etc/passwd"):
            self.assertEqual(api.post("/api/clipper/url", json={"url": bad}).status_code, 409, bad)

    def test_a_saved_video_takes_an_upload_from_its_creator(self):
        api = self.client()
        c = clipper.look_up(self.db, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        pid = api.post("/api/clipper/videos", json={"title": "Theirs"}).json()["story_id"]
        src = make_clip(self.tmp / "u.mp4", 6)
        r = api.put(f"/api/media/upload?title=Theirs&basis=permission&creator=Ada&evidence={'Ada agreed by email on 1 December 2026'}"
                    f"&confirm=true&project_id={pid}&candidate_id={c.id}", content=src.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        self.db.expire_all()
        self.assertEqual((self.db.get(Candidate, c.id).project_id, self.db.get(Candidate, c.id).status), (pid, "approved"))
        self.assertEqual(api.get("/api/clipper/library").json()["saved"], [])

    def test_lengths_written_by_uploaders(self):
        self.assertEqual([runtime_seconds(x) for x in ("1:32:10", "92 min", "5520", "", "long")], [5530, 5520, 5520, None, None])


class Loudness(StudioTest):
    def test_one_value_for_each_half_second(self):
        levels = media.loudness(make_clip(self.tmp / "n.mp4", 4))
        self.assertTrue(7 <= len(levels) <= 10, levels)
        self.assertTrue(all(-90 <= v <= 0 for v in levels))


class Volume(StudioTest):
    def test_the_video_volume_survives_the_loudness_levelling(self):
        src = make_clip(self.tmp / "v.mp4", 6)

        def level(volume):
            work = self.tmp / f"w{volume}"
            work.mkdir()
            out, _ = render.assemble([render.Scene(source=src, start=0, end=5, has_audio=True, sound=True)], work, fit="blur",
                                     original_volume=1.0, looks={"volume": volume}, size=(270, 480))
            return sum(media.loudness(out)) / len(media.loudness(out))

        self.assertLess(level(0.25), level(1.0) - 8)
