"""The connector's timeline editing: the same timeline the dashboard edits, changed one segment at a time."""
from unittest import mock

import httpx

from oddstudio import timeline, workflow
from oddstudio.errors import StudioError
from oddstudio.models import Job, Publication, Render, Timeline, TimelineRevision

from .helpers import make_clip
from .test_mcp import McpServer


class EditorTools(McpServer):
    def setUp(self):
        super().setUp()
        self.web = self.client()
        film = make_clip(self.tmp / "film.mp4", seconds=20)
        with film.open("rb") as f:
            r = self.web.post("/api/stories", json={"title": "Film", "prompt": "p"})
            self.pid = r.json()["id"]
            r = self.web.put(f"/api/media/upload?title=film&basis=unrecorded&project_id={self.pid}", content=f.read())
        self.assertEqual(r.status_code, 200, r.text)
        self.aid = r.json()["id"]
        view = self.web.get(f"/api/stories/{self.pid}/timeline").json()
        clips = [{"id": "a", "asset_id": self.aid, "in": 1, "out": 5, "focus": 0.3, "fit": "blur", "text": "Hello",
                  "sound": True, "track": [[1, 0.3], [3, 0.7]], "subs": [{"start": 2, "end": 3, "text": "hi there"}]},
                 {"id": "b", "asset_id": self.aid, "in": 8, "out": 12, "transition": "fade"}]
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={
            "revision": view["revision"], "clips": clips, "captions": False, "hook": "A hook", "fit": "crop",
            "look": {"volume": 0.5}})
        self.assertEqual(r.status_code, 200, r.text)
        self.token = self.sign_in()[1]["access_token"]

    def stored(self):
        self.db.expire_all()
        row = self.db.get(Timeline, self.pid)
        return row.revision, row.data

    def change(self, segment="a", start=2.0, end=6.5, version=None):
        version = version or self.call("get_editor_timeline", story_id=self.pid)["timeline_version"]
        return self.call("update_editor_segment", story_id=self.pid, segment_id=segment, start_seconds=start,
                         end_seconds=end, timeline_version=version)

    def refusal(self, **kw):
        with self.assertRaises(AssertionError) as e:
            self.change(**kw)
        return str(e.exception)

    def test_reading_the_timeline(self):
        got = self.call("get_editor_timeline", story_id=self.pid)
        self.assertEqual((got["story_id"], got["title"], got["aspect"], got["revision"]), (self.pid, "Film", "9:16", 1))
        self.assertEqual([(s["segment_id"], s["start_seconds"], s["end_seconds"], s["duration_seconds"],
                           s["position_seconds"]) for s in got["segments"]], [("a", 1, 5, 4, 0), ("b", 8, 12, 4, 4)])
        self.assertEqual(got["total_seconds"], 8)
        self.assertEqual(got["sources"], [{"asset_id": self.aid, "title": got["sources"][0]["title"],
                                           "duration_seconds": got["sources"][0]["duration_seconds"], "has_sound": True}])
        self.assertAlmostEqual(got["sources"][0]["duration_seconds"], 20, delta=0.1)
        self.assertEqual((got["settings"]["captions"], got["settings"]["headline"]), (False, "A hook"))
        self.assertIsNone(got["render"])

    def test_a_trim_changes_two_numbers_and_nothing_else(self):
        _, before = self.stored()
        jobs = self.db.query(Job).count()
        got = self.change()
        self.assertTrue(got["saved"])
        self.assertEqual(got["change"], {"segment_id": "a", "before": {"start_seconds": 1, "end_seconds": 5},
                                         "after": {"start_seconds": 2, "end_seconds": 6.5}})
        revision, after = self.stored()
        self.assertEqual(revision, 2)
        before["clips"][0].update({"in": 2.0, "out": 6.5})
        self.assertEqual(after, before)
        self.assertEqual(self.call("get_editor_timeline", story_id=self.pid)["segments"], got["segments"])
        # the dashboard reads the same thing
        self.assertEqual(self.web.get(f"/api/stories/{self.pid}/timeline").json()["clips"][0]["out"], 6.5)
        self.assertEqual(self.db.query(Job).count(), jobs)
        self.assertEqual((self.db.query(Render).count(), self.db.query(Publication).count()), (0, 0))
        self.assertFalse(self.change(start=2, end=6.5)["saved"])      # nothing to change: no new revision
        self.assertEqual(self.stored()[0], 2)

    def test_wrong_times_change_nothing(self):
        was = self.stored()
        for start, end in [(-1, 4), (2, 25), (5, 5), (6, 2), (3, 3.1), (float("nan"), 4), (1, float("inf"))]:
            self.refusal(start=start, end=end)
        self.assertIn("segments are: a, b", self.refusal(segment="zz"))
        self.assertEqual(self.stored(), was)
        self.change(start=3, end=3.2)       # the shortest a segment may be

    def test_the_longest_a_video_may_be(self):
        story = workflow.project(self.db, self.pid)
        story.edit = {"max_seconds": 10, "outro_text": ""}
        self.db.commit()
        was = self.stored()
        self.assertIn("limit is 10 s", self.refusal(start=1, end=7.5))
        self.assertEqual(self.stored(), was)
        self.change(start=1, end=7)          # exactly the limit
        story.edit = {"max_seconds": 5, "outro_text": ""}
        self.db.commit()
        self.change(start=1, end=4)          # already too long: shortening is still allowed

    def test_an_edit_made_elsewhere_is_never_overwritten(self):
        read = self.call("get_editor_timeline", story_id=self.pid)["timeline_version"]
        view = self.web.get(f"/api/stories/{self.pid}/timeline").json()
        clips = [{k: v for k, v in c.items() if k not in ("start", "length")} for c in view["clips"]]
        clips[1]["out"] = 13
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={"revision": view["revision"], "clips": clips,
                                                                   "hook": "Changed by hand"})
        self.assertEqual(r.status_code, 200, r.text)
        was = self.stored()
        self.assertIn("changed since it was read", self.refusal(version=read))
        self.assertEqual(self.stored(), was)
        self.change()                        # read again, and the other person's edit is still there
        _, after = self.stored()
        self.assertEqual((after["clips"][1]["out"], after["hook"]), (13, "Changed by hand"))
        # the dashboard, still holding the revision from before the connector's change, is refused in turn
        r = self.web.put(f"/api/stories/{self.pid}/timeline", json={"revision": 2, "clips": clips})
        self.assertEqual(r.status_code, 409, r.text)

    def test_two_saves_from_the_same_revision_cannot_both_win(self):
        story = workflow.project(self.db, self.pid)
        data = timeline.current(self.db, story)
        with mock.patch.object(timeline, "revision", return_value=1):       # both passed the first check
            timeline.save(self.db, story, data, 1, "one")
            with self.assertRaises(StudioError):
                timeline.save(self.db, story, data, 1, "two")
        self.assertEqual(self.stored()[0], 2)
        self.assertEqual(self.db.query(TimelineRevision).filter_by(project_id=self.pid).count(), 2)

    def test_preview_links_need_a_sign_in_and_answer_byte_ranges(self):
        was = self.stored()
        got = self.call("preview_editor_segment", story_id=self.pid, segment_id="a", start_seconds=2, end_seconds=4)
        self.assertEqual((got["start_seconds"], got["end_seconds"], got["is_saved_range"]), (2, 4, False))
        self.assertTrue(got["watch_url"].endswith(f"/api/stories/{self.pid}/footage/{self.aid}/stream#t=2.0,4.0"))
        self.assertEqual(got["stream_url"], f"{self.base}/mcp/preview/{self.pid}/{self.aid}")
        self.assertTrue(self.call("preview_editor_segment", story_id=self.pid, segment_id="b")["is_saved_range"])
        self.assertNotIn("sig=", str(got))
        with httpx.Client() as http:
            for headers in ({}, {"Authorization": "Bearer nope"}):
                self.assertEqual(http.get(got["stream_url"], headers=headers).status_code, 401)
            signed = {"Authorization": f"Bearer {self.token}"}
            r = http.get(got["stream_url"], headers={**signed, "Range": "bytes=100-199"})
            self.assertEqual((r.status_code, len(r.content), r.headers["content-type"]), (206, 100, "video/mp4"))
            self.assertTrue(r.headers["content-range"].startswith("bytes 100-199/"))
            other = f"{self.base}/mcp/preview/{self.pid}/999"
            self.assertEqual(http.get(other, headers=signed).status_code, 404)
        path = f"/api/stories/{self.pid}/footage/{self.aid}/stream"
        r = self.web.get(path, headers={"Range": "bytes=0-99"})
        self.assertEqual((r.status_code, len(r.content)), (206, 100))
        self.assertEqual(self.client(signed_in=False).get(path).status_code, 401)
        self.assertEqual(self.web.get(f"/api/stories/{self.pid}/footage/999/stream").status_code, 409)
        self.assertEqual(self.stored(), was)


def load_tests(loader, tests, pattern):
    """Only this file's cases: the base class brings the connector's own tests with it."""
    suite = loader.suiteClass()
    suite.addTests(EditorTools(n) for n in vars(EditorTools) if n.startswith("test_"))
    return suite
