"""A two-hour film is heard in parts, so the worker's memory stays flat (the old way took more than 4 GB and the system stopped it).
The sound and the speech model are stand-ins."""
import unittest
from pathlib import Path
from unittest import mock

from oddstudio import media


class Parts(unittest.TestCase):
    def heard(self, duration):
        calls, cuts = [], []

        def fake_ffmpeg(*args, **kw):
            cuts.append((float(args[args.index("-ss") + 1]), float(args[args.index("-t") + 1])))

        def fake_transcribe(path, words=False, progress=None):
            calls.append(path.name)
            at, length = cuts[-1] if cuts else (0.0, 0.0)
            # one sentence at the start of the part, and one heard in the 5 s spill past the part's end
            segs = [{"start": 1.0, "end": 2.0, "text": f"part at {at:.0f}"}]
            if length > media.PART_SECONDS:
                segs.append({"start": media.PART_SECONDS + 1.0, "end": media.PART_SECONDS + 3.0, "text": "spill"})
            if progress:
                progress(2.0)
            return {"available": True, "language": "en", "segments": segs}
        with mock.patch.object(media, "ffmpeg", fake_ffmpeg), mock.patch.object(media, "transcribe", fake_transcribe):
            out = media.transcribe_long(Path("film.mp4"), duration)
        return out, cuts, calls

    def test_a_long_film_is_cut_into_ten_minute_parts_with_times_kept_whole_film_wide(self):
        out, cuts, _ = self.heard(6820.07)
        self.assertEqual(len(cuts), 12)
        self.assertEqual([c[0] for c in cuts], [n * 600.0 for n in range(12)])
        self.assertTrue(all(c[1] == 605.0 for c in cuts))
        texts = [s["text"] for s in out["segments"]]
        self.assertEqual(texts.count("spill"), 1)                      # only the last part keeps what it heard past its end
        self.assertEqual(out["segments"][1]["start"], 601.0)           # the second part's first sentence is placed at 600 s + 1
        starts = [s["start"] for s in out["segments"]]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(out["language"], "en")

    def test_a_short_video_is_heard_in_one_go(self):
        out, cuts, calls = self.heard(300)
        self.assertEqual((cuts, calls), ([], ["film.mp4"]))

    def test_a_missing_speech_model_is_reported_not_hidden(self):
        with mock.patch.object(media, "ffmpeg"), mock.patch.object(media, "transcribe", return_value={"available": False, "segments": []}):
            self.assertFalse(media.transcribe_long(Path("f.mp4"), 3600)["available"])


class Progress(unittest.TestCase):
    def test_the_job_shows_how_far_it_has_heard_not_zero(self):
        from types import SimpleNamespace
        from oddstudio.agents import analyst
        asset = SimpleNamespace(storage_key="a.mp4", duration=6000.0, width=1140, height=480, has_audio=True, analysis={})
        said = []

        def long_film(path, duration, progress):
            for t in (0.0, 3000.0, 6000.0):
                progress(t)
            return {"available": True, "language": "en", "segments": []}
        db = mock.Mock()
        with mock.patch.object(analyst, "storage"), mock.patch.object(analyst.media, "cuts", return_value=[]), \
                mock.patch.object(analyst.media, "transcribe_long", long_film):
            analyst.analyze(db, asset, lambda m, p=None: said.append((m, p)))
        marks = [p for m, p in said if p is not None]
        self.assertEqual(marks, [10, 52, 95])                      # moves from the start to the end
        self.assertIn("Heard 50 of 100 minutes", [m for m, p in said])


if __name__ == "__main__":
    unittest.main()
