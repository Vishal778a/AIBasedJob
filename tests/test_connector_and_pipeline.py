"""Tests for the Adzuna connector (offline) and the ingestion pipeline."""

from __future__ import annotations

import json
import unittest

from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import (
    ConnectorError,
    SearchParams,
    SourceConnector,
)
from jobpilot.ingestion.pipeline import IngestionPipeline
from jobpilot.shared.models import ApplyType, RawJob


class TestAdzunaConnector(unittest.TestCase):
    def setUp(self):
        self.connector = AdzunaConnector(offline=True)
        self.params = SearchParams(country="gb")

    def test_fetch_returns_payloads_from_fixture(self):
        payloads = list(self.connector.fetch(self.params))
        self.assertEqual(len(payloads), 5)
        self.assertTrue(all("_country" in p for p in payloads))

    def test_normalize_maps_fields(self):
        payload = next(iter(self.connector.fetch(self.params)))
        raw = self.connector.normalize(payload)
        self.assertIsInstance(raw, RawJob)
        self.assertEqual(raw.source, "adzuna")
        self.assertEqual(raw.currency, "GBP")
        self.assertEqual(raw.company, "Globex Software")

    def test_remote_detection(self):
        raws = self.connector.fetch_normalized(self.params)
        remote_titles = {r.title for r in raws if r.remote}
        self.assertIn("Senior Python Engineer (Remote)", remote_titles)
        self.assertIn("Data Scientist", remote_titles)  # "work from home"

    def test_invalid_json_raises_connector_error(self):
        bad = AdzunaConnector(transport=lambda _url: b"{not json")
        with self.assertRaises(ConnectorError):
            list(bad.fetch(self.params))

    def test_missing_results_key_raises(self):
        bad = AdzunaConnector(transport=lambda _url: json.dumps({}).encode())
        with self.assertRaises(ConnectorError):
            list(bad.fetch(self.params))

    def test_build_url_includes_country_and_page(self):
        c = AdzunaConnector(app_id="id", app_key="key")
        url = c.build_url(SearchParams(what="python", country="us"), page=2)
        self.assertIn("/us/search/2?", url)
        self.assertIn("what=python", url)


class _BoomConnector(SourceConnector):
    """A connector that always fails, to test failure isolation."""

    name = "boom"
    apply_type = ApplyType.DEEPLINK

    def fetch(self, params):
        raise ConnectorError("kaboom")

    def normalize(self, payload):  # pragma: no cover - never reached
        raise NotImplementedError


class TestIngestionPipeline(unittest.TestCase):
    def test_pipeline_indexes_and_dedupes(self):
        catalog = JobCatalog()
        pipeline = IngestionPipeline([AdzunaConnector(offline=True)], catalog)
        report = pipeline.run(SearchParams(country="gb"))

        # 5 fixture jobs, two of which are the same logical role -> 4 indexed.
        self.assertEqual(report.total_normalized, 5)
        self.assertEqual(report.duplicates_removed, 1)
        self.assertEqual(report.indexed, 4)
        self.assertEqual(len(catalog), 4)
        self.assertGreater(report.dedup_rate, 0)

    def test_failing_source_is_isolated(self):
        catalog = JobCatalog()
        pipeline = IngestionPipeline(
            [_BoomConnector(), AdzunaConnector(offline=True)], catalog
        )
        report = pipeline.run(SearchParams(country="gb"))

        # The bad source is recorded as failed but the good source still indexes.
        boom = next(s for s in report.sources if s.source == "boom")
        self.assertTrue(boom.failed)
        self.assertEqual(boom.error, "kaboom")
        self.assertEqual(report.indexed, 4)

    def test_report_serializes(self):
        catalog = JobCatalog()
        pipeline = IngestionPipeline([AdzunaConnector(offline=True)], catalog)
        data = pipeline.run(SearchParams(country="gb")).as_dict()
        self.assertIn("dedup_rate", data)
        self.assertIn("sources", data)


if __name__ == "__main__":
    unittest.main()
