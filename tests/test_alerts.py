"""Tests for saved searches and de-duplicated alerts."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from jobpilot.alerts.models import AlertFrequency
from jobpilot.alerts.service import AlertService
from jobpilot.catalog.search import SearchQuery
from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SearchParams
from jobpilot.ingestion.pipeline import IngestionPipeline


def seeded_catalog() -> JobCatalog:
    catalog = JobCatalog()
    IngestionPipeline([AdzunaConnector(offline=True)], catalog).run(
        SearchParams(country="gb")
    )
    return catalog


class TestAlerts(unittest.TestCase):
    def setUp(self):
        self.catalog = seeded_catalog()
        self.svc = AlertService()

    def test_save_and_list(self):
        self.svc.save_search("u1", "python jobs", SearchQuery(q="python"))
        self.assertEqual(len(self.svc.list_searches("u1")), 1)
        self.assertEqual(len(self.svc.list_searches("u2")), 0)

    def test_run_produces_notification(self):
        self.svc.save_search("u1", "python jobs", SearchQuery(q="python"))
        notes = self.svc.run(self.catalog)
        self.assertEqual(len(notes), 1)
        self.assertGreaterEqual(len(notes[0].job_hashes), 1)

    def test_alerts_are_deduped_across_runs(self):
        self.svc.save_search(
            "u1", "all", SearchQuery(), frequency=AlertFrequency.IMMEDIATE
        )
        first = self.svc.run(self.catalog)
        self.assertEqual(len(first), 1)
        # Nothing new the second time -> no notification.
        second = self.svc.run(self.catalog)
        self.assertEqual(second, [])

    def test_off_frequency_never_runs(self):
        self.svc.save_search(
            "u1", "muted", SearchQuery(q="python"), frequency=AlertFrequency.OFF
        )
        self.assertEqual(self.svc.run(self.catalog), [])

    def test_daily_not_due_until_interval(self):
        search = self.svc.save_search(
            "u1", "daily", SearchQuery(q="python"), frequency=AlertFrequency.DAILY
        )
        now = datetime.now(timezone.utc)
        self.svc.run(self.catalog, now=now)
        # 12 hours later: not due yet.
        soon = now + timedelta(hours=12)
        self.assertEqual(self.svc.run(self.catalog, now=soon), [])
        self.assertEqual(search.frequency, AlertFrequency.DAILY)

    def test_channel_receives_notifications(self):
        self.svc.save_search("u1", "python", SearchQuery(q="python"))
        self.svc.run(self.catalog)
        self.assertEqual(len(self.svc.channel.sent), 1)


if __name__ == "__main__":
    unittest.main()
