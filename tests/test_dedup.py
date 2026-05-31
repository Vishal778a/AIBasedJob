"""Tests for cross-source deduplication and merge precedence."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from jobpilot.ingestion.dedup import Deduplicator
from jobpilot.shared.models import ApplyType, Job


def job(**overrides) -> Job:
    base = dict(
        source="adzuna",
        source_job_id="1",
        title="Senior Python Engineer",
        company="Globex",
        apply_url="https://x/1",
        apply_type=ApplyType.DEEPLINK,
        location="London, UK",
    )
    base.update(overrides)
    return Job(**base)


class TestDeduplicator(unittest.TestCase):
    def setUp(self):
        self.dedup = Deduplicator()

    def test_collapses_duplicate_titles(self):
        jobs = [
            job(source_job_id="1", title="Senior Python Engineer (Remote)"),
            job(source_job_id="2", title="Senior Python Engineer"),
        ]
        unique, removed = self.dedup.dedupe(jobs)
        self.assertEqual(len(unique), 1)
        self.assertEqual(removed, 1)

    def test_distinct_jobs_are_kept(self):
        jobs = [
            job(source_job_id="1", company="Globex"),
            job(source_job_id="2", company="Initech"),
        ]
        unique, removed = self.dedup.dedupe(jobs)
        self.assertEqual(len(unique), 2)
        self.assertEqual(removed, 0)

    def test_ats_apply_path_wins(self):
        deeplink = job(source_job_id="1", apply_type=ApplyType.DEEPLINK)
        ats = job(source="greenhouse", source_job_id="2", apply_type=ApplyType.ATS)
        unique, removed = self.dedup.dedupe([deeplink, ats])
        self.assertEqual(len(unique), 1)
        self.assertEqual(unique[0].apply_type, ApplyType.ATS)
        self.assertEqual(removed, 1)

    def test_more_complete_salary_wins_when_tier_equal(self):
        no_salary = job(source_job_id="1")
        with_salary = job(source_job_id="2", salary_min=80000, salary_max=100000)
        unique, _ = self.dedup.dedupe([no_salary, with_salary])
        self.assertEqual(unique[0].source_job_id, "2")

    def test_more_recent_wins_when_tier_and_salary_equal(self):
        jan = datetime(2026, 1, 1, tzinfo=timezone.utc)
        may = datetime(2026, 5, 1, tzinfo=timezone.utc)
        older = job(source_job_id="1", posted_at=jan)
        newer = job(source_job_id="2", posted_at=may)
        unique, _ = self.dedup.dedupe([older, newer])
        self.assertEqual(unique[0].source_job_id, "2")

    def test_preserves_first_seen_order(self):
        jobs = [
            job(source_job_id="a", company="A"),
            job(source_job_id="b", company="B"),
            job(source_job_id="c", company="C"),
        ]
        unique, _ = self.dedup.dedupe(jobs)
        self.assertEqual([j.company for j in unique], ["A", "B", "C"])


if __name__ == "__main__":
    unittest.main()
