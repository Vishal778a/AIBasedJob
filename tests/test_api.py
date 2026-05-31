"""End-to-end tests for the stdlib HTTP API."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request
from urllib.error import HTTPError

from jobpilot.api.server import create_server


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Port 0 lets the OS pick a free port; seeds the catalog on start.
        cls.server = create_server(host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str):
        url = f"http://127.0.0.1:{self.port}{path}"
        with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read())

    def test_health(self):
        status, body = self._get("/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["jobs_indexed"], 4)

    def test_search_endpoint(self):
        status, body = self._get("/jobs/search?q=python")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(body["total"], 1)
        self.assertIn("facets", body)
        self.assertIn("results", body)

    def test_search_remote_filter(self):
        _status, body = self._get("/jobs/search?remote=true")
        self.assertTrue(all(j["remote"] for j in body["results"]))

    def test_job_detail_roundtrip(self):
        _status, search = self._get("/jobs/search?q=python")
        job_hash = search["results"][0]["hash"]
        status, detail = self._get(f"/jobs/{job_hash}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["hash"], job_hash)
        self.assertIn("apply_url", detail)  # source attribution / original link

    def test_unknown_job_returns_404(self):
        with self.assertRaises(HTTPError) as ctx:
            self._get("/jobs/deadbeef")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
