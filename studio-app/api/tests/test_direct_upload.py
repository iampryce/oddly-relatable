"""Uploads that go from the browser to the bucket in parts, and the films the worker keeps on its disk. The bucket is a
folder behind the same calls boto3 makes: nothing here reaches the network."""
import hashlib
import os
import shutil
import time
import uuid
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from oddstudio import assets, config, routes, storage, workflow
from oddstudio.models import Asset, ProjectAsset, RightsRecord
from oddstudio.storage import S3Storage

from .helpers import StudioTest, make_clip


class FakeS3:
    def __init__(self, root: Path):
        self.root, self.parts = root, {}
        self.created, self.aborted, self.downloads, self.uploads, self.copies = [], [], [], [], []
        root.mkdir(parents=True, exist_ok=True)

    def file(self, key: str) -> Path:
        return self.root / key.replace("/", "__")

    def has(self, key: str) -> bool:
        return self.file(key).exists()

    def put(self, key: str, data: bytes) -> None:
        self.file(key).write_bytes(data)

    def keys(self) -> list[str]:
        return sorted(p.name.replace("__", "/") for p in self.root.iterdir())

    def create_multipart_upload(self, Bucket, Key, ContentType, ServerSideEncryption):
        uid = uuid.uuid4().hex
        self.created.append(Key)
        self.parts[Key, uid] = {}
        return {"UploadId": uid}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://fake.s3/{Params['Key']}?op={op}&part={Params.get('PartNumber', '')}&uid={Params.get('UploadId', '')}"

    def browser_put(self, url: str, data: bytes) -> str:
        """What S3 does with a part the browser sends to its address."""
        q, path = parse_qs(urlparse(url).query), urlparse(url).path.lstrip("/")
        self.parts[path, q["uid"][0]][int(q["part"][0])] = data
        return '"' + hashlib.md5(data).hexdigest() + '"'

    def complete_multipart_upload(self, Bucket, Key, UploadId, MultipartUpload):
        sent = self.parts[Key, UploadId]
        out = b""
        for part in MultipartUpload["Parts"]:
            data = sent[part["PartNumber"]]
            if part["ETag"] != '"' + hashlib.md5(data).hexdigest() + '"':
                raise ValueError("InvalidPart")
            out += data
        self.file(Key).write_bytes(out)

    def abort_multipart_upload(self, Bucket, Key, UploadId):
        self.aborted.append(Key)
        self.parts.pop((Key, UploadId), None)

    def head_object(self, Bucket, Key):
        data = self.file(Key).read_bytes()
        return {"ContentLength": len(data), "ETag": '"' + hashlib.md5(data).hexdigest() + '"'}

    def download_file(self, Bucket, Key, Filename):
        self.downloads.append(Key)
        shutil.copyfile(self.file(Key), Filename)

    def upload_file(self, Filename, Bucket, Key, ExtraArgs=None):
        self.uploads.append(Key)
        shutil.copyfile(Filename, self.file(Key))

    def copy(self, source, Bucket, Key, ExtraArgs=None):
        self.copies.append((source["Key"], Key))
        shutil.copyfile(self.file(source["Key"]), self.file(Key))

    def delete_object(self, Bucket, Key):
        self.file(Key).unlink(missing_ok=True)


class BucketTest(StudioTest):
    def setUp(self):
        super().setUp()
        os.environ.update(STORAGE_BACKEND="s3", S3_BUCKET="b", S3_PREFIX="")
        config.reset_settings()
        storage.reset_storage()
        self.s3 = FakeS3(self.tmp / "bucket")
        st = S3Storage.__new__(S3Storage)
        st.bucket, st.prefix, st.client, st.local = "b", "", self.s3, storage.LocalStorage()
        storage._storage, storage._storage_cfg = st, tuple(sorted(storage.storage_config().items()))
        self.st = st


TERMS = {"title": "Film", "basis": "unrecorded", "filename": "film.mp4", "content_type": "video/mp4"}


class Direct(BucketTest):
    def setUp(self):
        super().setUp()
        self.web = self.client()
        patch = mock.patch.object(routes, "PART_SIZE", 20_000)
        patch.start()
        self.addCleanup(patch.stop)
        self.data = make_clip(self.tmp / "c.mp4", 4, "640x360").read_bytes()

    def start(self, data=None, **more):
        data = self.data if data is None else data
        return self.web.post("/api/media/upload/start", json={**TERMS, "size": len(data), **more})

    def send(self, begun: dict, data=None) -> list[dict]:
        data, size = self.data if data is None else data, begun["part_size"]
        return [{"number": p["number"], "etag": self.s3.browser_put(p["url"], data[(p["number"] - 1) * size:p["number"] * size])}
                for p in begun["parts"]]

    def finish(self, begun, parts, **more):
        return self.web.post("/api/media/upload/finish", json={**TERMS, "size": len(self.data), "key": begun["key"],
                                                              "upload_id": begun["upload_id"], "parts": parts, **more})

    def test_a_file_goes_in_parts_straight_to_the_bucket_and_becomes_an_asset(self):
        story = workflow.create_project(self.db, "p")
        r = self.start(project_id=story.id)
        self.assertEqual(r.status_code, 200, r.text)
        begun = r.json()
        self.assertTrue(begun["direct"])
        self.assertGreater(len(begun["parts"]), 3)
        self.assertEqual(len(begun["parts"]), -(-len(self.data) // begun["part_size"]))
        self.assertRegex(begun["key"], r"^rf/incoming/[0-9a-f]{32}$")
        done = self.finish(begun, self.send(begun), project_id=story.id)
        self.assertEqual(done.status_code, 200, done.text)
        asset = self.db.get(Asset, done.json()["id"])
        self.assertRegex(asset.storage_key, r"^rf/media/[0-9a-f]{32}\.mp4$")
        self.assertEqual((asset.size_bytes, asset.kind), (len(self.data), "footage"))
        self.assertEqual(self.s3.file(asset.storage_key).read_bytes(), self.data)
        self.assertFalse(self.s3.has(begun["key"]), "the first name is gone")
        self.assertEqual(len(self.s3.copies), 1)
        self.assertEqual([k for k in self.s3.uploads if k.startswith("rf/media")], [], "the film was not uploaded a second time")
        self.assertTrue(self.s3.has(asset.thumbnail_key))
        self.assertEqual(self.db.query(RightsRecord).filter_by(asset_id=asset.id).count(), 1)
        self.assertEqual([x.asset_id for x in self.db.query(ProjectAsset).filter_by(project_id=story.id)], [asset.id])

    def test_the_same_file_again_is_one_asset(self):
        first = self.finish(*self.both()).json()["id"]
        begun = self.start().json()
        again = self.finish(begun, self.send(begun))
        self.assertEqual(again.json()["id"], first)
        self.assertEqual(self.db.query(Asset).count(), 1)
        self.assertEqual([k for k in self.s3.keys() if k.startswith("rf/incoming")], [])

    def both(self):
        begun = self.start().json()
        return begun, self.send(begun)

    def test_a_file_that_is_not_media_is_refused_and_nothing_is_kept(self):
        junk = b"this is not a video " * 5000
        begun = self.start(junk).json()
        r = self.finish(begun, self.send(begun, junk))
        self.assertEqual(r.status_code, 409)
        self.assertIn("ffprobe failed", r.json()["detail"])
        self.assertEqual(self.s3.keys(), [])
        self.assertEqual(self.db.query(Asset).count(), 0)

    def test_the_rules_are_checked_before_anything_is_sent(self):
        r = self.start(basis="own")                      # no confirmation that it may be used
        self.assertEqual(r.status_code, 409)
        self.assertIn("confirm", r.json()["detail"])
        os.environ["MAX_UPLOAD_MB"] = "1"
        config.reset_settings()
        r = self.web.post("/api/media/upload/start", json={**TERMS, "size": 2 << 20})
        self.assertEqual(r.status_code, 409)
        self.assertIn("larger", r.json()["detail"])
        self.assertEqual(self.s3.created, [])

    def test_parts_that_did_not_all_arrive_are_refused_and_cleaned_up(self):
        begun = self.start().json()
        parts = self.send(begun)
        parts[1]["etag"] = '"wrong"'
        r = self.finish(begun, parts)
        self.assertEqual(r.status_code, 409)
        self.assertIn("send the file again", r.json()["detail"])
        self.assertEqual(self.s3.aborted, [begun["key"]])

    def test_an_upload_can_be_given_up(self):
        begun = self.start().json()
        self.send(begun)
        self.assertEqual(self.web.post("/api/media/upload/abort", json={"key": begun["key"], "upload_id": begun["upload_id"]}).status_code, 200)
        self.assertEqual(self.s3.aborted, [begun["key"]])

    def test_only_this_studios_own_uploads_can_be_finished_or_given_up(self):
        for key in ("rf/media/abc.mp4", "rf/incoming/../media/x", "other/key"):
            self.assertEqual(self.finish({"key": key, "upload_id": "u"}, [{"number": 1, "etag": '"a"'}]).status_code, 409, key)
            self.assertEqual(self.web.post("/api/media/upload/abort", json={"key": key, "upload_id": "u"}).status_code, 409, key)

    def test_the_ordinary_upload_still_works_with_a_bucket(self):
        r = self.web.put("/api/media/upload?title=Film&basis=unrecorded", content=self.data)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(self.s3.has(self.db.get(Asset, r.json()["id"]).storage_key))


class Local(StudioTest):
    def test_without_a_bucket_the_browser_is_told_to_send_the_file_to_the_studio(self):
        r = self.client().post("/api/media/upload/start", json={**TERMS, "size": 1000})
        self.assertEqual((r.status_code, r.json()), (200, {"direct": False}))


class Cache(BucketTest):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(S3Storage, "CACHE_FROM", 1000)
        patch.start()
        self.addCleanup(patch.stop)
        self.s3.put("rf/media/a.mp4", b"film a" * 400)

    def get(self, key="rf/media/a.mp4", name="source.mp4"):
        dst = self.tmp / "job" / name
        self.st.get_to_file(key, dst)
        return dst

    def test_a_film_is_fetched_once_and_linked_after(self):
        one, two = self.get(name="one.mp4"), self.get(name="two.mp4")
        self.assertEqual(self.s3.downloads, ["rf/media/a.mp4"])
        for dst in (one, two):
            self.assertEqual(dst.read_bytes(), b"film a" * 400)
            self.assertTrue(dst.is_symlink())

    def test_a_changed_film_is_fetched_again(self):
        self.get()
        self.s3.put("rf/media/a.mp4", b"film a, edited " * 400)
        self.assertEqual(self.get().read_bytes(), b"film a, edited " * 400)
        self.assertEqual(len(self.s3.downloads), 2)

    def test_small_files_and_other_keys_are_not_kept(self):
        self.s3.put("rf/media/small.mp4", b"x" * 10)
        self.s3.put("rf/voice/v.wav", b"y" * 5000)
        for key in ("rf/media/small.mp4", "rf/voice/v.wav", "rf/media/small.mp4"):
            self.assertFalse(self.get(key, name=key.replace("/", "_")).is_symlink(), key)
        self.assertEqual(len(self.s3.downloads), 3)

    def test_it_can_be_turned_off(self):
        os.environ["SOURCE_CACHE_MB"] = "0"
        config.reset_settings()
        self.get()
        self.assertFalse(self.get().is_symlink())
        self.assertEqual(len(self.s3.downloads), 2)

    def test_the_oldest_films_go_first_and_one_in_use_stays(self):
        folder = self.tmp / "cache"
        folder.mkdir()
        now, names = time.time(), ["old", "older", "recent", "keep"]
        for name, age in zip(names, (3 * 3600, 5 * 3600, 60, 4 * 3600)):
            (folder / name).write_bytes(b"x" * 100)
            os.utime(folder / name, (now - age, now - age))
        (folder / "half.part").write_bytes(b"x")
        os.utime(folder / "half.part", (now - 7 * 3600, now - 7 * 3600))
        S3Storage.trim_cache(folder, 0, keep=folder / "keep")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["keep", "recent"])      # recent: asked for within the half hour

    def test_trimming_stops_when_it_fits(self):
        folder = self.tmp / "cache"
        folder.mkdir()
        now = time.time()
        for i, name in enumerate(("a", "b", "c")):
            (folder / name).write_bytes(b"x" * 100)
            os.utime(folder / name, (now - 7200 - i * 100, now - 7200 - i * 100))
        S3Storage.trim_cache(folder, 150)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["a"])
