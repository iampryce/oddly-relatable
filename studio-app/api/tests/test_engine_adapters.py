"""Engine adapters (engine_adapters.py): declared data, request bodies and the call path, with the provider clients
mocked (no network, no spend)."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import engines as E  # noqa: E402


import oddstudio  # noqa: E402

_MISSING = object()


def fake_module(name, **attrs):
    """Stand-in client module, installed both in sys.modules and as the package attribute (a real module imported
    earlier by another test would otherwise win in `from . import name`)."""
    m = types.ModuleType(f"oddstudio.{name}")
    m.__dict__.update(attrs)
    setattr(oddstudio, name, m)
    return m


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sheet, self.grid = self.dir / "sheet.png", self.dir / "grid.png"
        self.sheet.write_bytes(b"sheet")
        self.grid.write_bytes(b"grid")
        self.saved = {k: sys.modules.get(k) for k in ("oddstudio.wavespeed", "oddstudio.fal", "oddstudio.shot_compare")}
        self.attrs = {k: getattr(oddstudio, k, _MISSING) for k in ("wavespeed", "fal", "shot_compare")}
        self.env = {k: os.environ.get(k) for k in ("WAVESPEED_API_KEY", "FAL_KEY", "POLLO_API_KEY", "ODD_ENGINES_ENABLED")}
        self.calls = []

    def tearDown(self):
        for k, v in self.saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        for k, v in self.attrs.items():
            if v is _MISSING:
                if hasattr(oddstudio, k):
                    delattr(oddstudio, k)
            else:
                setattr(oddstudio, k, v)
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def req(self, **kw):
        base = dict(engine="wavespeed-seedance-2.0-reference", mode="reference", prompt="@Image 1 and @Image 2 build",
                    duration_s=15, resolution="480p", references=[str(self.sheet), str(self.grid)])
        base.update(kw)
        return E.Request(**base)

    def gen(self, r, per_run=10.0):
        return E.generate(r, ctx={"db": object(), "out": self.dir / "out.mp4", "log": lambda s: None},
                          ceilings=E.Ceilings(per_run, 50.0), folder=self.dir / "rec")

    # registry and data
    def test_registered_engines_and_their_state(self):
        reg = E.engines()
        for eid in ("wavespeed-seedance-2.0-reference", "fal-kling-2.6-pro-image", "pollo-wan-3.0-reference", "fal-generic"):
            self.assertIn(eid, reg)
            a = reg[eid]
            self.assertTrue(a.terms.commercial in ("yes", "no", "unknown"))
        for row in E.table():
            if row["price"]:
                self.assertTrue(row["price"]["source"] and row["price"]["checked"], row["engine"])

    def test_seedance_two_refs_15s_480p_costs_list_price(self):
        est = E.estimate_cost(self.req())
        self.assertAlmostEqual(est.usd, 1.80)               # 15 s x $0.12 (list; WaveSpeed shows $0.108 after 10% off)
        with self.assertRaisesRegex(E.EngineRefused, "16 s outside 4-15 s"):
            E.estimate_cost(self.req(duration_s=16))
        with self.assertRaisesRegex(E.EngineRefused, "1080p not supported"):
            E.estimate_cost(self.req(resolution="1080p"))

    def test_kling_caps_at_10s_and_fixed_lengths(self):
        r = dict(engine="fal-kling-2.6-pro-image", mode="image", resolution="1080p", references=[str(self.sheet)])
        self.assertAlmostEqual(E.estimate_cost(self.req(**r, duration_s=10)).usd, 0.70)
        with self.assertRaisesRegex(E.EngineRefused, "only 5, 10 s"):
            E.estimate_cost(self.req(**r, duration_s=15))
        with self.assertRaisesRegex(E.EngineRefused, "480p not supported"):
            E.estimate_cost(self.req(**{**r, "resolution": "480p"}, duration_s=5))

    def test_pollo_and_fal_stubs_stay_off_even_with_a_key_and_owner_enable(self):
        os.environ["POLLO_API_KEY"] = "x"
        os.environ["ODD_ENGINES_ENABLED"] = "pollo-wan-3.0-reference,fal-generic"
        for eid in ("pollo-wan-3.0-reference", "fal-generic"):
            on, why = E.enabled(E.get(eid))
            self.assertFalse(on, eid)
        self.assertAlmostEqual(E.estimate_cost(self.req(engine="pollo-wan-3.0-reference")).usd, round(0.0498 * 15, 4))
        with self.assertRaisesRegex(E.EngineRefused, "is off"):
            self.gen(self.req(engine="pollo-wan-3.0-reference", approve=True))

    def test_seedance_off_until_owner_enables_it(self):
        os.environ["WAVESPEED_API_KEY"] = "k"
        os.environ.pop("ODD_ENGINES_ENABLED", None)
        with self.assertRaisesRegex(E.EngineRefused, "terms 'unknown'"):
            self.gen(self.req(approve=True))

    # the call path, provider clients mocked
    def test_seedance_call_sends_refs_duration_resolution_and_audio_off(self):
        os.environ["WAVESPEED_API_KEY"] = "k"
        os.environ["ODD_ENGINES_ENABLED"] = "wavespeed-seedance-2.0-reference"
        calls = self.calls

        def run(db, endpoint, body, cost, note, out, log, **kw):
            calls.append((endpoint, body, cost))
            Path(out).write_bytes(b"mp4")
            return {"id": "t1"}, {"request_id": "t1", "output_url": "https://x/o.mp4", "seconds": 1}
        sys.modules["oddstudio.wavespeed"] = fake_module("wavespeed", upload=lambda p: f"https://up/{p.name}", run=run)
        rec = self.gen(self.req(approve=True))
        endpoint, body, cost = calls[0]
        self.assertEqual(endpoint, "bytedance/seedance-2.0/reference-to-video")
        self.assertEqual(body["reference_images"], ["https://up/sheet.png", "https://up/grid.png"])
        self.assertEqual((body["duration"], body["resolution"], body["generate_audio"]), (15, "480p", False))
        self.assertAlmostEqual(cost, 1.80)
        self.assertEqual((rec["status"], rec["job_id"], rec["estimated_usd"]), ("done", "t1", 1.8))
        self.assertEqual(len(rec["inputs"]), 2)

    def test_seedance_refused_without_approval_makes_no_call(self):
        os.environ["WAVESPEED_API_KEY"] = "k"
        os.environ["ODD_ENGINES_ENABLED"] = "wavespeed-seedance-2.0-reference"
        sys.modules["oddstudio.wavespeed"] = fake_module("wavespeed", upload=lambda p: self.calls.append("upload"),
                                                         run=lambda *a, **k: self.calls.append("run"))
        with self.assertRaises(E.EngineRefused):
            self.gen(self.req())
        with self.assertRaises(E.EngineRefused):
            self.gen(self.req(approve=True), per_run=1.0)          # $1.80 above a $1.00 per-run ceiling
        self.assertEqual(self.calls, [])

    def test_kling_wrapper_reuses_the_existing_route(self):
        os.environ["FAL_KEY"] = "k"
        os.environ["ODD_ENGINES_ENABLED"] = "fal-kling-2.6-pro-image"
        calls = self.calls
        sys.modules["oddstudio.shot_compare"] = fake_module("shot_compare", NEGATIVE="realistic", MODELS={
            "kling-2.6-pro-i2v": {"endpoint": "fal-ai/kling-video/v2.6/pro/image-to-video", "rate": 0.07, "label": "Kling"}})

        def run(db, endpoint, label, body, cost, note, out, log, **kw):
            calls.append((endpoint, body, cost))
            Path(out).write_bytes(b"mp4")
            return {}, {"request_id": "r1"}
        sys.modules["oddstudio.fal"] = fake_module("fal", run=run)
        rec = self.gen(self.req(engine="fal-kling-2.6-pro-image", mode="image", resolution="1080p", duration_s=5,
                                references=[str(self.sheet)], approve=True))
        endpoint, body, cost = calls[0]
        self.assertEqual(endpoint, "fal-ai/kling-video/v2.6/pro/image-to-video")
        self.assertTrue(body["start_image_url"].startswith("data:image/png;base64,"))
        self.assertEqual((body["duration"], body["generate_audio"], body["negative_prompt"]), ("5", False, "realistic"))
        self.assertAlmostEqual(cost, 0.35)
        self.assertEqual((rec["actual_usd"], rec["job_id"]), (0.35, "r1"))


if __name__ == "__main__":
    unittest.main()
