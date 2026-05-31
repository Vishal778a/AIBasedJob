"""Tests for canonical models, dedup hashing, and currency normalization."""

from __future__ import annotations

import unittest

from jobpilot.shared.models import ApplyType, Job, Seniority
from jobpilot.shared.money import normalize_salary, to_base_currency


def make_job(**overrides) -> Job:
    base = dict(
        source="adzuna",
        source_job_id="1",
        title="Senior Python Engineer",
        company="Globex Software",
        apply_url="https://example.com/1",
        apply_type=ApplyType.DEEPLINK,
        location="London, UK",
    )
    base.update(overrides)
    return Job(**base)


class TestJobModel(unittest.TestCase):
    def test_id_is_source_scoped(self):
        job = make_job(source="adzuna", source_job_id="42")
        self.assertEqual(job.id, "adzuna:42")

    def test_apply_tier_mapping(self):
        self.assertEqual(ApplyType.ATS.tier, 1)
        self.assertEqual(ApplyType.EXTERNAL.tier, 2)
        self.assertEqual(ApplyType.DEEPLINK.tier, 3)

    def test_hash_ignores_parenthetical_and_remote_token(self):
        # "(Remote)" suffix and standalone "remote" should not split the hash.
        a = make_job(title="Senior Python Engineer (Remote)")
        b = make_job(title="Senior Python Engineer")
        self.assertEqual(a.hash, b.hash)

    def test_hash_differs_for_different_company(self):
        a = make_job(company="Globex Software")
        b = make_job(company="Initech")
        self.assertNotEqual(a.hash, b.hash)

    def test_to_dict_is_json_friendly(self):
        job = make_job(seniority=Seniority.SENIOR)
        data = job.to_dict()
        self.assertEqual(data["apply_type"], "deeplink")
        self.assertEqual(data["apply_tier"], 3)
        self.assertEqual(data["seniority"], "senior")
        self.assertIn("hash", data)
        self.assertEqual(data["id"], "adzuna:1")


class TestMoney(unittest.TestCase):
    def test_to_base_currency_converts_known_currency(self):
        self.assertEqual(to_base_currency(100, "GBP"), 127.0)

    def test_to_base_currency_unknown_returns_none(self):
        self.assertIsNone(to_base_currency(100, "XYZ"))
        self.assertIsNone(to_base_currency(None, "USD"))

    def test_normalize_salary_uses_midpoint(self):
        # midpoint of 80k-100k = 90k GBP -> *1.27 = 114300 USD
        self.assertEqual(normalize_salary(80000, 100000, "GBP"), 114300.0)

    def test_normalize_salary_handles_hourly(self):
        # 50/hr * 2080 = 104000 USD
        self.assertEqual(normalize_salary(50, 50, "USD", period="hour"), 104000.0)

    def test_normalize_salary_missing_returns_none(self):
        self.assertIsNone(normalize_salary(None, None, "GBP"))


if __name__ == "__main__":
    unittest.main()
