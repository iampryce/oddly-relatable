"""Sound events (laughter, applause, crying...) from a small local model, and how they raise a moment's score."""
import subprocess

from oddstudio import audio_events, clips, detect

from .helpers import StudioTest
from .test_clipper import PLAIN, SIGNALS, talk


class AudioEvents(StudioTest):
    def test_a_sound_file_gives_one_percentage_per_half_second_for_every_group(self):
        wav = self.tmp / "noise.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=10:c=pink:a=0.3", "-ar", "16000", str(wav)], check=True)
        got = audio_events.analyse(wav)
        self.assertEqual(got["step"], 0.48)
        for group in audio_events.GROUPS:
            self.assertEqual(len(got[group]), 19, group)       # 10 s of sound = 19 windows of 0.96 s, 0.48 s apart
            self.assertTrue(all(0 <= v <= 100 for v in got[group]))
        self.assertLess(max(got["laughter"]), 40)               # noise is not laughter

    def test_a_file_without_sound_or_too_short_gives_nothing(self):
        wav = self.tmp / "short.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.5:a=0.3", "-ar", "16000", str(wav)], check=True)
        self.assertEqual(audio_events.analyse(wav)["laughter"], [])

    def test_stretches_join_close_frames_and_report_their_strength(self):
        audio = {"step": 0.48, "laughter": [0, 0, 60, 80, 70, 0, 0, 0, 0, 0, 0, 50, 0]}
        found = audio_events.ranges(audio, "laughter")
        self.assertEqual([(f["start"], f["strength"]) for f in found], [(1.0, 0.8), (5.3, 0.5)])
        self.assertEqual(audio_events.ranges(audio, "laughter", minimum=0.7), [{"start": 1.4, "end": 2.9, "strength": 0.8}])
        self.assertEqual(audio_events.ranges(audio, "applause"), [])
        self.assertEqual(audio_events.strongest(audio, "laughter", 0.0, 3.0), (0.8, 1.44))

    def test_laughter_after_a_line_makes_it_a_funnier_moment_and_says_so(self):
        sentences = clips.sentences(talk([PLAIN] * 30))
        quiet = detect.find(sentences, SIGNALS, 150, lengths=((15, 30),), each=1)[0]
        # a laugh at 62 s, just after the line that ends about then
        laugh = [0] * 320
        for i in range(129, 133):
            laugh[i] = 85
        loud = detect.find(sentences, {**SIGNALS, "audio": {"step": 0.48, "laughter": laugh}}, 150, lengths=((15, 30),), each=1)[0]
        self.assertLessEqual(loud["start"], 62.5)
        self.assertGreaterEqual(loud["end"], 61.0)
        self.assertEqual(loud["kind"], "funny")
        self.assertIn("aughter heard at 1:0", loud["reason"])
        self.assertNotEqual(quiet["kind"], "funny")
