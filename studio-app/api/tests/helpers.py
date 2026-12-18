"""Test setup: a throwaway SQLite database and storage folder per test case."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from oddstudio import config, db, options, providers, secrets_store, storage, queue
from oddstudio.auth import hash_password

PASSWORD = "a-test-password-123"


def make_clip(path: Path, seconds: int = 4, size: str = "640x360", audio: bool = True) -> Path:
    """A generated test pattern. A fixture only: it stands in for a video file, never for real footage in the product."""
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=30:d={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}", "-c:a", "aac", "-shortest"]
    subprocess.run(args + ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


class StudioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._env = dict(os.environ)
        for k in list(os.environ):
            if k.endswith(("_API_KEY", "_REFRESH_TOKEN", "_CLIENT_ID", "_CLIENT_SECRET")):
                del os.environ[k]
        os.environ.update(ODD_ENV="test", DATABASE_URL=f"sqlite:///{self.tmp}/t.db", ODD_WORK_DIR=str(self.tmp / "work"),
                          SESSION_SECRET="t" * 40, OWNER_EMAIL="owner@example.com", COOKIE_SECURE="false",
                          OWNER_PASSWORD_HASH=hash_password(PASSWORD, iterations=1000), REDIS_URL="", AUTH_DISABLED="false")
        self._reset()
        # Dailymotion needs no key, so it would be asked for real: tests never use the network.
        offline = mock.patch.object(providers.ALL["dailymotion"], "search", return_value=[])
        offline.start()
        self.addCleanup(offline.stop)
        db.Base.metadata.create_all(db.engine())
        self.db = db.new_session()

    def _reset(self):
        config.reset_settings()
        db.reset_engine()
        storage.reset_storage()
        queue.reset_queue()
        secrets_store._cache = None

    def tearDown(self):
        self.db.close()
        os.environ.clear()
        os.environ.update(self._env)
        self._reset()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self, signed_in=True):
        from fastapi.testclient import TestClient
        from oddstudio.main import app
        c = TestClient(app)
        if signed_in:
            r = c.post("/api/auth/login", json={"email": "owner@example.com", "password": PASSWORD})
            assert r.status_code == 200, r.text
        return c

    def run_jobs(self):
        from oddstudio.jobs import run_job
        from oddstudio.models import Job
        self.db.expire_all()
        ran = []
        while True:
            job = self.db.query(Job).filter_by(status="queued").order_by(Job.id).first()
            if job is None:
                return ran
            with db.new_session() as s:
                run_job(s, job.id)
            self.db.expire_all()
            ran.append(self.db.get(Job, job.id))
