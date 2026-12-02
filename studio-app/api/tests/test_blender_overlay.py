"""The kit's prop overlay (bpy-free): heap, wall grid fitted to the hands, held block, tape and level, scenery behind the character, calibration, end card."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

W, H, FPS = 720, 960, 24
HEAP_RGB = (196, 138, 84)


def frame(x, y, holding=None):
    return {"head": [x, y - 160], "wrL": [x - 40, y], "wrR": [x + 40, y], "root": [x, y + 100], "feetL": [x - 30, 880], "feetR": [x + 30, 880], "holding": holding, "tools": []}


def make_data(n=96):
    """2 s x 2: he grabs at 0.5 s (hands at 200,700) and 1.5 s, releases at 1.0 s (hands at 500,600: wall row 0, col 1) and 2.0 s (row 0, col 0), then
    measures with the tape (t 2.5-3.5) and levels (t 3.5-4.0) the block he placed last."""
    track = []
    for i in range(n):
        t = i / FPS
        pos = (200, 700) if t < 0.9 else (500, 600) if t < 1.4 else (200, 700) if t < 1.9 else (440, 600)
        track.append(frame(*pos, holding="block" if (0.5 <= t < 1.0 or 1.5 <= t < 2.0) else None))
    ev = [dict(t=0.5, type="grab", obj="block", src="heap"), dict(t=1.0, type="release", obj="block", dst="wall", slot=0, row=0, col=1),
          dict(t=1.5, type="grab", obj="block", src="heap"), dict(t=2.0, type="release", obj="block", dst="wall", slot=1, row=0, col=0),
          dict(t=2.5, type="tool_on", tool="tape", row=0, col=0), dict(t=3.5, type="tool_off", tool="tape"),
          dict(t=3.5, type="tool_on", tool="level", row=0, col=1), dict(t=4.0, type="tool_off", tool="level")]
    plan = {"plan": [], "events": ev, "targets": {"heap": {"kind": "pile", "count": 9}, "wall": {"kind": "slots", "cols": 3, "rows": 3}}, "duration": 4.0}
    return plan, track


def white():
    return Image.new("RGB", (W, H), (255, 255, 255))


def colour_pixels(img, rgb, tol=10):
    a = np.asarray(img).astype(int)
    return (np.abs(a - np.array(rgb)).max(axis=2) < tol)


class OverlayTests(unittest.TestCase):
    def setUp(self):
        from oddstudio.blender_director.overlay import Props
        self.plan, self.track = make_data()
        self.P = Props(self.plan, self.track)

    def test_the_heap_is_seeded_messy_and_loses_its_topmost_block_at_each_grab(self):
        from oddstudio.blender_director.overlay import Props
        again = Props(self.plan, self.track)
        self.assertEqual(self.P.heap, again.heap)                                        # seeded: the same every run
        self.assertEqual(len(self.P.heap), 9)
        self.assertGreater(len({round(b["ang"]) for b in self.P.heap}), 4)               # tilted differently: messy
        self.assertEqual((self.P.heap_left(0.2), self.P.heap_left(0.6), self.P.heap_left(1.6)), (9, 8, 7))
        top = self.P.heap[self.P.heap_order[0]]
        self.assertEqual(top["y"], min(b["y"] for b in self.P.heap))                     # the block with the smallest y is the one taken first
        def scenery(tt):
            img = white()
            self.P.draw_scenery(ImageDraw.Draw(img), tt)                                  # the scenery alone (the block in his hands is drawn separately)
            hx = int(self.P.hx)
            return int(colour_pixels(img.crop((hx - 220, 500, hx + 220, H)), HEAP_RGB, 45).sum())       # only the heap's area (the wall is elsewhere)
        self.assertGreater(scenery(0.2), scenery(0.6))                                   # fewer heap pixels once a block is taken
        self.assertGreater(scenery(0.6), scenery(1.6))

    def test_the_wall_snaps_to_a_grid_fitted_to_where_the_hands_were_and_stands_on_a_plinth(self):
        P = self.P
        for (r, c), m in P.slotpos.items():
            x, y = P.slot_xy(r, c)
            self.assertLess(abs(x - m[0]), P.pitch_x * 0.6, (r, c))                      # each block sits close to where the hands let go
            self.assertLess(abs(y - m[1]), P.pitch_y * 0.6, (r, c))
        self.assertEqual(P.slot_xy(0, 1)[0] - P.slot_xy(0, 0)[0], P.pitch_x)             # a neat grid: one block pitch per column ...
        self.assertEqual(P.slot_xy(0, 0)[1] - P.slot_xy(1, 0)[1], P.pitch_y)             # ... and per row
        img = P.draw_frame(white(), round(2.2 * FPS))
        wall = colour_pixels(img, (214, 160, 100), 8)
        self.assertGreater(int(wall.sum()), 3000)                                        # two wall blocks are drawn
        plinth = colour_pixels(img, (150, 150, 158), 6)
        ys, xs = np.nonzero(plinth)
        self.assertGreater(len(ys), 500)                                                 # the plinth is there ...
        wys, _ = np.nonzero(wall)
        self.assertGreaterEqual(int(ys.min()), int(wys.max()) - 8)                       # ... under the bottom row, so the wall stands on it
        self.assertEqual(int(colour_pixels(P.draw_frame(white(), 0), (214, 160, 100), 8).sum()), 0)    # nothing is on the wall before the first release

    def test_the_held_block_is_drawn_at_the_wrist_midpoint(self):
        t = 0.7
        img = self.P.draw_frame(white(), round(t * FPS))
        f = self.P.at(t)
        cx, cy = self.P.mid(f)
        blob = colour_pixels(img, HEAP_RGB, 3)                                           # exact block colour: heap blocks are shaded, the held one is not
        ys, xs = np.nonzero(blob)
        near = (np.abs(xs - cx) < 60) & (np.abs(ys - cy) < 50)
        self.assertGreater(int(near.sum()), 2500)                                        # a block-sized patch around the midpoint of the two wrists
        self.assertAlmostEqual(float(xs[near].mean()), cx, delta=6)
        self.assertAlmostEqual(float(ys[near].mean()), cy, delta=6)

    def test_scenery_is_behind_the_character_and_the_props_in_his_hands_are_in_front(self):
        img = white()
        d = ImageDraw.Draw(img)
        hx = int(self.P.hx)
        d.rectangle([hx - 150, 600, hx + 150, 900], fill=(20, 20, 20))                    # the character covers the heap
        out = self.P.draw_frame(img, 0)
        a = np.asarray(out)
        self.assertTrue((a[700:800, hx - 100:hx + 100] == 20).all())                      # the character's pixels are untouched: the heap is behind him
        self.assertGreater(int(colour_pixels(out, HEAP_RGB, 60).sum()), 100)             # the heap shows around him
        held = self.P.draw_frame(img, round(0.7 * FPS))                                   # the held block is drawn OVER the character
        f = self.P.at(0.7)
        cx, cy = map(int, self.P.mid(f))
        self.assertGreater(int(colour_pixels(held.crop((cx - 30, cy - 20, cx + 30, cy + 20)), HEAP_RGB, 3).sum()), 300)

    def test_the_tape_and_the_level_sit_on_the_block_named_in_the_tool_on_event(self):
        P = self.P
        tape = self.P.draw_frame(white(), round(3.0 * FPS))
        yel = colour_pixels(tape, (240, 200, 40), 8)
        ys, xs = np.nonzero(yel)
        bx, by = P.slot_xy(0, 0)                                                          # the tape event names row 0, column 0
        self.assertGreater(len(ys), 200)
        self.assertLess(abs(float(xs.mean()) - bx), P.bw)                                 # the tape's reel is at that block ...
        self.assertLess(abs(float(ys.mean()) - (by - P.bh / 2)), P.bh)                    # ... on its top edge
        lvl = self.P.draw_frame(white(), round(3.8 * FPS))
        grn = colour_pixels(lvl, (70, 170, 90), 8)
        ys, xs = np.nonzero(grn)
        bx, by = P.slot_xy(0, 1)                                                          # the level event names row 0, column 1
        self.assertGreater(len(ys), 500)
        self.assertLess(abs(float(xs.mean()) - bx), P.bw)
        self.assertLess(abs(float(ys.mean()) - (by - P.bh / 2)), P.bh)
        self.assertEqual(int(colour_pixels(self.P.draw_frame(white(), round(4.5 * FPS)), (70, 170, 90), 8).sum()), 0)    # off after tool_off

    def test_calibration_maps_blender_pixels_to_the_clip_as_s_times_p_plus_offset(self):
        from oddstudio.blender_director.overlay import Props
        c = Props(self.plan, self.track, s=0.5, ox=10, oy=20)
        self.assertEqual(c.T((100, 200)), (60.0, 120.0))
        self.assertEqual((c.bw, c.bh), (40.0, 30.0))                                      # the block scales with the clip
        img = c.draw_frame(white(), round(0.7 * FPS))
        blob = colour_pixels(img, HEAP_RGB, 3)
        ys, xs = np.nonzero(blob)
        cx, cy = c.T(c.mid(c.at(0.7)))
        near = (np.abs(xs - cx) < 40) & (np.abs(ys - cy) < 30)
        self.assertAlmostEqual(float(xs[near].mean()), cx, delta=4)
        self.assertAlmostEqual(float(ys[near].mean()), cy, delta=4)

    def test_the_end_card_has_the_text_and_the_logo(self):
        d = Path(tempfile.mkdtemp())
        Image.new("RGBA", (200, 100), (200, 30, 30, 255)).save(d / "logo.png")
        ec = self.P.end_card("FOLLOW FOR MORE", str(d / "logo.png"))
        self.assertEqual(ec.size, (W, H))
        a = np.asarray(ec).astype(int)
        self.assertGreater(int((a.sum(axis=2) < 200).sum()), 800)                         # dark text pixels
        self.assertGreater(int(colour_pixels(ec, (200, 30, 30), 6).sum()), 5000)          # the logo (red) is on the card
        plain = self.P.end_card("X")
        self.assertEqual(int(colour_pixels(plain, (200, 30, 30), 6).sum()), 0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg needed")
    def test_the_cli_overlays_a_whole_clip_and_appends_the_end_card(self):
        import json
        from oddstudio.blender_director import overlay
        d = Path(tempfile.mkdtemp())
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=white:s={W}x{H}:r={FPS}:d=2.5", "-pix_fmt", "yuv420p", str(d / "in.mp4")], check=True)
        (d / "plan.json").write_text(json.dumps(self.plan))
        (d / "track.json").write_text(json.dumps(self.track))
        rc = overlay.main([str(d / "in.mp4"), str(d / "plan.json"), str(d / "track.json"), str(d / "out.mp4"), "--endcard", "THE END", "--endsecs", "1"])
        self.assertEqual(rc, 0)
        n = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(d / "out.mp4")],
                           capture_output=True, text=True).stdout.strip()
        self.assertEqual(int(n), round(2.5 * FPS) + FPS)                                  # the clip's frames + 1 s of end card
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "2.2", "-i", str(d / "out.mp4"), "-frames:v", "1", str(d / "f.png")], check=True)
        got = Image.open(d / "f.png").convert("RGB")
        self.assertGreater(int(colour_pixels(got, (214, 160, 100), 25).sum()), 1500)      # the wall blocks are in the encoded video


if __name__ == "__main__":
    unittest.main()
