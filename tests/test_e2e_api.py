"""End-to-end test of the HTTP API across the full user journey."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request
from urllib.error import HTTPError

from jobpilot.api.server import create_server
from jobpilot.connectors import build_all_offline_connectors


class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(
            host="127.0.0.1", port=0, connectors=build_all_offline_connectors()
        )
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _req(self, method, path, body=None, token=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if body is not None:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read())

    def test_full_journey(self):
        # Health + multi-source catalog.
        _s, health = self._req("GET", "/health")
        self.assertGreater(health["jobs_indexed"], 5)

        # Register + login.
        self._req(
            "POST",
            "/auth/register",
            {"email": "e2e@example.com", "password": "password123"},
        )
        _s, login = self._req(
            "POST", "/auth/login", {"email": "e2e@example.com", "password": "password123"}
        )
        token = login["token"]
        self.assertTrue(token)

        # Build a profile.
        _s, profile = self._req(
            "PUT",
            "/profile",
            {
                "headline": "Senior Python Engineer",
                "skills": ["python", "fastapi", "postgresql", "aws", "docker"],
                "titles": ["Senior Python Engineer"],
                "years_experience": 8,
                "seniority": "senior",
                "remote_preference": True,
                "min_salary": 90000,
            },
            token=token,
        )
        self.assertEqual(profile["seniority"], "senior")

        # Personalized matches.
        _s, matches = self._req("GET", "/jobs/matches?limit=5", token=token)
        self.assertGreaterEqual(matches["total"], 1)
        top = matches["results"][0]
        self.assertIn("score", top)
        self.assertIn("explanation", top)
        job_hash = top["job"]["hash"]

        # Cover letter + resume suggestions.
        _s, cl = self._req("POST", f"/jobs/{job_hash}/cover-letter", {}, token=token)
        self.assertIn("cover_letter", cl)
        _s, sug = self._req("GET", f"/jobs/{job_hash}/resume-suggestions", token=token)
        self.assertIn("emphasize", sug)

        # Apply (confirmed) and track.
        _s, outcome = self._req(
            "POST",
            f"/jobs/{job_hash}/apply",
            {"confirm": True, "full_name": "E2E User"},
            token=token,
        )
        self.assertIn(outcome["status"], ("submitted", "autofill_ready", "deeplink"))
        app_id = outcome["application"]["id"]

        _s, apps = self._req("GET", "/applications", token=token)
        self.assertEqual(apps["total"], 1)

        # Advance the application status.
        _s, updated = self._req(
            "PATCH",
            f"/applications/{app_id}",
            {"status": "interviewing", "note": "phone screen"},
            token=token,
        )
        self.assertEqual(updated["status"], "interviewing")

        _s, dash = self._req("GET", "/applications/dashboard", token=token)
        self.assertEqual(dash["interviewing"], 1)

        # Feedback then re-rank excludes the dismissed job.
        self._req("POST", f"/jobs/{job_hash}/feedback", {"relevant": False}, token=token)
        _s, matches2 = self._req("GET", "/jobs/matches", token=token)
        self.assertNotIn(job_hash, [m["job"]["hash"] for m in matches2["results"]])

        # Saved search + alerts.
        self._req(
            "POST",
            "/saved-searches",
            {"name": "python", "query": {"q": "python"}},
            token=token,
        )
        _s, alerts = self._req("POST", "/alerts/run", {}, token=token)
        self.assertIn("notifications", alerts)

        # Metrics reflect activity.
        _s, metrics = self._req("GET", "/metrics")
        self.assertGreaterEqual(metrics["funnel"]["apply"], 1)

    def test_auth_required_for_protected_routes(self):
        with self.assertRaises(HTTPError) as ctx:
            self._req("GET", "/jobs/matches")
        self.assertEqual(ctx.exception.code, 401)

    def test_export_and_delete_me(self):
        self._req(
            "POST",
            "/auth/register",
            {"email": "del@example.com", "password": "password123"},
        )
        _s, login = self._req(
            "POST", "/auth/login", {"email": "del@example.com", "password": "password123"}
        )
        token = login["token"]
        _s, export = self._req("GET", "/me/export", token=token)
        self.assertEqual(export["user"]["email"], "del@example.com")
        _s, deleted = self._req("DELETE", "/me", token=token)
        self.assertTrue(deleted["user_removed"])


if __name__ == "__main__":
    unittest.main()
