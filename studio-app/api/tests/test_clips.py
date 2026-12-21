"""Clipping: passages snap to whole words, the framing follows faces, and each clip becomes its own story that renders
with its own sound and captions and waits for the owner. Transcription and face finding are stood in for; FFmpeg is real."""
from unittest import mock

from oddstudio import captions, clips, media, render, timeline, workflow
from oddstudio.errors import StudioError
from oddstudio.models import Project

from .helpers import StudioTest, make_clip


def word(text, start, end):
    return {"word": text, "start": start, "end": end}


WORDS = [word("Nobody", 0.5, 0.9), word("tells", 0.9, 1.3), word("you", 1.3, 1.5), word("this.", 1.5, 2.0),
         word("Money", 3.5, 4.0), word("is", 4.0, 4.2), word("loud.", 4.2, 5.0), word("Wealth", 6.5, 7.0),
         word("is", 7.0, 7.2), word("quiet.", 7.2, 8.0), word("Bye.", 10.0, 10.5)]


class Words(StudioTest):
    def test_sentences_end_at_punctuation_and_pauses(self):
        self.assertEqual([s["text"] for s in clips.sentences(WORDS)],
                         ["Nobody tells you this.", "Money is loud.", "Wealth is quiet.", "Bye."])

    def test_a_passage_keeps_whole_words_and_none_of_the_neighbours(self):
        start, end = clips.bounds(WORDS, 3.7, 7.9, 12)
        self.assertEqual((start, end), (3.3, 8.35))
        said = clips.between(WORDS, start, end)
        self.assertEqual([w["word"] for w in said], ["Money", "is", "loud.", "Wealth", "is", "quiet."])
        self.assertEqual(said[0]["start"], 0.2)
        with self.assertRaisesRegex(StudioError, "nothing is said"):
            clips.bounds(WORDS, 8.5, 9.5, 12)

    def test_captions_start_a_new_line_after_a_pause(self):
        lines = captions.caption_events(WORDS[:5], 0, 6).splitlines()
        self.assertNotIn("MONEY", lines[0])
        self.assertIn("MONEY", lines[-1])


class Framing(StudioTest):
    def test_the_crop_follows_the_biggest_face_shot_by_shot(self):
        samples = [(t / 2, [(0.25, 0.1), (0.8, 0.03)] if t < 10 else [(0.75, 0.1)]) for t in range(20)]
        out = clips.framing(samples, [5.0], 0, 10, 1920, 1080)
        self.assertEqual(out["fit"], "crop")
        self.assertEqual([t for t, _ in out["track"]], [0, 5.0])
        left, right = (f for _, f in out["track"])
        self.assertLess(left, 0.25)
        self.assertGreater(right, 0.75)
        self.assertEqual(out["focus"], left)

    def test_people_too_far_apart_and_no_faces_show_the_whole_picture(self):
        both = [(t, [(0.15, 0.1), (0.85, 0.1)]) for t in range(8)]
        self.assertEqual(clips.framing(both, [], 0, 8, 1920, 1080)["fit"], "blur")
        self.assertEqual(clips.framing([(0, [])], [], 0, 8, 1920, 1080)["fit"], "blur")
        self.assertEqual(clips.framing([(0, [])], [], 0, 8, 1080, 1920), {"fit": "crop", "focus": 0.5})

    def test_a_title_card_between_shots_is_shown_whole(self):
        samples = [(t / 2, [] if 8 <= t < 14 else [(0.7, 0.1)]) for t in range(20)]
        samples[2] = (1.0, [])      # one missed face changes nothing
        out = clips.framing(samples, [], 0, 10, 1920, 1080)
        self.assertEqual([(t, f < 0) for t, f in out["track"]], [(0, False), (4.0, True), (7.0, False)])
        self.assertEqual(out["fit"], "auto")
        self.assertEqual(timeline.followed(out["track"], out["focus"]), out["track"])
        src = make_clip(self.tmp / "c.mp4", 10, "1280x720")
        render.render_scene(render.Scene(source=src, start=0, end=10, has_audio=True, fit="auto", track=out["track"],
                                         focus=out["focus"]), self.tmp / "o.mp4", "crop", 1.0, (270, 480))
        self.assertAlmostEqual(media.probe(self.tmp / "o.mp4")["duration"], 10, delta=0.2)

    def test_following_stops_once_the_owner_sets_the_framing(self):
        track = [[0, 0.2], [5, 0.8]]
        self.assertEqual(timeline.followed(track, 0.2), track)
        self.assertIsNone(timeline.followed(track, 0.5))
        self.assertIsNone(timeline.followed("nonsense", 0.5))

    def test_a_following_crop_renders(self):
        src = make_clip(self.tmp / "w.mp4", 6, "1280x720")
        out = self.tmp / "o.mp4"
        scene = render.Scene(source=src, start=0, end=4, has_audio=True, track=[[0, 0.1], [2, 0.9]], fit="crop")
        render.render_scene(scene, out, "crop", 1.0, (270, 480))
        self.assertEqual((media.probe(out)["width"], media.probe(out)["height"]), (270, 480))


class MakingClips(StudioTest):
    def upload(self, api, project, basis="own"):
        clip = make_clip(self.tmp / "long.mp4", 12, "1280x720")
        r = api.put(f"/api/media/upload?title=Podcast&basis={basis}&confirm=true&project_id={project.id}", content=clip.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["id"]

    def heard(self):
        return mock.patch.object(media, "transcribe", return_value={"available": True, "segments": [{"words": WORDS}]})

    def test_from_upload_to_a_clip_waiting_for_approval(self):
        api, p = self.client(), workflow.create_project(self.db, "podcast")
        asset = self.upload(api, p)
        url = f"/api/stories/{p.id}/clips"
        self.assertEqual(api.post(url, json={"asset_id": asset, "clips": [{"start": 0, "end": 8}]}).status_code, 409)
        with self.heard():
            api.post(f"/api/stories/{p.id}/speech", json={"asset_id": asset})
            self.run_jobs()
        self.assertEqual(len(api.get(url).json()["videos"][0]["sentences"]), 4)
        said = []
        real = captions.caption_events
        with mock.patch.object(clips, "faces_in", return_value=[(0.8, 0.1)]), \
                mock.patch.object(captions, "caption_events", side_effect=lambda w, *a: said.extend(w) or real(w, *a)):
            r = api.post(url, json={"asset_id": asset, "clips": [{"start": 3.5, "end": 8, "headline": "Quiet money"}]})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual([j.status for j in self.run_jobs()], ["done", "done"])
        made = api.get(url).json()["made"][0]
        self.assertEqual((made["title"], made["approved"]), ("Money is loud. Wealth is quiet.", False))
        self.assertTrue(made["video"])
        self.assertEqual([w["word"] for w in said], ["Money", "is", "loud.", "Wealth", "is", "quiet."])
        clip = self.db.get(Project, made["story_id"])
        saved = timeline.current(self.db, clip)["clips"][0]
        self.assertEqual((saved["fit"], saved["sound"], saved["text"]), ("crop", True, "Quiet money"))
        self.assertGreater(saved["focus"], 0.9)
        self.assertEqual(api.post(f"/api/stories/{clip.id}/render/approve",
                                  json={"render_id": api.get(f"/api/stories/{clip.id}").json()["render"]["id"]}).status_code, 200)

    def test_lengths_are_limited_and_commentary_films_are_refused(self):
        api, p = self.client(), workflow.create_project(self.db, "film")
        asset = self.upload(api, p, basis="commentary")
        with self.assertRaisesRegex(StudioError, "commentary"):
            clips.source(self.db, asset)
        q = workflow.create_project(self.db, "mine")
        mine = self.upload(api, q)
        with self.heard():
            api.post(f"/api/stories/{q.id}/speech", json={"asset_id": mine})
            self.run_jobs()
        r = api.post(f"/api/stories/{q.id}/clips", json={"asset_id": mine, "clips": [{"start": 0.5, "end": 2}]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("between 5 and 90", r.text)
