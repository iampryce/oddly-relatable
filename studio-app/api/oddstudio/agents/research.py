"""Story research and footage discovery: search every configured provider, rank by what is visible, record the rights."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from .. import discovery, providers, rights
from .. import search_cache
from ..errors import StudioError
from ..models import Candidate, Event, Project, ResearchSession
from ..net import client

keywords = discovery.keywords
queries_for = discovery.fallback_queries
_locks: dict[str, threading.Lock] = {}


def ask(http, provider, query: str, limit: int) -> list:
    """One source, one question: cached for a day, one request at a time per source, with a pause between them."""
    found = search_cache.get(provider, query, limit)
    if found is None:
        with _locks.setdefault(provider.key, threading.Lock()), search_cache.turn(provider):
            found = search_cache.get(provider, query, limit)      # someone may have just asked the same thing
            if found is None:
                found = provider.search(http, query, limit)
                search_cache.put(provider, query, limit, found)
    return found


def gather(chosen: list, queries: list[str], per_query: int) -> tuple[list, dict]:
    """Different sources in parallel; each source's own queries one after another."""
    def one(provider):
        out, error, failed = [], "", 0
        with client() as http:
            for query in queries:
                try:
                    out += ask(http, provider, query, per_query)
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


def keep(db: Session, project: Project, hits: list, need: dict) -> tuple[dict[int, tuple[float, str]], int, int]:
    """Refuse unsafe results, merge duplicates, rank, and store what is new. Returns {candidate id: (score, why)}."""
    rows = db.query(Candidate).filter_by(project_id=project.id).all()
    by_id = {(c.provider, c.external_id): c for c in rows}
    by_url = {c.download_url: c for c in rows if c.download_url}
    by_clip = {k: c for c in rows if (k := discovery.same_clip(c.title, c.duration))}
    ranked, added, removed = {}, 0, 0
    for h in hits:
        if not h.source_url:
            continue
        if discovery.unsafe(h.title, h.description, h.tags, h.creator, h.external_id):
            removed += 1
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
        if c.status != "rejected" and value >= ranked.get(c.id, (-1e9, ""))[0]:
            ranked[c.id] = (value, why)
    return ranked, added, removed


def report(asked: set[str], hits: list, errors: dict) -> list[dict]:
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
        out.append({"key": key, "name": p.name, "kind": p.kind, "status": status, "results": found, "detail": detail})
    return out


def search(db: Session, project: Project, queries: list[str], only: list[str] | None = None, per_query: int = 8,
           initiated_by: str = "dashboard") -> dict:
    queries = [q.strip()[:200] for q in queries if q and q.strip() and discovery.keywords(q)][:5]
    if not queries:
        raise StudioError("enter something to search for: words for what should be visible")
    chosen = [p for p in providers.ALL.values() if p.configured() and (not only or p.key in only)]
    if not chosen:
        missing = ", ".join(f"{p.name} needs {p.needs.upper()}" for p in providers.ALL.values()
                            if not p.configured() and (not only or p.key in only))
        raise StudioError("no footage provider is configured for that choice" + (f": {missing}" if missing else ""))
    hits, errors = gather(chosen, queries, per_query)
    need = discovery.need_from_words(discovery.keywords(" ".join(queries)))
    need["aspect"] = project.aspect
    ranked, added, removed = keep(db, project, hits, need)
    latest = [cid for cid, _ in sorted(ranked.items(), key=lambda kv: (-kv[1][0], kv[0]))]
    checked = report({p.key for p in chosen}, hits, errors)
    log = dict(project.research or {})
    log["latest"], log["report"] = latest, checked
    log["last_search"] = {"queries": queries, "providers": only, "per_query": per_query}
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
            "queries": queries, "ranked": latest, "providers": checked}




def search_scenes(db: Session, project: Project, scenes: list[dict], per_scene: int = 10, initiated_by: str = "dashboard") -> dict:
    """Each scene of a plan is searched on its own, in every configured source, and ranked against what it needs.
    Every result is kept, best first; per_scene is only how many are shown at once."""
    if not 1 <= len(scenes) <= 10:
        raise StudioError("a scene plan has 1 to 10 scenes")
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
        hits, failed = gather([providers.ALL[k] for k in use if k not in errors], queries, 12)
        errors.update(failed)
        everything += hits
        ranked, added, removed = keep(db, project, hits, need)
        removed_total += removed
        best = sorted(ranked.items(), key=lambda kv: (-kv[1][0], kv[0]))
        plan.append({"scene": i, "description": description, **need, "queries": queries, "sources": use,
                     "shown": per_scene,
                     "results": [{"candidate_id": cid, "score": v, "why": why} for cid, (v, why) in diverse(db, best, per_scene)]})
        db.add(ResearchSession(project_id=project.id, queries=queries, providers=use, errors=failed, added=added,
                               initiated_by=initiated_by))
    checked = report(configured, everything, errors)
    project.research = {**(project.research or {}), "scene_plan": plan, "report": checked}
    db.add(Event(project_id=project.id, message=f"Searched footage for {len(plan)} scene(s)"
                 + (f", {removed_total} unsafe result(s) refused" if removed_total else "")))
    from .. import workflow
    workflow.refresh_status(db, project)
    db.commit()
    return {"scenes": plan, "providers": checked, "unavailable_sources": sorted(unavailable), "errors": errors, "unsafe_refused": removed_total}


MOST = 50       # per search and source; some sources stop earlier


def more(db: Session, project: Project, scene: int | None = None, initiated_by: str = "dashboard") -> dict:
    """Ask the sources for more than last time, for one scene of the plan or for the last search. Nothing already
    found is dropped."""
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
                       initiated_by=initiated_by)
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
    chosen = [providers.ALL[k] for k in entry["sources"] if providers.ALL[k].configured()]
    hits, errors = gather(chosen, entry["queries"], per_query)
    ranked, added, _ = keep(db, project, hits, entry)
    have = {r["candidate_id"] for r in entry["results"]}
    fresh = [{"candidate_id": i, "score": v, "why": why} for i, (v, why) in
             sorted(ranked.items(), key=lambda kv: (-kv[1][0], kv[0])) if i not in have]
    entry["results"], entry["per_query"] = entry["results"] + fresh, per_query
    checked = report({p.key for p in chosen}, hits, errors)
    project.research = {**log, "scene_plan": plan, "report": checked}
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
    return out[:limit] + sorted(out[limit:] + held, key=lambda kv: (-kv[1][0], kv[0]))
