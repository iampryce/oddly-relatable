"""Expression heads for a saved character, through the same API calls the dashboard makes: the price is shown first, the confirm
must repeat that price, the per-character $1 cap refuses before anything is sent, the job makes the 8 heads (keyed to
transparent), and the finished character is usable in a story. The WaveSpeed provider is replaced by its test hooks: no network,
no spend. Needs pycairo and PIL."""
import json
import unittest
from pathlib import Path

from helpers import Env

try:
    import cairo  # noqa: F401
    from PIL import Image, ImageDraw
    HAVE = True
except Exception:
    HAVE = False

SPEC = {"spec_version": 1, "name": "Tess", "body": {"width": "average", "height": "average"}, "hair": {"type": "none"},
        "headgear": {"type": "cap", "colour": "#D6A534"}, "accessories": []}


def fake_head(out: Path):
    im = Image.new("RGB", (420, 420), (250, 250, 250))
    d = ImageDraw.Draw(im)
    d.ellipse([60, 80, 360, 380], fill=(252, 252, 252), outline=(0, 0, 0), width=9)
    d.ellipse([140, 190, 175, 225], fill=(0, 0, 0))
    d.ellipse([245, 190, 280, 225], fill=(0, 0, 0))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class HeadsApiTests(unittest.TestCase):
    def setUp(self):
        from oddstudio import wavespeed as WS
        self.env = Env().login()
        self.c = self.env.client
        self.calls = []
        def run(endpoint, body, out):
            self.calls.append(body)
            fake_head(out)
            return {"id": f"t{len(self.calls)}", "outputs": [f"https://example.test/h{len(self.calls)}.png"]}
        WS.set_test_run(run)
        WS.set_test_upload(lambda p: f"https://example.test/up-{Path(p).name}")
        self.WS = WS

    def tearDown(self):
        self.WS.set_test_run(None)
        self.WS.set_test_upload(None)
        self.env.close()

    def saved(self):
        return self.c.post("/api/explainer/characters/saved", json={"name": "Tess", "spec": SPEC}).json()["id"]

    def test_price_first_then_confirm_then_eight_heads_and_the_character_is_ready(self):
        cid = self.saved()
        v = self.c.get(f"/api/explainer/characters/saved/{cid}/heads").json()
        self.assertEqual((v["have"], v["ready"], len(v["per_image"])), ([], False, 8))
        self.assertAlmostEqual(v["price_usd"], 0.315)                      # 1 head with 1 reference + 7 with 2
        self.assertEqual((v["spent_usd"], v["cap_usd"]), (0.0, 1.0))
        # a wrong or missing confirmation sends nothing
        r = self.c.post(f"/api/explainer/characters/saved/{cid}/heads", json={"confirm_usd": 0.01})
        self.assertEqual(r.status_code, 409)
        self.assertIn("the price is $0.32", r.json()["detail"])
        self.assertEqual(self.calls, [])
        r = self.c.post(f"/api/explainer/characters/saved/{cid}/heads", json={"confirm_usd": 0.315})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["job"]["status"], "queued")
        self.env.run_jobs(["character_heads"])
        v = self.c.get(f"/api/explainer/characters/saved/{cid}/heads").json()
        self.assertEqual((v["ready"], len(v["have"]), v["job"]["status"]), (True, 8, "succeeded"))
        self.assertAlmostEqual(v["spent_usd"], 0.315)
        self.assertEqual(len(self.calls), 8)
        # the calm head first, from the style master only; the others from the calm head and the master
        self.assertEqual(len(self.calls[0]["images"]), 1)
        self.assertEqual(len(self.calls[1]["images"]), 2)
        self.assertIn("Tess" if False else "baseball cap", self.calls[0]["prompt"])
        self.assertIn("'calm' expression", self.calls[0]["prompt"])
        img = self.c.get(v["images"]["happy"])
        self.assertEqual((img.status_code, img.headers["content-type"]), (200, "image/png"))
        # the saved character now carries its heads and compiles in a story
        spec = [x for x in self.c.get("/api/explainer/characters/saved").json() if x["id"] == cid][0]["spec"]
        self.assertEqual(spec["heads"], f"sc{cid}")
        from oddstudio.code_engine.compiler import compile_story
        story = {"schema_version": 1, "idea": "t", "title": "t", "style": "code_vector", "layout": "single", "set": "plain",
                 "characters": {"tess": spec}, "panels": [{"id": "m", "label": None, "cast": ["tess"]}],
                 "beats": [{"beat": 1, "seconds": 3, "steps": {"m": [{"who": "tess", "action": "idle", "emotion": "happy"}]}}]}
        res = compile_story(story)
        self.assertEqual(res["flags"], [])
        self.assertEqual(len(res["scene"]["panels"][0]["actors"][0]["spec"]["heads"]["order"]), 8)
        # all heads exist: nothing more to make
        self.assertEqual(self.c.post(f"/api/explainer/characters/saved/{cid}/heads", json={"confirm_usd": 0.0}).status_code, 409)

    def test_the_cap_per_character_refuses_before_anything_is_sent(self):
        from oddstudio.code_engine import heads
        cid = self.saved()
        folder = heads.work_cast_dir() / f"sc{cid}"
        folder.mkdir(parents=True)
        (folder / "ledger.json").write_text(json.dumps({"cap_usd": 1.0, "spent_usd": 0.8, "calls": [{"usd": 0.8}]}))
        v = self.c.get(f"/api/explainer/characters/saved/{cid}/heads").json()
        self.assertTrue(v["over_cap"])
        r = self.c.post(f"/api/explainer/characters/saved/{cid}/heads", json={"confirm_usd": v["price_usd"]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("cap", r.json()["detail"])
        self.assertEqual(self.calls, [])

    def test_a_character_without_headwear_or_hair_is_described_plainly(self):
        from oddstudio.code_engine import heads
        self.assertIn("plain bald round head", heads.describe({"hair": {"type": "none"}, "headgear": {"type": "none"}, "accessories": []}))
        d = heads.describe({"hair": {"type": "bun", "colour": "#3A2A20"}, "headgear": {"type": "none"}, "accessories": ["glasses"]})
        self.assertIn("bun", d)
        self.assertIn("glasses", d)


if __name__ == "__main__":
    unittest.main()
