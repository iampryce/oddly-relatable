"""Cutting a long video into shots and putting picked ones on the timeline, checked on real FFmpeg output."""
import subprocess
from unittest import mock

import httpx

from oddstudio import moments, net
from oddstudio.errors import StudioError
from oddstudio.media import probe
from oddstudio.models import Asset, Job, Render
from oddstudio.storage import storage

from .helpers import StudioTest


def film(path, sound=True):
    """63 s in three plain parts, so there are two cuts to find."""
    args = ["ffmpeg", "-loglevel", "error", "-y"]
    for c in ("red", "white", "blue"):
        args += ["-f", "lavfi", "-i", f"color=c={c}:s=320x240:r=30:d=21"]
    if sound:
        args += ["-f", "lavfi", "-i", "sine=frequency=330:duration=63"]
    args += ["-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1[v]", "-map", "[v]"] + (["-map", "3:a", "-c:a", "aac"] if sound else [])
    subprocess.run(args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


ITEM = {"metadata": {"title": "A Film", "collection": ["feature_films"], "licenseurl": "http://creativecommons.org/licenses/publicdomain/"},
        "files": [{"name": "film.mp4", "size": "1000"}, {"name": "huge.mp4", "size": str(10 ** 12)}]}


class Moments(StudioTest):
    def test_only_a_public_domain_feature_film_that_fits_is_taken(self):
        self.assertEqual(moments.film_file(ITEM, 10 ** 8)[1]["name"], "film.mp4")
        for change in ({"collection": ["opensource_movies"]}, {"licenseurl": ""}, {"access-restricted-item": "true"}):
            with self.assertRaises(StudioError):
                moments.film_file({**ITEM, "metadata": {**ITEM["metadata"], **change}}, 10 ** 8)
        with self.assertRaisesRegex(StudioError, "under"):
            moments.film_file(ITEM, 10)

    def test_a_film_is_cut_silenced_picked_from_and_rendered_without_a_script(self):
        api = self.client()
        pid = api.post("/api/stories", json={"title": "moments"}).json()["id"]
        source = film(self.tmp / "f.mp4")
        self.assertEqual(api.post(f"/api/stories/{pid}/films", json={"identifier": "a_film"}).status_code, 409)
        self.assertEqual(api.post(f"/api/stories/{pid}/films", json={"identifier": "a_film", "checked": True}).status_code, 200)
        with mock.patch.object(net, "get_json", return_value=ITEM), \
                mock.patch.object(net, "download", side_effect=lambda url, dst, *a, **k: dst.write_bytes(source.read_bytes())):
            job = self.run_jobs()[0]
        self.assertEqual((job.status, job.result.get("shots")), ("done", 3), job.error)
        video = api.get(f"/api/stories/{pid}/moments").json()["videos"][0]
        self.assertEqual([(round(s["start"]), round(s["end"])) for s in video["shots"]], [(0, 21), (21, 42), (42, 63)])
        self.assertEqual(api.get(video["shots"][0]["picture"]).status_code, 200)
        asset = self.db.get(Asset, video["id"])
        self.assertFalse(asset.has_audio)

        self.assertEqual(api.post(f"/api/stories/{pid}/moments", json={"asset_id": asset.id, "shots": [2, 9]}).status_code, 409)
        self.assertEqual(api.post(f"/api/stories/{pid}/moments", json={"asset_id": asset.id, "shots": [2, 0]}).json(), {"added": 2})
        clips = api.get(f"/api/stories/{pid}/timeline").json()["clips"]
        self.assertEqual([(round(c["in"]), round(c["out"])) for c in clips], [(42, 63), (0, 21)])
        api.put(f"/api/stories/{pid}/timeline", json={"revision": 1, "clips": [{**c, "out": c["in"] + 2} for c in clips], "muted": []})
        r = api.post(f"/api/stories/{pid}/render")
        self.assertEqual(r.status_code, 200, r.text)
        job = self.run_jobs()[0]
        self.assertEqual(job.status, "done", job.error)
        out = storage().get_to_file(self.db.query(Render).one().video_key, self.tmp / "out.mp4")
        self.assertGreaterEqual(probe(out)["duration"], 3.9)

class Stalled(httpx.SyncByteStream):
    def __iter__(self):
        yield b"a" * (1 << 16)
        raise httpx.ReadTimeout("stalled")


class Downloads(StudioTest):
    def test_a_stalled_download_is_picked_up_where_it_stopped(self):
        asked = []

        def reply(request):
            asked.append(request.headers.get("range"))
            if len(asked) == 1:
                return httpx.Response(200, stream=Stalled())
            return httpx.Response(206, content=b"b" * 10)
        with mock.patch.object(net.time, "sleep"), httpx.Client(transport=httpx.MockTransport(reply)) as http:
            net.download("https://archive.org/x.mp4", self.tmp / "x", 10 ** 6, http=http)
        self.assertEqual(asked, [None, "bytes=65536-"])
        self.assertEqual((self.tmp / "x").read_bytes(), b"a" * (1 << 16) + b"b" * 10)
