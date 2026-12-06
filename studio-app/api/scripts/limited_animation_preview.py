#!/usr/bin/env python3
"""Local preview of ONE limited-animation panel: a base picture held, whole-picture hard cuts to variant pictures at
given times, an optional slow push-in -> one mp4. Uses the same animation_segment() as the AI shots job. It is not a job,
not deployed, and makes no paid calls: it only downloads the pictures you point it at (https links or local files).

Run (from studio-app/api, with ffmpeg installed):
  python scripts/limited_animation_preview.py \
      --base https://example.com/base.png \
      --variant talk=https://example.com/mouth-open.png --variant sad=/path/to/sad.png \
      --timeline "0:base,1.2:talk,1.5:base,2.4:sad" \
      --seconds 4 --push-in --size 1080x1920 --out preview.mp4

--timeline  "time:picture" pairs, times going up; the picture is "base" or one of the --variant names. Before the first
            time the base shows. --size 1080x1920 (single) or 1080x960 (one half of a stacked shot).
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oddstudio.ai_shots_ffmpeg import animation_segment  # noqa: E402


def get(src: str, folder: Path, name: str) -> Path:
    dst = folder / name
    if src.startswith(("http://", "https://")):
        req = urllib.request.Request(src, headers={"User-Agent": "limited-animation-preview"})
        with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as f:
            shutil.copyfileobj(r, f)
    else:
        shutil.copyfile(src, dst)
    return dst


def parse_timeline(text: str) -> list[dict]:
    out = []
    for part in [p.strip() for p in text.split(",") if p.strip()]:
        t, _, pic = part.partition(":")
        out.append({"t": float(t), "variant": pic.strip()})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", required=True, help="the base picture (https link or file)")
    ap.add_argument("--variant", action="append", default=[], metavar="NAME=LINK", help="a variant picture; repeat")
    ap.add_argument("--timeline", default="", help='"0:base,1.2:name,1.5:base"')
    ap.add_argument("--seconds", type=float, default=3.0)
    ap.add_argument("--size", default="1080x1920")
    ap.add_argument("--push-in", action="store_true", help="slow push-in over the whole panel")
    ap.add_argument("--out", default="limited-animation-preview.mp4")
    a = ap.parse_args()
    try:
        w, h = (int(x) for x in a.size.lower().split("x"))
    except ValueError:
        ap.error("--size must look like 1080x1920")
    timeline = parse_timeline(a.timeline)
    names = {}
    for v in a.variant:
        name, _, link = v.partition("=")
        if not name or not link or name == "base":
            ap.error(f"--variant must be NAME=LINK and not 'base': {v!r}")
        names[name] = link
    for e in timeline:
        if e["variant"] != "base" and e["variant"] not in names:
            ap.error(f"the timeline uses {e['variant']!r}, which has no --variant")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        base = get(a.base, folder, "base")
        pics = {n: get(link, folder, f"variant-{i}") for i, (n, link) in enumerate(names.items())}
        out = animation_segment(base, pics, timeline, a.seconds, (w, h), a.push_in, Path(a.out).resolve())
    print(f"wrote {out} ({a.seconds:g} s, {w}x{h})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
