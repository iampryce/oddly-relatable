"""S3-compatible services other than AWS (Contabo and similar): the address, path-style URLs, and no AWS-only headers.
Nothing here reaches the network: presigned addresses are signed offline."""
import os
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

from oddstudio import config, storage
from oddstudio.storage import S3Storage

from .helpers import StudioTest


class Endpoint(StudioTest):
    def make(self, **env):
        os.environ.update(AWS_ACCESS_KEY_ID="AKIATESTTESTTESTTEST", AWS_SECRET_ACCESS_KEY="s" * 40, STORAGE_BACKEND="s3",
                          S3_BUCKET="films", S3_PREFIX="studio/", **env)
        config.reset_settings()
        storage.reset_storage()
        st = storage.storage()
        self.assertIsInstance(st, S3Storage)
        return st

    def test_a_contabo_endpoint_uses_path_style_addresses_on_its_own_host(self):
        st = self.make(S3_ENDPOINT_URL="https://eu2.contabostorage.com/", AWS_REGION="")
        self.assertEqual(st.client.meta.endpoint_url, "https://eu2.contabostorage.com")
        for url in (st.bucket_url("rf/media/a.mp4"), st.part_url("rf/incoming/x", "UPLOAD", 1, 600)):
            u = urlparse(url)
            self.assertEqual(u.netloc, "eu2.contabostorage.com")
            self.assertTrue(u.path.startswith("/films/studio/rf/"), u.path)          # the bucket is in the path
            self.assertIn("X-Amz-Signature", u.query)
            self.assertNotIn("checksum", u.query.lower())                            # no checksum parameters in a signed address
        self.assertTrue(st.part_url("rf/incoming/x", "UPLOAD", 3, 600).count("partNumber=3"))

    def test_aws_style_addresses_when_no_endpoint_is_set(self):
        st = self.make(AWS_REGION="eu-west-2")
        u = urlparse(st.bucket_url("rf/media/a.mp4"))
        self.assertTrue(u.netloc.startswith("films.s3.") and u.netloc.endswith("amazonaws.com"), u.netloc)      # AWS's own address

    def test_the_aws_only_encryption_header_is_sent_to_aws_and_not_elsewhere(self):
        aws = self.make(AWS_REGION="eu-west-2")
        with mock.patch.object(aws.client, "upload_file") as up:
            aws.put_file("rf/x.txt", Path(__file__), "text/plain")
        self.assertEqual(up.call_args.kwargs["ExtraArgs"]["ServerSideEncryption"], "AES256")
        other = self.make(S3_ENDPOINT_URL="https://eu2.contabostorage.com")
        with mock.patch.object(other.client, "upload_file") as up, mock.patch.object(other.client, "create_multipart_upload", return_value={"UploadId": "u"}) as mp:
            other.put_file("rf/x.txt", Path(__file__), "text/plain")
            other.start_multipart("rf/y", "video/mp4")
        self.assertNotIn("ServerSideEncryption", up.call_args.kwargs["ExtraArgs"])
        self.assertNotIn("ServerSideEncryption", mp.call_args.kwargs)

    def test_checksums_are_only_added_when_the_service_requires_them(self):
        st = self.make(S3_ENDPOINT_URL="https://eu2.contabostorage.com")
        cfg = st.client.meta.config
        self.assertEqual((cfg.request_checksum_calculation, cfg.response_checksum_validation), ("when_required", "when_required"))

    def test_virtual_host_style_can_be_chosen_for_a_service_that_wants_it(self):
        st = self.make(S3_ENDPOINT_URL="https://storage.example.com", S3_PATH_STYLE="false")
        self.assertEqual(urlparse(st.bucket_url("rf/media/a.mp4")).netloc, "films.storage.example.com")
