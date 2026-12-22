"""Settings -> Storage: saving the bucket details, refusing to switch before the keys exist, and the connection test.
The bucket itself is replaced by a stand-in: nothing here reaches the network."""
from unittest import mock

from oddstudio import routes_storage, secrets_store, storage
from oddstudio.errors import StudioError

from .helpers import StudioTest


class Settings(StudioTest):
    def keys(self):
        secrets_store.put_secrets(self.db, {"aws_access_key_id": "AKIATESTTESTTESTTEST", "aws_secret_access_key": "s" * 40})

    def test_a_fresh_studio_keeps_files_on_its_disk_and_reports_no_keys(self):
        v = routes_storage.get_storage()
        self.assertEqual((v["backend"], v["kind"], v["keys_set"]), ("local", "local", False))

    def test_switching_to_the_bucket_needs_a_bucket_name_and_saved_keys(self):
        with self.assertRaises(StudioError):
            routes_storage.put_storage({"backend": "s3"}, self.db)                      # no bucket
        with self.assertRaises(StudioError):
            routes_storage.put_storage({"backend": "s3", "bucket": "films"}, self.db)   # no keys yet
        self.assertEqual(routes_storage.get_storage()["backend"], "local")             # nothing changed
        self.keys()
        v = routes_storage.put_storage({"backend": "s3", "bucket": "films", "endpoint": "https://eu2.contabostorage.com/",
                                        "path_style": False}, self.db)
        self.assertEqual((v["backend"], v["kind"], v["bucket"], v["endpoint"], v["path_style"], v["keys_set"]),
                         ("s3", "s3", "films", "https://eu2.contabostorage.com", False, True))
        self.assertNotIn("AKIA", str(v))                                               # never reports a key

    def test_the_address_pasted_from_contabo_with_the_bucket_on_the_end_is_split(self):
        self.keys()
        v = routes_storage.put_storage({"backend": "s3", "endpoint": "https://eu2.contabostorage.com/films/"}, self.db)
        self.assertEqual((v["endpoint"], v["bucket"]), ("https://eu2.contabostorage.com", "films"))
        v = routes_storage.put_storage({"endpoint": "https://usc1.contabostorage.com/other", "bucket": "films"}, self.db)
        self.assertEqual((v["endpoint"], v["bucket"]), ("https://usc1.contabostorage.com", "films"))   # a typed bucket wins

    def test_a_plain_http_endpoint_and_unknown_fields_are_refused(self):
        for bad in ({"endpoint": "http://x.example"}, {"backend": "ftp"}, {"secret": "x"}):
            with self.assertRaises(StudioError):
                routes_storage.put_storage(bad, self.db)

    def test_the_connection_test_needs_keys_and_reports_each_step(self):
        with self.assertRaises(StudioError):
            routes_storage.test_storage({"bucket": "films"})
        self.keys()
        steps = [{"name": "a", "ok": True, "detail": "", "needed": True}, {"name": "cors", "ok": False, "detail": "no rule", "needed": False}]
        with mock.patch.object(routes_storage, "run_checks", return_value=steps):
            r = routes_storage.test_storage({"bucket": "films", "endpoint": "https://eu2.contabostorage.com"})
        self.assertTrue(r["ok"])                       # CORS is optional, so a missing rule does not fail the test
        self.assertEqual(r["steps"][1]["detail"], "no rule")
        steps[0]["ok"] = False
        with mock.patch.object(routes_storage, "run_checks", return_value=steps):
            self.assertFalse(routes_storage.test_storage({"bucket": "films"})["ok"])
        self.assertEqual(routes_storage.get_storage()["backend"], "local")             # testing changes nothing
