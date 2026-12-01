"""The per-character spend guard and the art test plan (no network, no key, no spend)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import importlib.util  # noqa: E402

def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ODD = Path(__file__).resolve().parents[1] / "oddstudio"
art_test = _load("art_test_tool", ODD / "art_test.py")
G = art_test.G


class GuardTests(unittest.TestCase):
    def test_prices_come_from_the_published_table(self):
        self.assertAlmostEqual(G.estimate("1k", 1), 0.0378)
        self.assertAlmostEqual(G.estimate("1k", 2), 0.0396)
        self.assertAlmostEqual(G.estimate("4k", 1), 0.1233)
        with self.assertRaises(ValueError):
            G.estimate("8k", 1)

    def test_the_default_plan_is_eight_heads_and_fits_the_one_dollar_cap(self):
        calls = art_test.plan("1k")
        self.assertEqual(len(calls), 8)                       # the 8 expression heads: the code draws the body
        self.assertAlmostEqual(sum(c["usd"] for c in calls), 0.0378 + 7 * 0.0396)    # calm (1 ref) + 7 more (2 refs)
        self.assertLess(sum(c["usd"] for c in calls), 1.0)

    def test_the_cap_refuses_and_the_ledger_persists(self):
        with tempfile.TemporaryDirectory() as d:
            led = G.Ledger(Path(d) / "l.json", cap=0.05)
            led.check(0.04)
            led.record(0.04, file="a.png")
            self.assertEqual(G.Ledger.load(Path(d) / "l.json", 0.05).spent, 0.04)
            with self.assertRaises(G.SpendRefused):
                led.check(0.02)

    def test_dry_run_spends_nothing_and_needs_no_key(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(art_test.main(["--out", d]), 0)
            self.assertFalse((Path(d) / "ledger.json").exists())


if __name__ == "__main__":
    unittest.main()
