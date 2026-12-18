"""Story research and footage discovery: search every configured provider, assess rights, rank."""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from .. import providers, rights
from ..errors import StudioError
from ..models import Candidate, Event, Project, ResearchSession
from ..net import client

STOP = set("a an and are be for from in is it of on or story about find me real life video footage someone who the to with".split())


def keywords(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2]


def queries_for(prompt: str) -> list[str]:
    """Free fallback when Claude is not used: the request's key words, then narrower pairs."""
    words = keywords(prompt)[:6]
    out = [" ".join(words[:4])] + [" ".join(words[i:i + 2]) for i in range(0, max(len(words) - 1, 0), 2)]
    return [q for q in dict.fromkeys(out) if q][:4] or [prompt[:80]]


def score(c: dict, words: list[str]) -> tuple[float, str]:
    """Metadata-only score: it has not watched the video."""
    text = f"{c['title']} {c['description']}".lower()
    matched = [w for w in words if w in text]
    value = 50 * len(matched) / max(len(words), 1)
    why = [f"matches {', '.join(matched)}" if matched else "no request words in the title or description"]
    status = c["rights"]["status"]
    value += {"allowed": 30, "permission_required": 0, "prohibited": -30}[status]
    why.append({"allowed": "licence permits reuse (check the source)", "permission_required": "needs the creator's permission",
                "prohibited": "licence forbids this use"}[status])
    d = c.get("duration")
    if d:
        if 8 <= d <= 600:
            value += 10
        why.append(f"{d:.0f}s long")
    if (c.get("height") or 0) >= 720:
        value += 10
        why.append(f"{c['height']}p")
    return round(value, 1), "; ".join(why)


def search(db: Session, project: Project, queries: list[str], only: list[str] | None = None, per_query: int = 8,
           initiated_by: str = "dashboard") -> dict:
    queries = [q.strip()[:200] for q in queries if q and q.strip()][:5]
    if not queries:
        raise StudioError("enter something to search for")
    chosen = [p for p in providers.ALL.values() if p.configured() and (not only or p.key in only)]
    if not chosen:
        raise StudioError("no footage provider is configured for that choice")

    def one(job):
        provider, query = job
        try:
            with client() as http:
                return provider, query, provider.search(http, query, per_query), ""
        except StudioError as e:
            return provider, query, [], str(e)
        except Exception as e:   # one broken provider must not lose the others' results
            return provider, query, [], f"{type(e).__name__}: {e}"

    jobs = [(p, q) for p in chosen for q in queries]
    with ThreadPoolExecutor(max_workers=6) as pool:
        done = list(pool.map(one, jobs))
    words = keywords(project.prompt or " ".join(queries))[:8]
    have = {(c.provider, c.external_id) for c in db.query(Candidate).filter_by(project_id=project.id)}
    added, errors = 0, {}
    for provider, _query, hits, error in done:
        if error:
            errors[provider.key] = error
        for h in hits:
            if (h.provider, h.external_id) in have or not h.source_url:
                continue
            have.add((h.provider, h.external_id))
            data = {"title": h.title[:500], "description": h.description, "duration": h.duration, "height": h.height,
                    "rights": rights.assess(h.provider, h.license_name, h.license_url, h.creator, h.title)}
            value, why = score(data, words)
            db.add(Candidate(project_id=project.id, provider=h.provider, external_id=h.external_id[:300],
                             creator=h.creator[:300], source_url=h.source_url[:1000], download_url=h.download_url[:1000],
                             thumbnail_url=h.thumbnail_url[:1000], preview_url=h.preview_url[:1000], width=h.width,
                             license_name=h.license_name[:200], license_url=h.license_url[:500], score=value, reason=why, **data))
            added += 1
    log = dict(project.research or {})
    log["queries"] = list(dict.fromkeys(log.get("queries", []) + queries))
    log["providers"] = sorted({p.key for p in chosen})
    log["errors"] = errors
    project.research = log
    db.add(Event(project_id=project.id, message=f"Searched {len(chosen)} source(s): {added} new candidate(s)"))
    session = ResearchSession(project_id=project.id, queries=queries, providers=sorted({p.key for p in chosen}), errors=errors,
                              added=added, initiated_by=initiated_by)
    db.add(session)
    from .. import workflow
    workflow.refresh_status(db, project)
    db.commit()
    return {"research_session_id": session.id, "added": added, "errors": errors, "searched": [p.key for p in chosen],
            "queries": queries}


