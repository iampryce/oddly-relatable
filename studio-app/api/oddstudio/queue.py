"""Job queue: the database holds each job (status, progress, result); Redis only carries job IDs to the worker.

Because the database is the source of truth, nothing is lost if Redis restarts: the worker re-announces queued jobs on
start. A job is claimed with a conditional UPDATE (queued -> running), so an ID delivered twice still runs once.
"""
from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Job, now

QUEUE_KEY = "oddstudio:studio-jobs"
_redis = None


def redis_client():
    global _redis
    url = get_settings().redis_url
    if not url:
        return None
    if _redis is None:
        import redis
        _redis = redis.Redis.from_url(url, socket_timeout=30, socket_connect_timeout=5)
    return _redis


def reset_queue() -> None:
    global _redis
    _redis = None


def enqueue(db: Session, kind: str, *, project_id: int | None = None, payload: dict | None = None) -> Job:
    """Queue a job. The same job already waiting or running for the same project is returned instead of a second one."""
    payload = payload or {}
    for j in db.query(Job).filter(Job.kind == kind, Job.project_id == project_id, Job.status.in_(["queued", "running"])):
        if j.payload == payload:
            return j
    job = Job(kind=kind, project_id=project_id, payload=payload, status="queued")
    db.add(job)
    db.commit()
    announce(job.id)
    return job


def announce(job_id: int) -> None:
    r = redis_client()
    if r is not None:
        r.lpush(QUEUE_KEY, job_id)


def claim(db: Session, job_id: int) -> Job | None:
    res = db.execute(update(Job).where(Job.id == job_id, Job.status == "queued")
                     .values(status="running", started_at=now(), attempts=Job.attempts + 1, error=""))
    db.commit()
    return db.get(Job, job_id) if res.rowcount == 1 else None


def recover(db: Session) -> int:
    """On worker start: jobs left 'running' by a stopped worker become failed (retryable); queued ones are re-announced."""
    for j in db.query(Job).filter(Job.status == "running"):
        j.status, j.error, j.finished_at = "failed", "The worker stopped while this job was running. Retry it.", now()
    for j in db.query(Job).filter(Job.status == "cancelling"):
        j.status, j.finished_at = "cancelled", now()
    db.commit()
    queued = db.query(Job).filter(Job.status == "queued").order_by(Job.id).all()
    for j in queued:
        announce(j.id)
    return len(queued)
