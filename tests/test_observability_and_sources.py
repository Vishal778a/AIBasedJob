"""Tests for the metrics registry and the additional source connectors."""

from __future__ import annotations

import unittest

from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors import build_all_offline_connectors
from jobpilot.connectors.arbeitnow import ArbeitnowConnector
from jobpilot.connectors.base import SearchParams
from jobpilot.connectors.remotive import RemotiveConnector
from jobpilot.connectors.usajobs import USAJobsConnector
from jobpilot.ingestion.pipeline import IngestionPipeline
from jobpilot.observability.metrics import MetricsRegistry
from jobpilot.shared.models import ApplyType


class TestNewConnectors(unittest.TestCase):
    def test_remotive(self):
        raws = RemotiveConnector(offline=True).fetch_normalized(SearchParams())
        self.assertEqual(len(raws), 2)
        self.assertTrue(all(r.remote for r in raws))
        self.assertNotIn("<", raws[0].description)  # HTML stripped

    def test_usajobs(self):
        raws = USAJobsConnector(offline=True).fetch_normalized(SearchParams())
        self.assertEqual(len(raws), 2)
        self.assertEqual(raws[0].currency, "USD")
        self.assertTrue(raws[0].salary_min and raws[0].salary_max)

    def test_arbeitnow_is_external_tier(self):
        c = ArbeitnowConnector(offline=True)
        self.assertEqual(c.apply_type, ApplyType.EXTERNAL)
        raws = c.fetch_normalized(SearchParams())
        self.assertEqual(len(raws), 2)


class TestFullPipeline(unittest.TestCase):
    def test_all_sources_ingest_together(self):
        catalog = JobCatalog()
        pipeline = IngestionPipeline(build_all_offline_connectors(), catalog)
        report = pipeline.run(SearchParams(country="gb"))
        # 6 sources, each contributing; some cross-source duplicates removed.
        self.assertEqual(len(report.sources), 6)
        self.assertGreater(report.indexed, 5)
        self.assertGreaterEqual(report.duplicates_removed, 1)


class TestMetrics(unittest.TestCase):
    def test_funnel_and_conversion(self):
        m = MetricsRegistry()
        for _ in range(10):
            m.record_funnel("view")
        for _ in range(4):
            m.record_funnel("apply")
        self.assertEqual(m.snapshot()["funnel"]["view"], 10)
        self.assertEqual(m.conversion_rate("view", "apply"), 0.4)

    def test_record_ingestion(self):
        catalog = JobCatalog()
        report = IngestionPipeline(build_all_offline_connectors(), catalog).run(
            SearchParams(country="gb")
        )
        m = MetricsRegistry()
        m.record_ingestion(report)
        snap = m.snapshot()
        self.assertIn("adzuna", snap["sources"])
        self.assertEqual(snap["gauges"]["ingestion.indexed"], report.indexed)

    def test_unknown_funnel_stage_raises(self):
        with self.assertRaises(ValueError):
            MetricsRegistry().record_funnel("teleport")


if __name__ == "__main__":
    unittest.main()
