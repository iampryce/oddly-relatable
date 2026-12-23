"""Branding kits: kits, validation, pictures, channel defaults, story snapshots and overrides, per-shape settings, and the
renderer. FFmpeg, the database, storage and the renderer are real."""
import io
import subprocess
from pathlib import Path

from PIL import Image

from unittest import mock

from oddstudio import branding, branding_service, captions, compose, media, render, timeline, workflow
from oddstudio.models import BrandingKit, Project, Render
from oddstudio.storage import storage

from .helpers import StudioTest, make_clip


def picture(color=(200, 30, 30, 255), size=(120, 60), fmt="PNG") -> bytes:
    out = io.BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size, color if fmt == "PNG" else color[:3]).save(out, fmt)
    return out.getvalue()


class Config(StudioTest):
    def test_a_default_kit_is_valid_and_unknown_or_bad_settings_are_refused(self):
        full = branding.clean({})
        self.assertEqual(full["schema"], 1)
        self.assertEqual(set(full["formats"]), {"9:16", "16:9", "1:1"})
        for bad in ({"nonsense": 1}, {"text": {"headline": {"color": "red"}}}, {"text": {"headline": {"size": 9999}}},
                    {"watermark": {"opacity": 5}}, {"text": {"subtitles": {"font": "comic"}}}, {"schema": 2},
                    {"formats": {"4:3": {}}}, {"formats": {"9:16": {"identity": {}}}}, {"identity": {"logo": {"key": "../x.png"}}}):
            with self.assertRaises(Exception, msg=str(bad)):
                branding.clean(bad)

    def test_format_settings_replace_only_what_they_name(self):
        cfg = branding.clean({"text": {"subtitles": {"size": 80}}, "formats": {"16:9": {"text": {"subtitles": {"size": 50, "position": 0.8}}}}})
        wide, tall = branding.for_shape(cfg, "16:9"), branding.for_shape(cfg, "9:16")
        self.assertEqual((wide["text"]["subtitles"]["size"], wide["text"]["subtitles"]["position"]), (50, 0.8))
        self.assertEqual(tall["text"]["subtitles"]["size"], 80)
        self.assertEqual(wide["text"]["headline"], tall["text"]["headline"])        # everything else is shared

    def test_pictures_are_checked_and_stored_as_clean_pngs(self):
        stored = branding.store_image(picture(fmt="JPEG"))
        self.assertTrue(stored["key"].startswith("rf/brand/") and stored["key"].endswith(".png"))
        with Image.open(storage().local_path(stored["key"])) as saved:
            self.assertEqual(saved.format, "PNG")
        big = branding.store_image(picture(size=(3000, 1500)))
        self.assertLessEqual(max(big["width"], big["height"]), branding.KEEP_SIDE)
        for bad in (b"", b"not a picture", b"<svg xmlns='http://www.w3.org/2000/svg'/>", picture(size=(8, 8)), b"x" * (6 << 20)):
            with self.assertRaises(Exception):
                branding.store_image(bad)


class Kits(StudioTest):
    def setUp(self):
        super().setUp()
        self.api = self.client()

    def make(self, name="Daily", **config):
        r = self.api.post("/api/branding/kits", json={"name": name, "description": "d", "config": config})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_create_read_edit_duplicate_and_list(self):
        kit = self.make("Daily", text={"headline": {"size": 90}})
        self.assertEqual((kit["version"], kit["config"]["text"]["headline"]["size"]), (1, 90))
        self.assertEqual(self.api.get(f"/api/branding/kits/{kit['id']}").json()["name"], "Daily")
        r = self.api.patch(f"/api/branding/kits/{kit['id']}", json={"name": "Daily v2", "version": 1,
                                                                   "config": {"text": {"headline": {"size": 100}}}})
        self.assertEqual((r.json()["version"], r.json()["config"]["text"]["headline"]["size"]), (2, 100))
        self.assertEqual(self.api.patch(f"/api/branding/kits/{kit['id']}", json={"name": "late", "version": 1}).status_code, 409)
        copy = self.api.post(f"/api/branding/kits/{kit['id']}/duplicate").json()
        self.assertNotEqual(copy["id"], kit["id"])
        self.assertEqual((copy["name"], copy["config"]), ("Daily v2 copy", r.json()["config"]))
        self.assertEqual([k["name"] for k in self.api.get("/api/branding/kits").json()["kits"]], ["Daily v2", "Daily v2 copy"])
        self.assertEqual(self.api.post("/api/branding/kits", json={"name": "  ", "config": {}}).status_code, 409)
        self.assertEqual(self.api.post("/api/branding/kits", json={"name": "x", "config": {"bad": 1}}).status_code, 409)
        self.assertEqual(self.api.get("/api/branding/kits/999").status_code, 409)

    def test_the_picture_upload_route_and_a_kit_that_uses_it(self):
        r = self.api.post("/api/branding/images?kind=logo", content=picture())
        self.assertEqual(r.status_code, 200, r.text)
        logo = r.json()
        self.assertEqual(self.api.post("/api/branding/images?kind=logo", content=b"nope").status_code, 409)
        self.assertEqual(self.api.post("/api/branding/images?kind=banner", content=picture()).status_code, 409)
        kit = self.make("Logo", identity={"logo": {k: logo[k] for k in ("key", "name", "width", "height")}})
        self.assertTrue(kit["logo"])
        self.assertEqual(self.api.post("/api/branding/images", content=b"x" * (6 << 20)).status_code, 409)

    def test_deleting_an_unused_kit_removes_it_and_a_used_one_is_archived(self):
        free, used = self.make("Free"), self.make("Used")
        story = self.api.post("/api/stories", json={"title": "S", "branding_kit_id": used["id"]}).json()
        self.assertEqual(self.api.delete(f"/api/branding/kits/{free['id']}").json()["deleted"], True)
        r = self.api.delete(f"/api/branding/kits/{used['id']}").json()
        self.assertEqual((r["deleted"], r["archived"], r["stories"]), (False, True, 1))
        self.assertEqual([k["name"] for k in self.api.get("/api/branding/kits").json()["kits"]], [])
        self.assertEqual(len(self.api.get("/api/branding/kits?archived=true").json()["kits"]), 1)
        s = self.api.get(f"/api/branding/stories/{story['id']}").json()
        self.assertTrue(s["kit"]["archived"] and s["resolved"])       # the story keeps working
        self.assertEqual(self.api.post(f"/api/branding/kits/{used['id']}/duplicate").status_code, 200)       # and can be copied
        self.assertEqual(self.api.put(f"/api/branding/stories/{story['id']}", json={"kit_id": used["id"]}).status_code, 409)

    def test_channel_default_is_suggested_and_never_applied_on_its_own(self):
        kit = self.make("Kids")
        self.assertEqual(self.api.put("/api/branding/channels", json={"channel": "Kids Animation", "kit_id": kit["id"]}).json(), {"Kids Animation": kit["id"]})
        s = self.api.post("/api/stories", json={"title": "A", "channel": "Kids Animation"}).json()
        view = self.api.get(f"/api/branding/stories/{s['id']}").json()
        self.assertEqual((view["kit"], view["suggested_kit_id"]), (None, kit["id"]))
        other = self.make("Other")
        self.assertEqual(self.api.put("/api/branding/channels", json={"channel": "Kids Animation", "kit_id": other["id"]}).json(), {"Kids Animation": other["id"]})
        self.assertEqual(self.api.put("/api/branding/channels", json={"channel": "Kids Animation", "kit_id": None}).json(), {})
        self.assertEqual(self.api.put("/api/branding/channels", json={"channel": "X", "kit_id": 999}).status_code, 409)
        self.assertEqual(self.api.get("/api/branding/kits").json()["defaults"], {})

    def test_a_story_gets_a_snapshot_and_its_overrides_never_touch_the_kit(self):
        kit = self.make("Main", text={"subtitles": {"size": 80, "highlight": "#00FF00"}})
        s = self.api.post("/api/stories", json={"title": "A", "branding_kit_id": kit["id"]}).json()
        sid = s["id"]
        v = self.api.get(f"/api/branding/stories/{sid}").json()
        self.assertEqual((v["kit"]["name"], v["kit"]["version"], v["kit"]["newer"]), ("Main", 1, False))
        r = self.api.put(f"/api/branding/stories/{sid}/overrides", json={"overrides": {"text": {"subtitles": {"size": 60}},
                                                                                       "formats": {"1:1": {"watermark": {"enabled": True}}}}})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["effective"]["text"]["subtitles"]["size"], 60)
        self.assertEqual(r.json()["effective"]["text"]["subtitles"]["highlight"], "#00FF00")
        self.assertEqual(self.api.get(f"/api/branding/kits/{kit['id']}").json()["config"]["text"]["subtitles"]["size"], 80)     # the kit is as it was
        # the kit changes later: the story keeps its snapshot, and is told the kit moved on
        self.api.patch(f"/api/branding/kits/{kit['id']}", json={"config": {"text": {"subtitles": {"size": 120}}}})
        v = self.api.get(f"/api/branding/stories/{sid}").json()
        self.assertEqual((v["effective"]["text"]["subtitles"]["size"], v["kit"]["newer"], v["kit"]["latest_version"]), (60, True, 2))
        # applying again takes the new version and clears the overrides
        v = self.api.put(f"/api/branding/stories/{sid}", json={"kit_id": kit["id"]}).json()
        self.assertEqual((v["effective"]["text"]["subtitles"]["size"], v["overrides"], v["kit"]["newer"]), (120, {}, False))
        self.assertEqual(self.api.put(f"/api/branding/stories/{sid}/overrides", json={"overrides": {"text": {"headline": {"size": 1}}}}).status_code, 409)
        v = self.api.put(f"/api/branding/stories/{sid}", json={"kit_id": None}).json()
        self.assertEqual((v["kit"], v["effective"]), (None, None))
        self.assertEqual(self.api.put(f"/api/branding/stories/{sid}/overrides", json={"overrides": {}}).status_code, 409)       # no kit to override

    def test_the_story_page_carries_its_branding(self):
        kit = self.make("Main")
        s = self.api.post("/api/stories", json={"title": "A"}).json()
        self.assertIsNone(self.api.get(f"/api/stories/{s['id']}").json()["branding"]["kit"])
        self.api.put(f"/api/branding/stories/{s['id']}", json={"kit_id": kit["id"]})
        self.assertEqual(self.api.get(f"/api/stories/{s['id']}").json()["branding"]["kit"]["id"], kit["id"])

    def test_preview_draws_the_real_engine_in_every_shape_and_moment(self):
        logo = self.api.post("/api/branding/images", content=picture()).json()
        cfg = {"identity": {"logo": {k: logo[k] for k in ("key", "name", "width", "height")}},
               "watermark": {"enabled": True, "x": 0.1, "y": 0.9}, "intro": {"mode": "custom", "text": "Welcome"},
               "outro": {"mode": "custom", "text": "Thanks", "background": "#112233"}, "cta": {"enabled": True, "text": "Follow us"},
               "end_screen": {"enabled": True, "logo": True}}
        sizes = {}
        for aspect in ("9:16", "16:9", "1:1"):
            for moment in ("video", "intro", "end"):
                r = self.api.post("/api/branding/preview", json={"config": cfg, "aspect": aspect, "moment": moment})
                self.assertEqual(r.status_code, 200, r.text)
                img = Image.open(io.BytesIO(r.content))
                sizes[aspect] = img.size
        self.assertEqual(sizes, {"9:16": (540, 960), "16:9": (960, 540), "1:1": (540, 540)})
        self.assertEqual(self.api.post("/api/branding/preview", json={"config": cfg, "aspect": "4:3"}).status_code, 409)


class Drawing(StudioTest):
    """Where things land, measured on the pixels of the rendered frame."""

    def frame(self, config, aspect="9:16", moment="video") -> Image.Image:
        return Image.open(io.BytesIO(branding_service.preview(config, aspect, moment))).convert("RGB")

    def bright(self, img, box):
        px = img.crop(box)
        return sum(1 for p in px.getdata() if min(p) > 235)

    def test_positions_move_the_text_and_the_watermark(self):
        logo = branding.store_image(picture((255, 255, 255, 255), (200, 100)))
        base = {"identity": {"logo": logo}, "watermark": {"enabled": True, "size": 0.2, "opacity": 1.0, "x": 0.0, "y": 0.0}}
        a = self.frame(base)
        b = self.frame({**base, "watermark": {**base["watermark"], "x": 1.0, "y": 1.0}})
        self.assertGreater(self.bright(a, (0, 0, 120, 80)), 1000)          # white mark in the top left corner
        self.assertEqual(self.bright(a, (400, 880, 540, 960)), 0)
        self.assertGreater(self.bright(b, (420, 880, 540, 960)), 1000)     # and in the bottom right when moved
        self.assertEqual(self.bright(b, (0, 0, 120, 80)), 0)
        high, low = (self.frame({"text": {"subtitles": {"position": p}}}) for p in (0.3, 0.7))
        rows = lambda img: [y for y in range(img.height) if self.bright(img, (0, y, img.width, y + 1)) > 4]
        self.assertLess(sum(rows(high)) / len(rows(high)), sum(rows(low)) / len(rows(low)))     # higher position, higher on the picture

    def test_the_format_settings_change_one_shape_only(self):
        cfg = {"formats": {"16:9": {"watermark": {"enabled": True, "opacity": 1.0, "x": 0.5, "y": 0.5, "size": 0.3}}},
               "identity": {"logo": branding.store_image(picture((255, 255, 255, 255), (200, 100)))}}
        wide, tall = self.frame(cfg, "16:9"), self.frame(cfg, "9:16")
        self.assertGreater(self.bright(wide, (380, 200, 580, 340)), 1000)
        self.assertEqual(self.bright(tall, (200, 400, 340, 560)), 0)

    def test_the_end_card_takes_the_kits_colour_and_the_intro_sits_where_it_is_put(self):
        end = self.frame({"outro": {"mode": "custom", "text": "", "background": "#FF0000"}}, moment="end")
        self.assertTrue(all(abs(a - b) <= 4 for a, b in zip(end.getpixel((10, 10)), (255, 0, 0))), end.getpixel((10, 10)))
        intro = {"intro": {"mode": "custom", "text": "HELLO", "x": 0.5, "y": 0.45, "size": 90}}
        low = {"intro": {**intro["intro"], "y": 0.9}}
        up, down = self.frame(intro, moment="intro"), self.frame(low, moment="intro")
        self.assertGreater(self.bright(up, (0, 380, 540, 490)), 200)
        self.assertEqual(self.bright(down, (0, 380, 540, 490)), 0)
        self.assertGreater(self.bright(down, (0, 820, 540, 910)), 200)


class Rendering(StudioTest):
    """A real story rendered through the real job, with and without a kit."""

    def setUp(self):
        super().setUp()
        self.api = self.client()
        self.pid = self.api.post("/api/clipper/videos", json={"title": "Film"}).json()["story_id"]
        src = make_clip(self.tmp / "s.mp4", 8, "640x360")
        r = self.api.put(f"/api/media/upload?title=Film&basis=own&confirm=true&project_id={self.pid}", content=src.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        p = self.p()
        clip = {"id": "clip1", "asset_id": r.json()["id"], "in": 1.0, "out": 7.0, "scene": None, "sound": True, "fit": "crop",
                "subs": [{"start": 1.5, "end": 4.0, "text": "hello there friend", "words": [
                    {"word": "hello", "start": 1.5, "end": 2.0}, {"word": "there", "start": 2.0, "end": 3.0}, {"word": "friend", "start": 3.0, "end": 4.0}]}]}
        timeline.save(self.db, p, {"clips": [clip], "muted": [], "captions": True, "hook": "Headline"}, 0, "owner@example.com")

    def p(self) -> Project:
        self.db.expire_all()
        return self.db.get(Project, self.pid)

    def render_now(self):
        self.assertEqual(self.api.post(f"/api/stories/{self.pid}/render").status_code, 200)
        jobs = self.run_jobs()
        self.assertEqual([j.status for j in jobs], ["done"], [j.error for j in jobs])
        return self.db.query(Render).filter_by(project_id=self.pid).order_by(Render.id.desc()).first()

    def frame_of(self, r, at=1.0) -> Image.Image:
        video = self.tmp / "v.mp4"
        video.write_bytes(storage().local_path(r.video_key).read_bytes())
        png = self.tmp / "f.png"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", str(at), "-i", str(video), "-frames:v", "1", str(png)], check=True)
        return Image.open(png).convert("RGB")

    def test_a_story_without_a_kit_renders_as_before(self):
        seen = {}
        real = render.assemble
        with mock.patch.object(render, "assemble", side_effect=lambda *a, **k: seen.update(k) or real(*a, **k)):
            r = self.render_now()
        self.assertIsNone(seen["brand"])
        self.assertEqual(seen["looks"], timeline.current(self.db, self.p()).get("look"))
        self.assertEqual(r.branding, "")
        info = media.probe(storage().local_path(r.video_key))
        self.assertTrue(info["has_audio"])        # the clip's own sound
        self.assertAlmostEqual(info["duration"], 8.0, delta=0.2)      # 6 s of clip and the 2 s end card the studio always had

    def test_a_kit_changes_the_picture_but_not_the_sound_the_captions_or_the_length(self):
        logo = branding.store_image(picture((255, 255, 255, 255), (200, 100)))
        kit = branding_service.create(self.db, "K", "", {"identity": {"logo": logo}, "watermark": {"enabled": True, "x": 0.0, "y": 0.0,
                                                          "size": 0.3, "opacity": 1.0}, "text": {"subtitles": {"highlight": "#00FF00"}}})
        before = self.render_now()
        plain = self.frame_of(before)
        self.assertEqual(self.api.put(f"/api/branding/stories/{self.pid}", json={"kit_id": kit.id}).status_code, 200)
        self.db.expire_all()
        self.assertFalse(workflow.is_current(self.db, self.p(), self.db.get(Render, before.id)))      # the old video is out of date
        said = []
        real = captions.line_events
        with mock.patch.object(captions, "line_events", side_effect=lambda line, *a: said.extend(line["words"]) or real(line, *a)):
            after = self.render_now()
        self.assertEqual([w["word"] for w in said], ["hello", "there", "friend"])        # the subtitles are still drawn, as written
        self.assertEqual(after.branding, branding.stamp(self.p()))
        self.assertTrue(workflow.is_current(self.db, self.p(), self.db.get(Render, after.id)))
        self.assertTrue(media.probe(storage().local_path(after.video_key))["has_audio"])
        self.assertAlmostEqual(media.probe(storage().local_path(after.video_key))["duration"], 8.0, delta=0.2)      # unchanged length
        marked = self.frame_of(after)
        white = lambda img: sum(1 for p in img.crop((0, 0, 300, 200)).getdata() if min(p) > 240)
        self.assertGreater(white(marked), white(plain) + 5000)          # the watermark, top left

    def test_the_shape_decides_the_layout_and_an_override_applies_to_this_story_only(self):
        logo = branding.store_image(picture((255, 255, 255, 255), (200, 100)))
        kit = branding_service.create(self.db, "K", "", {"identity": {"logo": logo}, "watermark": {"enabled": False},
            "formats": {"9:16": {"watermark": {"enabled": True, "x": 1.0, "y": 1.0, "size": 0.3, "opacity": 1.0}}}})
        self.api.put(f"/api/branding/stories/{self.pid}", json={"kit_id": kit.id})
        corner = lambda img: sum(1 for p in img.crop((700, 1500, 1080, 1920)).getdata() if min(p) > 240)
        self.assertGreater(corner(self.frame_of(self.render_now())), 5000)       # bottom right, in the reel
        self.api.put(f"/api/branding/stories/{self.pid}/overrides", json={"overrides": {"formats": {"9:16": {"watermark": {"enabled": False}}}}})
        self.assertLess(corner(self.frame_of(self.render_now())), 500)           # switched off for this story
        self.assertTrue(self.api.get(f"/api/branding/kits/{kit.id}").json()["config"]["formats"]["9:16"]["watermark"]["enabled"])

    def test_an_end_card_is_added_and_the_missing_picture_is_a_clear_error(self):
        kit = branding_service.create(self.db, "K", "", {"outro": {"mode": "custom", "text": "Bye", "seconds": 3.0, "background": "#00FF00"}})
        self.api.put(f"/api/branding/stories/{self.pid}", json={"kit_id": kit.id})
        r = self.render_now()
        self.assertAlmostEqual(media.probe(storage().local_path(r.video_key))["duration"], 9.0, delta=0.2)      # 6 s + the 3 s card
        end = self.frame_of(r, 8.0)
        self.assertGreater(end.getpixel((20, 20))[1], 200)
        gone = branding_service.create(self.db, "G", "", {"identity": {"logo": {"key": "rf/brand/" + "0" * 32 + ".png"}}, "watermark": {"enabled": True}})
        self.api.put(f"/api/branding/stories/{self.pid}", json={"kit_id": gone.id})
        self.assertEqual(self.api.post(f"/api/stories/{self.pid}/render").status_code, 200)
        job = self.run_jobs()[0]
        self.assertEqual(job.status, "failed")
        self.assertIn("picture used by this story's branding is missing", job.error)


class SquareWatermark(StudioTest):
    def test_the_watermark_leaves_the_headline_alone_on_a_square_video(self):
        top = branding.clean({"watermark": {"enabled": True, "x": 0.94, "y": 0.05}})
        sq = branding.for_shape(top, "1:1")["watermark"]
        self.assertEqual((sq["x"], sq["y"]), (0.94, 0.74))
        self.assertEqual(branding.for_shape(top, "9:16")["watermark"]["y"], 0.05)          # other shapes keep the kit's place
        own = branding.clean({"watermark": {"enabled": True, "y": 0.05}, "formats": {"1:1": {"watermark": {"y": 0.2}}}})
        self.assertEqual(branding.for_shape(own, "1:1")["watermark"]["y"], 0.2)           # a place chosen for squares is kept
