"""AI shots: limited animation panels (a base picture, face variants, a timeline of whole-picture cuts, no clip step).
Schema flags, the price (variants are their own line), variants made after their base and reviewed before Continue,
a remade base taking its variants with it at the price shown, the ffmpeg cuts (real pixels), the push-in, still
shots (an empty timeline), mixed panels, and the local preview script. No network and no spend: the paid calls are
stubs, the pictures are made here."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import Env
from test_ai_shots import CLIP, HAVE, KF, SHEET, make_clip, make_png, panel, probe

API = Path(__file__).resolve().parents[1]
BASE = (200, 180, 150)
RED, GREEN = (220, 30, 30), (30, 200, 60)


def variant(vid, prompt="same frame, mouth open", refs=()):
    return {"id": vid, "prompt": prompt, "reference_urls": list(refs)}


def anim(seconds=4, variants=(), timeline=(), push_in=False):
    return {"seconds": seconds, "push_in": push_in, "variants": list(variants), "timeline": list(timeline)}


def apanel(an, refs=(SHEET, "https://cdn.test/prev.png")):
    return {"keyframe": {"prompt": "one scene, same characters, neutral face", "reference_urls": list(refs)}, "animation": an}


def alist(panels, layout="stack2", **kw):
    sl = {"version": 1, "title": "Limited", "layout": layout, "seconds_per_clip_max": 5,
          "shots": [{"id": "s1", "panels": panels, "caption": "Day one"}],
          "music": {"track_id": None}, "end_card": {"style": "channel"}}
    sl.update(kw)
    return sl


def two_variants():
    return anim(4, [variant("talk", "same frame, mouth open, red"), variant("sad", "same frame, brows up, green")],
                [{"t": 1.0, "variant": "talk"}, {"t": 2.0, "variant": "sad"}, {"t": 3.0, "variant": "base"}])


class SchemaAndPriceTests(unittest.TestCase):
    def flags(self, sl):
        from oddstudio import ai_shots as A
        return [f["where"] + ": " + f["message"] for f in A.validate(sl)]

    def test_valid_animation_and_still_panels_have_no_flags(self):
        self.assertEqual(self.flags(alist([apanel(two_variants()), apanel(anim(4))])), [])        # the second is a still shot
        self.assertEqual(self.flags(alist([apanel(anim())], layout="single")), [])                # default 3 s
        mixed = alist([apanel(anim(2)), panel(2)])
        self.assertEqual(self.flags(mixed), [])                                                  # a clip next to an animation

    def test_every_rule_is_a_flag(self):
        def one(an=None, **panel_kw):
            p = apanel(an if an is not None else anim(4))
            p.update(panel_kw)
            return alist([p], layout="single")
        cases = {
            "either a clip or an animation": one(clip=panel(2)["clip"]),
            "unknown field": one(anim(4) | {"blink": True}),
            "whole number from 1 to 30": one(anim(0)),
            "is never used in the timeline": one(anim(4, [variant("a")], [])),
            "is not 'base' or one of this panel's variants": one(anim(4, [], [{"t": 1, "variant": "ghost"}])),
            "timeline times must go up": one(anim(4, [variant("a")], [{"t": 2, "variant": "a"}, {"t": 1, "variant": "base"}])),
            "at or after the end of the panel": one(anim(4, [variant("a")], [{"t": 4, "variant": "a"}])),
            "is the held base picture": one(anim(4, [variant("base")], [{"t": 1, "variant": "base"}])),
            "used twice": one(anim(4, [variant("a"), variant("a")], [{"t": 1, "variant": "a"}])),
            "the variant prompt is missing": one(anim(4, [variant("a", prompt=" ")], [{"t": 1, "variant": "a"}])),
            "each reference must be an https link": one(anim(4, [variant("a", refs=["http://x/y.png"])], [{"t": 1, "variant": "a"}])),
            "at most 12 variants": one(anim(20, [variant(f"v{i}") for i in range(13)], [{"t": i + 1, "variant": f"v{i}"} for i in range(13)])),
            "push_in must be true or false": one(anim(4) | {"push_in": "yes"}),
        }
        for why, sl in cases.items():
            self.assertTrue(any(why in f for f in self.flags(sl)), (why, self.flags(sl)))
        sl = alist([apanel(anim(4))], layout="stack2")
        sl["shots"][0]["stacked_keyframe"] = True                                                 # a flag, never a guess
        self.assertTrue(any("not supported on a stacked keyframe" in f for f in self.flags(sl)), self.flags(sl))
        neither = alist([{"keyframe": panel(2)["keyframe"]}], layout="single")
        self.assertTrue(any("the clip is missing (or give an animation)" in f for f in self.flags(neither)))
        uneven = alist([apanel(anim(3)), apanel(anim(4))])
        self.assertTrue(any("same clip seconds" in f for f in self.flags(uneven)))

    def test_a_base_prompt_must_be_neutral(self):
        from oddstudio import ai_shots as A
        def with_prompt(prompt, an=None):
            sl = alist([apanel(an or two_variants())], layout="single")
            sl["shots"][0]["panels"][0]["keyframe"]["prompt"] = prompt
            return sl
        self.assertEqual(self.flags(with_prompt("one scene, same characters, neutral face, arms at sides")), [])
        got = self.flags(with_prompt("He is Smiling with sweat on his forehead, raised eyebrows"))
        self.assertEqual(len(got), 1, got)
        for word in ("'smiling'", "'sweat'", "'eyebrows'", "must be neutral", "Move expression words into a variant"):
            self.assertIn(word, got[0])
        self.assertTrue(got[0].startswith("shots[0].panels[0].keyframe.prompt: "))
        self.assertEqual(A.expression_words("a frowning man, frown again, SAD"), ["frowning", "frown", "sad"])
        self.assertEqual(A.expression_words("a happyish bedroom, assad street, tearoom"), [])       # whole words only
        # the prompt is never edited, and variants (and clip panels) are free to say anything
        sl = with_prompt("neutral stance", anim(4, [variant("a", "same frame, big smile, sweat drops, arms raised")],
                                                [{"t": 1, "variant": "a"}]))
        self.assertEqual(self.flags(sl), [])
        self.assertEqual(sl["shots"][0]["panels"][0]["keyframe"]["prompt"], "neutral stance")
        clip = single_clip = {"version": 1, "title": "t", "layout": "single", "seconds_per_clip_max": 5, "music": {"track_id": None},
                              "end_card": {"style": "channel"},
                              "shots": [{"id": "b", "caption": "", "panels": [panel(2)]}]}
        clip["shots"][0]["panels"][0]["keyframe"]["prompt"] = "he smiles"
        self.assertEqual(self.flags(single_clip), [])
        reused = alist([{"keyframe": {"reuse_url": "https://cdn.test/a.png"}, "animation": anim(3)}], layout="single")
        self.assertEqual(self.flags(reused), [])                                                    # no prompt to judge

    def test_prices_variants_are_their_own_line(self):
        from oddstudio import ai_shots as A
        sl = alist([apanel(two_variants())], layout="single")
        est = A.estimate_shot_list(sl)
        self.assertEqual((est["keyframes_usd"], est["variants_usd"], est["clips_usd"]), (0.036, 0.056, 0.0))   # 2 x $0.028
        self.assertAlmostEqual(est["usd"], 0.092)
        self.assertIn("2 face variant(s) $0.056", est["text"])
        self.assertEqual([s["kind"] for s in A.plan(sl)], ["keyframe", "variant", "variant"])                # no clip step
        self.assertEqual([i["variant_id"] for i in est["items"] if i["kind"] == "variant"], ["talk", "sad"])
        still = A.estimate_shot_list(alist([apanel(anim(3))], layout="single"))
        self.assertAlmostEqual(still["usd"], 0.036)                                                      # a still: the picture only
        self.assertNotIn("face variant", still["text"])
        reused = alist([{"keyframe": {"reuse_url": "https://cdn.test/a.png"}, "animation": two_variants()}], layout="single")
        self.assertAlmostEqual(A.estimate_shot_list(reused)["usd"], 0.056)                               # reused base $0 + variants

    def test_six_beats_with_twelve_bases(self):
        from oddstudio import ai_shots as A
        shots = []
        for i in range(6):
            va = lambda: anim(4, [variant(f"v{k}") for k in range(4)], [{"t": k + 0.5, "variant": f"v{k}"} for k in range(4)])
            shots.append({"id": f"b{i}", "caption": "", "panels": [apanel(va()), apanel(va())]})
        sl = alist([], layout="stack2"); sl["shots"] = shots
        est = A.estimate_shot_list(sl)
        self.assertEqual(sum(1 for s in A.plan(sl) if s["kind"] == "keyframe"), 12)                      # per-panel bases
        self.assertEqual(sum(1 for s in A.plan(sl) if s["kind"] == "variant"), 48)
        self.assertAlmostEqual(est["keyframes_usd"], 0.432)
        self.assertAlmostEqual(est["variants_usd"], 1.344)                                               # base is the only reference
        self.assertAlmostEqual(est["usd"], 1.776)
        for sh in shots:                                                                                 # one extra reference each
            for p in sh["panels"]:
                for v in p["animation"]["variants"]:
                    v["reference_urls"] = [SHEET]
        self.assertAlmostEqual(A.estimate_shot_list(sl)["usd"], 2.16)
        self.assertFalse(A.estimate_shot_list(sl)["over_ceiling"])

    def test_text_without_variants_is_unchanged(self):
        from oddstudio import ai_shots as A
        sl = {"version": 1, "title": "t", "layout": "single", "seconds_per_clip_max": 5,
              "shots": [{"id": "b1", "panels": [panel(5)], "caption": ""}], "music": {"track_id": None},
              "end_card": {"style": "channel"}}
        self.assertEqual(A.estimate_shot_list(sl)["text"].split(" List price")[0],
                         "1 picture(s) $0.036 + 1 clip(s) $0.50 = $0.54 at list price.")

    def test_timeline_spans(self):
        from oddstudio.ai_shots_ffmpeg import spans
        self.assertEqual(spans([], 3), [(0.0, 3.0, "base")])
        self.assertEqual(spans([{"t": 1, "variant": "a"}, {"t": 2, "variant": "base"}], 4),
                         [(0.0, 1.0, "base"), (1.0, 2.0, "a"), (2.0, 4.0, "base")])
        self.assertEqual(spans([{"t": 0, "variant": "a"}], 2), [(0.0, 2.0, "a")])


def centre(video: Path, t: float, half: str | None = None):
    """The colour at the middle of the video (or of its top / bottom half) at time t."""
    from PIL import Image
    png = video.parent / f"f-{video.stem}-{t}-{half}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(png)], check=True)
    im = Image.open(png).convert("RGB")
    w, h = im.size
    y = {"top": h // 4, "bottom": int(h * 0.58)}.get(half, h // 2)   # clear of the caption pill
    return im.getpixel((w // 2, y))


def near(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class FfmpegTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cuts_land_where_the_timeline_says(self):
        from oddstudio.ai_shots_ffmpeg import animation_segment
        make_png(self.tmp / "b.png", colour=BASE); make_png(self.tmp / "r.png", colour=RED); make_png(self.tmp / "g.png", colour=GREEN)
        out = animation_segment(self.tmp / "b.png", {"talk": self.tmp / "r.png", "sad": self.tmp / "g.png"},
                                [{"t": 1.0, "variant": "talk"}, {"t": 2.0, "variant": "sad"}, {"t": 3.0, "variant": "base"}],
                                4, (540, 960), False, self.tmp / "o.mp4")
        info = probe(out)
        self.assertEqual((info["size"], round(info["duration"], 1)), ((540, 960), 4.0))
        self.assertNotIn("audio", info["streams"])
        for t, want in ((0.5, BASE), (1.5, RED), (2.5, GREEN), (3.5, BASE)):
            self.assertTrue(near(centre(out, t), want), (t, centre(out, t), want))

    def test_push_in_grows_the_picture_and_keeps_the_centre(self):
        from PIL import Image, ImageDraw
        from oddstudio.ai_shots_ffmpeg import animation_segment
        im = Image.new("RGB", (540, 960), (255, 255, 255))
        d = ImageDraw.Draw(im)
        for r in range(40, 480, 40):                                     # rings: the outer ones leave the frame as it zooms
            d.ellipse((270 - r, 480 - r, 270 + r, 480 + r), outline=(0, 0, 0), width=6)
        im.save(self.tmp / "b.png")
        still = animation_segment(self.tmp / "b.png", {}, [], 3, (540, 960), False, self.tmp / "still.mp4")
        push = animation_segment(self.tmp / "b.png", {}, [], 3, (540, 960), True, self.tmp / "push.mp4")
        self.assertEqual(round(probe(push)["duration"], 1), 3.0)
        first, last = centre(push, 0.0), centre(push, 2.9)
        self.assertTrue(near(first, centre(still, 0.0), 30))             # starts exactly like the still
        # the rings spread outward: a pixel that is ring-black in the still is no longer black near the end
        from PIL import Image as I
        def px(video, t, x, y):
            p = self.tmp / f"p-{video.stem}-{t}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(video), "-frames:v", "1", str(p)], check=True)
            return I.open(p).convert("L").getpixel((x, y))
        moved = [abs(px(push, 2.9, 270 + r, 480) - px(still, 2.9, 270 + r, 480)) for r in range(40, 280, 40)]
        self.assertGreater(max(moved), 100)
        self.assertEqual(first, centre(push, 0.0))

    def test_a_missing_picture_is_an_error_not_a_guess(self):
        from oddstudio.ai_shots_ffmpeg import animation_segment
        make_png(self.tmp / "b.png")
        with self.assertRaisesRegex(ValueError, "no such picture"):
            animation_segment(self.tmp / "b.png", {}, [{"t": 1, "variant": "ghost"}], 3, (540, 960), False, self.tmp / "o.mp4")

    def test_local_preview_script(self):
        make_png(self.tmp / "b.png", colour=BASE); make_png(self.tmp / "r.png", colour=RED)
        out = self.tmp / "preview.mp4"
        r = subprocess.run([sys.executable, str(API / "scripts" / "limited_animation_preview.py"), "--base", str(self.tmp / "b.png"),
                            "--variant", f"talk={self.tmp / 'r.png'}", "--timeline", "0:base,1:talk,2:base", "--seconds", "3",
                            "--size", "540x960", "--push-in", "--out", str(out)], capture_output=True, text=True,
                           env={**os.environ, "PYTHONPATH": str(API)})
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertEqual((probe(out)["size"], round(probe(out)["duration"], 1)), ((540, 960), 3.0))
        self.assertTrue(near(centre(out, 1.5), RED, 60))
        bad = subprocess.run([sys.executable, str(API / "scripts" / "limited_animation_preview.py"), "--base", str(self.tmp / "b.png"),
                              "--timeline", "1:ghost", "--out", str(out)], capture_output=True, text=True,
                             env={**os.environ, "PYTHONPATH": str(API)})
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("no --variant", bad.stderr)


@unittest.skipUnless(HAVE, "pycairo and ffmpeg needed")
class RunTests(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ("WAVESPEED_API_KEY", "ODD_ENGINES_ENABLED", "ODD_ENGINE_RUN_CEILING_USD")}
        os.environ["WAVESPEED_API_KEY"] = "test-key"
        os.environ["ODD_ENGINES_ENABLED"] = f"{KF},{CLIP}"
        self.env = Env().login()
        self.c = self.env.client
        from oddstudio import ai_shots_job as J, wavespeed
        self.calls = []
        wavespeed.set_test_upload(lambda p: f"https://up.test/{p.name}")
        wavespeed.set_test_run(self.fake_run)
        J.set_test_fetch(lambda url, dst: make_png(Path(dst)))

    def tearDown(self):
        from oddstudio import ai_shots_job as J, wavespeed
        wavespeed.set_test_upload(None); wavespeed.set_test_run(None); J.set_test_fetch(None)
        self.env.close()
        for k, v in self.saved.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def fake_run(self, endpoint, body, out):
        self.calls.append((endpoint, body))
        if endpoint.startswith("bytedance/"):
            colour = RED if "red" in body["prompt"] else GREEN if "green" in body["prompt"] else BASE
            make_png(Path(out), (480, 480) if body["aspect_ratio"] == "1:1" else (360, 640), colour)
        else:
            make_clip(Path(out), body["duration"], body["aspect_ratio"])
        return {"id": f"task{len(self.calls)}", "outputs": [f"https://cdn.test/out{len(self.calls)}"]}

    def make(self, sl):
        run = self.c.post("/api/ai-shots/runs", json={"shot_list": sl}).json()
        self.assertEqual(run["flags"], [], run["flags"])
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{run['id']}/approve", json={"usd": run["estimate_usd"]}).status_code, 200)
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{run['id']}/start").status_code, 200)
        return run

    def get(self, rid):
        return self.c.get(f"/api/ai-shots/runs/{rid}").json()

    def local(self, key):
        from oddstudio.storage import storage
        dst = self.env.tmp / "dl" / Path(key).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        return storage().get_to_file(key, dst)

    def test_variants_follow_their_base_wait_for_continue_and_cut_in_the_preview(self):
        sl = alist([apanel(two_variants()), apanel(anim(4, push_in=True))])
        run = self.make(sl)
        rid = run["id"]
        self.assertAlmostEqual(run["estimate_usd"], 0.036 * 2 + 0.056)                  # two bases + two variants, no clip
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "keyframes_ready")                                # the owner reviews base AND variants
        self.assertEqual([s["kind"] for s in v["steps"]], ["keyframe", "variant", "variant", "keyframe"])
        self.assertTrue(all(s["status"] == "done" and s["has_file"] for s in v["steps"]))
        self.assertEqual(len(self.calls), 4)
        self.assertTrue(all(c[0].startswith("bytedance/") for c in self.calls))         # no clip call exists
        self.assertEqual(self.calls[1][1]["images"][0], "https://up.test/s1-p0-keyframe.png")   # a variant edits ITS base
        self.assertEqual(self.calls[1][1]["resolution"], "1k")
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/continue").status_code, 200)
        self.env.run_jobs()
        self.assertEqual(len(self.calls), 4)                                            # nothing more was sent
        v = self.get(rid)
        self.assertEqual(v["status"], "ready", v["error"])
        prev = self.local(self.env_preview_key(rid))
        info = probe(prev)
        self.assertEqual((info["size"], round(info["duration"], 0)), ((1080, 1920), 6.0))     # 4 s shot + 2 s end card
        for t, want in ((0.5, BASE), (1.5, RED), (2.5, GREEN), (3.5, BASE)):
            self.assertTrue(near(centre(prev, t, "top"), want), (t, centre(prev, t, "top")))
        self.assertTrue(near(centre(prev, 1.5, "bottom"), BASE))                        # the other panel did not change

    def env_preview_key(self, rid):
        from oddstudio.db import new_session
        from oddstudio.models import AiShotRun
        with new_session() as s:
            return s.get(AiShotRun, rid).preview_key

    def test_a_remade_base_takes_its_variants_with_it_at_the_price_shown(self):
        sl = alist([apanel(anim(4, [variant("talk", "red")], [{"t": 1, "variant": "talk"}])), apanel(anim(4))])
        rid = self.make(sl)["id"]
        self.env.run_jobs()
        steps = self.get(rid)["steps"]
        base = steps[0]
        price = self.c.get(f"/api/ai-shots/runs/{rid}/steps/{base['id']}/retry").json()
        self.assertAlmostEqual(price["usd"], 0.036 + 0.028)
        self.assertIn("face variant", price["text"])
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/steps/{base['id']}/retry", json={"usd": 0.036}).status_code, 409)
        n = len(self.calls)
        no = self.c.post(f"/api/ai-shots/runs/{rid}/steps/{base['id']}/retry", json={"usd": 0.064, "prompt": "he is smiling"})
        self.assertEqual(no.status_code, 422)                                           # a new base prompt is held to the rule too
        self.assertIn("must be neutral", no.json()["detail"])
        self.assertEqual((len(self.calls), self.get(rid)["status"]), (n, "keyframes_ready"))
        r = self.c.post(f"/api/ai-shots/runs/{rid}/steps/{base['id']}/retry", json={"usd": 0.064, "prompt": "flatter stance"})
        self.assertEqual(r.status_code, 200, r.text)
        self.env.run_jobs()
        self.assertEqual(len(self.calls), n + 2)                                        # the base, then its variant
        self.assertEqual(self.calls[n][1]["prompt"], "flatter stance")
        self.assertEqual(self.get(rid)["status"], "keyframes_ready")                    # back to waiting for Continue
        # a variant alone is its own price
        var = [s for s in self.get(rid)["steps"] if s["kind"] == "variant"][0]
        self.assertAlmostEqual(self.c.get(f"/api/ai-shots/runs/{rid}/steps/{var['id']}/retry").json()["usd"], 0.028)

    def test_mixed_clip_and_animation_panels_and_a_still_shot(self):
        sl = alist([panel(2), apanel(anim(2, [variant("talk", "red")], [{"t": 0.5, "variant": "talk"}]))])
        sl["shots"][0]["panels"][0]["keyframe"]["reference_urls"] = [SHEET, "https://cdn.test/p.png"]
        sl["shots"].append({"id": "s2", "caption": "", "panels": [apanel(anim(3)), apanel(anim(3))]})   # a still shot, two panels
        run = self.make(sl)
        rid = run["id"]
        self.assertAlmostEqual(run["estimate_usd"], 0.036 + 0.2 + 0.036 + 0.028 + 0.036 * 2)
        self.env.run_jobs()
        self.assertEqual(self.c.post(f"/api/ai-shots/runs/{rid}/continue").status_code, 200)
        self.env.run_jobs()
        v = self.get(rid)
        self.assertEqual(v["status"], "ready", v["error"])
        self.assertEqual(sum(1 for c in self.calls if not c[0].startswith("bytedance/")), 1)           # one clip only
        self.assertTrue(all(c[1].get("generate_audio") is False for c in self.calls if not c[0].startswith("bytedance/")))
        prev = self.local(self.env_preview_key(rid))
        self.assertEqual(round(probe(prev)["duration"], 0), 7.0)                        # 2 + 3 s + the end card


if __name__ == "__main__":
    unittest.main()
