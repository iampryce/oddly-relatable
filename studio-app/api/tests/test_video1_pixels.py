"""Video 1 pixel guard: the published Video 1 must stay pixel-identical while the code engine changes (classic body,
`"style_lock": null`). Both builds are checked: the hand-keyed v6 port (stories/video1_perfectionist.py) and the story JSON
(stories/json/video1_perfectionist.json), 768 frames each (32 s at 24 fps).

Every frame's SHA-256 must equal tests/fixtures/video1_frames.json, one list per build. The fixture was made from 29dc118, the last
commit where Video 1 was checked 768/768 by hand (the two builds are close but not identical to each other: the JSON build is the
compiler's version of the story, so each has its own hashes). Frame bytes depend on the cairo version and the fonts installed (the end card and labels use Poppins when present), so the
    fixture records the environment it was made in (`fingerprint`). On another environment the hash check is skipped with the reason;
    in GitHub CI a different environment FAILS, so the guard can never switch itself off there.

The fast part (16 frames, the default CI shards) runs always; all 768 frames of both builds run with ODD_SLOW_TESTS=1 (the
"Slow tests" workflow; stem `test_video1_pixels*` in slow_tests.txt).

Regenerate (only from a commit known to draw Video 1 correctly, in the CI environment):
    python tests/test_video1_pixels.py --write"""
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import cairo
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "video1_frames.json"
FPS, FRAMES = 24, 768
SAMPLE = sorted({round(k * (FRAMES - 1) / 15) for k in range(16)})        # 16 frames spread over the whole video
SLOW = os.environ.get("ODD_SLOW_TESTS") == "1"
IN_CI = os.environ.get("GITHUB_ACTIONS") == "true"


def fingerprint() -> dict:
    """What the frame bytes depend on besides the code: the cairo library, pycairo and the font the labels resolve to."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, 10, 10)
    c = cairo.Context(s)
    c.select_font_face("Poppins", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    c.set_font_size(46)
    return {"cairo": cairo.cairo_version_string(), "pycairo": cairo.version,
            "label_font_width": round(c.text_extents("PERFECTIONIST").width, 3)}


def scenes() -> dict:
    from oddstudio.code_engine.compiler import compile_story
    from oddstudio.code_engine.stories import video1_perfectionist as v1
    story = json.loads((Path(v1.__file__).parent / "json" / "video1_perfectionist.json").read_text())
    res = compile_story(story)
    assert res["flags"] == [], res["flags"]
    return {"hand": v1.build(), "json": res["scene"]}


def frame_hash(scene: dict, i: int) -> str:
    from oddstudio.code_engine.scene import frame
    return hashlib.sha256(bytes(frame(scene, i / FPS).get_data())).hexdigest()


@unittest.skipUnless(HAVE_CAIRO, "pycairo is not installed")
class Video1PixelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fix = json.loads(FIXTURE.read_text())
        cls.sc = scenes()
        fp = fingerprint()
        cls.same_env = fp == cls.fix["fingerprint"]
        cls.env_note = f"fixture made on {cls.fix['fingerprint']}, this machine is {fp}"

    def _check(self, frames):
        if not self.same_env:
            if IN_CI:
                self.fail("the CI environment no longer matches the Video 1 fixture: " + self.env_note +
                          ". Regenerate it from a commit known to draw Video 1 correctly (see this file's docstring).")
            self.skipTest("frame hashes not compared on this environment: " + self.env_note)
        for build in ("hand", "json"):
            want = self.fix["frames_sha256"][build]
            bad = [i for i in frames if frame_hash(self.sc[build], i) != want[i]]
            self.assertEqual(bad, [], f"Video 1 ({build} build) changed at {len(bad)} of {len(list(frames))} checked frames")

    def test_fixture_covers_every_frame(self):
        self.assertEqual((self.fix["fps"], self.fix["frames"]), (FPS, FRAMES))
        self.assertEqual({k: len(v) for k, v in self.fix["frames_sha256"].items()}, {"hand": FRAMES, "json": FRAMES})
        self.assertEqual((self.sc["hand"]["fps"], self.sc["hand"]["seconds"]), (FPS, FRAMES / FPS))

    def test_sample_frames_are_identical(self):
        self._check(SAMPLE)

    @unittest.skipUnless(SLOW, "all 768 frames run in the Slow tests workflow (ODD_SLOW_TESTS=1)")
    def test_all_768_frames_are_identical(self):
        self._check(range(FRAMES))


if __name__ == "__main__" and "--write" in sys.argv:
    sc = scenes()
    hashes = {b: [frame_hash(sc[b], i) for i in range(FRAMES)] for b in ("hand", "json")}
    FIXTURE.write_text(json.dumps({"made_from": sys.argv[sys.argv.index("--write") + 1] if len(sys.argv) > sys.argv.index("--write") + 1 else "",
                                   "fingerprint": fingerprint(), "fps": FPS, "frames": FRAMES, "frames_sha256": hashes}, indent=1) + "\n")
    print(f"wrote {FIXTURE} ({FRAMES} frames, {fingerprint()})")
elif __name__ == "__main__":
    unittest.main()
