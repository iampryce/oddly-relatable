"""AI shots, step 1: the keyframe adapter (Seedream 5.5 edit) and the clip adapter (Wan 3.0 image-to-video) on
WaveSpeed, and the beat estimate. Prices and fields checked 2026-12-05 against WaveSpeed's live schemas and quotes.
No network and no spend: the WaveSpeed client is replaced by a stand-in module."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import engines as E  # noqa: E402
import oddstudio  # noqa: E402

KF, CLIP = "wavespeed-seedream-5.5-edit", "wavespeed-wan-3.0-image"
_MISSING = object()


def fake_wavespeed(**attrs):
    m = types.ModuleType("oddstudio.wavespeed")
    m.__dict__.update(attrs)
    setattr(oddstudio, "wavespeed", m)
    sys.modules["oddstudio.wavespeed"] = m
    return m


class AiShotAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.sheet, self.prev, self.last = (self.dir / n for n in ("sheet.png", "prev.png", "last.png"))
        for f in (self.sheet, self.prev, self.last):
            f.write_bytes(f.name.encode())
        self.saved_mod = sys.modules.get("oddstudio.wavespeed")
        self.saved_attr = getattr(oddstudio, "wavespeed", _MISSING)
        self.env = {k: os.environ.get(k) for k in ("WAVESPEED_API_KEY", "ODD_ENGINES_ENABLED")}
        self.calls = []

    def tearDown(self):
        if self.saved_mod is None:
            sys.modules.pop("oddstudio.wavespeed", None)
        else:
            sys.modules["oddstudio.wavespeed"] = self.saved_mod
        if self.saved_attr is _MISSING:
            if hasattr(oddstudio, "wavespeed"):
                delattr(oddstudio, "wavespeed")
        else:
            oddstudio.wavespeed = self.saved_attr
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def kf(self, **kw):
        base = dict(engine=KF, mode="reference", prompt="one full-frame vertical scene, neutral faces", duration_s=1,
                    resolution="1k", aspect_ratio="9:16", references=[str(self.sheet), str(self.prev)])
        base.update(kw)
        return E.Request(**base)

    def clip(self, **kw):
        base = dict(engine=CLIP, mode="image", prompt="static camera, he saws, she steadies the plank", duration_s=5,
                    resolution="720p", aspect_ratio="9:16", references=[str(self.prev)])
        base.update(kw)
        return E.Request(**base)

    def gen(self, r):
        return E.generate(r, ctx={"db": object(), "out": self.dir / "out.bin", "log": lambda s: None},
                          ceilings=E.Ceilings(10.0, 50.0), folder=self.dir / "rec")

    def stub(self):
        calls = self.calls

        def run(db, endpoint, body, cost, note, out, log, **kw):
            calls.append((endpoint, body, cost))
            Path(out).write_bytes(b"result")
            return {"id": "t1"}, {"request_id": "t1", "output_url": "https://x/o", "seconds": 1}
        fake_wavespeed(upload=lambda p: f"https://up/{p.name}", run=run)

    def enable(self, *ids):
        os.environ["WAVESPEED_API_KEY"] = "k"
        os.environ["ODD_ENGINES_ENABLED"] = ",".join(ids)

    # ---------------------------------------------------------------- registry, data, off by default
    def test_both_registered_with_unknown_terms_and_dated_prices(self):
        reg = E.engines()
        for eid in (KF, CLIP):
            a = reg[eid]
            self.assertEqual(a.terms.commercial, "unknown")
            self.assertEqual(a.price.checked, "2026-12-05")
            self.assertIn("live quote", a.price.source)

    def test_both_off_until_named_in_engines_enabled(self):
        os.environ["WAVESPEED_API_KEY"] = "k"
        os.environ.pop("ODD_ENGINES_ENABLED", None)
        self.stub()
        for r in (self.kf(approve=True), self.clip(approve=True)):
            self.assertIn("terms 'unknown'", E.enabled(E.get(r.engine))[1])
            with self.assertRaisesRegex(E.EngineRefused, "is off"):
                self.gen(r)
        os.environ["ODD_ENGINES_ENABLED"] = KF                     # naming one does not switch on the other
        self.assertTrue(E.enabled(E.get(KF))[0])
        self.assertFalse(E.enabled(E.get(CLIP))[0])
        self.assertEqual(self.calls, [])

    def test_off_without_a_key(self):
        os.environ.pop("WAVESPEED_API_KEY", None)
        os.environ["ODD_ENGINES_ENABLED"] = f"{KF},{CLIP}"
        try:
            from oddstudio import secrets_store  # noqa: F401  (the credential store may hold a key in a dev database)
        except Exception:
            pass
        for eid in (KF, CLIP):
            a = E.get(eid)
            if not a.key_present():
                self.assertIn("no key", E.enabled(a)[1])

    # ---------------------------------------------------------------- prices (list)
    def test_keyframe_two_references_1k_is_0_036_list(self):
        est = E.estimate_cost(self.kf())
        self.assertAlmostEqual(est.usd, 0.036)
        self.assertIn("$0.036 (1 image + 2 reference(s))", est.text())
        self.assertIn("commercial-use terms: unknown", est.text())

    def test_keyframe_2k_and_3k_refused_until_confirmed(self):
        for res in ("2k", "3k"):
            with self.assertRaisesRegex(E.EngineRefused, f"{res} not supported"):
                E.estimate_cost(self.kf(resolution=res))

    def test_keyframe_reference_limits(self):
        many = [str(self.sheet)] * 11
        with self.assertRaisesRegex(E.EngineRefused, "11 references, max 10"):
            E.estimate_cost(self.kf(references=many))
        with self.assertRaisesRegex(E.EngineRefused, "at least one reference"):
            E.estimate_cost(self.kf(references=[]))

    def test_clip_5s_720p_is_0_50_list(self):
        self.assertAlmostEqual(E.estimate_cost(self.clip()).usd, 0.50)
        self.assertAlmostEqual(E.estimate_cost(self.clip(resolution="480p")).usd, 0.25)
        self.assertAlmostEqual(E.estimate_cost(self.clip(resolution="1080p")).usd, 1.00)
        self.assertAlmostEqual(E.estimate_cost(self.clip(duration_s=2)).usd, 0.20)

    def test_clip_duration_below_2_or_above_30_refused(self):
        for d in (0, 1, 31):
            with self.assertRaisesRegex(E.EngineRefused, f"{d} s outside 2-30 s"):
                E.estimate_cost(self.clip(duration_s=d))
        self.assertAlmostEqual(E.estimate_cost(self.clip(duration_s=30)).usd, 3.00)

    def test_clip_image_counts_per_mode_and_aspects(self):
        with self.assertRaisesRegex(E.EngineRefused, "needs exactly 1 image"):
            E.estimate_cost(self.clip(references=[str(self.prev), str(self.last)]))
        with self.assertRaisesRegex(E.EngineRefused, "needs exactly 2 image"):
            E.estimate_cost(self.clip(mode="first_last"))
        with self.assertRaisesRegex(E.EngineRefused, "aspect 21:9 not supported"):
            E.estimate_cost(self.clip(aspect_ratio="21:9"))
        with self.assertRaisesRegex(E.EngineRefused, "audio requested"):
            E.estimate_cost(self.clip(audio=True))

    def test_other_engines_price_exactly_as_before(self):
        r = E.Request(engine="wavespeed-seedance-2.0-reference", mode="reference", prompt="x", duration_s=15,
                      resolution="480p", references=[str(self.sheet)])
        est = E.estimate_cost(r)
        self.assertAlmostEqual(est.usd, 1.80)
        self.assertTrue(est.text().startswith("$1.80 (15 s x $0.1200/s); "))

    # ---------------------------------------------------------------- beat estimate (free, nothing downloaded)
    def test_beat_estimates(self):
        from oddstudio.engine_adapters import estimate_beat
        reuse = estimate_beat(5)                                   # the accepted keyframe reused: clip only
        self.assertAlmostEqual(reuse["usd"], 0.50)
        self.assertEqual([x["what"] for x in reuse["lines"]], ["clip"])
        new = estimate_beat(5, keyframe_refs=2)                    # sheet + previous keyframe -> keyframe, then clip
        self.assertAlmostEqual(new["usd"], 0.536)
        self.assertEqual([x["what"] for x in new["lines"]], ["keyframe", "clip"])
        self.assertIn("$0.536", new["text"])
        self.assertAlmostEqual(estimate_beat(5, last_frame=True)["usd"], 0.50)
        with self.assertRaisesRegex(E.EngineRefused, "1 s outside 2-30 s"):
            estimate_beat(1)
        with self.assertRaisesRegex(E.EngineRefused, "2k not supported"):
            estimate_beat(5, keyframe_refs=1, keyframe_resolution="2k")

    # ---------------------------------------------------------------- the call path (client stubbed)
    def test_keyframe_call_body(self):
        self.enable(KF)
        self.stub()
        rec = self.gen(self.kf(approve=True))
        endpoint, body, cost = self.calls[0]
        self.assertEqual(endpoint, "bytedance/seedream-v5.5/edit")
        self.assertEqual(body, {"prompt": "one full-frame vertical scene, neutral faces",
                                "images": ["https://up/sheet.png", "https://up/prev.png"], "aspect_ratio": "9:16",
                                "resolution": "1k", "output_format": "png"})
        self.assertAlmostEqual(cost, 0.036)
        self.assertEqual((rec["status"], rec["job_id"], rec["estimated_usd"]), ("done", "t1", 0.036))
        self.assertEqual(len(rec["inputs"]), 2)

    def test_clip_call_body_sends_audio_off_explicitly(self):
        self.enable(CLIP)
        self.stub()
        rec = self.gen(self.clip(approve=True))
        endpoint, body, cost = self.calls[0]
        self.assertEqual(endpoint, "alibaba/wan-3.0/image-to-video")
        self.assertIn("generate_audio", body)                      # the API default is TRUE: always sent as false
        self.assertIs(body["generate_audio"], False)
        self.assertEqual(body, {"prompt": "static camera, he saws, she steadies the plank", "image": "https://up/prev.png",
                                "resolution": "720p", "aspect_ratio": "9:16", "duration": 5, "generate_audio": False,
                                "enable_prompt_expansion": False})
        self.assertAlmostEqual(cost, 0.50)
        self.assertEqual(rec["status"], "done")

    def test_clip_first_and_last_frame_and_seed(self):
        self.enable(CLIP)
        self.stub()
        self.gen(self.clip(mode="first_last", references=[str(self.prev), str(self.last)], seed=7, duration_s=2,
                           approve=True))
        _, body, cost = self.calls[0]
        self.assertEqual((body["image"], body["last_image"], body["seed"], body["duration"]),
                         ("https://up/prev.png", "https://up/last.png", 7, 2))
        self.assertIs(body["generate_audio"], False)
        self.assertAlmostEqual(cost, 0.20)

    def test_no_call_without_approval(self):
        self.enable(KF, CLIP)
        self.stub()
        for r in (self.kf(), self.clip()):
            with self.assertRaisesRegex(E.EngineRefused, "needs the owner's explicit approval"):
                self.gen(r)
        self.assertEqual(self.calls, [])
        statuses = [r["status"] for r in E.read_records(self.dir / "rec")]
        self.assertEqual(statuses, ["refused", "refused"])

    def test_dry_run_records_the_estimate_and_sends_nothing(self):
        self.enable(CLIP)
        self.stub()
        rec = self.gen(self.clip(dry_run=True))
        self.assertEqual((rec["status"], rec["estimated_usd"]), ("dry_run", 0.5))
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
