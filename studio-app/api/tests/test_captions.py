"""The connector's caption tools: the same timeline the dashboard edits, drawn by the renderer's own code."""
import json
import subprocess
import unittest

import httpx

from oddstudio import captioning, captions, clips, emoji, timeline, workflow
from oddstudio.models import Asset, Job, Publication, Render, Timeline
from oddstudio.storage import storage

from .helpers import StudioTest
from .test_mcp import McpServer

SAID = "well that was not what I expected at all my friend".split()
WORDS = [{"word": w, "start": 1 + i * 0.5, "end": 1.4 + i * 0.5} for i, w in enumerate(SAID)]
TOOLS = ["get_caption_timeline", "get_caption_styles", "create_caption", "update_caption", "delete_caption",
         "update_caption_style", "preview_caption", "preview_caption_timeline", "update_caption_timeline"]


def black_film(path, seconds=12):
    """A black picture with a tone, so anything bright in a frame is text."""
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c=black:s=1280x720:r=30:d={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}", "-c:a", "aac", "-c:v", "libx264", "-pix_fmt",
                    "yuv420p", "-shortest", str(path)], check=True)
    return path


class Captions(McpServer):
    def setUp(self):
        super().setUp()
        self.web = self.client()
        self.pid = self.web.post("/api/stories", json={"title": "Square", "prompt": "p"}).json()["id"]
        with black_film(self.tmp / "film.mp4").open("rb") as f:
            r = self.web.put(f"/api/media/upload?title=film&basis=unrecorded&project_id={self.pid}", content=f.read())
        self.assertEqual(r.status_code, 200, r.text)
        self.aid = r.json()["id"]
        (self.tmp / "w.json").write_text(json.dumps(WORDS))
        storage().put_file(clips.words_key(self.aid), self.tmp / "w.json")
        asset = self.db.get(Asset, self.aid)
        asset.analysis = {**(asset.analysis or {}), "speech_words": len(WORDS)}
        story = workflow.project(self.db, self.pid)
        story.aspect, story.edit = "1:1", {"framed": True, "max_seconds": 120, "outro_text": ""}
        self.db.commit()
        view = self.web.get(f"/api/stories/{self.pid}/timeline").json()
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={"revision": view["revision"], "captions": True, "clips": [
            {"id": "a", "asset_id": self.aid, "in": 0, "out": 4, "sound": True, "fit": "crop"},
            {"id": "b", "asset_id": self.aid, "in": 4, "out": 8, "sound": True, "fit": "crop"}]})
        self.assertEqual(r.status_code, 200, r.text)
        self.token = self.sign_in()[1]["access_token"]

    def read(self):
        return self.call("get_caption_timeline", story_id=self.pid)

    def elements(self, view=None):
        return {e["id"]: e for e in (view or self.read())["elements"]}

    def save(self, *changes, version=None):
        return self.call("update_caption_timeline", story_id=self.pid, timeline_version=version or self.read()["timeline_version"],
                         changes=list(changes))

    def refused_save(self, *changes, version=None):
        with self.assertRaises(AssertionError) as e:
            self.save(*changes, version=version)
        return str(e.exception)

    def stored(self):
        self.db.expire_all()
        row = self.db.get(Timeline, self.pid)
        return row.revision, row.data

    def raw(self, name, **args):
        async def go(client):
            return await client.call_tool(name, args)
        r = self.session(self.token, go)
        self.assertFalse(r.is_error, r.content)
        return r.content

    def bright(self, image, crop=None):
        """The box of anything bright in a picture, or None."""
        chain = (f"crop={crop}," if crop else "") + "format=gray,bbox=min_val=100"
        log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(image), "-vf", chain, "-frames:v", "1", "-f", "null", "-"],
                             capture_output=True, text=True, check=True).stderr
        return "x1:" in log

    def test_the_tools_are_there_and_reading_shows_everything(self):
        async def go(client):
            return (await client.list_tools()).tools
        listed = {t.name: t for t in self.session(self.token, go)}
        self.assertLessEqual(set(TOOLS), set(listed))
        for name in ("get_caption_timeline", "get_caption_styles", "preview_caption", "preview_caption_timeline"):
            self.assertTrue(listed[name].annotations.read_only_hint, name)
        for name in ("create_caption", "update_caption", "delete_caption", "update_caption_style", "update_caption_timeline"):
            self.assertIn("timeline_version", listed[name].input_schema["required"], name)
        view = self.read()
        self.assertEqual((view["canvas"], view["black_band_above_picture"], view["video_seconds"]),
                         ({"width": 1080, "height": 1920}, 420, 8.0))
        subs = [e for e in view["elements"] if e["type"] == "subtitle"]
        self.assertEqual((subs[0]["text"], subs[0]["clip_id"], subs[0]["start_seconds"], subs[0]["source"]),
                         ("well that was", "a", 1.0, "as heard"))
        self.assertIn("sans", self.call("get_caption_styles", story_id=self.pid)["fonts"])

    def test_headline_create_move_style_and_delete(self):
        jobs = self.db.query(Job).count()
        got = self.call("create_caption", story_id=self.pid, timeline_version=self.read()["timeline_version"],
                        type="headline", text="Women always have the worst timing")
        head = self.elements(got)["headline"]
        self.assertEqual((head["start_seconds"], head["end_seconds"], head["until_end_of_video"]), (0, 8.0, True))
        got = self.save({"action": "update", "id": "headline", "style": {"color": "#FF0000", "align": "left", "band_gap": 60,
                         "size": 60, "background_color": "#000080"}})
        head = self.elements(got)["headline"]
        self.assertEqual((head["style"]["color"], head["style"]["align"], head["own_style"]["band_gap"]), ("#FF0000", "left", 60))
        self.assertEqual(self.stored()[1]["hook"], "Women always have the worst timing")      # unrelated values stay
        got = self.save({"action": "update", "id": "headline", "start_seconds": 1, "end_seconds": 5})
        self.assertEqual((self.elements(got)["headline"]["end_seconds"], self.elements(got)["headline"]["style"]["color"]), (5, "#FF0000"))
        got = self.save({"action": "update", "id": "headline", "to_end": True, "style": {"background_color": None}})
        self.assertEqual((self.elements(got)["headline"]["end_seconds"], self.elements(got)["headline"]["style"]["background_color"]), (8.0, "none"))
        got = self.call("delete_caption", story_id=self.pid, timeline_version=got["timeline_version"], caption_id="headline")
        self.assertNotIn("headline", self.elements(got))
        self.assertEqual(self.db.query(Job).count(), jobs)
        self.assertEqual((self.db.query(Render).count(), self.db.query(Publication).count()), (0, 0))

    def test_subtitles_edit_add_delete_and_go_back(self):
        first = next(e for e in self.read()["elements"] if e["type"] == "subtitle")
        got = self.save({"action": "update", "id": first["id"], "text": "Well that was quite the surprise",
                         "start_seconds": 0.5, "end_seconds": 2.4})
        line = self.elements(got)[first["id"]]
        self.assertEqual((line["text"], line["start_seconds"], line["end_seconds"], line["source"]),
                         ("Well that was quite the surprise", 0.5, 2.4, "edited"))
        self.assertIn("overlaps", self.refused_save({"action": "update", "id": first["id"], "end_seconds": 3.0}))
        self.assertIn("between", self.refused_save({"action": "update", "id": first["id"], "end_seconds": 6.0}))
        got = self.save({"action": "create", "type": "subtitle", "clip_id": "b", "text": "Added by hand", "start_seconds": 7,
                         "end_seconds": 7.9, "style": {"highlight_color": "#00FF00"}})
        added = self.elements(got)["subtitle:b:n1"]
        self.assertEqual((added["start_seconds"], added["own_style"]), (7, {"highlight_color": "#00FF00"}))
        self.assertEqual(self.stored()[1]["clips"][1]["subs"][-1]["start"], 7)      # kept as seconds of the file
        got = self.call("delete_caption", story_id=self.pid, timeline_version=got["timeline_version"], caption_id="subtitle:b:n1")
        self.assertNotIn("subtitle:b:n1", self.elements(got))
        got = self.save({"action": "delete", "id": "subtitles:a"}, {"action": "settings", "words_per_line": 2})
        self.assertEqual(next(e for e in got["elements"] if e["type"] == "subtitle")["text"], "well that")
        got = self.save({"action": "settings", "subtitles_enabled": False})
        self.assertFalse(any(e["visible"] for e in got["elements"] if e["type"] == "subtitle"))

    def test_clip_text_follows_its_clip(self):
        got = self.save({"action": "create", "type": "overlay", "clip_id": "b", "text": "Second part", "start_seconds": 5, "end_seconds": 6})
        self.assertEqual(self.elements(got)["overlay:b"]["start_seconds"], 5)
        view = self.web.get(f"/api/stories/{self.pid}/timeline").json()
        moved = [{k: v for k, v in c.items() if k not in ("start", "length")} for c in reversed(view["clips"])]
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={"revision": view["revision"], "clips": moved, "captions": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.elements()["overlay:b"]["start_seconds"], 1)          # the clip is first now
        got = self.save({"action": "update", "id": "overlay:b", "text": "Renamed", "style": {"font": "serif"}})
        self.assertEqual((self.elements(got)["overlay:b"]["text"], self.elements(got)["overlay:b"]["start_seconds"]), ("Renamed", 1))
        got = self.save({"action": "delete", "id": "overlay:b"})
        self.assertNotIn("overlay:b", self.elements(got))

    def test_defaults_do_not_overwrite_an_elements_own_style(self):
        self.save({"action": "create", "type": "overlay", "clip_id": "a", "text": "One", "style": {"color": "#FF0000"}},
                  {"action": "create", "type": "overlay", "clip_id": "b", "text": "Two"})
        got = self.call("update_caption_style", story_id=self.pid, timeline_version=self.read()["timeline_version"],
                        target="overlays", style={"color": "#00FF00"})
        found = self.elements(got)
        self.assertEqual((found["overlay:a"]["style"]["color"], found["overlay:b"]["style"]["color"]), ("#FF0000", "#00FF00"))
        self.assertEqual(found["overlay:b"]["style"]["size"], 50)        # changing the colour changed nothing else

    def test_the_dashboard_keeps_what_the_connector_set(self):
        self.save({"action": "create", "type": "headline", "text": "Head", "end_seconds": 6, "style": {"color": "#FF0000"}},
                  {"action": "create", "type": "overlay", "clip_id": "a", "text": "Over", "end_seconds": 2},
                  {"action": "settings", "words_per_line": 2}, {"action": "create", "type": "intro", "text": "Hello"})
        view = self.web.get(f"/api/stories/{self.pid}/timeline").json()
        before = self.stored()[1]
        body = {k: view[k] for k in ("muted", "fit", "captions", "look", "hook", "headline", "caption_words", "intro_text", "outro_text")}
        body["clips"] = [{k: v for k, v in c.items() if k not in ("start", "length")} for c in view["clips"]]
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={**body, "revision": view["revision"]})
        self.assertEqual(r.status_code, 200, r.text)
        after = self.stored()[1]
        for key in ("hook", "headline", "caption_words", "intro_text", "look"):
            self.assertEqual(after.get(key), before.get(key), key)
        self.assertEqual(after["clips"][0]["text_end"], 2)

    def test_a_batch_is_all_or_nothing_and_stale_versions_are_refused(self):
        version = self.read()["timeline_version"]
        was = self.stored()
        message = self.refused_save({"action": "create", "type": "headline", "text": "Fine"},
                                    {"action": "create", "type": "overlay", "clip_id": "zz", "text": "No such clip"})
        self.assertIn("change 2", message)
        self.assertEqual(self.stored(), was)
        self.assertIn("band_gap", self.refused_save({"action": "create", "type": "headline", "text": "x", "style": {"position": 0.5}}))
        self.assertIn("between", self.refused_save({"action": "create", "type": "headline", "text": "x", "end_seconds": 30}))
        self.assertIn("off the canvas", self.refused_save({"action": "create", "type": "headline", "text": "W" * 60,
                                                          "style": {"size": 72}}))
        self.assertIn("off the canvas", self.refused_save({"action": "create", "type": "headline", "text": "low",
                                                             "style": {"size": 40}}, {"action": "update", "id": "headline",
                                                             "text": "one two three " * 5, "style": {"size": 72, "band_gap": 300}}))
        self.assertEqual(self.stored(), was)
        self.save({"action": "create", "type": "headline", "text": "First"})
        self.assertIn("changed since it was read", self.refused_save({"action": "update", "id": "headline", "text": "Late"}, version=version))
        self.assertEqual(self.stored()[1]["hook"], "First")

    def test_preview_saves_nothing_and_matches_the_final_video(self):
        was = self.stored()
        changes = [{"action": "create", "type": "headline", "text": "Worst timing ever"}]
        content = self.raw("preview_caption", story_id=self.pid, changes=changes, times=[0, 7.9])
        images = [c for c in content if c.type == "image"]
        self.assertEqual(len(images), 2)
        self.assertEqual(self.stored(), was)
        story = workflow.project(self.db, self.pid)
        report, _ = captioning.preview(self.db, story, changes, None)
        self.assertEqual([f["at_seconds"] for f in report["frames"]][0], 0)
        box = report["boxes"]["headline"]
        self.assertLessEqual(box["y"] + box["height"], 420)
        self.assertEqual(report["would_be_refused_because"], [])

        self.save(*changes)
        story = workflow.project(self.db, self.pid)
        self.db.refresh(story)
        workflow.request_render(self.db, story)
        self.run_jobs()
        render = self.db.query(Render).one()
        final = storage().local_path(render.video_key)
        _, shots = captioning.preview(self.db, story, [], [0, 2.2, 7.9])
        for (t, jpeg), at in zip(shots, (0, 2.2, 7.9)):
            (self.tmp / "p.jpg").write_bytes(jpeg)
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at}", "-i", str(final), "-frames:v", "1",
                            "-vf", "scale=540:960", str(self.tmp / "f.jpg")], check=True)
            self.assertTrue(self.bright(self.tmp / "f.jpg", "540:210:0:0"), f"headline missing from the video at {at}")
            log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(self.tmp / "p.jpg"), "-i", str(self.tmp / "f.jpg"),
                                  "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
            score = log.rsplit("average:", 1)[1].split()[0]
            self.assertGreater(float("100" if score == "inf" else score), 30, f"preview differs from the video at {at}")

    @unittest.skipUnless(emoji.font_path(), "the emoji font is not installed")
    def test_an_emoji_in_the_headline_is_in_the_preview_and_in_the_video(self):
        self.save({"action": "create", "type": "headline", "text": "Balls of steel \U0001F480"})
        story = workflow.project(self.db, self.pid)
        o = emoji.layer(captioning.track(captioning.Story(self.db, story, timeline.current(self.db, story))), self.tmp)[1][0]
        box = (o.x // 2, o.y // 2, o.width // 2, o.height // 2)         # previews and the test frames are half size
        _, shots = captioning.preview(self.db, story, [], [0])
        (self.tmp / "p.jpg").write_bytes(shots[0][1])
        self.assertTrue(self.bright(self.tmp / "p.jpg", f"{box[2]}:{box[3]}:{box[0]}:{box[1]}"), "no emoji in the preview")
        self.db.refresh(story)
        workflow.request_render(self.db, story)
        self.run_jobs()
        final = storage().local_path(self.db.query(Render).one().video_key)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "1", "-i", str(final), "-frames:v", "1",
                        "-vf", "scale=540:960", str(self.tmp / "f.jpg")], check=True)
        self.assertTrue(self.bright(self.tmp / "f.jpg", f"{box[2]}:{box[3]}:{box[0]}:{box[1]}"), "no emoji in the video")

    def test_only_a_signed_in_connector_can_reach_them(self):
        with httpx.Client(base_url=self.base) as http:
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "get_caption_timeline",
                                                                                  "arguments": {"story_id": self.pid}}}
            self.assertEqual(http.post("/mcp", json=body).status_code, 401)
            headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json, text/event-stream"}
            for origin, allowed in (("https://chatgpt.com", True), ("https://evil.example", False)):
                r = http.post("/mcp", json=body, headers={**headers, "Origin": origin})
                self.assertEqual(r.status_code == 200, allowed, f"{origin}: {r.status_code}")


def load_tests(loader, tests, pattern):
    suite = loader.suiteClass()
    suite.addTests(Captions(n) for n in vars(Captions) if n.startswith("test_"))
    return suite


BUNDLED = {"poppins": "Poppins-Bold", "anton": "Anton-Regular", "bebas": "BebasNeue-Regular", "archivo": "ArchivoBlack-Regular",
           "bangers": "Bangers-Regular", "typewriter": "CourierPrime-Bold"}


class BundledFonts(StudioTest):
    def test_every_font_is_found_and_the_bundled_ones_come_from_the_folder(self):
        import subprocess
        for key, family in captions.FONTS.items():
            ass = self.tmp / f"{key}.ass"
            ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n\n[V4+ Styles]\n"
                           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
                           "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
                           f"Style: S,{family},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,5,10,10,10,1\n\n"
                           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                           "Dialogue: 0,0:00:00.00,0:00:02.00,S,,0,0,0,,Hello there\n", encoding="utf-8")
            log = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "verbose", "-f", "lavfi", "-i", "color=c=black:s=640x360:d=1",
                                  "-vf", f"ass={ass.name}:{captions.ASS}", "-frames:v", "1", "-f", "null", "-"],
                                 cwd=self.tmp, capture_output=True, text=True).stderr
            chosen = [l for l in log.splitlines() if "fontselect" in l and f"({family}," in l]
            self.assertTrue(chosen, f"{key}: {family} was not looked up\n{log[-600:]}")
            if key in BUNDLED:
                self.assertIn(f"-> {BUNDLED[key]}", chosen[0], f"{key}: not taken from the bundled folder: {chosen[0]}")
                self.assertTrue((captions.FONT_DIR / f"{BUNDLED[key]}.ttf").is_file())
