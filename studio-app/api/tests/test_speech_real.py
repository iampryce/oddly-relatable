"""Runs the real recognition engine on speech made by the studio's own voice (Piper). Skipped unless
SPEECH_REAL_TEST=1: it downloads a model and takes about a minute, so it is run by hand (see docs/SPEECH.md). A mocked
engine in test_speech.py proves the studio's logic; only this proves the engine itself works on a given server."""
import glob
import os
import subprocess
import unittest
from pathlib import Path
import tempfile

from oddstudio import media
from oddstudio.speech import providers, service


@unittest.skipUnless(os.environ.get("SPEECH_REAL_TEST") == "1", "set SPEECH_REAL_TEST=1 to run the real engine")
class RealEngine(unittest.TestCase):
    def test_the_configured_engine_hears_spoken_words_with_times(self):
        voices = glob.glob(os.environ.get("PIPER_VOICES_DIR", "/app/voices") + "/*.onnx")
        if not voices:
            self.skipTest("no Piper voice to make speech with")
        work = Path(tempfile.mkdtemp())
        subprocess.run(["piper", "--model", voices[0], "--output_file", str(work / "say.wav")],
                       input="Why would you say that to me? I did not mean it.", text=True, check=True, capture_output=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-t", "3", "-i", "anullsrc=r=22050:cl=mono", "-i",
                        str(work / "say.wav"), "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1", "-ac", "1", str(work / "a.wav")], check=True)
        length = media.probe(work / "a.wav")["duration"]
        heard = service.hear(providers.get(), work / "a.wav", length, None, work, lambda *a: None)
        words = [w for s in heard.segments for w in (s.words or [])]
        self.assertIn("mean", " ".join(w.text.lower() for w in words))
        self.assertTrue(all(0 <= w.start < w.end <= length + 0.5 for w in words))
        self.assertEqual(words, sorted(words, key=lambda w: w.start))
