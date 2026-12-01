"""Run the API tests in SHARDS, so the suite uses every core (locally, in the container, and in CI).

  python tests/run_shard.py --shard 0 --of 4 --exclude-slow     one shard of the fast tests (what a CI matrix job runs)
  python tests/run_shard.py --jobs 8 --exclude-slow              all shards at once as 8 processes, with one summary
  python tests/run_shard.py --slow-only --shard 0 --of 2         the slow files (listed in tests/slow_tests.txt)
  python tests/run_shard.py --list --of 4                        which file goes to which shard (nothing is run)
  python tests/run_shard.py --jobs 8 --only test_posekit,test_heads   just those files (the affected tests)

Files are dealt out biggest first to the lightest shard (file size is the cost proxy), so every shard gets about the same work. Run it from
studio-app/api (the same place `python -m unittest discover -s tests` runs from)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def slow_stems() -> set:
    f = HERE / "slow_tests.txt"
    return {ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")} if f.is_file() else set()


def pick(only=None, slow: str = "all") -> list:
    files = sorted(HERE.glob("test_*.py"))
    stems = {p.stem for p in files}
    if only:
        want = {x.strip() for x in only.split(",") if x.strip()}
        missing = want - stems
        if missing:
            raise SystemExit(f"no such test file: {', '.join(sorted(missing))}")
        files = [p for p in files if p.stem in want]
    sl = slow_stems()
    if slow == "exclude":
        files = [p for p in files if p.stem not in sl]
    elif slow == "only":
        files = [p for p in files if p.stem in sl]
    return files


def deal(files: list, n: int) -> list:
    shards, load = [[] for _ in range(n)], [0] * n
    for p in sorted(files, key=lambda p: (-p.stat().st_size, p.name)):
        i = load.index(min(load))
        shards[i].append(p)
        load[i] += p.stat().st_size
    return [sorted(s, key=lambda p: p.name) for s in shards]


def run_one(files: list) -> bool:
    sys.path.insert(0, str(HERE))
    loader = unittest.TestLoader()
    suite = unittest.TestSuite(loader.loadTestsFromName(p.stem) for p in files)
    res = unittest.TextTestRunner(verbosity=1, durations=10).run(suite)
    return res.wasSuccessful()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--of", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=0, help="run all shards at once as this many processes")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--exclude-slow", action="store_true")
    g.add_argument("--slow-only", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--exact", action="store_true", help="run exactly the --only files (used for the child processes of --jobs)")
    a = ap.parse_args()
    slow = "exclude" if a.exclude_slow else "only" if a.slow_only else "all"
    files = pick(a.only, slow)
    if a.exact:
        os.environ.setdefault("ODD_ENV", "test")
        return 0 if (not files or run_one(files)) else 1
    n = a.jobs or a.of
    shards = deal(files, n)
    if a.list:
        for i, s in enumerate(shards):
            print(f"shard {i}/{n}: {sum(p.stat().st_size for p in s) // 1024} KB: {' '.join(p.stem for p in s)}")
        return 0
    os.environ.setdefault("ODD_ENV", "test")
    if not a.jobs:
        mine = shards[a.shard]
        print(f"shard {a.shard}/{n}: {len(mine)} files", flush=True)
        return 0 if (not mine or run_one(mine)) else 1
    t0, procs = time.time(), []
    for i, s in enumerate(shards):
        if not s:
            continue
        cmd = [sys.executable, str(HERE / "run_shard.py"), "--exact", "--only", ",".join(p.stem for p in s)]
        procs.append((i, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=os.getcwd())))
    bad = 0
    for i, pr in procs:
        out = pr.communicate()[0]
        tail = [ln for ln in out.splitlines() if ln.startswith(("Ran ", "OK", "FAILED", "FAIL:", "ERROR:"))]
        print(f"-- shard {i}: {' | '.join(tail) or out[-300:]}")
        if pr.returncode:
            bad += 1
            print(out[-3000:])
    print(f"{len(procs)} shards in {time.time() - t0:.0f} s: {'ALL PASSED' if not bad else f'{bad} FAILED'}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
