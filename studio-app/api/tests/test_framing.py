"""Framing: "crop" stays cropped, "blur" shows the whole picture, "auto" follows the tracking, and the caption preview
frames exactly as the render does. The test picture is red, green and blue thirds: a crop of the middle is green at its
left edge, the whole picture over its blurred copy is red there."""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from oddstudio import captioning, clips, compose, media, render, timeline, workflow

from .helpers import StudioTest, make_clip

SIZE = (270, 480)
# face present 0-3 s, absent 3-6 s, present 6-9 s: what the tracker saves for such a clip
TRACK = [[0, 0.5], [3, -1], [6, 0.5]]
AT = (1.0, 4.5, 7.5)


class Framing(StudioTest):
    def setUp(self):
        super().setUp()
        self.src = self.tmp / "thirds.mp4"
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=green:s=1280x720:r=30:d=9",
                        "-vf", "drawbox=x=0:w=427:h=720:c=red:t=fill,drawbox=x=853:w=427:h=720:c=blue:t=fill",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.src)], check=True)
        self.asset = SimpleNamespace(id=1, has_audio=False, duration=9.0, storage_key="thirds.mp4")

    def clip(self, fit):
        return {"id": "clip1", "asset_id": 1, "in": 0.0, "out": 9.0, "fit": fit, "focus": 0.5, "track": TRACK,
                "start": 0.0, "length": 9.0}

    def left_edge(self, path: Path, at: float = 0.0) -> str:
        frame = self.tmp / "frame.rgb"
        media.ffmpeg("-ss", f"{at:.3f}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", str(frame))
        pixel = frame.read_bytes()[(240 * SIZE[0] + 10) * 3:][:3]
        return "red" if pixel[0] > pixel[1] else "green"

    def rendered(self, fit: str) -> list[str]:
        out = self.tmp / f"{fit}.mp4"
        scene = compose.scene(self.clip(fit), self.asset, self.src, None)
        render.render_scene(scene, out, scene.fit or "blur", 0.0, SIZE)      # as assemble() chooses the framing
        return [self.left_edge(out, t) for t in AT]

    def previewed(self, fit: str) -> list[str]:
        story = SimpleNamespace(plan={"clips": [self.clip(fit)]}, assets={1: self.asset}, picture=SIZE, page=SIZE,
                                band=0, data={"fit": None}, edit={"fit": "blur"})
        files = {1: self.src}
        return [self.left_edge(captioning.picture_at(story, t, self.tmp, files)) for t in AT]

    def test_crop_never_shows_the_whole_picture(self):
        self.assertEqual(self.rendered("crop"), ["green", "green", "green"])
        self.assertEqual(self.previewed("crop"), self.rendered("crop"))

    def test_blur_shows_the_whole_picture_throughout(self):
        self.assertEqual(self.rendered("blur"), ["red", "red", "red"])
        self.assertEqual(self.previewed("blur"), self.rendered("blur"))

    def test_automatic_shows_the_whole_picture_only_without_a_face(self):
        self.assertEqual(self.rendered("auto"), ["green", "red", "green"])
        self.assertEqual(self.previewed("auto"), self.rendered("auto"))


class Choosing(StudioTest):
    def story(self):
        p = workflow.create_project(self.db, "clip", aspect="9:16")
        api = self.client()
        video = make_clip(self.tmp / "long.mp4", 12, "1280x720")
        r = api.put(f"/api/media/upload?title=Talk&basis=own&confirm=true&project_id={p.id}", content=video.read_bytes())
        clip = {"id": "clip1", "asset_id": r.json()["id"], "in": 0.0, "out": 9.0, "sound": True, "fit": "crop"}
        timeline.save(self.db, p, {"clips": [clip]}, 0, "test")
        return p

    def framed(self, p, meanwhile=lambda: None):
        def look(*_):
            meanwhile()
            return [(i / 2, [] if 6 <= i < 12 else [(0.7, 0.1)]) for i in range(18)], []
        with mock.patch.object(clips, "look", side_effect=look):
            clips.frame(self.db, p, "test", lambda *a: None, then_render=False)
        return timeline.current(self.db, p)["clips"][0]

    def test_face_finding_saves_mixed_framing_as_automatic(self):
        clip = self.framed(self.story())
        self.assertEqual(clip["fit"], "auto")
        self.assertIn(-1, [f for _, f in clip["track"]])

    def test_a_framing_chosen_while_faces_are_found_is_kept(self):
        p = self.story()

        def choose():
            data = timeline.current(self.db, p)
            timeline.save(self.db, p, {**data, "fit": "crop"}, timeline.revision(self.db, p), "owner")
        clip = self.framed(p, choose)
        self.assertEqual(clip["fit"], "crop")
        self.assertNotIn("track", clip)

    def test_choosing_a_framing_for_the_video_ends_automatic_framing(self):
        p = self.story()
        self.framed(p)
        workflow.set_edit(self.db, p, {"fit": "crop"})
        self.assertIsNone(timeline.current(self.db, p)["clips"][0]["fit"])
