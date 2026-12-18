"""Worker process: python -m oddstudio.worker. Takes job IDs from Redis (or polls the database without Redis)."""
from __future__ import annotations

import logging
import signal
import sys
import time

from .config import get_settings
from .db import new_session
from .jobs import run_job
from .models import Job
from .queue import QUEUE_KEY, recover, redis_client

log = logging.getLogger("oddstudio.worker")
_stop = False


def _graceful(*_):
    global _stop
    _stop = True


def _run(job_id: int) -> None:
    with new_session() as db:
        job = run_job(db, job_id)
        if job is not None:
            log.info("job %s %s: %s", job.id, job.kind, job.status if job.status != "failed" else job.error[:200])


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, _graceful)
    signal.signal(signal.SIGINT, _graceful)
    r = redis_client()
    if r is None and get_settings().env == "production":
        log.error("REDIS_URL is not set; the production worker needs the queue")
        return 2
    with new_session() as db:
        log.info("worker started; %d queued job(s)", recover(db))
    while not _stop:
        if r is not None:
            item = r.brpop(QUEUE_KEY, timeout=5)
            if item:
                _run(int(item[1]))
            continue
        with new_session() as db:
            ids = [j.id for j in db.query(Job).filter_by(status="queued").order_by(Job.id).limit(10)]
        for job_id in ids:
            _run(job_id)
        if not ids:
            time.sleep(1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
