"""The speech filter (VAD) drops lines shouted over crowd noise. Story 38's cone scene ("Losers!" four times, "Pass them
around!") came back with no words at all, while the same model without the filter heard them. Every stretch the first
pass leaves silent is now heard again without the filter, and only confidently heard words are kept from it."""
import sys
import types
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest import mock

from oddstudio import config
from oddstudio.speech import providers


def word(text, start, end, p):
    return NS(word=f" {text}", start=start, end=end, probability=p)


def seg(start, end, words, no_speech=0.1):
    return NS(start=start, end=end, text=" ".join(w.word.strip() for w in words), words=words, no_speech_prob=no_speech)


class FakeModel:
    """First pass (filter on) hears only the calm kitchen line; the second pass hears the shouting in the gaps."""
    calls: list = []

    def __init__(self, *a, **k):
        pass

    def transcribe(self, audio, language=None, vad_filter=True, word_timestamps=True, clip_timestamps=None, **k):
        FakeModel.calls.append({"vad": vad_filter, "clips": clip_timestamps})
        info = NS(language="en", duration=30.0)
        if vad_filter:
            if FakeModel.nothing_first:
                raise ValueError("max() arg is an empty sequence")
            return iter([seg(24.0, 26.0, [word("That's", 24.0, 24.4, 0.9), word("one", 24.4, 24.7, 0.95),
                                          word("lie.", 24.7, 25.2, 0.9)])]), info
        return iter([
            seg(7.8, 8.4, [word("Losers!", 7.8, 8.4, 0.81)]),
            seg(8.8, 9.4, [word("Losers!", 8.8, 9.4, 0.88)]),
            seg(13.8, 14.4, [word("Oh", 13.8, 14.0, 0.2), word("my", 14.0, 14.2, 0.3), word("god!", 14.2, 14.4, 0.25)]),
            seg(18.0, 19.1, [word("Pass", 18.0, 18.3, 0.97), word("them", 18.3, 18.6, 0.96), word("around!", 18.6, 19.1, 0.97)]),
            seg(28.5, 29.5, [word("Thank", 28.5, 28.9, 0.9), word("you.", 28.9, 29.5, 0.9)]),     # Whisper over music
            seg(24.1, 24.6, [word("That's", 24.1, 24.6, 0.9)]),                                   # already heard
        ]), info


class NoisyPass(unittest.TestCase):
    def setUp(self):
        FakeModel.calls, FakeModel.nothing_first = [], False
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = FakeModel
        patcher = mock.patch.dict(sys.modules, {"faster_whisper": fake})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(config.reset_settings)
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.audio = Path(self.tmp.name) / "piece0.wav"
        with wave.open(str(self.audio), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(b"\0\0" * 16000 * 30)

    def heard(self):
        return providers.FasterWhisper().transcribe(self.audio, "en")

    def texts(self, heard):
        return [s.text for s in heard.segments]

    def test_shouted_lines_in_the_silent_stretches_are_found(self):
        h = self.heard()
        self.assertEqual(self.texts(h), ["Losers!", "Losers!", "Pass them around!", "That's one lie."])
        self.assertEqual([c["vad"] for c in FakeModel.calls], [True, False])
        clips = FakeModel.calls[1]["clips"]          # only the gaps, padded: 0-24 and 26-30
        self.assertEqual(clips, [0.0, 24.15, 25.85, 30.0])

    def test_unsure_words_and_whispers_phantoms_are_not_kept(self):
        text = " ".join(self.texts(self.heard()))
        self.assertNotIn("Oh my god", text)
        self.assertNotIn("Thank you", text)
        self.assertEqual(text.count("That's"), 1)

    def test_a_clip_the_filter_found_empty_is_heard_whole(self):
        FakeModel.nothing_first = True
        h = self.heard()
        self.assertEqual(self.texts(h), ["Losers!", "Losers!", "Pass them around!", "That's"])
        self.assertEqual(FakeModel.calls[1]["clips"], [0.0, 30.0])

    def test_it_can_be_switched_off(self):
        with mock.patch.dict("os.environ", {"SPEECH_NOISY_PASS": "false"}):
            config.reset_settings()
            self.assertEqual(self.texts(self.heard()), ["That's one lie."])
        self.assertEqual(len(FakeModel.calls), 1)

    def test_silent_stretches(self):
        S = providers.Segment
        self.assertEqual(providers.silent_stretches([S(2, 3, "a"), S(3.5, 6, "b")], 10), [(0, 2), (6, 10)])
        self.assertEqual(providers.silent_stretches([], 5), [(0, 5)])
        self.assertEqual(providers.silent_stretches([S(0, 4.5, "a")], 5), [])


if __name__ == "__main__":
    unittest.main()
