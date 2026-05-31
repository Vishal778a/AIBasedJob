"""Tests for the Greenhouse and Lever ATS connectors (offline) + ATS dedup."""

from __future__ import annotations

import unittest

from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SearchParams
from jobpilot.connectors.greenhouse import GreenhouseConnector
from jobpilot.connectors.lever import LeverConnector
from jobpilot.ingestion.pipeline import IngestionPipeline
from jobpilot.shared.models import ApplyType


class TestGreenhouse(unittest.TestCase):
    def setUp(self):
        self.c = GreenhouseConnector(
            board="globex", company_name="Globex Software", offline=True
        )

    def test_fetch_and_normalize(self):
        raws = self.c.fetch_normalized(SearchParams())
        self.assertEqual(len(raws), 2)
        first = raws[0]
        self.assertEqual(first.company, "Globex Software")
        self.assertIn("Python", first.description)  # HTML stripped
        self.assertNotIn("<", first.description)

    def test_apply_type_is_ats(self):
        self.assertEqual(self.c.apply_type, ApplyType.ATS)
        self.assertEqual(self.c.ats_provider, "greenhouse")


class TestLever(unittest.TestCase):
    def setUp(self):
        self.c = LeverConnector(company="initech", company_name="Initech", offline=True)

    def test_fetch_and_normalize(self):
        raws = self.c.fetch_normalized(SearchParams())
        self.assertEqual(len(raws), 2)
        titles = {r.title for r in raws}
        self.assertIn("Backend Engineer (Go)", titles)

    def test_remote_detection_from_location(self):
        raws = self.c.fetch_normalized(SearchParams())
        remote = [r for r in raws if r.remote]
        self.assertTrue(remote)


class TestAtsDedupWins(unittest.TestCase):
    def test_ats_job_wins_over_adzuna_duplicate(self):
        # Adzuna and Greenhouse both carry "Senior Python Engineer @ Globex
        # Software / London, UK". The ATS (Tier 1) record must win.
        catalog = JobCatalog()
        pipeline = IngestionPipeline(
            [
                AdzunaConnector(offline=True),
                GreenhouseConnector(
                    board="globex", company_name="Globex Software", offline=True
                ),
            ],
            catalog,
        )
        pipeline.run(SearchParams(country="gb"))
        senior = [
            j
            for j in catalog.all()
            if j.title.lower().startswith("senior python engineer")
        ]
        self.assertEqual(len(senior), 1)
        self.assertEqual(senior[0].apply_type, ApplyType.ATS)
        self.assertEqual(senior[0].ats_provider, "greenhouse")


if __name__ == "__main__":
    unittest.main()
