"""Story research and footage discovery: search every configured provider, rank by what is visible, record the rights."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from .. import discovery, providers, recency, rights
from .. import search_cache
from ..errors import StudioError
from ..models import Candidate, Event, Project, ResearchSession
from ..net import client

keywords = discovery.keywords
queries_for = discovery.fallback_queries
_locks: dict[str, threading.Lock] = {}


def ask(http, provider, query: str, limit: int, period: str, ranking: str) -> list:
    """One source, one question: cached for a day, one request at a time per source, with a pause between them."""
    asked = (provider, query, limit, period, ranking)
    found = search_cache.get(*asked)
    if found is None:
        with _locks.setdefault(provider.key, threading.Lock()), search_cache.turn(provider):
            found = search_cache.get(*asked)      # someone may have just asked the same thing
            if found is None:
                since = recency.cutoff(period) if provider.filters_date else None
                found = provider.search(http, query, limit, **({"since": since} if since else {}))
                search_cache.put(*asked, found)
    for i, hit in enumerate(found):
        hit.position = i / len(found)
    return found


def gather(chosen: list, queries: list[str], per_query: int, period: str, ranking: str) -> tuple[list, dict]:
    """Different sources in parallel; each source's own queries one after another."""
    def one(provider):
        out, error, failed = [], "", 0
        with client() as http:
            for query in queries:
                try:
                    out += ask(http, provider, query, per_query, period, ranking)
                    failed = 0
                except StudioError as e:      # its own retries with backoff are already spent
                    error, failed = str(e), failed + 1
                    if failed == 2:           # it is refusing or down: asking again now makes that worse
                        break
                except Exception as e:   # one broken provider must not lose the others' results
                    error = f"{type(e).__name__}: {e}"
                    break
        return provider.key, out, error

    hits, errors = [], {}
    with ThreadPoolExecutor(max_workers=max(len(chosen), 1)) as pool:
        for key, found, error in pool.map(one, chosen):
            hits += found
            if error:
                errors[key] = error
    return hits, errors


def best_first(ranked: dict) -> list:
    return sorted(ranked.items(), key=lambda kv: (-kv[1][2], kv[0]))


def keep(db: Session, project: Project, hits: list, need: dict, period: str,
         ranking: str) -> tuple[dict[int, tuple[float, str, float]], int, int, dict]:
    """Refuse unsafe results, leave out ones older than the period, merge duplicates, rank, and store what is new.
    Returns ({candidate id: (relevance, why, order)}, added, unsafe refused, {source: older ones left out})."""
    rows = db.query(Candidate).filter_by(project_id=project.id).all()
    by_id = {(c.provider, c.external_id): c for c in rows}
    by_url = {c.download_url: c for c in rows if c.download_url}
    by_clip = {k: c for c in rows if (k := discovery.same_clip(c.title, c.duration))}
    ranked, added, removed, older = {}, 0, 0, {}
    popular = recency.popularity(hits)
    for h in hits:
        if not h.source_url:
            continue
        if discovery.unsafe(h.title, h.description, h.tags, h.creator, h.external_id):
            removed += 1
            continue
        if not recency.within(period, h.published_at, h.original_date):
            older[h.provider] = older.get(h.provider, 0) + 1
            continue
        clip = discovery.same_clip(h.title, h.duration)
        c = by_id.get((h.provider, h.external_id)) or by_url.get(h.download_url) or by_clip.get(clip)
        verdict = c.rights if c else rights.assess(h.provider, h.license_name, h.license_url, h.creator, h.title)
        value, why = discovery.rank(need, title=h.title, description=h.description, tags=h.tags, creator=h.creator,
                                    duration=h.duration,
                                    width=h.width, height=h.height)
        if c is None:
            c = Candidate(project_id=project.id, provider=h.provider, external_id=h.external_id[:300], title=h.title[:500],
                          description=h.description, creator=h.creator[:300], source_url=h.source_url[:1000],
                          download_url=h.download_url[:1000], thumbnail_url=h.thumbnail_url[:1000],
                          preview_url=h.preview_url[:1000], duration=h.duration, width=h.width, height=h.height,
                          license_name=h.license_name[:200], license_url=h.license_url[:500], rights=verdict,
                          score=value, reason=why)
            db.add(c)
            db.flush()
            added += 1
            by_id[(h.provider, h.external_id)] = c
            if h.download_url:
                by_url[h.download_url] = c
            if clip:
                by_clip[clip] = c
        c.score, c.reason = value, why
        if (c.provider, c.external_id) == (h.provider, h.external_id[:300]):      # not another source's copy
            c.published_at = h.published_at or c.published_at or ""
            c.original_date = h.original_date or c.original_date or ""
            c.popularity = h.stats or c.popularity or {}
        order = value
        if ranking == "popularity":
            # how well the words match decides the group; popularity only reorders inside it
            fit, _ = discovery.rank(need, title=h.title, description=h.description, tags=h.tags, creator=h.creator)
            named, _ = discovery.rank(need, title=h.title)      # the title says it, not only a long list of tags
            group = (fit > 0) + (fit >= 35) + (named >= 35)
            order += 1000 * group + recency.POPULARITY_WEIGHT * popular[(h.provider, h.external_id)]
        if c.status != "rejected" and order >= ranked.get(c.id, (0, "", -1e9))[2]:
            ranked[c.id] = (value, why, order)
    return ranked, added, removed, older


def report(asked: set[str], hits: list, errors: dict, older: dict) -> list[dict]:
    """What happened at every source, so nothing looks searched that was not."""
    out = []
    for key, p in providers.ALL.items():
        found = sum(h.provider == key for h in hits)
        if not p.configured():
            status, detail = "not_set_up", f"No key: add {p.needs.upper()} in Settings to search it."
        elif key not in asked:
            status, detail = "not_asked", "Left out of this search."
        elif key in errors:
            status, detail = "failed" if not found else "partly_failed", errors[key]
        else:
            status, detail = "searched", ""
        out.append({"key": key, "name": p.name, "kind": p.kind, "status": status, "results": found, "detail": detail,
                    "older_left_out": older.get(key, 0), "popularity": p.popularity,
                    "date_filter": "at_source" if p.filters_date else "after_search" if p.gives_date else "no_dates"})
    return out


def search(db: Session, project: Project, queries: list[str], only: list[str] | None = None, per_query: int = 8,
           initiated_by: str = "dashboard", period: str | None = None, ranking: str | None = None) -> dict:
    period, ranking = recency.settings(period, ranking)
    queries = [q.strip()[:200] for q in queries if q and q.strip() and discovery.keywords(q)][:5]
    if not queries:
        raise StudioError("enter something to search for: words for what should be visible")
    chosen = [p for p in providers.ALL.values() if p.configured() and (not only or p.key in only)]
    if not chosen:
        missing = ", ".join(f"{p.name} needs {p.needs.upper()}" for p in providers.ALL.values()
                            if not p.configured() and (not only or p.key in only))
        raise StudioError("no footage provider is configured for that choice" + (f": {missing}" if missing else ""))
    hits, errors = gather(chosen, queries, per_query, period, ranking)
    need = discovery.need_from_words(discovery.keywords(" ".join(queries)))
    need["aspect"] = project.aspect
    ranked, added, removed, older = keep(db, project, hits, need, period, ranking)
    latest = [cid for cid, _ in best_first(ranked)]
    checked = report({p.key for p in chosen}, hits, errors, older)
    log = dict(project.research or {})
    log["latest"], log["report"] = latest, checked
    log["last_search"] = {"queries": queries, "providers": only, "per_query": per_query,
                          "period": period, "ranking": ranking}
    log["settings"] = {"period": period, "ranking": ranking}
    log["queries"] = list(dict.fromkeys(log.get("queries", []) + queries))
    log["providers"] = sorted({p.key for p in chosen})
    log["errors"] = errors
    project.research = log
    db.add(Event(project_id=project.id, message=f"Searched {len(chosen)} source(s): {added} new candidate(s)"
                 + (f", {removed} unsafe result(s) refused" if removed else "")))
    session = ResearchSession(project_id=project.id, queries=queries, providers=sorted({p.key for p in chosen}), errors=errors,
                              added=added, initiated_by=initiated_by)
    db.add(session)
    from .. import workflow
    workflow.refresh_status(db, project)
    db.commit()
    return {"research_session_id": session.id, "added": added, "errors": errors, "searched": [p.key for p in chosen],
            "queries": queries, "ranked": latest, "providers": checked, "period": period, "ranking": ranking}




def search_scenes(db: Session, project: Project, scenes: list[dict], per_scene: int = 10, initiated_by: str = "dashboard",
                  period: str | None = None, ranking: str | None = None) -> dict:
    """Each scene of a plan is searched on its own, in every configured source, and ranked against what it needs.
    Every result is kept, best first; per_scene is only how many are shown at once."""
    if not 1 <= len(scenes) <= 10:
        raise StudioError("a scene plan has 1 to 10 scenes")
    period, ranking = recency.settings(period, ranking)
    older_total: dict[str, int] = {}
    configured = {k for k, p in providers.ALL.items() if p.configured()}
    plan, unavailable, errors, removed_total, everything = [], set(), {}, 0, []
    for i, scene in enumerate(scenes, 1):
        need = {k: scene.get(k) for k in ("subject", "action", "setting")}
        need = {k: [v] if isinstance(v, str) and v else list(v or []) for k, v in need.items()}
        category = scene.get("category") or "broll"
        if category not in discovery.CATEGORIES:
            raise StudioError("footage category must be one of: " + ", ".join(discovery.CATEGORIES))
        need.update(shot_type=str(scene.get("shot_type") or ""), category=category, news_ok=bool(scene.get("news_ok")),
                    aspect=project.aspect)
        description = str(scene.get("description") or "")[:600]
        queries = [q.strip()[:100] for q in scene.get("queries") or [] if discovery.keywords(q)][:3] \
            or discovery.fallback_queries(description)
        if not queries:
            raise StudioError(f"scene {i} needs words for what should be visible")
        if not any(need[k] for k in ("subject", "action", "setting")):
            need.update({k: v for k, v in discovery.need_from_words(discovery.keywords(description or " ".join(queries))).items()
                         if k in ("subject", "action", "setting")})
        use, missing = discovery.route(configured, providers.ALL)
        unavailable.update(missing)
        # a source that refused earlier in this plan is left alone for the rest of it
        hits, failed = gather([providers.ALL[k] for k in use if k not in errors], queries, 12, period, ranking)
        errors.update(failed)
        everything += hits
        ranked, added, removed, older = keep(db, project, hits, need, period, ranking)
        removed_total += removed
        for key, n in older.items():
            older_total[key] = older_total.get(key, 0) + n
        best = best_first(ranked)
        plan.append({"scene": i, "description": description, **need, "queries": queries, "sources": use,
                     "shown": per_scene, "period": period, "ranking": ranking,
                     "results": [{"candidate_id": cid, "score": v, "why": why} for cid, (v, why, _) in diverse(db, best, per_scene)]})
        db.add(ResearchSession(project_id=project.id, queries=queries, providers=use, errors=failed, added=added,
                               initiated_by=initiated_by))
    checked = report(configured, everything, errors, older_total)
    project.research = {**(project.research or {}), "scene_plan": plan, "report": checked,
                        "settings": {"period": period, "ranking": ranking}}
    db.add(Event(project_id=project.id, message=f"Searched footage for {len(plan)} scene(s)"
                 + (f", {removed_total} unsafe result(s) refused" if removed_total else "")))
    from .. import workflow
    workflow.refresh_status(db, project)
    db.commit()
    return {"scenes": plan, "providers": checked, "unavailable_sources": sorted(unavailable), "errors": errors,
            "unsafe_refused": removed_total, "period": period, "ranking": ranking}


MOST = 50       # per search and source; some sources stop earlier


def more(db: Session, project: Project, scene: int | None = None, initiated_by: str = "dashboard",
         period: str | None = None, ranking: str | None = None) -> dict:
    """Ask the sources for more than last time, for one scene of the plan or for the last search, with the same period
    and ranking unless others are given. Nothing already found is dropped. Searches made before there was a period
    had no date limit, so they carry on without one."""
    log = dict(project.research or {})
    if scene is None:
        last = log.get("last_search")
        if not last:                    # searched before the search was remembered: go by the history
            past = (db.query(ResearchSession).filter_by(project_id=project.id)
                    .order_by(ResearchSession.id.desc()).first())
            last = past and {"queries": past.queries, "providers": None, "per_query": 8}
        if not last:
            raise StudioError("search for something first")
        if last["per_query"] >= MOST:
            raise StudioError("the sources have been asked for as many results as they give: try other words")
        before = list(log.get("latest", []))
        found = search(db, project, last["queries"], last["providers"], per_query=min(last["per_query"] + 22, MOST),
                       initiated_by=initiated_by, period=period or last.get("period", "any"),
                       ranking=ranking or last.get("ranking", "relevance"))
        fresh = [i for i in found["ranked"] if i not in before]
        project.research = {**project.research, "latest": before + fresh}       # what was on screen stays where it was
        db.commit()
        return {"added": len(fresh)}
    plan = [dict(x) for x in log.get("scene_plan", [])]
    entry = next((x for x in plan if x["scene"] == scene), None)
    if entry is None:
        raise StudioError("there is no such scene; search for each scene first")
    asked = entry.get("per_query", 12)
    if asked >= MOST:
        raise StudioError("the sources have been asked for as many results as they give: try other words")
    per_query = min(asked + 20, MOST)
    period, ranking = recency.settings(period or entry.get("period", "any"), ranking or entry.get("ranking", "relevance"))
    chosen = [providers.ALL[k] for k in entry["sources"] if providers.ALL[k].configured()]
    hits, errors = gather(chosen, entry["queries"], per_query, period, ranking)
    ranked, added, _, older = keep(db, project, hits, entry, period, ranking)
    have = {r["candidate_id"] for r in entry["results"]}
    fresh = [{"candidate_id": i, "score": v, "why": why} for i, (v, why, _) in best_first(ranked) if i not in have]
    entry["results"], entry["per_query"] = entry["results"] + fresh, per_query
    entry["period"], entry["ranking"] = period, ranking
    checked = report({p.key for p in chosen}, hits, errors, older)
    project.research = {**log, "scene_plan": plan, "report": checked, "settings": {"period": period, "ranking": ranking}}
    db.add(ResearchSession(project_id=project.id, queries=entry["queries"], providers=entry["sources"], errors=errors,
                           added=added, initiated_by=initiated_by))
    db.commit()
    return {"added": len(fresh), "providers": checked}


def diverse(db: Session, ranked: list, limit: int) -> list:
    """All the results, without letting one creator or one source fill the first places when others have something close."""
    out, held, by_creator = [], [], {}
    for cid, value in ranked:
        c = db.get(Candidate, cid)
        who = (c.provider, c.creator or str(cid))
        by_creator[who] = by_creator.get(who, 0) + 1
        (held if by_creator[who] > 3 else out).append((cid, value))
    return out[:limit] + sorted(out[limit:] + held, key=lambda kv: (-kv[1][2], kv[0]))
