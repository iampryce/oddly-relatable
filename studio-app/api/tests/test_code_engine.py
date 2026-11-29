"""Code engine (code_engine/ + the `code` engine provider). Rendering tests need pycairo (CI installs it; the worker
image has it); they are skipped where cairo is missing. No network, no spend."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import engines as E  # noqa: E402

try:
    import cairo  # noqa: F401
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False


def req(**kw):
    base = dict(engine="code-engine", mode="code", prompt=json.dumps({"story": "video1_perfectionist", "set": "B"}),
                duration_s=32, resolution="1080p", aspect_ratio="9:16")
    base.update(kw)
    return E.Request(**base)


class ProviderTests(unittest.TestCase):
    def test_code_provider_is_free_enabled_and_needs_no_key_or_approval(self):
        a = E.get("code-engine")
        self.assertEqual((a.provider, a.terms.commercial), ("code", "yes"))
        self.assertEqual(E.enabled(a), (True, "on"))
        self.assertEqual(E.estimate_cost(req()).usd, 0.0)
        with self.assertRaisesRegex(E.EngineRefused, "121 s outside 1-120 s"):
            E.estimate_cost(req(duration_s=121))
        with self.assertRaisesRegex(E.EngineRefused, "480p not supported"):
            E.estimate_cost(req(resolution="480p"))


@unittest.skipUnless(HAVE_CAIRO, "pycairo not installed")
class RenderTests(unittest.TestCase):
    def test_three_frames_have_the_right_size_and_are_not_blank(self):
        from oddstudio.code_engine.layout import frame
        from oddstudio.code_engine.stories import load
        story = load("video1_perfectionist")
        for t in (1.0, 15.0, 31.0):
            s = frame(story, t, "sunset-site")
            self.assertEqual((s.get_width(), s.get_height()), (1080, 1920))
            data = bytes(s.get_data())
            sample = data[:: 4 * 997]
            self.assertGreater(len(set(sample)), 20, f"frame at {t} s looks blank")

    def test_sets_resolve_by_id_and_letter(self):
        from oddstudio.code_engine.sets import SETS, set_id
        self.assertEqual(set_id("B"), "sunset-site")
        self.assertIn("workshop", SETS)
        with self.assertRaises(KeyError):
            set_id("Z")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_two_second_smoke_render_through_the_engine_layer(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            rec = E.generate(req(duration_s=2), ctx={"out": d / "smoke.mp4", "log": lambda s: None},
                             ceilings=E.Ceilings(10, 20), folder=d / "rec")
            self.assertEqual((rec["status"], rec["estimated_usd"], rec["actual_usd"]), ("done", 0.0, 0.0))
            out = Path(rec["output"])
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                                    "-of", "json", str(out)], capture_output=True, text=True, check=True)
            info = json.loads(probe.stdout)
            self.assertEqual((info["streams"][0]["width"], info["streams"][0]["height"]), (1080, 1920))
            self.assertAlmostEqual(float(info["format"]["duration"]), 2.0, delta=0.1)
            # music: a 5 s tone is trimmed to the video and faded out
            tone = d / "tone.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=5", str(tone)], check=True)
            from oddstudio.code_engine.music import add_music
            r = add_music(out, d / "music.mp4", tone)
            self.assertAlmostEqual(r["seconds"], 2.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
