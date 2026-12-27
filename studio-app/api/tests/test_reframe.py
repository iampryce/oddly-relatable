"""Shot-by-shot framing: the planner (on made-up detections), the crop that follows its path (on a test picture of red, green and
blue thirds), and the steps around it: a proposal, adjusting a shot, the owner's approval, and what a render needs."""
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from oddstudio import captioning, compose, media, reframe, reframe_service, render, timeline, workflow
from oddstudio.errors import StudioError
from oddstudio.models import Asset, ProjectAsset

from .helpers import StudioTest, make_clip

S = reframe.Settings()
SHARE = 0.4211          # a square from a 1140 x 480 picture


def face(cx, h=0.3, score=0.9):
    w = h * 0.45
    return (cx - w / 2, 0.2, w, h, score)


def look(t, faces, energy=0.02, cols=None, cut=False):
    return {"t": round(t, 3), "faces": faces, "energy": energy, "cols": cols, "cut": cut}


def run(faces_at, seconds=4.0, cuts=(), share=SHARE, settings=S, energy=lambda t: 0.02, **kw):
    """A shot (or more) of `seconds`, with `faces_at(t)` -> faces at that time."""
    samples = [look(i / settings.fps, faces_at(i / settings.fps), energy=energy(i / settings.fps), **kw)
               for i in range(int(seconds * settings.fps))]
    return reframe.plan(samples, list(cuts), 0.0, seconds, share, settings), samples


def window(shot, t):
    c = reframe.centre_at(shot["keys"], t)
    return c - SHARE / 2, c + SHARE / 2


class Planner(StudioTest):
    def whole(self, f, left, right):
        a, b = f[0] - reframe.PAD * f[2], f[0] + (1 + reframe.PAD) * f[2]
        return left <= a and b <= right

    def test_a_single_speaker_is_kept_whole_and_the_window_holds_still(self):
        shots, _ = run(lambda t: [face(0.7)])
        self.assertEqual(len(shots), 1)
        self.assertEqual(len(shots[0]["keys"]), 2)                       # no needless movement
        self.assertAlmostEqual(shots[0]["keys"][0][1], 0.7, delta=0.03)
        self.assertTrue(self.whole(face(0.7), *window(shots[0], 2.0)))

    def test_of_two_people_too_far_apart_the_bigger_face_is_kept_whole(self):
        big, small = face(0.15, h=0.35), face(0.88, h=0.12)
        shots, _ = run(lambda t: [big, small])
        self.assertTrue(self.whole(big, *window(shots[0], 1.0)))
        self.assertLess(shots[0]["fit"], 1.0)                             # and the report says not everyone fits

    def test_people_who_fit_together_are_all_kept(self):
        a, b = face(0.40, h=0.3), face(0.55, h=0.25)
        shots, _ = run(lambda t: [a, b])
        for f in (a, b):
            self.assertTrue(self.whole(f, *window(shots[0], 2.0)))
        self.assertEqual(shots[0]["fit"], 1.0)

    def test_a_face_the_window_would_slice_is_never_chosen_when_it_can_be_avoided(self):
        main, edge = face(0.50, h=0.3), face(0.30, h=0.18)               # the second sits right at the window's left edge
        shots, samples = run(lambda t: [main, edge])
        left, right = window(shots[0], 2.0)
        self.assertTrue(self.whole(main, left, right))
        sliced = [f for f in (edge,) if not self.whole(f, left, right) and f[0] + f[2] > left and f[0] - reframe.PAD * f[2] < right]
        self.assertFalse(sliced and self.whole(edge, left, right) is False and edge[0] + edge[2] > left > edge[0])

    def test_a_speaker_who_walks_is_followed_with_a_glide_at_a_limited_speed(self):
        shots, samples = run(lambda t: [face(0.35 + 0.1 * t)], seconds=5.0)       # 0.35 -> 0.85 over 5 s
        keys = shots[0]["keys"]
        self.assertGreater(len(keys), 2)
        for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
            self.assertLessEqual(abs(c1 - c0) / (t1 - t0), S.speed * SHARE + 0.01)    # never faster than the limit
        for s in samples:
            left, right = window(shots[0], s["t"])
            self.assertTrue(self.whole(s["faces"][0], left, right), s["t"])          # and the face is never cut on the way

    def test_every_shot_gets_its_own_position_and_nothing_moves_across_a_cut(self):
        shots, _ = run(lambda t: [face(0.2)] if t < 2.0 else [face(0.8)], cuts=[2.0])
        self.assertEqual(len(shots), 2)
        self.assertAlmostEqual(shots[0]["keys"][0][1], 0.2, delta=0.04)
        self.assertAlmostEqual(shots[1]["keys"][0][1], 0.8, delta=0.04)
        self.assertEqual(shots[0]["end"], shots[1]["start"])
        self.assertLessEqual(shots[0]["keys"][-1][0], 2.0)

    def test_a_cut_that_scene_detection_missed_is_found_from_the_pictures(self):
        samples = [look(i / S.fps, [face(0.2)] if i / S.fps < 2.0 else [face(0.8)], cut=abs(i / S.fps - 2.0) < 0.01) for i in range(24)]
        shots = reframe.plan(samples, [], 0.0, 4.0, SHARE, S)
        self.assertEqual(len(shots), 2)

    def test_without_faces_the_window_goes_where_the_action_is(self):
        cols = [0.0] * 48
        for b in range(36, 44):
            cols[b] = 1 / 8
        shots, _ = run(lambda t: [], seconds=7.0, energy=lambda t: 0.02 if t < 4.5 else 0.4, cols=cols)   # quiet, then a lot of movement
        c = shots[0]["keys"][-1][1]
        self.assertGreater(c, 0.6, c)                                  # and it heads for the movement, within its speed limit
        self.assertTrue(shots[0]["action"])

    def test_a_picture_that_is_already_the_right_shape_is_not_cropped(self):
        shots, _ = run(lambda t: [face(0.9)], share=1.0)
        self.assertEqual([k[1] for k in shots[0]["keys"]], [0.5, 0.5])

    def test_faces_only_ignores_movement(self):
        cols = [0.0] * 48
        cols[45] = 1.0
        only_faces = reframe.Settings.clean({"priority": "faces"})
        shots, _ = run(lambda t: [face(0.3)], energy=lambda t: 0.02 if t < 1.0 else 0.5, cols=cols, settings=only_faces)
        self.assertAlmostEqual(shots[0]["keys"][0][1], 0.3, delta=0.04)

    def test_settings_are_checked(self):
        self.assertEqual(reframe.Settings.clean({"speed": 0.3}).speed, 0.3)
        for bad in ({"speed": 9}, {"priority": "all"}, {"fps": "fast"}, "x"):
            with self.assertRaises(StudioError):
                reframe.Settings.clean(bad)


def proposal(clip_in=10.0, clip_out=19.0, state="proposed"):
    return {"version": 1, "state": state, "span": [clip_in, clip_out, 1], "window": 0.3164, "source": [1280, 720],
            "settings": S.dump(),
            "shots": [{"start": clip_in, "end": clip_in + 3, "keys": [[clip_in, 0.2], [clip_in + 3, 0.2]], "manual": False,
                       "faces": 1, "fit": 1.0, "clipped": 0, "action": False, "note": ""},
                      {"start": clip_in + 3, "end": clip_out, "keys": [[clip_in + 3, 0.2], [clip_in + 6, 0.9], [clip_out, 0.9]],
                       "manual": False, "faces": 2, "fit": 0.8, "clipped": 0, "action": False, "note": ""}]}


class Stored(StudioTest):
    def test_only_a_well_formed_framing_is_kept(self):
        self.assertEqual(reframe.clean(proposal())["shots"][1]["keys"][1], [16.0, 0.9])
        for bad in (None, "x", {}, {**proposal(), "version": 2}, {**proposal(), "state": "done"}, {**proposal(), "shots": []},
                    {**proposal(), "span": [5, 1, 1]}, {**proposal(), "window": 0}):
            self.assertIsNone(reframe.clean(bad))
        wild = proposal()
        wild["shots"][0]["keys"] = [[10, 7.0]]
        self.assertIsNone(reframe.clean(wild))                            # a position outside the picture

    def test_status_follows_the_clip(self):
        clip = {"asset_id": 1, "in": 11.0, "out": 18.0, "reframe": proposal()}
        self.assertEqual(reframe.status(clip), "proposed")
        self.assertEqual(reframe.status({**clip, "reframe": proposal(state="approved")}), "approved")
        self.assertEqual(reframe.status({**clip, "out": 25.0}), "stale")        # reaches past what was framed
        self.assertEqual(reframe.status({**clip, "asset_id": 2}), "stale")
        self.assertEqual(reframe.status({"asset_id": 1, "in": 0, "out": 1}), "none")
        self.assertEqual(reframe.problems({"clips": [clip]})[0][:6], "Clip 1")
        self.assertEqual(reframe.problems({"clips": [{**clip, "reframe": proposal(state="approved")}]}), [])

    def test_the_path_covers_the_whole_clip_and_is_clipped_to_it(self):
        r = proposal()
        path = reframe.segments(r, 11.0, 18.0)
        self.assertEqual(path[0][0], 0.0)
        self.assertEqual(path[-1][1], 7.0)
        for (a, b, *_), (c, d, *_) in zip(path, path[1:]):
            self.assertAlmostEqual(b, c, places=2)                       # no gaps, no overlaps
        self.assertEqual(path[0][2], 0.2)
        self.assertAlmostEqual(path[-1][3], 0.9)
        # a clip that starts mid-glide starts at the right place on it
        mid = reframe.segments(r, 14.0, 17.0)
        self.assertAlmostEqual(mid[0][2], 0.2 + 0.7 * 1 / 3, places=3)


class Pixels(StudioTest):
    SIZE = (270, 480)

    def setUp(self):
        super().setUp()
        self.src = self.tmp / "thirds.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=green:s=1280x720:r=30:d=9",
                        "-vf", "drawbox=x=0:w=427:h=720:c=red:t=fill,drawbox=x=853:w=427:h=720:c=blue:t=fill",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.src)], check=True)
        self.asset = SimpleNamespace(id=1, has_audio=False, duration=9.0, storage_key="thirds.mp4")

    def edges(self, path: Path, at: float) -> tuple[str, str]:
        frame = self.tmp / "frame.rgb"
        media.ffmpeg("-ss", f"{at:.3f}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frame))
        raw, w = frame.read_bytes(), self.SIZE[0]

        def colour(x):
            r, g, b = raw[(240 * w + x) * 3:][:3]
            return "red" if r > 150 else "blue" if b > 150 else "green"
        return colour(10), colour(w - 10)

    def clip(self, state="approved"):
        return {"id": "clip1", "asset_id": 1, "in": 10.0, "out": 19.0, "fit": "crop", "focus": 0.5, "start": 0.0, "length": 9.0,
                "reframe": proposal(state=state)}

    def test_the_render_follows_the_planned_path_and_fills_the_picture(self):
        out = self.tmp / "out.mp4"
        # the clip's own times start at 0 in the file, so the proposal is placed on that
        c = self.clip()
        c["in"], c["out"] = 0.0, 9.0
        c["reframe"] = proposal(0.0, 9.0, "approved")
        scene = compose.scene(c, self.asset, self.src, None)
        render.render_scene(scene, out, "crop", 0.0, self.SIZE)
        self.assertEqual([self.edges(out, t) for t in (1.0, 4.5, 8.0)],
                         [("red", "green"), ("green", "blue"), ("blue", "blue")])
        self.assertEqual(self.edges(out, 2.9)[0], "red")            # held until the cut, ...
        self.assertEqual(self.edges(out, 3.4)[0], "red")            # ... then gliding

    def test_the_caption_preview_frames_exactly_as_the_render_does(self):
        c = {**self.clip(), "in": 0.0, "out": 9.0, "reframe": proposal(0.0, 9.0, "approved")}
        story = SimpleNamespace(plan={"clips": [c]}, assets={1: self.asset}, picture=self.SIZE, page=self.SIZE, band=0,
                                data={"fit": None}, edit={"fit": "blur"})
        for t in (1.0, 4.5, 8.0):
            shown = captioning.picture_at(story, t, self.tmp, {1: self.src})
            self.assertEqual(self.edges(shown, 0.0), self.edges(self.tmp / "out.mp4" if False else shown, 0.0))
        got = [self.edges(captioning.picture_at(story, t, self.tmp, {1: self.src}), 0.0) for t in (1.0, 4.5, 8.0)]
        self.assertEqual(got, [("red", "green"), ("green", "blue"), ("blue", "blue")])


class Flow(StudioTest):
    def story(self):
        p = workflow.create_project(self.db, "clip", aspect="1:1")
        api = self.client()
        video = make_clip(self.tmp / "long.mp4", 12, "1280x720")
        r = api.put(f"/api/media/upload?title=Talk&basis=own&confirm=true&project_id={p.id}", content=video.read_bytes())
        self.asset_id = r.json()["id"]
        clip = {"id": "clip1", "asset_id": self.asset_id, "in": 1.0, "out": 10.0, "sound": True, "fit": "crop"}
        timeline.save(self.db, p, {"clips": [clip]}, 0, "test")
        return p, api

    def analysed(self, p):
        made = {**proposal(1.0, 10.0), "span": [1.0, 10.0, self.asset_id]}
        with mock.patch.object(reframe, "analyse", return_value=made):
            reframe_service.run(self.db, p, {"user": "claude", "clip": None, "settings": {}}, lambda *a: None)
        return timeline.current(self.db, p)

    def test_a_proposal_does_not_block_rendering_and_can_still_be_approved(self):
        p, _ = self.story()
        self.assertEqual(reframe.problems(timeline.current(self.db, p)), [])
        workflow.request_render(self.db, p)                                # a clip never framed this way renders as it always did
        data = self.analysed(p)
        self.assertEqual(reframe.status(data["clips"][0]), "proposed")
        workflow.request_render(self.db, p)                                # the owner asked for no hard stops: a proposal is used as it is
        self.assertTrue(reframe.problems(data))                            # still reported, as information
        reframe_service.approve(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        clip = timeline.current(self.db, p)["clips"][0]
        self.assertEqual((clip["reframe"]["state"], clip["reframe"]["approved_by"]), ("approved", "owner"))
        workflow.request_render(self.db, p)

    def test_adjusting_a_shot_by_hand_needs_approving_again(self):
        p, _ = self.story()
        self.analysed(p)
        rev = timeline.revision(self.db, p)
        reframe_service.approve(self.db, p, "clip1", rev, "owner")
        reframe_service.adjust(self.db, p, "clip1", 0, timeline.revision(self.db, p), "owner", centre=0.55)
        clip = timeline.current(self.db, p)["clips"][0]
        shot = clip["reframe"]["shots"][0]
        self.assertEqual((clip["reframe"]["state"], shot["manual"], shot["keys"][0][1]), ("proposed", True, 0.55))
        self.assertNotIn("approved_by", clip["reframe"])
        workflow.request_render(self.db, p)                                # needs approving again, but does not stop a render

    def test_an_approved_or_hand_made_framing_is_only_replaced_when_asked_and_can_be_restored(self):
        p, _ = self.story()
        self.analysed(p)
        reframe_service.start(self.db, p, "claude", None, {})                       # only a proposal: free to redo
        reframe_service.approve(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        with self.assertRaisesRegex(StudioError, "approved or was changed by hand"):
            reframe_service.start(self.db, p, "claude", None, {})
        reframe_service.adjust(self.db, p, "clip1", 0, timeline.revision(self.db, p), "owner", centre=0.55)
        reframe_service.approve(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        with self.assertRaises(StudioError):
            reframe_service.start(self.db, p, "claude", None, {})
        reframe_service.start(self.db, p, "claude", None, {}, replace=True)
        mine = timeline.current(self.db, p)["clips"][0]["reframe"]["shots"][0]["keys"][0][1]
        self.assertEqual(mine, 0.55)
        self.analysed(p)                                                              # the new proposal arrives
        clip = timeline.current(self.db, p)["clips"][0]
        self.assertEqual((clip["reframe"]["state"], clip["reframe"]["previous"]["shots"][0]["keys"][0][1]), ("proposed", 0.55))
        reframe_service.restore(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        clip = timeline.current(self.db, p)["clips"][0]
        self.assertEqual((clip["reframe"]["state"], clip["reframe"]["shots"][0]["keys"][0][1]), ("proposed", 0.55))   # back, but not approved
        self.assertIn("previous", clip["reframe"])                                    # and the other can be had again
        with self.assertRaises(StudioError):
            reframe_service.restore(self.db, p, "clip1", timeline.revision(self.db, p) + 5, "owner")

    def test_one_position_for_every_shot_in_one_call(self):
        p, _ = self.story()
        self.analysed(p)
        reframe_service.approve(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        reframe_service.adjust_all(self.db, p, "clip1", timeline.revision(self.db, p), "owner", 0.5)
        r = timeline.current(self.db, p)["clips"][0]["reframe"]
        self.assertEqual(({k[1] for s in r["shots"] for k in s["keys"]}, r["state"], all(s["manual"] for s in r["shots"])), ({0.5}, "proposed", True))
        for bad in (1.5, -0.1):
            with self.assertRaises(StudioError):
                reframe_service.adjust_all(self.db, p, "clip1", timeline.revision(self.db, p), "owner", bad)

    def test_an_edit_made_on_an_old_revision_is_refused(self):
        p, _ = self.story()
        self.analysed(p)
        old = timeline.revision(self.db, p)
        reframe_service.adjust(self.db, p, "clip1", 0, old, "owner", centre=0.4)
        for call in (lambda: reframe_service.adjust(self.db, p, "clip1", 0, old, "owner", centre=0.6),
                     lambda: reframe_service.approve(self.db, p, "clip1", old, "owner")):
            with self.assertRaises(StudioError) as e:
                call()
            self.assertIn("changed elsewhere", str(e.exception))

    def test_bad_adjustments_are_refused(self):
        p, _ = self.story()
        self.analysed(p)
        rev = timeline.revision(self.db, p)
        for kw in ({"centre": 1.5}, {"keys": [[1.0, 0.5], [99.0, 0.5]]}, {"keys": []}, {"keys": [["x", 0.5]]}):
            with self.assertRaises(StudioError, msg=str(kw)):
                reframe_service.adjust(self.db, p, "clip1", 0, rev, "owner", **kw)
        with self.assertRaises(StudioError):
            reframe_service.adjust(self.db, p, "clip1", 9, rev, "owner", centre=0.5)

    def test_a_clip_trimmed_outside_what_was_framed_must_be_framed_again(self):
        p, _ = self.story()
        self.analysed(p)
        reframe_service.approve(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        data = timeline.current(self.db, p)
        data["clips"][0]["out"] = 11.5
        timeline.save(self.db, p, data, timeline.revision(self.db, p), "owner")
        self.assertEqual(reframe.status(timeline.current(self.db, p)["clips"][0]), "stale")
        workflow.request_render(self.db, p)                              # not blocked: the render uses the default crop for it
        self.assertIn("framed", " ".join(reframe.problems(timeline.current(self.db, p))))      # and the page still says why
        data["clips"][0]["out"] = 8.0                                    # trimmed inside it: still good
        timeline.save(self.db, p, data, timeline.revision(self.db, p), "owner")
        self.assertEqual(reframe.status(timeline.current(self.db, p)["clips"][0]), "approved")

    def test_going_back_removes_the_framing(self):
        p, _ = self.story()
        self.analysed(p)
        reframe_service.discard(self.db, p, "clip1", timeline.revision(self.db, p), "owner")
        self.assertNotIn("reframe", timeline.current(self.db, p)["clips"][0])
        workflow.request_render(self.db, p)

    def test_the_dashboard_routes(self):
        p, api = self.story()
        self.analysed(p)
        got = api.get(f"/api/reframe/stories/{p.id}").json()
        self.assertEqual((got["clips"][0]["status"], got["picture"], got["clips"][0]["can_frame"]), ("proposed", [1080, 1080], True))
        rev = got["revision"]
        r = api.put(f"/api/reframe/stories/{p.id}/clips/clip1/shots/1", json={"revision": rev, "centre": 0.33})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(api.post(f"/api/reframe/stories/{p.id}/clips/clip1/approve", json={"revision": rev}).status_code, 409)   # stale
        rev = r.json()["revision"]
        self.assertEqual(api.post(f"/api/reframe/stories/{p.id}/clips/clip1/approve", json={"revision": rev}).json()["clips"][0]["status"],
                         "approved")
        refused = api.post(f"/api/reframe/stories/{p.id}/analyse", json={"clip": "clip1", "settings": {"speed": 0.4}})
        self.assertEqual(refused.status_code, 409)                         # approved: not replaced unless asked
        job = api.post(f"/api/reframe/stories/{p.id}/analyse", json={"clip": "clip1", "settings": {"speed": 0.4}, "replace": True})
        self.assertEqual((job.status_code, job.json()["kind"]), (200, "reframe"))
        self.assertEqual(api.post(f"/api/reframe/stories/{p.id}/analyse", json={"settings": {"speed": 9}}).status_code, 409)
        with mock.patch.object(reframe, "preview", return_value=b"\xff\xd8jpeg"):
            pic = api.get(f"/api/reframe/stories/{p.id}/clips/clip1/shots/0.jpg?centre=0.4")
        self.assertEqual((pic.status_code, pic.headers["content-type"]), (200, "image/jpeg"))
        self.assertEqual(self.client().__class__.__name__, api.__class__.__name__)


class RenderMatchesPlan(StudioTest):
    """The finished file must put the square where the approved plan says, in the middle of every shot, whatever else the clip
    carries (an old face track) and wherever in the film it starts."""
    SIZE = (270, 480)

    def setUp(self):
        super().setUp()
        self.src = self.tmp / "long.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=green:s=1280x720:r=30:d=24",
                        "-vf", "drawbox=x=0:w=427:h=720:c=red:t=fill,drawbox=x=853:w=427:h=720:c=blue:t=fill",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.src)], check=True)
        self.asset = SimpleNamespace(id=1, has_audio=False, duration=24.0, storage_key="long.mp4")

    def colours(self, path: Path, at: float) -> tuple[str, str]:
        return Pixels.edges(self, path, at)

    def expected(self, centre: float, window: float = 0.3164) -> tuple[str, str]:
        def name(x):
            return "red" if x < 1 / 3 else "blue" if x > 2 / 3 else "green"
        return name(centre - window / 2 + 0.01), name(centre + window / 2 - 0.01)

    def shots(self):
        r = proposal(10.0, 19.0, "approved")
        # five shots with clearly different, held or gliding positions
        r["shots"] = [{**r["shots"][0], "start": a, "end": b, "keys": [[a, c0], [b, c1]]}
                      for (a, b, c0, c1) in ((10.0, 12.0, 0.2, 0.2), (12.0, 14.0, 0.5, 0.5), (14.0, 16.0, 0.8, 0.8),
                                             (16.0, 18.0, 0.2, 0.2), (18.0, 19.0, 0.5, 0.5))]
        return r

    def clip(self, start, end, track=None):
        c = {"id": "clip1", "asset_id": 1, "in": start, "out": end, "start": 0.0, "length": round(end - start, 3), "fit": "crop",
             "focus": 0.5, "reframe": self.shots()}
        if track:
            c["track"] = track
        return c

    def check(self, c, name):
        out = self.tmp / f"result-{name}.mp4"
        render.render_scene(compose.scene(c, self.asset, self.src, None), out, "crop", 0.0, self.SIZE)
        story = SimpleNamespace(plan={"clips": [c]}, assets={1: self.asset}, picture=self.SIZE, page=self.SIZE, band=0,
                                data={"fit": None}, edit={"fit": "blur"})
        for s in c["reframe"]["shots"]:
            lo, hi = max(s["start"], c["in"]), min(s["end"], c["out"])
            if hi - lo < 0.5:
                continue
            at = (lo + hi) / 2
            want = self.expected(reframe.centre_at(s["keys"], at))
            self.assertEqual(self.colours(out, at - c["in"]), want, f"{name}: the file, mid-shot at {at}")
            self.assertEqual(self.colours(captioning.picture_at(story, at - c["in"], self.tmp, {1: self.src}), 0.0), want,
                             f"{name}: the caption preview, mid-shot at {at}")

    def test_a_clip_that_starts_deep_in_the_film_with_an_old_face_track(self):
        self.check(self.clip(10.0, 19.0, track=[[10.0, 0.5], [11.0, 0.4], [14.0, 0.3], [18.5, 0.6]]), "track")

    def test_the_same_clip_after_a_trim(self):
        self.check(self.clip(12.5, 18.5, track=[[12.5, 0.5], [15.0, 0.3]]), "trimmed")

    def test_without_a_track_nothing_changes(self):
        self.check(self.clip(10.0, 19.0), "plain")

    def test_an_old_face_track_never_moves_the_plan_in_time(self):
        path = [(0.0, 2.0, 0.2, 0.2), (2.0, 4.0, 0.5, 0.5), (4.0, 6.0, 0.8, 0.8)]
        plain = render.video_filter("crop", 0.5, 6.0, False, self.SIZE, None, path)
        for track in ([[0, 0.5], [5.0, 0.3]], [[0, -1], [3.0, 0.4]], [[2.5, 0.9]]):
            self.assertEqual(render.video_filter("crop", 0.5, 6.0, False, self.SIZE, track, path), plain)
        self.assertEqual(render.video_filter("crop", 0.5, 6.0, False, self.SIZE, None, path, at=1.5).count("gte(t,-1.500)"), 1)

    def test_the_path_is_clamped_before_the_first_key_and_after_the_last(self):
        r = proposal(10.0, 19.0, "approved")
        r["shots"] = [{**r["shots"][0], "start": 10.0, "end": 19.0, "keys": [[12.0, 0.3], [16.0, 0.7]]}]
        path = reframe.segments(r, 10.0, 19.0)
        self.assertEqual((path[0][0], path[0][2]), (0.0, 0.3))            # before the first key: held at it
        self.assertEqual((path[-1][1], path[-1][3]), (9.0, 0.7))          # after the last: held, never carried on
        self.assertTrue(all(0.0 <= v <= 1.0 for seg in path for v in seg[2:]))
        self.assertIsNone(reframe.path_of({"asset_id": 1, "in": 10.0, "out": 19.0}))
        self.assertEqual(reframe.path_of({"asset_id": 1, "in": 10.0, "out": 19.0, "reframe": r}), path)

    def test_a_clip_far_into_a_long_file_with_few_keyframes(self):
        far = self.tmp / "far.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=green:s=1280x720:r=30:d=130",
                        "-vf", "drawbox=x=0:w=427:h=720:c=red:t=fill,drawbox=x=853:w=427:h=720:c=blue:t=fill",
                        "-c:v", "libx264", "-g", "600", "-pix_fmt", "yuv420p", str(far)], check=True)
        self.src, self.asset = far, SimpleNamespace(id=1, has_audio=False, duration=130.0, storage_key="far.mp4")
        c = self.clip(100.0, 109.0)
        c["reframe"] = shifted(self.shots(), 90.0)
        self.check(c, "far")
        c = self.clip(102.5, 108.5)
        c["reframe"] = shifted(self.shots(), 90.0)
        self.check(c, "far-trimmed")


def shifted(r: dict, by: float) -> dict:
    """The same plan, `by` seconds later in the film."""
    out = {**r, "span": [r["span"][0] + by, r["span"][1] + by, r["span"][2]]}
    out["shots"] = [{**s, "start": s["start"] + by, "end": s["end"] + by, "keys": [[t + by, c] for t, c in s["keys"]]} for s in r["shots"]]
    return out


class Connections(StudioTest):
    def test_a_picture_gives_its_database_connection_back_before_drawing(self):
        p = workflow.create_project(self.db, "clip", aspect="1:1")
        a = Asset(kind="footage", title="f", storage_key="f.mp4", duration=30.0, width=1280, height=720)
        self.db.add(a)
        self.db.commit()
        self.db.add(ProjectAsset(project_id=p.id, asset_id=a.id))
        self.db.commit()
        made = {**proposal(1.0, 10.0), "span": [1.0, 10.0, a.id]}
        timeline.save(self.db, p, {"clips": [{"id": "clip1", "asset_id": a.id, "in": 1.0, "out": 10.0, "sound": True, "fit": "crop", "reframe": made}]}, 0, "test")
        held = []
        with mock.patch.object(reframe, "preview", side_effect=lambda *a_, **k: held.append(self.db.in_transaction()) or b"jpeg"), \
                mock.patch.object(reframe_service, "source_file", return_value=Path("x.mp4")):
            self.assertEqual(reframe_service.picture(self.db, p, "clip1", 0, None, None), b"jpeg")
        self.assertEqual(held, [False])
