"""OpenAI image spend guard and the layered plan (no network, no key, no spend)."""
import json
import tempfile
import unittest
from pathlib import Path

from oddstudio import image_guard as G
from oddstudio.code_engine.layered import plan as P


def _calls(n=2, size="1024x1024"):
    return [G.Call(id=f"l{i}", prompt="x" * 400, size=size) for i in range(n)]


class EstimateTests(unittest.TestCase):
    def test_the_measured_call_prices_back_to_its_receipt(self):
        usage = {"input_tokens_details": {"image_tokens": 4580, "text_tokens": 691},
                 "output_tokens_details": {"image_tokens": 4312}}
        self.assertAlmostEqual(G.cost_from_usage(usage), 0.1695, places=4)   # the 2026-11-24 receipt said $0.16946

    def test_estimate_is_above_the_measured_cost(self):
        c = G.Call(id="m", prompt="x" * 2764, size="1536x864", references=["a", "b", "c"])
        self.assertGreater(G.estimate_call(c).usd, 0.1695)

    def test_bad_size_and_unmeasured_quality_are_refused(self):
        with self.assertRaises(ValueError):
            G.estimate_call(G.Call(id="a", prompt="p", size="1000x1000"))
        with self.assertRaises(ValueError):
            G.estimate_call(G.Call(id="a", prompt="p", quality="low"))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.ceil = G.Ceilings(per_run=2.5, daily=4.0)

    def _sent(self):
        return []

    def test_without_approve_nothing_is_sent_and_the_refusal_is_recorded(self):
        sent = []
        with self.assertRaises(G.SpendRefused):
            G.run(_calls(), send=sent.append, ceilings=self.ceil, folder=self.d)
        self.assertEqual(sent, [])
        self.assertEqual(G.read_records(self.d)[-1]["status"], "refused")

    def test_dry_run_records_estimates_and_sends_nothing(self):
        sent = []
        recs = G.run(_calls(3), send=sent.append, dry_run=True, ceilings=self.ceil, folder=self.d)
        self.assertEqual([r["status"] for r in recs], ["dry_run"] * 3)
        self.assertEqual(sent, [])
        self.assertEqual(G.spent_today(self.d), 0)

    def test_per_run_ceiling_refuses_before_sending(self):
        with self.assertRaises(G.SpendRefused):
            G.run(_calls(30), send=lambda c: None, approve=True, ceilings=self.ceil, folder=self.d)

    def test_daily_ceiling_counts_earlier_spend(self):
        def send(c):
            return {"usage": {"input_tokens_details": {"text_tokens": 100}, "output_tokens_details": {"image_tokens": 4000}}}
        G.run(_calls(2), send=send, approve=True, ceilings=G.Ceilings(5, 0.4), folder=self.d)
        self.assertGreater(G.spent_today(self.d), 0.2)
        with self.assertRaises(G.SpendRefused):
            G.run(_calls(2), send=send, approve=True, ceilings=G.Ceilings(5, 0.4), folder=self.d)

    def test_approved_run_records_actual_cost_and_output_hash(self):
        out = self.d / "o.png"
        out.write_bytes(b"png")

        def send(c):
            return {"output": out, "usage": {"input_tokens_details": {"text_tokens": 100},
                                             "output_tokens_details": {"image_tokens": 3000}}}
        recs = G.run(_calls(1), send=send, approve=True, ceilings=self.ceil, folder=self.d)
        self.assertEqual(recs[0]["status"], "done")
        self.assertAlmostEqual(recs[0]["actual_usd"], 0.0905, places=4)
        self.assertEqual(len(recs[0]["output_sha256"]), 64)
        line = json.loads((next(self.d.glob("*.jsonl"))).read_text().splitlines()[0])
        self.assertNotIn("key", json.dumps(line).lower().replace("monkey", ""))

    def test_a_failed_send_is_not_retried_and_stays_counted(self):
        n = []

        def send(c):
            n.append(c.id)
            raise RuntimeError("boom")
        recs = G.run(_calls(2), send=send, approve=True, ceilings=self.ceil, folder=self.d)
        self.assertEqual(n, ["l0", "l1"])
        self.assertEqual([r["status"] for r in recs], ["failed_after_send"] * 2)
        self.assertGreater(G.spent_today(self.d), 0.2)


class PlanTests(unittest.TestCase):
    def test_planner_plan_fits_the_default_run_ceiling(self):
        plan = P.load("planner")
        ids = [l["id"] for l in plan["layers"]]
        for need in ("master", "head_neutral", "head_talk", "head_worried", "head_annoyed", "head_determined", "torso",
                     "upper_arm", "lower_arm", "hands", "legs", "shoes", "glasses"):
            self.assertIn(need, ids)
        total = sum(r["usd"] for r in P.table(plan))
        self.assertLess(total, G.Ceilings(2.5, 4.0).per_run)

    def test_every_prompt_repeats_style_identity_and_flat_key_background(self):
        plan = P.load("planner")
        for l in plan["layers"]:
            p = P.prompt(plan, l)
            self.assertIn("#FF00FF", p)
            self.assertIn("the Planner", p)
            self.assertNotIn("transparent background", p.lower())    # gpt-image-2 paints a fake checkerboard


if __name__ == "__main__":
    unittest.main()
