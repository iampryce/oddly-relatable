"""The publication period and popularity ranking: defaults, what each source is asked, what is left out and what order
results come in. No network."""
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import unquote_plus

import httpx
from sqlalchemy import create_engine, text

from oddstudio import providers, recency, search_cache, workflow
from oddstudio.agents import research
from oddstudio.errors import StudioError
from oddstudio.models import Candidate
from oddstudio.providers import Hit

from .helpers import StudioTest

API = Path(__file__).resolve().parents[1]


def ago(years: float) -> str:
    return recency.stamp((recency.now() - timedelta(days=years * 365.25)).isoformat())


def hit(n, title="Flood water", provider="wikimedia", years=None, **kw):
    return Hit(provider=provider, external_id=str(n), title=title, source_url=f"https://x.test/{provider}/{n}",
               download_url=f"https://upload.wikimedia.org/{provider}{n}.webm", license_name="CC0",
               published_at="" if years is None else ago(years), **kw)


class Sources:
    """Every configured keyless source answers with fixed hits, and remembers what it was asked."""

    def __init__(self, test, **answers):
        self.asked = []
        for key in ("wikimedia", "internet_archive", "dailymotion"):
            def search(http, query, limit, since=None, key=key):
                self.asked.append((key, since))
                return [Hit(**vars(h)) for h in answers.get(key, [])]
            patch = mock.patch.object(providers.ALL[key], "search", side_effect=search)
            patch.start()
            test.addCleanup(patch.stop)


class Periods(StudioTest):
    def look(self, hits, **kw):
        Sources(self, wikimedia=hits)
        p = workflow.create_project(self.db, "floods")
        found = research.search(self.db, p, ["flood water"], only=["wikimedia"], **kw)
        return found, sorted(int(self.db.get(Candidate, i).external_id) for i in found["ranked"])

    def ages(self):
        return [hit(n, f"Flood water {n}", years=y, duration=10 + n) for n, y in enumerate((0.5, 3, 8, 30, 50), 1)]

    def test_ten_years_is_the_default_and_leaves_out_30_and_50_year_old_uploads(self):
        found, kept = self.look(self.ages())
        self.assertEqual((found["period"], found["ranking"], kept), ("10y", "popularity", [1, 2, 3]))
        self.assertEqual({r["key"]: r["older_left_out"] for r in found["providers"]}["wikimedia"], 2)

    def test_one_year(self):
        self.assertEqual(self.look(self.ages(), period="1y")[1], [1])

    def test_five_years(self):
        self.assertEqual(self.look(self.ages(), period="5y")[1], [1, 2])

    def test_any_time_has_no_cutoff_and_asks_the_source_for_none(self):
        sources = Sources(self, wikimedia=self.ages())
        p = workflow.create_project(self.db, "history")
        found = research.search(self.db, p, ["flood water"], only=["wikimedia"], period="any")
        self.assertEqual(len(found["ranked"]), 5)
        self.assertEqual(sources.asked, [("wikimedia", None)])

    def test_an_unknown_date_stays_and_is_left_empty(self):
        found, kept = self.look([hit(1)])
        self.assertEqual(kept, [1])
        self.assertEqual(self.db.get(Candidate, found["ranked"][0]).published_at, "")

    def test_a_recent_upload_of_a_work_the_source_dates_as_old_is_left_out(self):
        hits = [hit(1, years=1, original_date="1950-01-19T00:00:00Z"), hit(2, "Flood water now", years=1, duration=9)]
        self.assertEqual(self.look(hits)[1], [2])

    def test_an_unknown_choice_is_refused(self):
        p = workflow.create_project(self.db, "x")
        with self.assertRaisesRegex(StudioError, "publication period"):
            research.search(self.db, p, ["flood water"], period="3y")


class Dates(StudioTest):
    def test_every_source_format_becomes_utc_and_nothing_is_invented(self):
        self.assertEqual(recency.stamp(0), "1970-01-01T00:00:00Z")
        self.assertEqual(recency.stamp("2021-09-13T06:36:04.671Z"), "2021-09-13T06:36:04Z")
        self.assertEqual(recency.stamp("2021-09-13T01:00:00+02:00"), "2021-09-12T23:00:00Z")
        self.assertEqual(recency.stamp("2022-04-27"), "2022-04-27T00:00:00Z")
        self.assertEqual(recency.stamp("1950"), "1950-12-31T00:00:00Z")
        for unreadable in ("", None, "Taken on 23 March 2011", "unknown", "0001-01-01", "2999-01-01"):
            self.assertEqual(recency.stamp(unreadable), "", unreadable)


class Ranking(StudioTest):
    def order(self, hits, **kw):
        Sources(self, wikimedia=hits)
        p = workflow.create_project(self.db, "rank")
        found = research.search(self.db, p, ["street fight"], only=["wikimedia"], **kw)
        return [self.db.get(Candidate, i).external_id for i in found["ranked"]]

    def test_among_equal_matches_the_more_watched_comes_first(self):
        hits = [hit(n, f"Street fight {n}", years=2, duration=10 + n, stats={"views": v, "likes": v // 100})
                for n, v in ((1, 100), (2, 900000), (3, 5000))]
        self.assertEqual(self.order(hits), ["2", "3", "1"])

    def test_the_same_views_in_less_time_count_for_more(self):
        hits = [hit(1, "Street fight old", years=9, duration=11, stats={"views": 5000}),
                hit(2, "Street fight new", years=1, duration=12, stats={"views": 5000})]
        self.assertEqual(self.order(hits), ["2", "1"])

    def test_a_popular_clip_that_does_not_match_never_passes_one_that_does(self):
        hits = [hit(1, "Cat video", years=1, stats={"views": 50_000_000, "likes": 900_000}),
                hit(2, "Street fight at night", years=9, stats={"views": 3}),
                hit(3, "Street market", years=1, stats={"views": 80_000_000})]
        self.assertEqual(self.order(hits), ["2", "3", "1"])

    def test_a_popular_clip_that_only_matches_in_its_tags_stays_below_one_whose_title_says_it(self):
        hits = [hit(1, "New York Stock Exchange", years=2, tags="street fight finance", stats={"views": 900_000}),
                hit(2, "Street fight at night", years=2, stats={"views": 3})]
        self.assertEqual(self.order(hits), ["2", "1"])

    def test_best_match_ignores_popularity(self):
        hits = [hit(1, "Street fight", years=2, duration=20, height=1080, stats={"views": 1}),
                hit(2, "Street fight crowd", years=2, duration=700, stats={"views": 10 ** 7})]
        self.assertEqual(self.order(hits, ranking="relevance"), ["1", "2"])

    def test_sources_without_numbers_or_dates_are_still_searched_and_keep_their_own_order(self):
        hits = [hit(n, f"Street fight {n}", duration=10 + n) for n in (1, 2, 3)]
        self.assertEqual(self.order(hits), ["1", "2", "3"])
        report = research.report({"wikimedia"}, [], {}, {})
        by = {r["key"]: r for r in report}
        self.assertEqual((by["pexels"]["date_filter"], by["pexels"]["popularity"]), ("no_dates", ""))
        self.assertEqual(by["coverr"]["date_filter"], "after_search")
        self.assertEqual(by["wikimedia"]["date_filter"], "at_source")
        self.assertEqual(self.db.query(Candidate).filter(Candidate.popularity != {}).count(), 0)


class Memory(StudioTest):
    def test_answers_are_saved_separately_for_each_period_and_ranking(self):
        wiki = providers.ALL["wikimedia"]
        for args in (("10y", "popularity"), ("any", "popularity"), ("10y", "relevance")):
            self.assertIsNone(search_cache.get(wiki, "flood", 8, *args))
            search_cache.put(wiki, "flood", 8, *args, [hit(args[0] + args[1])])
        self.assertEqual(search_cache.get(wiki, "flood", 8, "10y", "popularity")[0].external_id, "10ypopularity")
        self.assertEqual(search_cache.get(wiki, "flood", 8, "any", "popularity")[0].external_id, "anypopularity")

    def test_every_source_is_asked_once_per_period(self):
        sources = Sources(self)
        p = workflow.create_project(self.db, "all")
        research.search(self.db, p, ["flood water"])
        research.search(self.db, p, ["flood water"])
        research.search(self.db, p, ["flood water"], period="any")
        self.assertEqual(sorted(k for k, _ in sources.asked), sorted(["dailymotion", "internet_archive", "wikimedia"] * 2))
        self.assertEqual(sum(since is not None for _, since in sources.asked), 3)

    def test_find_more_keeps_the_settings_of_the_search_unless_changed(self):
        Sources(self, wikimedia=[hit(1, years=2)])
        p = workflow.create_project(self.db, "more")
        research.search(self.db, p, ["flood water"], only=["wikimedia"], period="5y", ranking="relevance")
        research.more(self.db, p)
        self.assertEqual(p.research["settings"], {"period": "5y", "ranking": "relevance"})
        research.more(self.db, p, period="any")
        self.assertEqual(p.research["settings"], {"period": "any", "ranking": "relevance"})
        research.search_scenes(self.db, p, [{"description": "flood", "subject": ["flood"], "queries": ["flood water"]}], period="1y")
        research.more(self.db, p, scene=1)
        self.assertEqual(p.research["scene_plan"][0]["period"], "1y")

    def test_a_story_searched_before_there_were_periods_carries_on_without_one(self):
        Sources(self, wikimedia=[hit(1, years=30)])
        p = workflow.create_project(self.db, "legacy")
        p.research = {"last_search": {"queries": ["flood water"], "providers": ["wikimedia"], "per_query": 8}}
        self.db.commit()
        research.more(self.db, p)
        self.assertEqual(p.research["settings"], {"period": "any", "ranking": "relevance"})
        self.assertEqual(self.db.query(Candidate).count(), 1)


class Dashboard(StudioTest):
    def test_the_dashboard_uses_the_same_defaults_and_marks_older_results(self):
        Sources(self, wikimedia=[hit(1, years=20), hit(2, "Flood water now", years=1, duration=9, stats={"views": 7})])
        p = workflow.create_project(self.db, "page")
        api = self.client()
        any_time = api.post(f"/api/stories/{p.id}/search", json={"queries": ["flood water"], "period": "any"}).json()
        self.assertEqual(any_time["added"], 2)
        out = api.post(f"/api/stories/{p.id}/search", json={"queries": ["flood water"]}).json()
        self.assertEqual((out["period"], out["ranking"], len(out["ranked"])), ("10y", "popularity", 1))
        story = api.get(f"/api/stories/{p.id}").json()
        self.assertEqual(story["search"]["settings"], {"period": "10y", "ranking": "popularity"})
        shown = {c["title"]: (c["in_period"], c["popularity"]) for c in story["candidates"]}
        self.assertEqual(shown, {"Flood water": (False, {}), "Flood water now": (True, {"views": 7})})     # nothing deleted
        scenes = api.post(f"/api/stories/{p.id}/search-scenes")
        self.assertEqual(scenes.json()["period"], "10y")
        self.assertEqual(api.post(f"/api/stories/{p.id}/search-more", json={"scene": None}).status_code, 200)
        self.assertEqual(api.post(f"/api/stories/{p.id}/search", json={"queries": ["flood"], "period": "2y"}).status_code, 409)


class WhatSourcesAreAsked(StudioTest):
    def requests(self, source, reply, since):
        seen = []

        def handler(r):
            seen.append(unquote_plus(str(r.url)))
            return httpx.Response(200, json=reply(r))
        with httpx.Client(transport=httpx.MockTransport(handler)) as http:
            hits = source.search(http, "flood water", 5, since=since)
        return seen, hits

    def test_each_source_with_a_date_filter_is_given_it_and_reports_what_it_has(self):
        since = recency.cutoff("10y")
        day = f"{since:%Y-%m-%d}"
        seen, (h,) = self.requests(providers.Dailymotion(), lambda r: {"list": [{
            "id": "x1", "title": "Flood", "url": "https://www.dailymotion.com/video/x1", "created_time": 1700000000,
            "views_total": 12, "likes_total": 2, "comments_total": 1}]}, since)
        self.assertIn(f"created_after={int(since.timestamp())}", seen[0])
        self.assertEqual((h.published_at, h.stats), ("2023-11-14T22:13:20Z", {"views": 12, "likes": 2, "comments": 1}))
        seen, (h,) = self.requests(providers.ALL["internet_archive"], lambda r: {"response": {"docs": [{
            "identifier": "a", "title": "Flood", "publicdate": "2025-04-19T20:52:49Z", "date": "1950-01-19T00:00:00Z",
            "downloads": 135}]}}, since)
        self.assertIn(f"publicdate:[{day} TO", seen[0])
        self.assertIn("-date:[0000-01-01 TO", seen[0])
        self.assertEqual((h.original_date, h.stats), ("1950-01-19T00:00:00Z", {"downloads": 135}))

        def commons(r):
            if "pvipcontinue" in str(r.url):
                return {"query": {"pages": {"1": {"pageviews": {"2026-01-02": 4}}}}}
            return {"continue": {"pvipcontinue": "1", "continue": "||"}, "query": {"pages": {"1": {
                "pageid": 1, "index": 1, "title": "File:Flood.webm", "pageviews": {"2026-01-01": 3, "2026-01-02": None},
                "videoinfo": [{"url": "https://upload.wikimedia.org/f.webm", "timestamp": "2024-06-16T18:43:19Z",
                               "extmetadata": {"DateTimeOriginal": {"value": "<time>2023-03-23</time>"}}}]}}}}
        seen, (h,) = self.requests(providers.ALL["wikimedia"], commons, since)
        self.assertIn(f"creationdate:>={day}", seen[0])
        self.assertEqual((h.published_at, h.original_date, h.stats),
                         ("2024-06-16T18:43:19Z", "2023-03-23T00:00:00Z", {"page_views_60d": 7}))
        os.environ["YOUTUBE_API_KEY"] = "test-key"

        def youtube(r):
            if r.url.path.endswith("search"):
                return {"items": [{"id": {"videoId": "v"}}]}
            return {"items": [{"id": "v", "snippet": {"title": "Flood", "publishedAt": "2025-01-02T03:04:05Z"},
                               "statistics": {"viewCount": "10", "likeCount": "1"}}]}
        seen, (h,) = self.requests(providers.ALL["youtube"], youtube, since)
        self.assertIn(f"publishedAfter={day}T", seen[0])
        self.assertIn("statistics", seen[1])
        self.assertEqual(h.stats, {"views": 10, "likes": 1})

    def test_any_time_sends_no_date_limit(self):
        seen, _ = self.requests(providers.Dailymotion(), lambda r: {"list": []}, None)
        self.assertNotIn("created_after", seen[0])
        seen, _ = self.requests(providers.ALL["internet_archive"], lambda r: {"response": {"docs": []}}, None)
        self.assertNotIn("publicdate:[", seen[0])
        seen, _ = self.requests(providers.ALL["wikimedia"], lambda r: {}, None)
        self.assertNotIn("creationdate", seen[0])


class Upgrade(StudioTest):
    def test_the_new_columns_leave_saved_results_as_they_were(self):
        url = f"sqlite:///{self.tmp}/u.db"
        env = {**os.environ, "DATABASE_URL": url}

        def alembic(*args):
            p = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=API, env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        alembic("upgrade", "0041")
        engine = create_engine(url)
        with engine.begin() as c:
            c.execute(text("INSERT INTO footage_candidates (provider, external_id, title, description, creator, source_url, "
                           "download_url, thumbnail_url, preview_url, license_name, license_url, rights, score, reason, status, "
                           "permission, created_at) VALUES ('wikimedia', '1', 'Kept', '', '', 'u', '', '', '', '', '', '{}', "
                           "5, '', 'approved', '{}', '2026-01-01')"))
        alembic("upgrade", "head")
        with engine.connect() as c:
            row = c.execute(text("SELECT title, status, published_at, popularity FROM footage_candidates")).one()
        self.assertEqual(tuple(row), ("Kept", "approved", "", "{}"))
        alembic("downgrade", "0041")
        with engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT title FROM footage_candidates")).scalar(), "Kept")
