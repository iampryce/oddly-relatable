"""Video engine layer (engines.py): capability checks, cost estimates, the spend guard and the generation record.
No network and no web stack: fake adapters only."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from oddstudio import engines as E  # noqa: E402


class Fake(E.Adapter):
    id = "fake-ref-video"
    provider = "fake"
    model = "fake-1"
    caps = E.Capabilities(modes=("reference", "image"), max_refs=2, min_seconds=4, max_seconds=10,
                          resolutions=("480p", "720p"), aspect_ratios=("16:9", "1:1"))
    price = E.Price(per_second={"480p": 0.10, "720p": 0.20}, unit="per output second", source="https://example.test/price",
                    checked="2026-11-28", minimum_seconds=5)
    terms = E.Terms("yes", "https://example.test/terms", "2026-11-28")
    key_env = "FAKE_ENGINE_KEY"
    implemented = True
    calls = 0

    def submit(self, req, ctx):
        Fake.calls += 1
        return {"job_id": f"job-{Fake.calls}", "output": "/tmp/out.mp4", "actual_usd": 0.5, "seed": 7}


class Fixed(Fake):
    id = "fake-fixed"
    caps = E.Capabilities(modes=("image",), max_refs=1, durations=(5, 10), resolutions=("720p",))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.ref = self.dir / "ref.png"
        self.ref.write_bytes(b"png")
        os.environ["FAKE_ENGINE_KEY"] = "k"
        os.environ.pop("ODD_ENGINES_ENABLED", None)
        E.register(Fake())
        E.register(Fixed())
        Fake.calls = 0
        self.ceil = E.Ceilings(per_run=10.0, daily=20.0)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("FAKE_ENGINE_KEY", None)

    def req(self, **kw):
        base = dict(engine="fake-ref-video", mode="reference", prompt="two builders", duration_s=8, resolution="480p",
                    references=[str(self.ref)])
        base.update(kw)
        return E.Request(**base)

    def gen(self, r, ceil=None):
        return E.generate(r, ceilings=ceil or self.ceil, folder=self.dir / "rec")

    # cost estimates
    def test_estimate_per_second_with_minimum_and_assumptions(self):
        est = E.estimate_cost(self.req(duration_s=8))
        self.assertEqual(est.usd, 0.8)
        self.assertEqual(E.estimate_cost(self.req(duration_s=4)).billed_seconds, 5, "billed at the 5 s minimum")
        self.assertEqual(E.estimate_cost(self.req(resolution="720p", duration_s=10)).usd, 2.0)
        self.assertIn("https://example.test/price", est.text())

    # capability validation
    def test_refuses_duration_above_the_model_cap(self):
        with self.assertRaisesRegex(E.EngineRefused, "15 s outside 4-10 s"):
            E.estimate_cost(self.req(duration_s=15))

    def test_refuses_unsupported_resolution_and_fixed_lengths(self):
        with self.assertRaisesRegex(E.EngineRefused, "480p not supported"):
            E.estimate_cost(self.req(engine="fake-fixed", mode="image", resolution="480p", duration_s=5))
        with self.assertRaisesRegex(E.EngineRefused, "only 5, 10 s"):
            E.estimate_cost(self.req(engine="fake-fixed", mode="image", resolution="720p", duration_s=8))

    def test_refuses_too_many_references_missing_files_and_wrong_mode(self):
        with self.assertRaisesRegex(E.EngineRefused, "3 references, max 2"):
            E.estimate_cost(self.req(references=[str(self.ref)] * 3))
        with self.assertRaisesRegex(E.EngineRefused, "reference not found"):
            E.estimate_cost(self.req(references=[str(self.dir / "nope.png")]))
        with self.assertRaisesRegex(E.EngineRefused, "mode 'text' not supported"):
            E.estimate_cost(self.req(mode="text"))

    # enabled flag
    def test_disabled_without_key_or_with_unknown_terms(self):
        os.environ.pop("FAKE_ENGINE_KEY")
        with self.assertRaisesRegex(E.EngineRefused, "is off: no key"):
            self.gen(self.req(approve=True))

        class Unknown(Fake):
            id = "fake-unknown-terms"
            terms = E.Terms("unknown")
        E.register(Unknown())
        os.environ["FAKE_ENGINE_KEY"] = "k"
        with self.assertRaisesRegex(E.EngineRefused, "terms 'unknown'"):
            self.gen(self.req(engine="fake-unknown-terms", approve=True))
        os.environ["ODD_ENGINES_ENABLED"] = "fake-unknown-terms"   # the owner enables it by name
        self.assertEqual(self.gen(self.req(engine="fake-unknown-terms", approve=True))["status"], "done")
        os.environ.pop("ODD_ENGINES_ENABLED")

    # spend guard
    def test_paid_call_needs_explicit_approval(self):
        with self.assertRaisesRegex(E.EngineRefused, "needs the owner's explicit approval"):
            self.gen(self.req())
        self.assertEqual(Fake.calls, 0, "nothing was sent")

    def test_dry_run_never_calls_the_provider(self):
        rec = self.gen(self.req(dry_run=True))
        self.assertEqual(rec["status"], "dry_run")
        self.assertEqual(Fake.calls, 0)

    def test_per_run_ceiling_refuses_not_warns(self):
        with self.assertRaisesRegex(E.EngineRefused, "above the per-run ceiling"):
            self.gen(self.req(resolution="720p", duration_s=10, approve=True), E.Ceilings(per_run=1.0, daily=20.0))
        self.assertEqual(Fake.calls, 0)

    def test_daily_ceiling_counts_todays_records(self):
        ceil = E.Ceilings(per_run=10.0, daily=1.2)
        self.gen(self.req(duration_s=8, approve=True), ceil)          # actual $0.50 recorded
        self.gen(self.req(duration_s=5, approve=True), ceil)          # $0.50 + $0.50 = $1.00
        with self.assertRaisesRegex(E.EngineRefused, "above the daily ceiling"):
            self.gen(self.req(duration_s=5, approve=True), ceil)      # $1.00 + $0.50 > $1.20
        self.assertEqual(Fake.calls, 2)

    # generation record
    def test_record_has_everything_and_no_key(self):
        rec = self.gen(self.req(seed=3, approve=True))
        for k in ("provider", "model", "params", "estimated_usd", "actual_usd", "seed", "inputs", "output", "date", "job_id"):
            self.assertIn(k, rec)
        self.assertEqual((rec["provider"], rec["model"], rec["job_id"], rec["actual_usd"]), ("fake", "fake-1", "job-1", 0.5))
        import hashlib
        self.assertEqual(rec["inputs"][0]["sha256"], hashlib.sha256(b"png").hexdigest())
        self.assertEqual(E.poll("job-1", self.dir / "rec")["status"], "done")
        raw = "".join(f.read_text() for f in (self.dir / "rec").glob("*.jsonl"))
        self.assertNotIn('"k"', raw)
        self.assertTrue(all(json.loads(line) for line in raw.splitlines()))

    def test_refusals_are_recorded(self):
        with self.assertRaises(E.EngineRefused):
            self.gen(self.req())
        recs = E.read_records(self.dir / "rec")
        self.assertEqual(recs[-1]["status"], "refused")
        self.assertIn("approval", recs[-1]["reason"])


if __name__ == "__main__":
    unittest.main()
