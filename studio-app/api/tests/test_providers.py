"""Providers and downloads against canned replies (no network)."""
from pathlib import Path
from unittest import mock as unittest_mock

import httpx

from oddstudio import net, providers
from oddstudio.agents import research
from oddstudio.errors import StudioError
from oddstudio.models import Candidate
from oddstudio import workflow

from .helpers import StudioTest

COMMONS = {"query": {"pages": {"7": {"pageid": 7, "index": 1, "title": "File:Helping an elderly man.webm", "videoinfo": [{
    "url": "https://upload.wikimedia.org/x/orig.webm", "descriptionurl": "https://commons.wikimedia.org/wiki/File:x",
    "thumburl": "https://upload.wikimedia.org/x/t.jpg", "duration": 42.5, "width": 1920, "height": 1080,
    "derivatives": [{"src": "https://upload.wikimedia.org/x/720.webm", "height": 720},
                    {"src": "https://upload.wikimedia.org/x/2160.webm", "height": 2160}],
    "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}, "Artist": {"value": "<a href='u'>Ann Example</a>"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"}}}]}}}}


def mock(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


class Providers(StudioTest):
    def test_wikimedia_parses_licence_creator_and_smaller_transcode(self):
        with mock(lambda r: httpx.Response(200, json=COMMONS)) as http:
            hit = providers.ALL["wikimedia"].search(http, "elderly man", 5)[0]
        self.assertEqual((hit.creator, hit.license_name, hit.duration), ("Ann Example", "CC BY 4.0", 42.5))
        self.assertTrue(hit.download_url.endswith("720.webm"))

    def test_wikimedia_busy_reply_is_retried_and_never_read_as_no_results(self):
        from oddstudio.providers import wikimedia
        replies = [{"error": {"info": "Search is currently too busy."}}, COMMONS]
        with unittest_mock.patch.object(wikimedia, "RETRY_SECONDS", 0):
            with mock(lambda r: httpx.Response(200, json=replies.pop(0))) as http:
                self.assertEqual(len(providers.ALL["wikimedia"].search(http, "x", 5)), 1)
            with mock(lambda r: httpx.Response(200, json={"error": {"info": "too busy"}})) as http, self.assertRaises(StudioError):
                providers.ALL["wikimedia"].search(http, "x", 5)

    def test_archive_resolve_picks_a_playable_file(self):
        files = {"metadata": {}, "files": [{"name": "a.mp4", "height": "480", "length": "61"}, {"name": "b.mp4", "height": "2160"},
                                           {"name": "notes.txt"}]}
        hit = providers.Hit(provider="internet_archive", external_id="item", title="t", source_url="u")
        with mock(lambda r: httpx.Response(200, json=files)) as http:
            providers.ALL["internet_archive"].resolve(http, hit)
        self.assertEqual(hit.download_url, "https://archive.org/download/item/a.mp4")
        self.assertEqual(hit.duration, 61)

    def test_keyed_providers_wait_for_credentials(self):
        state = {p["key"]: p for p in providers.status()}
        self.assertFalse(state["pexels"]["configured"] or state["youtube"]["configured"])
        self.assertTrue(state["wikimedia"]["configured"])
        self.assertFalse(state["youtube"]["downloads"])

    def test_search_keeps_results_when_one_source_fails(self):
        project = workflow.create_project(self.db, "", "a story about helping an elderly man")

        def fake_client(**_):
            def handler(r):
                return httpx.Response(200, json=COMMONS) if "wikimedia" in r.url.host else httpx.Response(403)
            return mock(handler)

        real, research.client = research.client, fake_client
        try:
            out = research.search(self.db, project, ["elderly man"])
            again = research.search(self.db, project, ["elderly man"])
        finally:
            research.client = real
        self.assertEqual((out["added"], again["added"]), (1, 0))
        self.assertIn("internet_archive", out["errors"])
        c = self.db.query(Candidate).one()
        self.assertEqual(c.rights["status"], "allowed")
        self.assertGreater(c.score, 50)
        self.assertEqual(project.status, "awaiting_footage_approval")

    def test_downloads_only_from_media_hosts_including_redirects(self):
        dst = self.tmp / "f"
        for bad in ("http://upload.wikimedia.org/a", "https://example.com/a", "https://archive.org.evil.com/a",
                    "https://127.0.0.1/a"):
            with mock(lambda r: httpx.Response(200, content=b"x")) as http, self.assertRaises(StudioError):
                net.download(bad, dst, 10, http=http)
        with mock(lambda r: httpx.Response(302, headers={"location": "https://169.254.169.254/"})) as http, \
                self.assertRaises(StudioError):
            net.download("https://archive.org/download/a", dst, 10, http=http)
        with mock(lambda r: httpx.Response(200, content=b"x" * 11)) as http, self.assertRaises(StudioError):
            net.download("https://archive.org/download/a", dst, 10, http=http)
