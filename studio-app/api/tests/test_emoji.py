"""Colour emoji: libass cannot draw them, so each is laid over the video in the gap the text leaves for it. These tests draw
real frames and look at the pixels: an emoji that only exists in the input string, or comes out as an empty square, fails."""
import logging
import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from oddstudio import emoji, media, render

from .helpers import StudioTest, make_clip

SKULL, LAUGH, FIRE = "\U0001F480", "\U0001F602", "\U0001F525"
STORY_16 = f"POV: Bro literally has balls of steel {SKULL}"
LAYOUTS = {"9:16": ((1080, 1920), 0), "1:1": ((1080, 1920), 420), "16:9": ((1920, 1080), 0)}
GREY = 0x30


def have_font():
    return emoji.font_path() is not None


def words(text, at=1.0):
    return [{"word": w, "start": at + i * 0.4, "end": at + i * 0.4 + 0.35} for i, w in enumerate(text.split())]


def scene(**kw):
    return render.Scene(source=Path("x.mp4"), start=0, end=6, has_audio=True, **kw)


def track(page=(1080, 1920), band=0, hook="", looks=None, words_=None):
    scenes = [scene(words=words_)] if words_ else []
    return render.text_track(scenes, page=page, band=band, total=6, hook=hook, looks=looks, show_captions=True)


def frame(work: Path, ass: str, page, at=1.0, overlays=True) -> np.ndarray:
    """The text drawn on a grey picture the way the renderer does it (emoji laid over, or only their gaps)."""
    plain, laid = emoji.layer(ass, work)
    (work / "text.ass").write_text(plain, encoding="utf-8")
    pictures, over = emoji.overlay_graph(laid if overlays else [], 1, "t", "v")
    media.ffmpeg("-f", "lavfi", "-i", f"color=c=0x{GREY:02x}{GREY:02x}{GREY:02x}:s={page[0]}x{page[1]}:r=25:d=6", *pictures,
                 "-filter_complex", f"[0:v]ass=text.ass[t];{over}", "-map", "[v]", "-ss", f"{at}", "-frames:v", "1", "-f", "rawvideo",
                 "-pix_fmt", "rgb24", "out.rgb", cwd=work)
    return np.frombuffer((work / "out.rgb").read_bytes(), np.uint8).reshape(page[1], page[0], 3)


def changed(shown: np.ndarray, box) -> float:
    """The share of a box that is not the grey background."""
    x, y, w, h = box
    part = shown[y:y + h, x:x + w].astype(int)
    return float((np.abs(part - GREY).sum(axis=2) > 40).mean())


@unittest.skipUnless(have_font(), "the emoji font is not installed (fonts-noto-color-emoji)")
class Drawn(StudioTest):
    def boxes(self, ass):
        return [(o.x, o.y, o.width, o.height) for o in emoji.layer(ass, self.tmp)[1]]

    def test_the_skull_in_the_story_16_headline_is_drawn_in_every_layout(self):
        for name, (page, band) in LAYOUTS.items():
            with self.subTest(layout=name):
                ass = track(page, band, STORY_16)
                self.assertTrue(emoji.has_emoji(ass))
                plain, laid = emoji.layer(ass, self.tmp)
                self.assertNotIn(SKULL, plain)
                self.assertEqual(len(laid), 1)
                o = laid[0]
                self.assertTrue(0 <= o.x and o.x + o.width <= page[0] and 0 <= o.y and o.y + o.height <= page[1])
                self.assertGreater(changed(frame(self.tmp, ass, page), (o.x, o.y, o.width, o.height)), 0.35, "no emoji in the frame")
                # the same place without the picture is empty: the gap is not a square
                self.assertLess(changed(frame(self.tmp, ass, page, overlays=False), (o.x, o.y, o.width, o.height)), 0.02)

    def test_the_emoji_sits_after_the_text_on_the_same_line_and_in_the_headline_area(self):
        ass = track((1080, 1920), 420, STORY_16)
        o = emoji.layer(ass, self.tmp)[1][0]
        words_only = frame(self.tmp, ass, (1080, 1920), overlays=False)       # the text, with an empty gap where the emoji goes
        ink = np.abs(words_only.astype(int) - GREY).sum(axis=2) > 60
        rows, cols = np.nonzero(ink.any(axis=1))[0], np.nonzero(ink.any(axis=0))[0]
        self.assertLessEqual(o.y + o.height, 420)           # in the black band above a square picture
        self.assertLess(abs((o.y + o.height / 2) - (rows.min() + rows.max()) / 2), 14)       # on the line of the text
        self.assertGreaterEqual(o.x + 2, cols.max())          # right after the last letter, not on top of it
        self.assertLess(o.x - cols.max(), 24)      # one space

    def test_laughing_and_fire_in_subtitles_in_their_own_colours(self):
        line = f"well {LAUGH} that was {FIRE}"
        ass = track(words_=words(line))
        for at, want, hi in ((1.5, LAUGH, "yellow"), (2.9, FIRE, "orange")):
            plain, laid = emoji.layer(ass, self.tmp)
            self.assertEqual(len(laid), 2)
            shown = frame(self.tmp, ass, (1080, 1920), at=at)
            boxes = {s: (o.x, o.y, o.width, o.height) for s, o in zip((LAUGH, FIRE), laid)}
            x, y, w, h = boxes[want]
            part = shown[y:y + h, x:x + w].reshape(-1, 3).astype(int)
            r, g, b = part[:, 0], part[:, 1], part[:, 2]
            hits = ((r > 200) & (g > 150) & (b < 110)) if hi == "yellow" else ((r > 200) & (g > 70) & (g < 190) & (b < 70))
            self.assertGreater(hits.mean(), 0.1, f"{want} is not {hi}")

    def test_several_emoji_in_one_caption_keep_their_order(self):
        ass = track(hook=f"{SKULL}{FIRE}{LAUGH} ok {FIRE}")
        laid = emoji.layer(ass, self.tmp)[1]
        self.assertEqual(len(laid), 4)
        xs = [o.x for o in laid]
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len({o.y for o in laid}), 1)
        for a, b in zip(laid, laid[1:]):
            self.assertLessEqual(a.x + a.width, b.x + 1)
        shown = frame(self.tmp, ass, (1080, 1920))
        for o in laid:
            self.assertGreater(changed(shown, (o.x, o.y, o.width, o.height)), 0.35)

    def test_the_emoji_grows_with_the_text(self):
        sizes = {}
        for size in (40, 60, 90):
            ass = track(hook=f"HEY {SKULL}", looks={"top": {"size": size}})
            o = emoji.layer(ass, self.tmp)[1][0]
            sizes[size] = o.width
            self.assertGreater(changed(frame(self.tmp, ass, (1080, 1920)), (o.x, o.y, o.width, o.height)), 0.35)
        self.assertEqual(sorted(sizes.values()), list(sizes.values()))
        for size, width in sizes.items():
            self.assertAlmostEqual(width, size, delta=size * 0.1 + 2)

    def test_the_emoji_at_the_end_of_a_wrapped_headline_is_on_the_last_line(self):
        long = "this headline is long enough that it has to wrap onto a second line " * 2 + SKULL
        ass = track(hook=long)
        o = emoji.layer(ass, self.tmp)[1][0]
        first = emoji.layer(track(hook="short " + SKULL), self.tmp)[1][0]
        self.assertGreater(o.y, first.y + 20)
        self.assertGreater(changed(frame(self.tmp, ass, (1080, 1920)), (o.x, o.y, o.width, o.height)), 0.35)

    def test_it_stays_on_screen_for_the_whole_time_the_text_does(self):
        ass = track(hook=STORY_16)
        o = emoji.layer(ass, self.tmp)[1][0]
        self.assertEqual(o.times, [[0.0, 6.0]])

    def test_a_missing_emoji_is_left_out_with_a_warning_not_drawn_as_a_square(self):
        with self.assertLogs("oddstudio.emoji", logging.WARNING) as log:
            ass = track(hook="HEY \U0001FAFF")
            plain, laid = emoji.layer(ass, self.tmp)
        self.assertEqual(laid, [])
        self.assertIn("not in the emoji font", log.output[0])
        self.assertNotIn("\U0001FAFF", plain)
        self.assertEqual(changed(frame(self.tmp, ass, (1080, 1920)), (0, 380, 1080, 200)) > 0, True)     # the words are still there


class Plain(StudioTest):
    def test_text_without_emoji_is_not_touched(self):
        ass = track(hook="Worst timing ever! 100% 2024 \u2605 \u2665 \u2713 \u00a9 #1", words_=words("no emoji at all"))
        self.assertFalse(emoji.has_emoji(ass))
        self.assertIs(emoji.prepare(ass), ass)
        self.assertEqual(emoji.layer(ass, self.tmp), (ass, []))
        self.assertEqual(emoji.overlay_graph([], 3, "t", "v"), ([], "[t]null[v]"))

    def test_what_counts_as_an_emoji(self):
        for yes in (SKULL, LAUGH, "\u2764\ufe0f", "\u26a1", "\U0001F44D\U0001F3FD", "\U0001F1EC\U0001F1E7", "1\ufe0f\u20e3",
                    "\U0001F468\u200d\U0001F469\u200d\U0001F467", "\u2728"):
            self.assertEqual(emoji.EMOJI.fullmatch(yes) is not None, True, repr(yes))
        for no in ("a", "1", "#", "\u2605", "\u2665", "\u2713", "\u00a9", "\u2122", "\u2192", "\u00e9", "\u4e2d"):
            self.assertIsNone(emoji.EMOJI.search(no), repr(no))

    def test_without_the_font_the_emoji_is_left_out_everywhere(self):
        with mock.patch.object(emoji, "font_path", return_value=None), self.assertLogs("oddstudio.emoji", logging.WARNING):
            emoji.glyph.cache_clear()
            ass = track(hook=STORY_16)
            plain, laid = emoji.layer(ass, self.tmp)
        emoji.glyph.cache_clear()
        self.assertEqual(laid, [])
        self.assertNotIn(SKULL, plain)
        self.assertNotRegex(plain, r"\\p1")


@unittest.skipUnless(have_font(), "the emoji font is not installed (fonts-noto-color-emoji)")
class InTheVideo(StudioTest):
    def test_the_finished_video_shows_the_skull_in_the_headline(self):
        src = self.tmp / "black.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=30:d=6",
                        "-f", "lavfi", "-i", "sine=frequency=330:duration=6", "-c:a", "aac", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-shortest", str(src)], check=True)
        size = (540, 960)
        work = self.tmp / "work"
        work.mkdir()
        final, _ = render.assemble([render.Scene(source=src, start=0, end=5, has_audio=True, fit="crop")], work, fit="crop",
                                   original_volume=0.0, music=None, hook=STORY_16, size=size, show_captions=False)
        box = [(o.x, o.y, o.width, o.height) for o in emoji.layer(track(size, 0, STORY_16), self.tmp)[1]][0]
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "1", "-i", str(final), "-frames:v", "1",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", str(self.tmp / "f.rgb")], check=True)
        shown = np.frombuffer((self.tmp / "f.rgb").read_bytes(), np.uint8).reshape(size[1], size[0], 3)
        x, y, w, h = box
        part = shown[y:y + h, x:x + w].astype(int)
        self.assertGreater((part.sum(axis=2) > 300).mean(), 0.3, "the skull is not in the video")
        last = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "4.8", "-i", str(final), "-frames:v", "1",
                               "-f", "rawvideo", "-pix_fmt", "rgb24", str(self.tmp / "g.rgb")], check=True)
        late = np.frombuffer((self.tmp / "g.rgb").read_bytes(), np.uint8).reshape(size[1], size[0], 3)
        self.assertGreater((late[y:y + h, x:x + w].astype(int).sum(axis=2) > 300).mean(), 0.3, "the skull is gone before the end")

    def test_the_thumbnail_shows_it_too(self):
        src = make_clip(self.tmp / "c.mp4", 2, "640x360")
        work = self.tmp / "t"
        work.mkdir()
        size = (540, 960)
        jpg = render.thumbnail(src, 0.5, f"Balls of steel {SKULL}", work, size)
        self.assertTrue(jpg.is_file())
        self.assertTrue(list(work.glob("emoji*.png")))
