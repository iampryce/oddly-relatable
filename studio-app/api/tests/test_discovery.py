"""Footage discovery: queries say what is visible, unsafe results are refused, relevance beats licence, sources are
asked politely and each scene is searched on its own. No network."""
import time
from unittest import mock

import httpx

from oddstudio import discovery, mcp_server, net, providers, workflow
from oddstudio.agents import research
from oddstudio.errors import StudioError
from oddstudio.models import Candidate
from oddstudio.providers import Hit

from .helpers import StudioTest


def hit(n, title, provider="wikimedia", licence="CC0", **kw):
    return Hit(provider=provider, external_id=str(n), title=title, source_url=f"https://x.test/{n}", license_name=licence,
               download_url=kw.pop("url", f"https://upload.wikimedia.org/{n}.webm"), **kw)


class Words(StudioTest):
    def test_queries_describe_something_visible(self):
        text = ("Short about neighbours helping each other after a flood. Real footage only, free to reuse. "
                "Options shown to the user before any download.")
        queries = discovery.fallback_queries(text)
        self.assertEqual(queries[0], "neighbours helping")
        words = " ".join(queries).split()
        for word in ("each", "other", "free", "download", "user", "options", "short"):
            self.assertNotIn(word, words)
        self.assertEqual(discovery.fallback_queries("people helping each other"), ["people helping"])

    def test_matching_is_by_whole_word(self):
        need = discovery.need_from_words(["art"])
        self.assertIn("nothing", discovery.rank(need, title="Start of the party")[1])
        self.assertIn("art", discovery.rank(need, title="Art class")[1])

    def test_relevance_beats_licence_and_news_is_pushed_down(self):
        need = {"subject": ["team"], "action": ["meeting"], "setting": ["office"], "category": "broll"}
        good = discovery.rank(need, title="Team meeting in an office", rights_status="permission_required")[0]
        free = discovery.rank(need, title="A lighthouse", rights_status="allowed")[0]
        news = discovery.rank(need, title="President remarks at Oval Office meeting with his team", rights_status="allowed")[0]
        self.assertGreater(good, free)
        weak = discovery.rank(need, title="Film", description="an office")[0]                   # unknown size, one faint word
        polished = discovery.rank(need, title="A lighthouse", rights_status="allowed", provider="pexels", duration=20,
                                  width=1080, height=1920)[0]
        self.assertGreater(weak, polished)
        self.assertGreater(good, news)
        wanted = discovery.rank({**need, "news_ok": True}, title="President remarks at Oval Office meeting with his team")[0]
        self.assertGreater(wanted, news)

    def test_unsafe_material_is_refused_but_history_is_not(self):
        for text in ("Couples Are Too Sore To F*ck Each Other", "ZOG Enforcement Waging War", "Kids shooting each other",
                     "XXX collection", "How They Kill Each Other",
                     "The Pickup (Stag Film)"):
            self.assertTrue(discovery.unsafe(text), text)
        self.assertTrue(discovery.unsafe("A harmless title", "", "", "Jared Taylor"))       # from the creator
        for text in ("War production: Nazi Germany defeated, 1945", "Essex flood 1953", "Middlesex county fair",
                     "Volunteers helping each other"):
            self.assertEqual(discovery.unsafe(text), "", text)


class Duplicates(StudioTest):
    def test_another_size_of_the_same_video_is_one_clip(self):
        self.assertEqual(discovery.same_clip("Food Safety Officer (720p) (987616).webm", 60),
                         discovery.same_clip("Food Safety Officer (1080p) (987617).webm", 60))
        self.assertNotEqual(discovery.same_clip("Flood 1953", 60), discovery.same_clip("Flood 1954", 60))


class Search(StudioTest):
    def setUp(self):
        super().setUp()
        research._cache.clear()
        for p in providers.ALL.values():
            patcher = mock.patch.object(p, "min_interval", 0)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_one_clip_listed_twice_is_stored_once_and_unsafe_is_never_stored(self):
        p = workflow.create_project(self.db, "floods")
        hits = [hit(1, "Heavy rains (labels).webm", duration=117), hit(2, "Heavy rains (no labels).webm", duration=117),
                hit(3, "Flood porn", duration=10), hit(4, "Same file", url="https://upload.wikimedia.org/1.webm")]
        with mock.patch.object(providers.ALL["wikimedia"], "search", return_value=hits), \
                mock.patch.object(providers.ALL["internet_archive"], "search", return_value=[]):
            research.search(self.db, p, ["heavy rains"])
        self.assertEqual([c.title for c in self.db.query(Candidate)], ["Heavy rains (labels).webm"])

    def test_one_source_is_asked_one_thing_at_a_time_and_answers_are_cached(self):
        wikimedia = providers.ALL["wikimedia"]
        running, peak, calls = [], [], []

        def slow(http, query, limit):
            running.append(1)
            peak.append(len(running))
            calls.append(query)
            time.sleep(0.02)
            running.pop()
            return []
        with mock.patch.object(wikimedia, "search", side_effect=slow):
            research.gather([wikimedia], ["one two", "three four", "five six"], 5)
            research.gather([wikimedia], ["one two"], 5)
        self.assertEqual((max(peak), len(calls)), (1, 3))

    def test_a_source_that_refuses_is_not_hammered(self):
        wikimedia = providers.ALL["wikimedia"]
        with mock.patch.object(wikimedia, "search", side_effect=StudioError("HTTP 429")) as search:
            _, errors = research.gather([wikimedia], ["a flood", "a fire", "a storm"], 5)
        self.assertEqual(search.call_count, 2)
        self.assertIn("429", errors["wikimedia"])

    def test_scenes_are_routed_searched_and_grouped(self):
        p = workflow.create_project(self.db, "two scenes")
        seen = []

        def answer(provider):
            def search(http, query, limit):
                seen.append((provider, query))
                return [hit(f"{provider}-{query}", f"{query} by {provider}", provider=provider, duration=20)]
            return search
        with mock.patch.object(providers.ALL["wikimedia"], "search", side_effect=answer("wikimedia")), \
                mock.patch.object(providers.ALL["internet_archive"], "search", side_effect=answer("internet_archive")):
            found = research.search_scenes(self.db, p, [
                {"description": "typing", "subject": ["laptop"], "category": "broll", "queries": ["typing laptop"]},
                {"description": "factory", "subject": ["factory"], "category": "historical", "queries": ["factory workers"]}])
        self.assertEqual(found["unavailable_sources"], ["pexels", "pixabay"])
        self.assertEqual(found["scenes"][0]["sources"], ["wikimedia"])                  # no stock key: the fallback
        self.assertEqual(found["scenes"][1]["sources"], ["internet_archive", "wikimedia"])
        self.assertEqual(seen[0], ("wikimedia", "typing laptop"))
        self.assertEqual([len(s["results"]) for s in found["scenes"]], [1, 2])
        self.assertEqual(p.research["scene_plan"][1]["description"], "factory")
        api = self.client()
        self.assertEqual(len(api.get(f"/api/stories/{p.id}").json()["scene_plan"]), 2)

    def test_stock_sources_are_used_once_their_keys_are_set(self):
        self.assertEqual(discovery.route("broll", {"pexels", "pixabay", "wikimedia"}), (["pexels", "pixabay"], []))
        with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "k"}):
            from oddstudio import secrets_store
            secrets_store._cache = None
            self.assertTrue(providers.ALL["pixabay"].configured())

    def test_internet_archive_only_searches_curated_film(self):
        asked = []

        def reply(request):
            asked.append(str(request.url.params["q"]))
            return httpx.Response(200, json={"response": {"docs": []}})
        with httpx.Client(transport=httpx.MockTransport(reply)) as http:
            providers.ALL["internet_archive"].search(http, "factory workers", 5)
        self.assertIn("collection:(prelinger", asked[0])
        self.assertIn("factory AND workers", asked[0])

    def test_previews_come_only_from_picture_hosts(self):
        with self.assertRaises(StudioError):
            net.thumbnail("https://evil.test/x.jpg")
        with self.assertRaises(StudioError):
            net.thumbnail("http://upload.wikimedia.org/x.jpg")
        page = httpx.MockTransport(lambda r: httpx.Response(200, headers={"content-type": "text/html"}, content=b"<p>"))
        with httpx.Client(transport=page) as http, self.assertRaises(StudioError):
            net.thumbnail("https://upload.wikimedia.org/x.jpg", http=http)
