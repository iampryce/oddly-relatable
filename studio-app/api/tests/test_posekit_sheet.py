"""The cast step of the pose-sheet renderer through the API the dashboard uses: price first (shown, then confirmed), the standard no-props clause
in every prompt, 18 poses keyed with anchors, an approval screen, a redo that is counted inside the $1.50 cap, and the approved sheet reused.
WaveSpeed is replaced by its test hooks and answers with the EXISTING stick-v3 sheet: no network, no spend."""
import os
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


FAST = ("stand", "sit", "type")                 # the default fixture: 3 poses (the base, a seated pose, the typing pose with its hands)


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class PoseSheetApiTests(unittest.TestCase):
    POSE_SUBSET = FAST

    def setUp(self):
        from oddstudio import wavespeed as WS
        from oddstudio.code_engine.posekit import sheet
        self.sheet = sheet
        self._saved = (sheet.POSES, sheet.NAMES, sheet.POSE_COUNT)
        if self.POSE_SUBSET:
            sheet.POSES = [p for p in sheet.POSES if p[0] in self.POSE_SUBSET]
            sheet.NAMES = [p[0] for p in sheet.POSES]
            sheet.POSE_COUNT = len(sheet.POSES)
        self.n = sheet.POSE_COUNT
        self.first_price = 0.0378
        self.env = Env().login()
        self.c = self.env.client
        self.calls = []

        def run(endpoint, body, out):
            self.calls.append(body)
            prompt = body["prompt"]
            pose = next(n for n, text, _ in sheet.POSES if prompt.endswith("Pose: " + text))
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(CAST / "raw" / f"{sheet.V3_RAW[pose]}.png", out)
            if "Do NOT draw a hair bun" in prompt:                       # the real model obeys the prompt: no bun in the picture (the kit draws it)
                import numpy as np
                im = Image.open(out).convert("RGBA")
                a = np.array(im)
                a[(a[..., 0].astype(int) - a[..., 2].astype(int) > 35)] = [255, 255, 255, 255]
                Image.fromarray(a, "RGBA").save(out)
            return {"id": f"t{len(self.calls)}", "outputs": [f"https://example.test/{pose}.png"]}
        WS.set_test_run(run)
        WS.set_test_upload(lambda p: f"https://example.test/up-{Path(p).name}")
        self.WS = WS

    def tearDown(self):
        self.sheet.POSES, self.sheet.NAMES, self.sheet.POSE_COUNT = self._saved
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
        self.assertEqual((v["pose_count"], v["have"], v["ready"], v["approved"]), (self.n, [], False, False))
        self.assertAlmostEqual(v["price_usd"], 0.0378 + (self.n - 1) * 0.0396, places=4)       # the first pose with 1 reference, the rest with 2
        self.assertEqual((v["spent_usd"], v["cap_usd"]), (0.0, 1.5))
        r = self.c.post(self.url(cid), json={"confirm_usd": 0.5})
        self.assertEqual(r.status_code, 409)
        self.assertIn(f"the price is ${0.0378 + (self.n - 1) * 0.0396:.2f}", r.json()["detail"])
        self.assertEqual(self.calls, [])                                               # nothing was sent

    def test_the_sheet_is_made_keyed_and_anchored_and_every_prompt_has_the_standard_clause(self):
        cid = self.saved()
        v = self.make_all(cid)
        self.assertEqual(len(self.calls), self.n)
        self.assertEqual(len(self.calls[0]["images"]), 1)                              # the base pose copies only the style
        self.assertTrue(all(len(c["images"]) == 2 for c in self.calls[1:]))            # the others copy the approved base and the style
        for c in self.calls:
            self.assertIn("No chair, no desk, no laptop, no props, nothing but the character. Plain white mitten hands without separate fingers.", c["prompt"])
            self.assertIn("BLANK face", c["prompt"])
        self.assertTrue(v["ready"])
        self.assertEqual(len(v["images"]), self.n)
        self.assertAlmostEqual(v["spent_usd"], 0.0378 + (self.n - 1) * 0.0396, places=3)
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
        self.assertGreater(int(brown.sum()), 3000, int(brown.sum()))                                        # the kit-drawn bun
        self.assertEqual(int(((np.array(raw)[..., 0].astype(int) - np.array(raw)[..., 2].astype(int) > 35) & (np.array(raw)[..., 3] > 200)).sum()), 0)   # no bun in the cut-out

    def test_every_approved_pose_image_returns_200_and_the_list_shows_thumb_spend_and_archive(self):
        cid = self.saved()
        v = self.make_all(cid)
        self.assertEqual(self.c.post(self.url(cid, "/approve")).status_code, 200)
        v = self.c.get(self.url(cid)).json()
        self.assertTrue(v["images"])
        for pose, url in v["images"].items():
            for q in ("", "?raw=1"):
                r = self.c.get(url + q)
                self.assertEqual(r.status_code, 200, f"{pose}{q}")
                self.assertTrue(r.content.startswith(b"\x89PNG"), f"{pose}{q}")
        row = next(x for x in self.c.get("/api/explainer/characters/saved").json() if x["id"] == cid)
        self.assertTrue(row["approved"])
        self.assertEqual(self.c.get(row["thumb"]).status_code, 200)             # the list's thumbnail is the stand pose
        self.assertGreater(row["spent_usd"], 0)
        self.assertEqual(self.c.post(f"/api/explainer/characters/saved/{cid}/archive").json()["archived"], True)
        row = next(x for x in self.c.get("/api/explainer/characters/saved").json() if x["id"] == cid)
        self.assertTrue(row["archived"])                                          # hidden, not deleted
        self.assertEqual(self.c.get(row["thumb"]).status_code, 200)
        self.assertNotIn(cid, [x["id"] for x in self.c.get("/api/explainer/posekit/characters").json()])
        self.assertEqual(self.c.post(f"/api/explainer/characters/saved/{cid}/archive?restore=true").json()["archived"], False)
        self.assertIn(cid, [x["id"] for x in self.c.get("/api/explainer/posekit/characters").json()])

    def test_approve_then_redo_one_pose_is_priced_counted_and_needs_a_new_approval(self):
        cid = self.saved()
        self.make_all(cid)
        sheet_dir = self.sheet  # noqa: F841
        self.assertEqual(self.c.post(self.url(cid, "/approve")).json()["approved"], True)
        v = self.c.get(self.url(cid)).json()
        self.assertAlmostEqual(v["redo_usd"]["sit"], 0.0396, places=4)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.01, "pose": "sit"})
        self.assertEqual(r.status_code, 409)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "sit"})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs(["posekit_sheet"])
        v = self.c.get(self.url(cid)).json()
        self.assertEqual(len(self.calls), self.n + 1)
        self.assertEqual(v["attempts"]["sit"], 2)                                       # retries are counted
        self.assertAlmostEqual(v["spent_usd"], 0.0378 + (self.n - 1) * 0.0396 + 0.0396, places=3)
        self.assertFalse(v["approved"])                                                 # a changed sheet is approved again
        self.assertEqual(self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "nope"}).status_code, 422)

    def test_the_cap_refuses_before_anything_is_sent(self):
        from oddstudio.code_engine import heads
        cid = self.saved()
        self.make_all(cid)
        from oddstudio import art_guard as G
        folder = heads.work_cast_dir() / f"sc{cid}" / "poses"
        lg = G.Ledger.load(folder / "ledger.json", cap=1.5)
        lg.record(1.5 - 0.0378 - (self.n - 1) * 0.0396 - 0.0396 - 0.01, file="x.png")      # leaves room for exactly one redo
        n = len(self.calls)
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "sit"})
        self.assertEqual(r.status_code, 200)
        lg.record(0.05, file="y.png")                                                    # now at the cap: the next redo is refused
        self.env.run_jobs(["posekit_sheet"])
        r = self.c.post(self.url(cid, "/redo"), json={"confirm_usd": 0.0396, "pose": "type"})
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
        self.assertEqual(len(man["poses"]), self.n)

    def test_adopting_the_existing_sheet_needs_no_paid_call(self):
        import tempfile
        folder = Path(tempfile.mkdtemp()) / "poses"
        man = self.sheet.adopt(folder, CAST, SPEC, "Mia")
        self.assertEqual(len(man["poses"]), self.n)
        self.assertEqual(self.calls, [])


@unittest.skipUnless(HAVE and os.environ.get("ODD_SLOW_TESTS") == "1", "the full 18-pose run is slow: it runs on the server (ODD_SLOW_TESTS=1)")
class PoseSheetFullRunTests(PoseSheetApiTests):
    """The same flow with the whole 18-pose sheet (price $0.71, 18 calls, every anchor found)."""
    POSE_SUBSET = None

    def test_full_price(self):
        cid = self.saved()
        v = self.c.get(self.url(cid)).json()
        self.assertEqual(v["pose_count"], 18)
        self.assertAlmostEqual(v["price_usd"], 0.0378 + 17 * 0.0396, places=4)


if __name__ == "__main__":
    unittest.main()
