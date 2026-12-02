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
            self.assertGreater(ys.min(), 0.50 * H, age)                                    # mid-lower, not the top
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
        self.assertGreaterEqual(ys.min(), 0.11 * H - 4)
        self.assertLess(ys.max(), 0.40 * H)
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

    def test_a_pose_change_blends_over_three_to_five_frames_and_a_sit_down_takes_five(self):
        from oddstudio.code_engine.posekit import bedroom, render
        kit = render.Kit("stick-v3", bedroom.draw())
        story = {"title": "t", "character": "stick-v3", "set": "bedroom", "fps": FPS, "seconds": 6.0,
                 "walk": {"keys": ["walk_contact_a", "walk_pass", "walk_contact_b", "walk_pass"], "start_x": 60}, "blinks": [],
                 "beats": [{"do": "stand", "pose": "stand", "dur": 2.0, "face": "calm"}, {"do": "sit", "pose": "sit", "dur": 2.0, "face": "calm"},
                           {"do": "stand", "pose": "point", "dur": "rest", "face": "calm"}]}
        states, _ = render.plan(story, kit)
        for beat, want in ((1, 5), (2, 5)):                                                 # stand -> sit and sit -> stand are mode changes: 5 frames
            frames = [s for s in states if s["beat"] == beat and s.get("from")]
            self.assertEqual(len(frames), want, beat)
            self.assertEqual([round(s["blend"], 2) for s in frames], sorted(round(s["blend"], 2) for s in frames))
            self.assertTrue(0 < frames[0]["blend"] < frames[-1]["blend"] < 1)
        story["beats"][1:] = [{"do": "stand", "pose": "point", "dur": 2.0, "face": "calm"}, {"do": "stand", "pose": "wave", "dur": "rest", "face": "calm"}]
        states, _ = render.plan(story, kit)
        for beat in (1, 2):                                                                  # a pose change on the floor: 4 frames (within 3..5)
            k = len([s for s in states if s["beat"] == beat and s.get("from")])
            self.assertTrue(3 <= k <= 5, (beat, k))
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
