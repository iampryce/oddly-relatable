"""The Alembic history builds exactly the models' tables, on top of the retired studio's schema."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import inspect

from oddstudio import db

from .helpers import StudioTest

API = Path(__file__).resolve().parents[1]


class Migrations(StudioTest):
    def test_upgrade_head_matches_models(self):
        env = {**os.environ, "DATABASE_URL": f"sqlite:///{self.tmp}/m.db"}
        for args in (["upgrade", "head"], ["check"]):
            p = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=API, env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        from sqlalchemy import create_engine
        tables = set(inspect(create_engine(env["DATABASE_URL"])).get_table_names())
        self.assertTrue(set(db.Base.metadata.tables) <= tables)
        self.assertIn("episodes", tables)          # the old studio's data is left in place
