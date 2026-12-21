"""Reviewing suggested moments: playing the source in ranges behind the sign-in, adjusting and keeping them, and handing
a kept one to the editor without rendering anything."""
import io
import json
from unittest import mock

from oddstudio import clipper, clips, media, playback, timeline
from oddstudio.models import Job, Project, Publication, Render
from oddstudio.storage import storage

from .test_clipper import LINES, SIGNALS, talk
from .helpers import StudioTest, make_clip


class Review(StudioTest):
    def analysed(self, api, seconds=110):
        pid = api.post("/api/clipper/videos", json={"title": "Film"}).json()["story_id"]
        src = make_clip(self.tmp / "f.mp4", seconds, "640x360")
        r = api.put(f"/api/media/upload?title=Film&basis=unrecorded&project_id={pid}", content=src.read_bytes())
        self.assertEqual(r.status_code, 200, r.text)
        asset = clipper.video_of(self.db, self.db.get(Project, pid))
        (self.tmp / "w.json").write_text(json.dumps(talk(LINES[:18])))
        storage().put_file(clips.words_key(asset.id), self.tmp / "w.json", "application/json")
        clipper._store(asset, "signals", SIGNALS)
        asset.analysis = {**asset.analysis, "speech_words": 100, "signals": True}
        self.db.commit()
        clipper.suggest(self.db, asset, [{"start": 1, "end": 20, "title": "First", "description": "d", "caption": "POV: first"},
                                         {"start": 30, "end": 50, "title": "Second", "description": "d"}])
        return pid, asset

    def moments(self, api, pid):
        return api.get(f"/api/clipper/videos/{pid}").json()["suggestions"]

    def saved(self, asset):
        self.db.refresh(asset)
        return clipper.read_suggestions(asset)

    def url(self, pid, sid, tail=""):
        return f"/api/clipper/videos/{pid}/suggestions/{sid}{tail}"

    def test_the_video_plays_in_ranges_and_only_when_signed_in(self):
        api = self.client()
        pid, asset = self.analysed(api)
        whole = storage().local_path(asset.storage_key).read_bytes()
        stream = f"/api/clipper/videos/{pid}/stream"
        self.assertEqual(self.client(signed_in=False).get(stream).status_code, 401)
        r = api.get(stream, headers={"Range": "bytes=1000-1999"})
        self.assertEqual((r.status_code, r.content), (206, whole[1000:2000]))
        self.assertEqual(r.headers["content-range"], f"bytes 1000-1999/{len(whole)}")
        self.assertEqual(r.headers["content-type"], "video/mp4")
        tail = api.get(stream, headers={"Range": f"bytes={len(whole) - 500}-"})          # where a seek lands
        self.assertEqual((tail.status_code, tail.content), (206, whole[-500:]))
        self.assertEqual(api.get(stream, headers={"Range": f"bytes={len(whole) + 10}-"}).status_code, 416)
        page = api.get(f"/api/clipper/videos/{pid}").json()
        self.assertNotIn("url", page["video"])                                          # no signed link to the film
        self.assertNotIn("sig=", json.dumps(page["video"]["rights"]))
        self.assertEqual(api.get(f"/api/clipper/videos/{pid}/playback").json(), {"available": True, "reason": "", "warnings": []})

    def test_a_missing_damaged_or_unplayable_file_is_said_to_be_so(self):
        api = self.client()
        pid, asset = self.analysed(api)
        with mock.patch.object(media, "codecs", return_value={"video": "hevc", "audio": "ac3"}):
            warnings = api.get(f"/api/clipper/videos/{pid}/playback").json()["warnings"]
        self.assertTrue(any("HEVC" in w for w in warnings) and any("AC3" in w for w in warnings), warnings)
        path = storage().local_path(asset.storage_key)
        path.write_bytes(b"not a video")
        self.assertFalse(api.get(f"/api/clipper/videos/{pid}/playback").json()["available"])
        path.unlink()
        state = api.get(f"/api/clipper/videos/{pid}/playback").json()
        self.assertEqual((state["available"], "missing" in state["reason"]), (False, True))
        self.assertEqual(api.get(f"/api/clipper/videos/{pid}/stream").status_code, 404)

    def test_a_file_in_object_storage_is_passed_on_range_by_range(self):
        class Body(io.BytesIO):
            def iter_chunks(self, size):
                return iter([self.getvalue()])

        asked = []

        class Client:
            def head_object(self, **kw):
                return {}

            def get_object(self, **kw):
                asked.append(kw)
                return {"Body": Body(b"abcd"), "ContentLength": 4, "ContentRange": "bytes 4-7/100"}

        class Remote:
            kind, bucket, client = "s3", "b", Client()

            def local_path(self, key):
                return None

            def _k(self, key):
                return "p/" + key

        api = self.client()
        pid, asset = self.analysed(api)
        with mock.patch.object(playback, "storage", return_value=Remote()):
            r = api.get(f"/api/clipper/videos/{pid}/stream", headers={"Range": "bytes=4-7"})
        self.assertEqual((r.status_code, r.content, r.headers["content-range"]), (206, b"abcd", "bytes 4-7/100"))
        self.assertEqual(asked, [{"Bucket": "b", "Key": "p/" + asset.storage_key, "Range": "bytes=4-7"}])

    def test_adjusting_is_kept_apart_from_what_was_suggested_and_can_be_reset(self):
        api = self.client()
        pid, asset = self.analysed(api)
        first, second = self.saved(asset)
        self.moments(api, pid)
        self.assertEqual(self.saved(asset), [first, second])          # looking changes nothing
        r = api.post(self.url(pid, first["id"]), json={"start": 2.033, "end": 24.5, "caption": "mine", "hook": "wait"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["cut"], r.json()["status"], r.json()["adjusted"]), ({"start": 2.033, "end": 24.5}, "reviewing", True))
        kept = self.moments(api, pid)[0]                              # after a reload
        self.assertEqual((kept["start"], kept["end"], kept["title"], kept["description"], kept["caption"]),
                         (first["start"], first["end"], "First", "d", "POV: first"))
        self.assertEqual((kept["cut"], kept["draft"]), ({"start": 2.033, "end": 24.5}, {"caption": "mine", "hook": "wait"}))
        self.assertEqual(self.saved(asset)[1], second)
        r = api.post(self.url(pid, first["id"]), json={"reset": True}).json()
        self.assertEqual((r["cut"], r["adjusted"]), ({"start": first["start"], "end": first["end"]}, False))

    def test_boundaries_that_make_no_clip_are_refused(self):
        api = self.client()
        pid, asset = self.analysed(api)
        sid = self.saved(asset)[0]["id"]
        before = self.saved(asset)
        for bad in ({"start": -1}, {"end": 999}, {"start": 19, "end": 20}, {"start": 30, "end": 10}, {"start": 0, "end": 95}):
            self.assertEqual(api.post(self.url(pid, sid), json=bad).status_code, 409, bad)
        self.assertEqual(api.post(self.url(pid, sid), content='{"start": NaN}', headers={"Content-Type": "application/json"}).status_code, 409)
        self.assertEqual(api.post(self.url(pid, sid), json={"status": "approved"}).status_code, 409)
        self.assertEqual(api.post(self.url(pid, "nothing"), json={"status": "kept"}).status_code, 409)
        self.assertEqual(self.saved(asset), before)
        self.assertEqual(self.client(signed_in=False).post(self.url(pid, sid), json={"status": "kept"}).status_code, 401)

    def test_states_and_what_approval_means(self):
        api = self.client()
        pid, asset = self.analysed(api)
        sid = self.saved(asset)[0]["id"]
        step = lambda **body: api.post(self.url(pid, sid), json=body).json()
        self.assertEqual(step(status="kept")["approved"]["by"], "owner@example.com")
        changed = step(end=30)                      # a new cut has not been approved yet
        self.assertEqual((changed["status"], "approved" in changed), ("reviewing", False))
        self.assertEqual(step(status="rejected")["status"], "rejected")
        self.assertEqual(api.get("/api/clipper/library").json()["videos"][0]["suggestions"], 1)
        self.assertEqual(api.post(self.url(pid, sid, "/edit"), json={}).status_code, 409)
        self.assertEqual(step(status="reviewing")["status"], "reviewing")
        self.assertEqual(api.post(self.url(pid, sid, "/edit"), json={}).status_code, 409)

    def test_older_suggestions_read_in_the_new_states(self):
        api = self.client()
        pid, asset = self.analysed(api)
        with clipper.writing(self.db, asset) as items:
            items[0]["status"], items[1]["status"] = "used", "dismissed"
        self.assertEqual([m["status"] for m in self.moments(api, pid)], ["kept", "rejected"])

    def test_only_a_kept_moment_reaches_the_editor_cut_as_approved_and_nothing_is_rendered(self):
        api = self.client()
        pid, asset = self.analysed(api)
        sid = self.saved(asset)[0]["id"]
        source = storage().local_path(asset.storage_key)
        before = source.read_bytes()
        api.post(self.url(pid, sid), json={"start": 2.345, "end": 17.777, "caption": "mine", "hook": "wait"})
        api.post(self.url(pid, sid), json={"status": "kept"})
        self.assertEqual(self.db.query(Job).filter_by(kind="frame").count(), 0)     # keeping alone starts nothing
        with mock.patch.object(clips, "faces_in", return_value=[]):
            r = api.post(self.url(pid, sid, "/edit"), json={"aspect": "9:16"})
            self.assertEqual(r.status_code, 200, r.text)
            cid = r.json()["story_id"]
            self.assertTrue(self.moments(api, pid)[0]["preparing"])
            self.assertEqual(api.post(self.url(pid, sid, "/edit"), json={}).json(), {"story_id": cid, "made": False})
            self.assertEqual([(j.kind, j.status) for j in self.run_jobs()], [("frame", "done")])
        self.assertEqual((self.db.query(Render).count(), self.db.query(Publication).count()), (0, 0))
        data = timeline.current(self.db, self.db.get(Project, cid))
        clip = data["clips"][0]
        self.assertEqual((clip["in"], clip["out"], clip["text"], data["hook"]), (2.345, 17.777, "mine", "wait"))
        self.assertEqual(self.db.get(Project, cid).aspect, "9:16")
        editor = api.get(f"/api/stories/{cid}/timeline")
        self.assertEqual(editor.status_code, 200, editor.text)
        self.assertEqual(api.post(self.url(pid, sid), json={"end": 30}).status_code, 409)     # trimmed in the editor now
        self.assertEqual(source.read_bytes(), before)
        api.delete(f"/api/clipper/clips/{cid}")                  # the clip is deleted: the moment can be used again
        m = self.moments(api, pid)[0]
        self.assertEqual((m["story_id"], m["status"], m["cut"]), (None, "kept", {"start": 2.345, "end": 17.777}))

    def test_framing_does_not_overwrite_an_edit_made_while_it_ran(self):
        api = self.client()
        pid, asset = self.analysed(api)
        sid = self.saved(asset)[0]["id"]
        api.post(self.url(pid, sid), json={"status": "kept"})
        cid = api.post(self.url(pid, sid, "/edit"), json={}).json()["story_id"]

        def edited_meanwhile(*args):
            from oddstudio import db as database
            with database.new_session() as other:
                p = other.get(Project, cid)
                data = timeline.current(other, p)
                data["clips"][0]["text"] = "typed while waiting"
                timeline.save(other, p, data, timeline.revision(other, p), "owner@example.com")
            return [], []

        with mock.patch.object(clips, "look", side_effect=edited_meanwhile):
            self.assertEqual([j.status for j in self.run_jobs()], ["done"])
        self.assertEqual(timeline.current(self.db, self.db.get(Project, cid))["clips"][0]["text"], "typed while waiting")
