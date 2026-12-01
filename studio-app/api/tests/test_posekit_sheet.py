"""The cast step of the pose-sheet renderer through the API the dashboard uses: price first (shown, then confirmed), the standard no-props clause
in every prompt, 18 poses keyed with anchors, an approval screen, a redo that is counted inside the $1.50 cap, and the approved sheet reused.
WaveSpeed is replaced by its test hooks and answers with the EXISTING stick-v3 sheet: no network, no spend."""
import shutil
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    from PIL import Image  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False

SPEC = {"spec_version": 1, "name": "Mia", "body": {"width": "slim", "height": "average"}, "hair": {"type": "bun", "colour": "#A0522D"},
        "headgear": {"type": "none"}, "accessories": []}
CAST = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "cast" / "stick-v3"


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class PoseSheetApiTests(unittest.TestCase):
    def setUp(self):
        from oddstudio import wavespeed as WS
        from oddstudio.code_engine.posekit import sheet
        self.sheet = sheet
        self.env = Env().login()
        self.c = self.env.client
        self.calls = []

        def run(endpoint, body, out):
            self.calls.append(body)
            prompt = body["prompt"]
            pose = next(n for n, text, _ in sheet.POSES if prompt.endswith("Pose: " + text))
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CAST / "raw" / f"{sheet.V3_RAW[pose]}.png", out)
            return {"id": f"t{len(self.calls)}", "outputs": [f"https://example.test/{pose}.png"]}
        WS.set_test_run(run)
        WS.set_test_upload(lambda p: f"https://example.test/up-{Path(p).name}")
        self.WS = WS

    def tearDown(self):
        self.WS.set_test_run(None)
        self.WS.set_test_upload(None)
        self.env.close()

    def saved(self):
        return self.c.post("/api/explainer/characters/saved", json={"name": "Mia", "spec": SPEC}).json()["id"]

    def url(self, cid, tail=""):
        return f"/api/explainer/characters/saved/{cid}/posesheet{tail}"

    def make_all(self, cid):
        v = self.c.get(self.url(cid)).json()
        r = self.c.post(self.url(cid), json={"confirm_usd": v["price_usd"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_sheet"])
        v = self.c.get(self.url(cid)).json()
        self.assertEqual(v["job"]["status"], "succeeded", v["job"])
        return v

    def test_price_is_shown_first_and_the_confirm_must_repeat_it(self):
        cid = self.saved()
        v = self.c.get(self.url(cid)).json()
        self.assertEqual((v["pose_count"], v["have"], v["ready"], v["approved"]), (18, [], False, False))
        self.assertAlmostEqual(v["price_usd"], 0.0378 + 17 * 0.0396, places=4)       # the first pose with 1 reference, the rest with 2
        self.assertEqual((v["spent_usd"], v["cap_usd"]), (0.0, 1.5))
        r = self.c.post(self.url(cid), json={"confirm_usd": 0.5})
        self.assertEqual(r.status_code, 409)
        self.assertIn("the price is $0.71", r.json()["detail"])
        self.assertEqual(self.calls, [])                                               # nothing was sent

    def test_the_sheet_is_made_keyed_and_anchored_and_every_prompt_has_the_standard_clause(self):
        cid = self.saved()
        v = self.make_all(cid)
        self.assertEqual(len(self.calls), 18)
        self.assertEqual(len(self.calls[0]["images"]), 1)                              # the base pose copies only the style
        self.assertTrue(all(len(c["images"]) == 2 for c in self.calls[1:]))            # the others copy the approved base and the style
        for c in self.calls:
            self.assertIn("No chair, no desk, no laptop, no props, nothing but the character. Plain white mitten hands without separate fingers.", c["prompt"])
            self.assertIn("BLANK face", c["prompt"])
        self.assertTrue(v["ready"])
        self.assertEqual(len(v["images"]), 18)
        self.assertAlmostEqual(v["spent_usd"], 0.0378 + 17 * 0.0396, places=3)
        a = v["anchors"]
        self.assertLess(abs(a["sit"]["hip"][0] - 440) + abs(a["sit"]["hip"][1] - 812), 40)          # found in the image
        self.assertLess(abs(a["type"]["hip"][0] - 395) + abs(a["type"]["hip"][1] - 820), 40)
        hands = sorted(a["type"]["hands"], key=lambda p: p[1])
        self.assertEqual(len(hands), 2)
        self.assertLess(abs(hands[0][0] - 650) + abs(hands[0][1] - 662), 60)
        self.assertEqual(self.c.get(v["images"]["stand"]).status_code, 200)

    def test_the_review_shows_each_pose_as_the_kit_renders_it_with_a_raw_toggle(self):
        import io
        import numpy as np
        cid = self.saved()
        v = self.make_all(cid)
        kit = Image.open(io.BytesIO(self.c.get(v["images"]["stand"]).content)).convert("RGBA")
        raw = Image.open(io.BytesIO(self.c.get(v["images"]["stand"] + "?raw=1").content)).convert("RGBA")
        self.assertEqual(kit.size, raw.size)                                              # anchors still line up
        h = v["anchors"]["stand"]["head"]
        box = (int(h["cx"] - h["d"] / 2.2), int(h["cy"] - h["d"] / 3), int(h["cx"] + h["d"] / 2.2), int(h["cy"] + h["d"] / 4))
        dark = lambda im: int((np.array(im.crop(box))[..., :3].sum(2) < 120).sum())
        self.assertGreater(dark(kit), dark(raw) + 600)                                    # the v3 face (eyes, brows, mouth) is on the head
        a = np.array(kit)
        brown = (a[..., 0].astype(int) - a[..., 2].astype(int) > 35) & (a[..., 3] > 200)
        self.assertGreater(int(brown.sum()), 3000)                                        # the kit-drawn bun
        self.assertEqual(int(((np.array(raw)[..., 0].astype(int) - np.array(raw)[..., 2].astype(int) > 35) & (np.array(raw)[..., 3] > 200)).sum()), 0)   # no bun in the cut-out

    def test_approve_then_redo_one_pose_is_priced_counted_and_needs_a_new_approval(self):
        cid = self.saved()
        self.make_all(cid)
        sheet_dir = self.sheet  # noqa: F841
        self.assertEqual(self.c.post(self.url(cid, "/approve")).json()["approved"], True)
        v = self.c.get(self.url(cid)).json()
        self.assertAlmostEqual(v["redo_usd"]["wave"], 0.0396, places=4)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.01, "pose": "wave"})
        self.assertEqual(r.status_code, 409)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "wave"})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_sheet"])
        v = self.c.get(self.url(cid)).json()
        self.assertEqual(len(self.calls), 19)
        self.assertEqual(v["attempts"]["wave"], 2)                                      # retries are counted
        self.assertAlmostEqual(v["spent_usd"], 0.0378 + 17 * 0.0396 + 0.0396, places=3)
        self.assertFalse(v["approved"])                                                 # a changed sheet is approved again
        self.assertEqual(self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "nope"}).status_code, 422)

    def test_the_cap_refuses_before_anything_is_sent(self):
        from oddstudio.code_engine import heads
        cid = self.saved()
        self.make_all(cid)
        from oddstudio import art_guard as G
        folder = heads.work_cast_dir() / f"sc{cid}" / "poses"
        lg = G.Ledger.load(folder / "ledger.json", cap=1.5)
        lg.record(0.74, file="x.png")                                                    # 0.71 + 0.74 = 1.45
        n = len(self.calls)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "wave"})
        self.assertEqual(r.status_code, 200)
        lg.record(0.05, file="y.png")                                                    # now 1.50: the next redo is refused
        self.env.run_jobs(["posekit_sheet"])
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "point"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("cap", r.json()["detail"])
        self.assertLessEqual(len(self.calls), n + 1)

    def test_an_approved_sheet_is_what_later_videos_use(self):
        from oddstudio.code_engine import heads
        cid = self.saved()
        self.make_all(cid)
        folder = heads.work_cast_dir() / f"sc{cid}" / "poses"
        self.assertIsNone(self.sheet.approved_manifest(folder))
        self.c.post(self.url(cid, "/approve"))
        man = self.sheet.approved_manifest(folder)
        self.assertEqual(man["identity"], "bun")
        self.assertEqual(len(man["poses"]), 18)

    def test_adopting_the_existing_sheet_needs_no_paid_call(self):
        import tempfile
        folder = Path(tempfile.mkdtemp()) / "poses"
        man = self.sheet.adopt(folder, CAST, SPEC, "Mia")
        self.assertEqual(len(man["poses"]), 18)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
