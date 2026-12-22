"""Moving files from the server's disk to the bucket: copy, check, and only then remove."""
from pathlib import Path

from oddstudio import storage_migrate
from oddstudio.storage import LocalStorage, S3Storage

from .helpers import StudioTest


class Bucket:
    def __init__(self):
        self.objects, self.break_put = {}, set()

    def upload_file(self, src, bucket, key, ExtraArgs=None):
        data = Path(src).read_bytes()
        self.objects[key] = data[:-1] if key in self.break_put else data       # a copy that arrives short

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            from botocore.exceptions import ClientError
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key])}


class Migrating(StudioTest):
    def setUp(self):
        super().setUp()
        self.local = LocalStorage()
        for key, data in (("rf/media/a.mp4", b"A" * 100), ("rf/renders/1.mp4", b"B" * 50), ("rf/thumbs/t.jpg", b"C" * 5)):
            path = self.local.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (self.local.root / "rf/media/half.mp4.part").write_bytes(b"x")
        self.st = S3Storage.__new__(S3Storage)
        self.st.bucket, self.st.prefix, self.st.client, self.st.local, self.st.sse = "b", "p/", Bucket(), self.local, {}

    def run_it(self, **kw):
        lines = []
        return storage_migrate.migrate(self.st, self.local.root, say=lines.append, **kw), lines

    def test_by_default_it_only_says_what_it_would_do(self):
        done, lines = self.run_it(apply=False, delete_local=False)
        self.assertEqual((done["files"], done["sent"], done["removed"]), (3, 0, 0))
        self.assertEqual(self.st.client.objects, {})
        self.assertEqual(len(lines), 3)
        self.assertTrue((self.local.root / "rf/media/a.mp4").exists())

    def test_copy_keeps_the_disk_copies_and_delete_local_removes_only_checked_ones(self):
        done, _ = self.run_it(apply=True, delete_local=False)
        self.assertEqual((done["sent"], done["removed"], done["failed"]), (3, 0, 0))
        self.assertEqual(set(self.st.client.objects), {"p/rf/media/a.mp4", "p/rf/renders/1.mp4", "p/rf/thumbs/t.jpg"})
        self.assertTrue((self.local.root / "rf/media/a.mp4").exists())
        done, _ = self.run_it(apply=True, delete_local=True)           # run again: already there, now removed from the disk
        self.assertEqual((done["sent"], done["already"], done["removed"]), (0, 3, 3))
        self.assertFalse((self.local.root / "rf/media/a.mp4").exists())
        self.assertTrue((self.local.root / "rf/media/half.mp4.part").exists())     # a half-written file is left alone

    def test_a_copy_that_arrives_short_is_never_followed_by_a_delete(self):
        self.st.client.break_put = {"p/rf/media/a.mp4"}
        done, lines = self.run_it(apply=True, delete_local=True)
        self.assertEqual((done["failed"], done["sent"], done["removed"]), (1, 2, 2))
        self.assertTrue((self.local.root / "rf/media/a.mp4").exists())        # kept: the bucket's copy is not whole
        self.assertTrue(any("not the same size" in x for x in lines))
