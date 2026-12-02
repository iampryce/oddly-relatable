"""The acting layer of the pose-sheet kit (silent explainers): caption chunks, hook bubble, listener reactions, transitions, eased camera, idle life, SFX."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    import cairo  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False

FPS = 24


class ChunkTests(unittest.TestCase):
    def test_chunks_are_two_to_four_words_read_at_about_three_words_a_second(self):
        from oddstudio.code_engine.posekit import acting
        for n in range(2, 13):
            text = " ".join(f"w{i}" for i in range(n))
            ch = acting.chunks(text, 6.0, FPS)
            self.assertEqual(sum(len(c["words"]) for c in ch), n)
            for c in ch:
                self.assertTrue(2 <= len(c["words"]) <= 4, (n, [len(x["words"]) for x in ch]))
            self.assertEqual(ch[0]["start_f"], 0)                                      # timed to the beat's start (no audio)
            for a, b in zip(ch, ch[1:]):
                self.assertEqual(a["end_f"], b["start_f"])                              # back to back
            self.assertEqual(ch[-1]["end_f"], 6 * FPS)                                  # the last chunk stays to the end of the beat
            for c in ch[:-1]:                                                           # reading time ~ words / 3 per second
                self.assertAlmostEqual((c["end_f"] - c["start_f"]) / FPS, len(c["words"]) / 3.0, delta=0.2)
        self.assertEqual(len(acting.chunks("HELLO", 2.0, FPS)), 1)
        self.assertEqual(acting.chunks("", 2.0, FPS), [])

    def test_the_emphasis_word_is_found_in_its_chunk_and_gives_the_moment(self):
        from oddstudio.code_engine.posekit import acting
        text = "FIVE MORE MINUTES PLEASE I BEG"
        ch = acting.chunks(text, 4.0, FPS, "please")
        hit = [c for c in ch if c["emph"] is not None]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["words"][hit[0]["emph"]], "PLEASE")
        self.assertEqual(acting.emphasis_frame(text, 4.0, FPS, "PLEASE"), hit[0]["start_f"])
        self.assertIsNone(acting.emphasis_frame(text, 4.0, FPS, "nothing"))

    def test_a_beat_is_never_shorter_than_its_caption_takes_to_read(self):
        from oddstudio.code_engine.posekit import acting
        self.assertGreaterEqual(acting.min_beat_seconds("ONE TWO THREE FOUR FIVE SIX"), 2.0)
        self.assertEqual(acting.min_beat_seconds(""), 0.8)


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class OverlayTests(unittest.TestCase):
    def test_the_caption_pops_in_over_four_frames_sits_mid_lower_and_the_emphasis_word_has_the_accent_colour(self):
        import numpy as np
        from PIL import Image
        from oddstudio.code_engine.posekit import captions
        W, H = 720, 1280
        sizes = []
        for age in range(0, 6):
            lay = captions.chunk_layer((W, H), ["FIVE", "MORE", "MINUTES"], 2, age)
            a = np.array(lay)[..., 3] > 0
            ys, xs = np.nonzero(a)
            sizes.append(xs.max() - xs.min())
            self.assertLessEqual(ys.max(), 0.76 * H + 2, age)                              # never inside the bottom 18 % UI zone
        self.assertLess(sizes[0], sizes[3])                                                # it grows in ...
        self.assertGreater(sizes[1], sizes[3])                                             # ... with a bounce past full size ...
        self.assertEqual(sizes[3], sizes[4])                                               # ... and is steady from frame 4
        rgb = np.array(captions.chunk_layer((W, H), ["FIVE", "MORE", "MINUTES"], 2, 9))
        accent = (abs(rgb[..., 0].astype(int) - 255) < 6) & (abs(rgb[..., 1].astype(int) - 214) < 8) & (rgb[..., 2] < 40) & (rgb[..., 3] > 200)
        white = (rgb[..., :3].min(2) > 245) & (rgb[..., 3] > 200)
        self.assertGreater(int(accent.sum()), 500)                                         # the emphasis word is in the accent colour ...
        self.assertGreater(int(white.sum()), 500)                                          # ... the other words are white

    def test_the_hook_bubble_sits_below_the_platform_top_bar_for_two_seconds_and_fades(self):
        import numpy as np
        from oddstudio.code_engine.posekit import acting, captions
        W, H = 720, 1280
        k = round(acting.HOOK_SECONDS * FPS)
        a = np.array(captions.hook_layer((W, H), "WHY DO WE ALWAYS HIT SNOOZE?", 10, k))[..., 3]
        ys, _ = np.nonzero(a > 0)
        self.assertGreaterEqual(ys.min(), 0.105 * H - 4)                                  # below the platform's top bar
        self.assertLess(ys.max(), 0.19 * H)                                                # one line: it leaves room for the caption under it
        faded = np.array(captions.hook_layer((W, H), "WHY DO WE ALWAYS HIT SNOOZE?", k - 1, k))[..., 3]
        self.assertLess(int(faded.max()), int(a.max()))                                    # the last frames fade out
        self.assertEqual(acting.hook_track(100, FPS, "x")[k - 1], k - 1)
        self.assertIsNone(acting.hook_track(100, FPS, "x")[k])
        self.assertEqual(acting.hook_track(10, FPS, ""), [None] * 10)


class BitTests(unittest.TestCase):
    def _per(self, n=96):
        mk = lambda cx: [{"beat": 0 if i < n else 1, "cx": cx, "pose": "stand", "face": "calm", "head": "front"} for i in range(n)]
        return {"Mia": mk(300.0), "Bo": mk(700.0)}

    def test_the_listener_reacts_three_to_six_frames_after_the_emphasis_word_and_the_speaker_does_not(self):
        from oddstudio.code_engine.posekit import acting
        for bi in range(4):                                                                # the delay varies with the beat, always 3..6
            per = self._per()
            beats = [{"who": "Mia", "text": "I NEVER SAID THAT AT ALL", "emphasis": "NEVER", "intent": "complaining", "dur": 4.0}]
            beats = beats * (bi + 1)
            per_bi = {k: [dict(s, beat=bi) for s in v] for k, v in per.items()}
            out = acting.apply_reactions(per_bi, beats, FPS)
            self.assertEqual(len(out), 1, out)
            r = out[0]
            self.assertEqual((r["listener"], r["bit"]), ("Bo", "wince"))                   # a complaint makes the listener wince
            self.assertTrue(3 <= r["start_frame"] - r["emphasis_frame"] <= 6, r)
            self.assertEqual(r["emphasis_frame"], acting.emphasis_frame(beats[0]["text"], 96 / FPS, FPS, "NEVER"))
            bo, mia = per_bi["Bo"], per_bi["Mia"]
            first = next(i for i, s in enumerate(bo) if s.get("bit"))
            self.assertEqual(first, r["start_frame"])                                       # nothing moves before the reaction starts
            self.assertTrue(any(abs(s.get("dx", 0)) > 3 for s in bo[first:first + r["frames"]]))
            self.assertFalse(any(s.get("bit") for s in mia))                                # the speaker keeps acting, it does not react to itself

    def test_the_intent_chooses_the_reaction(self):
        from oddstudio.code_engine.posekit import acting
        self.assertEqual(acting.reaction_for("complaining about the alarm"), "wince")
        self.assertEqual(acting.reaction_for("announcing a big surprise"), "eyebrow_raise")
        self.assertEqual(acting.reaction_for("asking if it is true"), "head_tilt")
        self.assertEqual(acting.reaction_for("lying about it"), "glance_away")
        self.assertEqual(acting.reaction_for("the phone is ringing"), "phone_shake")
        self.assertEqual(acting.reaction_for("something else"), "head_tilt")                 # the default
        self.assertEqual(acting.reaction_for("complaining", "glance_away"), "glance_away")   # an explicit one wins

    def test_every_bit_is_deterministic_and_each_one_moves_something_the_kit_can_draw(self):
        from oddstudio.code_engine.posekit import acting
        for name in acting.BITS:
            n = acting.bit_frames(name, FPS)
            a = [acting.bit_pose(name, i, n, 1, "3q_right") for i in range(n)]
            self.assertEqual(a, [acting.bit_pose(name, i, n, 1, "3q_right") for i in range(n)])
            self.assertTrue(any(d.get(k) for d in a for k in ("dx", "dy", "brow", "gaze", "head", "face")), name)
        self.assertEqual(set(acting.REACTION_BITS), {"wince", "eyebrow_raise", "head_tilt", "glance_away", "phone_shake"})

    def test_idle_life_never_runs_inside_a_hold(self):
        from oddstudio.code_engine.posekit import acting
        n = 96
        states = [{"beat": 0, "pose": "stand", "cx": 500.0} for _ in range(n)]
        acting.idle_life(states, [{"hold": 0.5}], FPS)
        k = n - round(0.5 * FPS)
        self.assertTrue(any(abs(s.get("dx", 0)) > 0.2 for s in states[:k]))                 # alive while the beat plays
        self.assertTrue(all("dx" not in s and "gaze" not in s and s.get("held") for s in states[k:]))      # still while it lands

    def test_sfx_events_fire_when_the_emphasis_word_appears(self):
        from oddstudio.code_engine.posekit import acting
        states = [{"beat": 0}] * 48 + [{"beat": 1}] * 72
        beats = [{"text": "HELLO THERE", "sfx": "ding"}, {"text": "FIVE MORE MINUTES PLEASE I BEG", "emphasis": "PLEASE", "sfx": "alarm"}]
        ev = acting.sfx_events(states, beats, FPS)
        self.assertEqual([e["name"] for e in ev], ["ding", "alarm"])
        self.assertEqual(ev[0]["t"], 0.0)
        self.assertAlmostEqual(ev[1]["t"], (48 + acting.emphasis_frame(beats[1]["text"], 3.0, FPS, "PLEASE")) / FPS, places=2)


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class MotionTests(unittest.TestCase):
    def test_the_camera_eases_in_and_out_and_holds_still_for_a_standing_actor(self):
        from oddstudio.code_engine.posekit import render
        n = 120
        # an actor stands, walks 400 px in 2 s, stands again
        xs = [500.0] * 24 + [500.0 + 400.0 * min(1.0, i / 48.0) for i in range(48)] + [900.0] * 48
        states = [{"cx": x, "walk": 24 <= i < 72} for i, x in enumerate(xs)]
        render.follow_camera(states, 1080, 720, fps=FPS)
        cam = [s["cam"] for s in states]
        vel = [b - a for a, b in zip(cam, cam[1:])]
        acc = [b - a for a, b in zip(vel, vel[1:])]
        self.assertAlmostEqual(vel[0], 0.0, delta=0.01)                                     # starts from rest
        self.assertLess(abs(vel[-1]), 0.5)                                                  # and settles
        self.assertLess(max(abs(a) for a in acc), 4.0, "no jerk: the camera never changes speed abruptly")
        self.assertGreaterEqual(min(cam), 0.0)
        self.assertLessEqual(max(cam), 1080 - 720 + 1e-6)
        still = [{"cx": 500.0 + (3 if i % 2 else -3), "walk": False} for i in range(60)]
        render.follow_camera(still, 1080, 720, fps=FPS)
        self.assertLess(max(s["cam"] for s in still) - min(s["cam"] for s in still), 0.5)   # a standing actor's tiny moves do not shake the frame

    def test_every_pose_change_is_a_hard_cut_with_a_small_hop_and_never_a_see_through_cross_fade(self):
        from oddstudio.code_engine.posekit import bedroom, render
        kit = render.Kit("stick-v3", bedroom.draw())
        story = {"title": "t", "character": "stick-v3", "set": "bedroom", "fps": FPS, "seconds": 6.0,
                 "walk": {"keys": ["walk_contact_a", "walk_pass", "walk_contact_b", "walk_pass"], "start_x": 60}, "blinks": [],
                 "beats": [{"do": "stand", "pose": "stand", "dur": 2.0, "face": "calm"}, {"do": "sit", "pose": "sit", "dur": 2.0, "face": "calm"},
                           {"do": "stand", "pose": "point", "dur": "rest", "face": "calm"}]}
        states, _ = render.plan(story, kit)
        for beat in (1, 2):                                                                  # stand -> sit and sit -> stand: a hard cut + hop, no cross-fade
            frames = [s for s in states if s["beat"] == beat and s.get("from")]
            self.assertTrue(1 <= len(frames) <= 3 and all(s["hard"] for s in frames), (beat, len(frames)))
        story["beats"][1:] = [{"do": "stand", "pose": "point", "dur": 2.0, "face": "calm"}, {"do": "stand", "pose": "wave", "dur": "rest", "face": "calm"}]
        states, _ = render.plan(story, kit)
        for beat in (1, 2):                                                                  # a pose change on the floor: a hard cut + hop (no cross-fade, so no see-through double)
            fr = [s for s in states if s["beat"] == beat and s.get("from")]
            self.assertTrue(1 <= len(fr) <= 3 and all(s["hard"] for s in fr), (beat, len(fr)))
        self.assertFalse(any(s.get("from") for s in states if s["beat"] == 0))               # nothing blends into the very first frame

    def test_the_face_draws_gaze_and_raised_brows(self):
        import numpy as np
        from oddstudio.code_engine.posekit import bedroom, render
        kit = render.Kit("stick-v3", bedroom.draw())
        base = np.array(kit.face("calm", False, "front")).astype(int)
        up = np.array(kit.face("calm", False, "front", 1.0, (0.0, 0.0), 11)).astype(int)
        look = np.array(kit.face("calm", False, "front", 1.0, (2.3, 0.0), 0)).astype(int)
        dark = lambda a: np.nonzero((a[..., :3].sum(2) < 150) & (a[..., 3] > 200))
        ys0, ys1 = dark(base)[0], dark(up)[0]
        self.assertLess(float(ys1.min()), float(ys0.min()) - 2)                              # the brows went up
        x0, x1 = dark(base)[1], dark(look)[1]
        self.assertNotEqual(int(x0.sum()), int(x1.sum()))                                    # the pupils moved


@unittest.skipUnless(HAVE, "pycairo and PIL needed")
class SceneTests(unittest.TestCase):
    """The sample story (two characters, six beats, reactions, a stand-up at the end) planned exactly as the renderer does."""
    STORY = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "posekit" / "stories" / "snooze_acting.json"
    CAST = Path(__file__).resolve().parent.parent / "oddstudio" / "code_engine" / "cast" / "stick-v3"

    @classmethod
    def setUpClass(cls):
        from oddstudio.code_engine.posekit import compile as C, render, sets
        man = json.loads((cls.CAST / "manifest.json").read_text())
        story = json.loads(cls.STORY.read_text())
        cls.render = render
        cls.comp = C.compile_story(story, {"Mia": man, "Bo": man}, FPS)
        assert not cls.comp["flags"], cls.comp["flags"]
        cls.ks = cls.comp["kit_story"]
        layers = sets.draw(cls.ks["set"])
        cls.kits = {n: render.Kit("stick-v3", layers) for n in cls.ks["actors"]}
        cls.per, cls.notes, cls.cams = render.scene_plan(cls.ks, cls.kits)
        cls.n = len(cls.per["Mia"])

    def boxes(self, i):
        return {a: self.kits[a].state_boxes(self.per[a][i])["full"] for a in self.per}

    def test_every_frame_both_actors_are_fully_inside_the_frame_and_never_overlap(self):
        W = self.kits["Mia"].vig.width
        self.assertEqual(self.notes["layout"], "solver")
        for i in range(self.n):
            bx = self.boxes(i)
            for a, b in bx.items():
                self.assertGreaterEqual(b[0] - self.cams[i], 0.0, (i, a, b, self.cams[i]))                 # not cropped on the left ...
                self.assertLessEqual(b[2] - self.cams[i], W, (i, a, b, self.cams[i]))                      # ... or the right
            (a0, a1, a2, a3), (b0, b1, b2, b3) = bx["Mia"], bx["Bo"]
            w, h = min(a2, b2) - max(a0, b0), min(a3, b3) - max(a1, b1)
            inter = max(0.0, w) * max(0.0, h)
            small = min((a2 - a0) * (a3 - a1), (b2 - b0) * (b3 - b1))
            self.assertLess(inter / small, 0.15, (i, bx))                                                  # overlap under 15 % (in fact none)

    def test_no_pose_is_held_still_for_more_than_about_three_seconds(self):
        from oddstudio.code_engine.posekit import acting
        for name, sts in self.per.items():
            run = longest = 0
            for i in range(len(sts)):
                run = 0 if acting.moves(sts, i) else run + 1
                longest = max(longest, run)
            self.assertLessEqual(longest / FPS, 3.2, (name, longest / FPS))
        self.assertTrue(any(s.get("bit") for s in self.per["Mia"]))                                          # the bits were added, not just the face changing

    def test_the_caption_never_covers_a_character_and_stays_in_the_safe_zone(self):
        from oddstudio.code_engine.posekit import acting, captions
        import numpy as np
        W, H = self.kits["Mia"].vig.width, self.kits["Mia"].back.height
        caps = acting.caption_track(self.per["Mia"], self.ks["beats"], FPS)
        hooks = acting.hook_track(self.n, FPS, self.ks.get("hook"))
        tops = self.render.beat_tops(self.per, self.kits, self.ks["beats"], list(self.per))
        checked = 0
        for i in range(self.n):
            if not caps[i]:
                continue
            band = self.render.caption_band(tops[self.per["Mia"][i]["beat"]], H, hooks[i] is not None)
            a = np.array(captions.chunk_layer((W, H), caps[i]["words"], caps[i]["emph"], caps[i]["age"], band=band))[..., 3] > 0
            ys, xs = np.nonzero(a)
            self.assertLessEqual(ys.max(), 0.76 * H + 1, i)                                                 # inside the platform safe zone
            self.assertGreaterEqual(ys.min(), 0.10 * H - 8, i)
            for b in self.boxes(i).values():                                                                # clear of every actor's box (arms and all)
                bx = (b[0] - self.cams[i], b[1], b[2] - self.cams[i], b[3])
                w, h = min(xs.max(), bx[2]) - max(xs.min(), bx[0]), min(ys.max(), bx[3]) - max(ys.min(), bx[1])
                self.assertFalse(w > 0 and h > 0, (i, (xs.min(), ys.min(), xs.max(), ys.max()), bx))
            if hooks[i] is not None and caps[i]["age"] >= 4:                                                  # under the hook bubble while it shows (once popped in)
                self.assertGreaterEqual(ys.min(), captions.HOOK_BOTTOM * H - 12, i)
            checked += 1
        self.assertGreater(checked, self.n // 2)


    def test_every_beat_has_a_visible_body_action_and_the_motion_stays_above_a_floor(self):
        """Body action = a pose change, a step, or a body bit. Floor: at least 4 body events per 10 seconds on the sample story (it measures about 8)."""
        from oddstudio.code_engine.posekit import acting
        prev = {}
        for kb in self.ks["beats"]:
            if "src" not in kb:
                continue
            moved = kb["do"] in ("walk", "jump") or (kb["who"] in prev and prev[kb["who"]] != kb.get("pose"))
            self.assertTrue(moved or kb.get("secondary") in acting.BODY_BITS, kb)                          # a body action, not only the face
            prev[kb["who"]] = kb.get("pose")
        events = 0
        for name, sts in self.per.items():
            for i in range(1, self.n):
                if sts[i]["pose"] != sts[i - 1]["pose"]:
                    events += 1                                                                              # a pose change
                elif sts[i].get("bit") in acting.BODY_BITS and sts[i - 1].get("bit") != sts[i].get("bit"):
                    events += 1                                                                              # a body bit starts
        per10 = events / (self.n / FPS / 10.0)
        print(f"\nmotion: {events} body events in {self.n / FPS:.1f} s = {per10:.1f} per 10 s")
        self.assertGreaterEqual(per10, 4.0)

    def test_body_poses_replace_the_face_only_bit_where_the_sheet_has_one_and_fall_back_where_it_does_not(self):
        from oddstudio.code_engine.posekit import acting
        poses = {k for st in self.per["Bo"] for k in [st["pose"]]}
        shown = [d for d in self.notes["pose_bits"] if d["actor"] == "Bo"]
        self.assertTrue(shown, "a standing listener's head tilt shows the think pose")
        self.assertTrue(all(d["pose"] in self.kits["Bo"].man for d in shown))
        self.assertIn("think", poses)
        self.assertTrue(all(d["actor"] != "Mia" for d in self.notes["pose_bits"]))                           # the seated one has no such pose: face-only bits
        kit = self.kits["Bo"]
        saved = kit.man.pop("think")                                                                          # a sheet without the pose: the bit stays face-only
        try:
            states = [{"beat": 0, "pose": "stand", "mode": "floor", "flip": False, "org": (0.0, 0.0), "cx": 400.0, "bit": "head_tilt", "scale": 1.0} for _ in range(20)]
            self.assertEqual(acting.apply_pose_bits({"Bo": states}, {"Bo": kit}), [])
            self.assertTrue(all(s["pose"] == "stand" for s in states))
        finally:
            kit.man["think"] = saved

    def test_punch_in_on_the_emphasis_word_and_a_slow_push_on_stillness_never_crop_anybody(self):
        from oddstudio.code_engine.posekit import acting
        W, H = self.kits["Mia"].vig.width, self.kits["Mia"].back.height
        z = acting.zoom_track(self.per, self.ks["beats"], FPS)
        self.assertEqual(len(z), self.n)
        beat = self.ks["beats"][2]                                                                           # "YOU SAID FIVE MINUTES TWICE"
        a, _ = acting.beat_spans(self.per["Mia"])[2]
        ef = acting.emphasis_frame(beat["text"], 2.8, FPS, beat["emphasis"])
        self.assertGreaterEqual(z[a + ef + 3], 1.05)                                                         # the punch-in peaks within 3 frames of the word
        self.assertLessEqual(z[a + ef + 12], z[a + ef + 3])                                                  # and eases back
        self.assertGreater(max(z), 1.0)
        for i in range(self.n):
            bx = list(self.boxes(i).values())
            L, R = min(b[0] for b in bx) - self.cams[i], max(b[2] for b in bx) - self.cams[i]
            fx = (L + R) / 2
            s = min(z[i], self.render.safe_zoom(L, R, min(b[1] for b in bx), max(b[3] for b in bx), W, H, fx))
            for b in bx:                                                                                     # after the zoom both boxes are still fully inside the frame
                xl, xr = fx + (b[0] - self.cams[i] - fx) * s, fx + (b[2] - self.cams[i] - fx) * s
                self.assertGreaterEqual(xl, -0.5, (i, s))
                self.assertLessEqual(xr, W + 0.5, (i, s))
        still = [i for i in range(self.n) if not any(acting.moves(sts, i) for sts in self.per.values())]
        self.assertTrue(still)

    def test_a_walk_in_never_walks_through_the_character_on_the_set(self):
        from oddstudio.code_engine.posekit import compile as C, sets
        man = json.loads((self.CAST / "manifest.json").read_text())
        story = json.loads(self.STORY.read_text())
        story["beats"][0] = {"character": "Mia", "pose": "walk", "emotion": "tired", "text": "6:30 AM. ALARM.", "emphasis": "ALARM", "seconds": 2.6}
        comp = C.compile_story(story, {"Mia": man, "Bo": man}, FPS)
        self.assertFalse(comp["flags"], comp["flags"])
        ks = comp["kit_story"]
        kits = {n: self.render.Kit("stick-v3", sets.draw(ks["set"])) for n in ks["actors"]}
        per, notes, cams = self.render.scene_plan(ks, kits)
        for i in range(len(per["Mia"])):
            if per["Mia"][i].get("alpha", 1.0) < 0.5 or per["Bo"][i].get("alpha", 1.0) < 0.5:
                continue                                                                                    # a character that is not on screen yet cannot overlap anyone
            a, b = kits["Mia"].state_boxes(per["Mia"][i])["full"], kits["Bo"].state_boxes(per["Bo"][i])["full"]
            w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
            self.assertLess(max(0.0, w) * max(0.0, h) / small, 0.15, i)


class SfxTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg needed")
    def test_every_effect_is_synthesised_and_a_track_has_the_length_of_the_video(self):
        from oddstudio.code_engine.posekit import acting, sfx
        self.assertEqual(set(sfx.RECIPES), set(acting.SFX))
        d = Path(tempfile.mkdtemp())
        for name in sfx.RECIPES:
            f = sfx.synth(name, d / f"{name}.wav")
            self.assertGreater(sfx.duration(f), 0.05, name)
        tr = sfx.track([{"name": "ding", "t": 0.5}, {"name": "thud", "t": 2.0}], 4.0, d / "t.wav", d / "w")
        self.assertAlmostEqual(sfx.duration(tr), 4.0, delta=0.1)
        probe = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(tr), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        self.assertIn("max_volume", probe)
        self.assertNotIn("max_volume: -inf", probe)                                          # it is not silence


if __name__ == "__main__":
    unittest.main()
