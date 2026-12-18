"""The owner stays signed in: a 30-day cookie that still arrives when the site is opened from a link elsewhere."""
from fastapi.testclient import TestClient

from oddstudio.main import app

from .helpers import PASSWORD, StudioTest


class Session(StudioTest):
    def test_sign_in_cookie_lasts_and_follows_links(self):
        r = TestClient(app).post("/api/auth/login", json={"email": "owner@example.com", "password": PASSWORD})
        self.assertEqual(r.status_code, 200)
        cookie = r.headers["set-cookie"].lower()
        self.assertIn("max-age=2592000", cookie)
        self.assertIn("samesite=lax", cookie)     # lax still withholds it from cross-site POSTs
        self.assertIn("httponly", cookie)
