"""Footage discovery: queries say what is visible, unsafe results are refused, licences never filter or reorder, sources are
asked politely and each scene is searched on its own. No network."""
import io
import logging
import time
from unittest import mock

import httpx

from oddstudio import discovery, mcp_server, net, providers, rights, search_cache, secrets_store, workflow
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

    def test_relevance_ranks_and_news_is_pushed_down(self):
        need = {"subject": ["team"], "action": ["meeting"], "setting": ["office"], "category": "broll"}
        good = discovery.rank(need, title="Team meeting in an office")[0]
        news = discovery.rank(need, title="President remarks at Oval Office meeting with his team")[0]
        weak = discovery.rank(need, title="Film", description="an office")[0]                   # unknown size, one faint word
        polished = discovery.rank(need, title="A lighthouse", duration=20, width=1080, height=1920)[0]
        self.assertGreater(weak, polished)
        self.assertGreater(good, news)
        wanted = discovery.rank({**need, "news_ok": True}, title="President remarks at Oval Office meeting with his team")[0]
        self.assertGreater(wanted, news)

    def test_unsafe_material_is_refused_but_history_is_not(self):
        for text in ("Couples Are Too Sore To F*ck Each Other", "ZOG Enforcement Waging War", "Kids shooting each other",
                     "XXX collection", "How They Kill Each Other",
                     "The Pickup (Stag Film)", "White people Vs Black people fighting"):
            self.assertTrue(discovery.unsafe(text), text)
        self.assertTrue(discovery.unsafe("A harmless title", "", "", "Jared Taylor"))       # from the creator
        for text in ("War production: Nazi Germany defeated, 1945", "Essex flood 1953", "Middlesex county fair",
                     "Volunteers helping each other", "Black and white film of a boxing fight", "Black dog vs white cat"):
            self.assertEqual(discovery.unsafe(text), "", text)


class Situations(StudioTest):
    def test_the_button_searches_everyday_situations_in_plain_words(self):
        plan = discovery.auto_plan("Friends gisting while sitting together", [], "comedy")[0]
        self.assertEqual(plan["queries"][0], "friends talking")
        quarrel = discovery.auto_plan("My wife and I quarrel about money", [], "comedy")[0]
        self.assertEqual(quarrel["queries"][:2], ["angry", "couple talking"])
        self.assertNotIn("queries", discovery.auto_plan("A man waits for a bus", [], "comedy")[0])
        self.assertNotIn("queries", discovery.auto_plan("Farmers argue over the flood", [], "documentary")[0])
        self.assertNotIn("queries", discovery.auto_plan("Firefighters at work", [], "comedy")[0])


class RightsPolicy(StudioTest):
    """Find everything relevant first; decide what can be used afterwards."""

    def test_every_result_is_kept_in_relevance_order_whatever_its_licence(self):
        p = workflow.create_project(self.db, "floods")
        hits = [hit(1, "Flood volunteers stacking sandbags", licence="CC BY-NC-ND 4.0", duration=20),
                hit(2, "Flood volunteers stacking", licence="", duration=21),
                hit(3, "Flood water", licence="CC0", duration=22),
                *[hit(n, f"Flood clip {n}", licence="", duration=20 + n) for n in range(4, 9)]]
        with mock.patch.object(providers.ALL["wikimedia"], "search", return_value=hits), \
                mock.patch.object(providers.ALL["internet_archive"], "search", return_value=[]):
            found = research.search_scenes(self.db, p, [{"description": "flood", "subject": ["flood"], "action": ["stacking"],
                                                         "setting": ["sandbags"], "queries": ["flood volunteers"]}], per_scene=2)
        results = found["scenes"][0]["results"]
        self.assertEqual(len(results), 8)                   # none dropped, none cut off
        first = self.db.get(Candidate, results[0]["candidate_id"])
        self.assertEqual((first.external_id, first.rights["status"]), ("1", "prohibited"))

    def test_a_blocked_clip_says_why_and_what_would_resolve_it(self):
        for verdict, licence, downloads in ((rights.assess("wikimedia", "CC BY-NC 4.0"), "CC BY-NC 4.0", True),
                                            (rights.assess("wikimedia"), "", True),
                                            (rights.assess("youtube", "youtube"), "youtube", False),
                                            (rights.assess("coverr", "Coverr Premium"), "Coverr Premium", True)):
            gate = rights.acquisition("Source", downloads, verdict, licence)
            self.assertTrue(gate["why"] and gate["to_resolve"], licence)       # always said plainly
            # a licence that does not allow reuse is a warning; only a site that forbids downloading or a paid licence blocks
            self.assertEqual(gate["blocked"], licence in ("youtube", "Coverr Premium"), licence)
        self.assertFalse(rights.acquisition("Source", True, rights.assess("wikimedia", "CC0"), "CC0")["blocked"])
        self.assertFalse(rights.acquisition("Source", True, rights.assess("wikimedia"), "", permitted=True)["blocked"])
        self.assertTrue(rights.acquisition("Source", True, rights.assess("coverr", "Coverr Premium"), "Coverr Premium",
                                           permitted=True)["blocked"])       # permission cannot replace a paid licence

    def test_the_archive_and_youtube_searches_do_not_limit_by_licence(self):
        seen = []

        def reply(request):
            seen.append(request.url.params)
            return httpx.Response(200, json={"response": {"docs": []}, "items": []})
        with mock.patch.dict("os.environ", {"YOUTUBE_API_KEY": "k"}), httpx.Client(transport=httpx.MockTransport(reply)) as http:
            secrets_store._cache = None
            providers.ALL["internet_archive"].search(http, "flood", 3)
            providers.ALL["youtube"].search(http, "flood", 3)
        self.assertNotIn("license", seen[0]["q"].lower())
        self.assertNotIn("videoLicense", seen[1])


class WebVideo(StudioTest):
    def test_web_video_is_previewed_in_its_own_player_and_never_downloaded(self):
        item = {"id": "x1", "title": "Street argument", "url": "https://www.dailymotion.com/video/x1", "duration": 20,
                "allow_embed": True, "thumbnail_480_url": "https://s1.dmcdn.net/v/a/x480", "owner.screenname": "Ann"}
        dailymotion = type(providers.ALL["dailymotion"])()
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"list": [item]}))) as http:
            found = dailymotion.search(http, "argument", 3)[0]
        self.assertEqual((found.download_url, dailymotion.downloads), ("", False))
        self.assertEqual(found.preview_url, "")        # its player refuses other sites: watched at source_url
        self.assertTrue(net.allowed(found.thumbnail_url, net.THUMB_HOSTS))
        self.assertTrue(rights.acquisition("Dailymotion", False, rights.assess("dailymotion"))["blocked"])


class OneSearch(StudioTest):
    def test_a_search_answers_with_its_own_results_not_the_storys_older_ones(self):
        p = workflow.create_project(self.db, "one story")
        answers = {"cat walking": [hit(1, "Cat walking", duration=20, height=1080)], "street fight": [hit(2, "Street fight")]}
        with mock.patch.object(providers.ALL["wikimedia"], "search", side_effect=lambda h, q, n: answers.get(q, [])):
            research.search(self.db, p, ["cat walking"], only=["wikimedia"])
            found = research.search(self.db, p, ["street fight"], only=["wikimedia"])
        self.assertEqual([self.db.get(Candidate, i).title for i in found["ranked"]], ["Street fight"])
        self.assertEqual({r["key"]: r["status"] for r in found["providers"]}["dailymotion"], "not_asked")


class MoreResults(StudioTest):
    def test_asking_for_more_adds_further_results_and_keeps_what_was_there(self):
        p = workflow.create_project(self.db, "more")
        asked = []

        def answer(http, query, limit):
            asked.append(limit)
            return [hit(i, f"Flood {i}", duration=20 + i) for i in range(min(limit, 25))]
        with mock.patch.object(providers.ALL["wikimedia"], "search", side_effect=answer), \
                mock.patch.object(providers.ALL["internet_archive"], "search", return_value=[]):
            research.search_scenes(self.db, p, [{"description": "flood", "subject": ["flood"], "queries": ["flood water"]}])
            first = [r["candidate_id"] for r in p.research["scene_plan"][0]["results"]]
            added = research.more(self.db, p, scene=1)["added"]
            now = [r["candidate_id"] for r in p.research["scene_plan"][0]["results"]]
            self.assertEqual((len(first), added, now[:len(first)]), (12, 13, first))
            self.assertEqual(asked, [12, 32])
            research.more(self.db, p, scene=1)
            with self.assertRaisesRegex(StudioError, "as many results"):
                research.more(self.db, p, scene=1)


    def test_a_story_searched_before_searches_were_remembered_can_still_ask_for_more(self):
        p = workflow.create_project(self.db, "old")
        with mock.patch.object(providers.ALL["wikimedia"], "search",
                               side_effect=lambda http, q, limit: [hit(i, f"Flood {i}", duration=20 + i) for i in range(limit)]), \
                mock.patch.object(providers.ALL["internet_archive"], "search", return_value=[]):
            research.search(self.db, p, ["flood water"], only=["wikimedia"])
            p.research = {k: v for k, v in p.research.items() if k != "last_search"}
            self.db.commit()
            self.assertEqual(research.more(self.db, p)["added"], 22)


class OnThePage(StudioTest):
    def test_the_story_page_is_told_what_each_source_did(self):
        p = workflow.create_project(self.db, "page")
        with mock.patch.object(providers.ALL["wikimedia"], "search", return_value=[hit(1, "Flood", duration=9)]):
            research.search(self.db, p, ["flood water"], only=["wikimedia"])
        search = self.client().get(f"/api/stories/{p.id}").json()["search"]
        self.assertEqual((len(search["latest"]), {r["key"]: r["status"] for r in search["report"]}["wikimedia"]), (1, "searched"))


class Duplicates(StudioTest):
    def test_another_size_of_the_same_video_is_one_clip(self):
        self.assertEqual(discovery.same_clip("Food Safety Officer (720p) (987616).webm", 60),
                         discovery.same_clip("Food Safety Officer (1080p) (987617).webm", 60))
        self.assertNotEqual(discovery.same_clip("Flood 1953", 60), discovery.same_clip("Flood 1954", 60))


class Sources(StudioTest):
    def test_keys_never_reach_the_logs(self):
        def reply(request):
            return httpx.Response(200, json={"hits": []})
        with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "very-secret-key"}), self.assertLogs(level="INFO") as logs:
            logging.getLogger().setLevel(logging.INFO)
            logging.getLogger("test").info("start")
            with httpx.Client(transport=httpx.MockTransport(reply)) as http:
                secrets_store._cache = None
                providers.ALL["pixabay"].search(http, "people", 3)
        self.assertNotIn("very-secret-key", " ".join(logs.output))

    def test_no_key_reaches_logs_or_errors_at_any_level_or_on_any_failure(self):
        """Pixabay and YouTube take the key in the address. Every such call, succeeding or failing, at DEBUG."""
        key = "very-secret-key"
        outcomes = [lambda r: httpx.Response(200, json={"hits": [], "items": []}), lambda r: httpx.Response(400, text="bad"),
                    lambda r: httpx.Response(429, headers={"retry-after": "0"}), lambda r: httpx.Response(500),
                    lambda r: httpx.Response(200, text="not json"),
                    lambda r: (_ for _ in ()).throw(httpx.ConnectError(f"cannot reach {r.url}", request=r))]
        calls = [("pixabay", lambda h: providers.ALL["pixabay"].search(h, "people", 3)),
                 ("youtube", lambda h: providers.ALL["youtube"].search(h, "people", 3))]
        stream = io.StringIO()
        handler, root = logging.StreamHandler(stream), logging.getLogger()
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.addCleanup(root.setLevel, root.level)
        root.setLevel(logging.DEBUG)
        with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": key, "YOUTUBE_API_KEY": key}), mock.patch("time.sleep"):
            secrets_store._cache = None
            for reply in outcomes:
                for name, call in calls:
                    with httpx.Client(transport=httpx.MockTransport(reply)) as http:
                        try:
                            call(http)
                        except Exception:
                            logging.getLogger("oddstudio").exception("%s failed", name)
        self.assertIn("failed", stream.getvalue())
        self.assertNotIn(key, stream.getvalue())

    def test_saved_answers_survive_a_restart_and_the_hourly_limit_holds(self):
        coverr = providers.ALL["coverr"]
        search_cache.put(coverr, "a couple", 5, [hit(1, "Couple", provider="coverr")])
        self.assertEqual(search_cache.get(coverr, "A Couple", 5)[0].title, "Couple")
        with mock.patch.object(coverr, "per_hour", 2), mock.patch.object(coverr, "min_interval", 0):
            for _ in range(2):
                with search_cache.turn(coverr):
                    pass
            with self.assertRaises(StudioError), search_cache.turn(coverr):
                pass

    def test_coverr_says_when_its_hourly_limit_is_used_up(self):
        reply = lambda r: httpx.Response(403, json={"message": "Exceeded query limit"})
        with httpx.Client(transport=httpx.MockTransport(reply)) as http, self.assertRaisesRegex(StudioError, "hourly limit"):
            providers.ALL["coverr"].search(http, "people", 3)

    def test_coverr_leaves_out_ai_clips_marks_premium_and_asks_for_its_credit(self):
        seen = []
        item = lambda n, **kw: {"id": n, "slug": f"clip-{n}", "title": f"Clip {n}", "duration": "8.5", "max_width": 1920, "max_height": 1080,
                                "thumbnail": f"https://cdn.coverr.co/videos/{n}/thumbnail",
                                "urls": {"mp4": f"https://cdn.coverr.co/videos/{n}/1080p.mp4"}, **kw}

        def reply(request):
            seen.append(request)
            return httpx.Response(200, json={"hits": [item("a"), item("b", is_ai_generated=True), item("c", is_premium=True)]})
        with mock.patch.dict("os.environ", {"COVERR_API_KEY": "k-123"}), \
                httpx.Client(transport=httpx.MockTransport(reply)) as http:
            secrets_store._cache = None
            found = providers.ALL["coverr"].search(http, "couple", 5)
        self.assertEqual([h.external_id for h in found], ["a", "c"])
        self.assertNotIn("is_premium", str(seen[0].url))
        self.assertEqual((found[1].license_name, found[1].download_url), ("Coverr Premium", ""))
        self.assertEqual(rights.assess("coverr", found[1].license_name)["status"], "permission_required")
        self.assertEqual((found[0].duration, found[0].source_url), (8.5, "https://coverr.co/videos/clip-a"))
        self.assertTrue(net.allowed(found[0].download_url) and net.allowed(found[0].thumbnail_url, net.THUMB_HOSTS))
        self.assertEqual(seen[0].headers["x-api-key"], "k-123")
        self.assertNotIn("k-123", str(seen[0].url))
        assessed = rights.assess("coverr", found[0].license_name)
        self.assertEqual((assessed["status"], assessed["attribution_required"]), ("allowed", True))
        self.assertEqual(rights.credit_line("Clip", "Coverr", "Coverr License", ""), "Videos by Coverr (coverr.co)")


class Search(StudioTest):
    def setUp(self):
        super().setUp()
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
        self.assertEqual((max(peak), len(calls)), (1, 3))       # the second time came from the saved answer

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
        self.assertEqual(found["unavailable_sources"], ["coverr", "pexels", "pixabay", "youtube"])
        states = {r["key"]: r["status"] for r in found["providers"]}
        self.assertEqual((states["pexels"], states["youtube"], states["wikimedia"]), ("not_set_up", "not_set_up", "searched"))
        self.assertEqual(found["scenes"][0]["sources"], ["dailymotion", "internet_archive", "wikimedia"])   # every set-up source
        self.assertEqual(found["scenes"][1]["sources"], ["dailymotion", "internet_archive", "wikimedia"])
        self.assertIn(("internet_archive", "typing laptop"), seen)
        self.assertEqual([len(s["results"]) for s in found["scenes"]], [2, 2])
        self.assertEqual(p.research["scene_plan"][1]["description"], "factory")
        api = self.client()
        self.assertEqual(len(api.get(f"/api/stories/{p.id}").json()["scene_plan"]), 2)

    def test_stock_sources_are_used_once_their_keys_are_set(self):
        self.assertEqual(discovery.route({"pexels", "pixabay", "coverr", "wikimedia"}, providers.ALL)[0],
                         ["coverr", "pexels", "pixabay", "wikimedia"])      # every one of them, none preferred
        with mock.patch.dict("os.environ", {"PIXABAY_API_KEY": "k"}):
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
