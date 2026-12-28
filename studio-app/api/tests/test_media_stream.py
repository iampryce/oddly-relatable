"""Browsers get media only from the studio's own address. A shared S3 host (Contabo's eu2.contabostorage.com) can be on
Safe Browsing lists because of other customers' files, and Safari then shows a malware warning for every download. With S3
storage, /api/media streams the object from the bucket, ranges included (Safari needs them to play a video)."""
import io
import os
import re
from unittest import mock

from botocore.exceptions import ClientError

from oddstudio import config, storage
from oddstudio.storage import S3Storage

from .helpers import StudioTest

DATA = bytes(range(256)) * 40          # 10 240 bytes


class FakeBody(io.BytesIO):
    def iter_chunks(self, size):
        while chunk := self.read(size):
            yield chunk


def fake_get_object(Bucket, Key, Range=None):
    if not Key.endswith("rf/renders/38-1.mp4"):
        raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
    if not Range:
        return {"Body": FakeBody(DATA), "ContentLength": len(DATA), "ContentType": "video/mp4"}
    a, b = re.fullmatch(r"bytes=(\d*)-(\d*)", Range).groups()
    if a == "":
        a, b = len(DATA) - int(b), len(DATA) - 1
    a, b = int(a), min(int(b) if b else len(DATA) - 1, len(DATA) - 1)
    if a >= len(DATA):
        raise ClientError({"Error": {"Code": "InvalidRange"}}, "GetObject")
    part = DATA[a:b + 1]
    return {"Body": FakeBody(part), "ContentLength": len(part), "ContentType": "video/mp4",
            "ContentRange": f"bytes {a}-{b}/{len(DATA)}"}


class MediaFromBucket(StudioTest):
    def setUp(self):
        super().setUp()
        os.environ.update(AWS_ACCESS_KEY_ID="AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY="s" * 40, STORAGE_BACKEND="s3",
                          S3_BUCKET="films", S3_PREFIX="studio/", S3_ENDPOINT_URL="https://eu2.contabostorage.com", AWS_REGION="")
        config.reset_settings()
        storage.reset_storage()
        self.st = storage.storage()
        self.assertIsInstance(self.st, S3Storage)
        patcher = mock.patch.object(self.st.client, "get_object", side_effect=fake_get_object)
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        self.web = self.client(signed_in=False)          # media links work without the session cookie, as before

    def test_links_point_at_the_studio_not_the_bucket(self):
        link = self.st.url("rf/renders/38-1.mp4")
        self.assertTrue(link.startswith("/api/media/rf/renders/38-1.mp4?exp="), link)
        self.assertNotIn("contabostorage", link)

    def test_whole_file_is_streamed_from_the_bucket(self):
        r = self.web.get(self.st.url("rf/renders/38-1.mp4"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, DATA)
        self.assertEqual(r.headers["content-type"], "video/mp4")
        self.assertEqual(r.headers["accept-ranges"], "bytes")
        self.assertEqual(self.get.call_args.kwargs["Key"], "studio/rf/renders/38-1.mp4")

    def test_ranges_are_passed_on_for_video_playback(self):
        url = self.st.url("rf/renders/38-1.mp4")
        r = self.web.get(url, headers={"Range": "bytes=0-1"})
        self.assertEqual((r.status_code, r.content, r.headers["content-range"]), (206, DATA[:2], f"bytes 0-1/{len(DATA)}"))
        r = self.web.get(url, headers={"Range": "bytes=100-"})
        self.assertEqual((r.status_code, r.content), (206, DATA[100:]))
        r = self.web.get(url, headers={"Range": "bytes=-10"})
        self.assertEqual((r.status_code, r.content), (206, DATA[-10:]))
        self.assertEqual(self.web.get(url, headers={"Range": "bytes=999999-"}).status_code, 416)

    def test_a_range_the_bucket_should_not_see_is_ignored(self):
        r = self.web.get(self.st.url("rf/renders/38-1.mp4"), headers={"Range": "bytes=0-1,5-9"})
        self.assertEqual((r.status_code, r.content), (200, DATA))
        self.assertIsNone(self.get.call_args.kwargs.get("Range"))

    def test_bad_or_expired_links_and_missing_files(self):
        url = self.st.url("rf/renders/38-1.mp4")
        self.assertEqual(self.web.get(url.replace("sig=", "sig=0")).status_code, 403)
        self.assertEqual(self.web.get(self.st.url("rf/renders/missing.mp4")).status_code, 404)
        self.assertEqual(self.web.get(self.st.url("rf/renders/38-1.mp4", seconds=-5)).status_code, 403)
        self.get.assert_called_once()                    # only the missing file reached the bucket

    def test_a_file_still_on_the_server_volume_is_sent_from_disk(self):
        path = self.st.local.local_path("rf/renders/old.mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"local copy")
        r = self.web.get(self.st.url("rf/renders/old.mp4"))
        self.assertEqual((r.status_code, r.content), (200, b"local copy"))
        self.get.assert_not_called()
