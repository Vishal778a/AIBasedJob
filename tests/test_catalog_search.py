"""Tests for catalog storage, expiry, and faceted search."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from jobpilot.catalog.search import SearchQuery, search_jobs
from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SearchParams
from jobpilot.ingestion.pipeline import IngestionPipeline
from jobpilot.shared.models import ApplyType, Job, Seniority


def seeded_catalog() -> JobCatalog:
    catalog = JobCatalog()
    IngestionPipeline([AdzunaConnector(offline=True)], catalog).run(
        SearchParams(country="gb")
    )
    return catalog


class TestCatalogStore(unittest.TestCase):
    def test_upsert_is_idempotent_by_hash(self):
        catalog = seeded_catalog()
        before = len(catalog)
        # Re-running ingestion should not grow the catalog (same hashes).
        IngestionPipeline([AdzunaConnector(offline=True)], catalog).run(
            SearchParams(country="gb")
        )
        self.assertEqual(len(catalog), before)

    def test_expire_stale_marks_old_jobs(self):
        catalog = JobCatalog()
        old = Job(
            source="adzuna",
            source_job_id="1",
            title="Old Role",
            company="X",
            apply_url="https://x/1",
            apply_type=ApplyType.DEEPLINK,
            last_seen_at=datetime.now(timezone.utc) - timedelta(days=40),
        )
        catalog.upsert(old)
        expired = catalog.expire_stale(timedelta(days=30))
        self.assertEqual(expired, 1)
        self.assertEqual(catalog.all(), [])  # excluded by default
        self.assertEqual(len(catalog.all(include_expired=True)), 1)


class TestSearch(unittest.TestCase):
    def setUp(self):
        self.jobs = seeded_catalog().all()

    def test_keyword_search_ranks_title_matches(self):
        result = search_jobs(self.jobs, SearchQuery(q="python"))
        self.assertGreaterEqual(result.total, 1)
        self.assertIn("Python", result.jobs[0].title)

    def test_remote_filter(self):
        result = search_jobs(self.jobs, SearchQuery(remote=True))
        self.assertTrue(all(j.remote for j in result.jobs))
        self.assertGreaterEqual(result.total, 2)

    def test_salary_min_filter_uses_normalized(self):
        result = search_jobs(self.jobs, SearchQuery(salary_min=130000))
        for j in result.jobs:
            self.assertIsNotNone(j.salary_normalized)
            self.assertGreaterEqual(j.salary_normalized, 130000)

    def test_seniority_filter(self):
        result = search_jobs(self.jobs, SearchQuery(seniority="senior"))
        self.assertTrue(all(j.seniority == Seniority.SENIOR for j in result.jobs))

    def test_facets_present(self):
        result = search_jobs(self.jobs, SearchQuery())
        self.assertIn("country", result.facets)
        self.assertIn("remote", result.facets)
        self.assertIn("seniority", result.facets)

    def test_pagination(self):
        page1 = search_jobs(self.jobs, SearchQuery(page=1, page_size=2))
        page2 = search_jobs(self.jobs, SearchQuery(page=2, page_size=2))
        self.assertEqual(page1.page_size, 2)
        self.assertLessEqual(len(page1.jobs), 2)
        # Pages must not overlap.
        ids1 = {j.id for j in page1.jobs}
        ids2 = {j.id for j in page2.jobs}
        self.assertEqual(ids1 & ids2, set())

    def test_empty_query_returns_recent_first(self):
        result = search_jobs(self.jobs, SearchQuery())
        posted = [j.posted_at for j in result.jobs if j.posted_at]
        self.assertEqual(posted, sorted(posted, reverse=True))


if __name__ == "__main__":
    unittest.main()
