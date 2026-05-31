"""Tests for RawJob -> Job normalization, skill and seniority extraction."""

from __future__ import annotations

import unittest

from jobpilot.ingestion.normalizer import (
    classify_employment,
    classify_seniority,
    extract_skills,
    normalize_job,
)
from jobpilot.shared.models import ApplyType, EmploymentType, RawJob, Seniority


class TestSkillExtraction(unittest.TestCase):
    def test_extracts_known_skills(self):
        text = "We use Python, FastAPI and PostgreSQL on AWS."
        skills = extract_skills(text)
        self.assertIn("python", skills)
        self.assertIn("fastapi", skills)
        self.assertIn("postgresql", skills)
        self.assertIn("aws", skills)

    def test_no_false_substring_match(self):
        # "java" must not match inside "javascript".
        skills = extract_skills("Strong JavaScript skills")
        self.assertIn("javascript", skills)
        self.assertNotIn("java", skills)

    def test_empty_text(self):
        self.assertEqual(extract_skills(""), [])


class TestClassification(unittest.TestCase):
    def test_seniority_levels(self):
        self.assertEqual(classify_seniority("Senior Engineer"), Seniority.SENIOR)
        self.assertEqual(classify_seniority("Junior Developer"), Seniority.JUNIOR)
        self.assertEqual(classify_seniority("Principal Architect"), Seniority.LEAD)
        self.assertEqual(classify_seniority("Software Intern"), Seniority.INTERN)
        self.assertEqual(classify_seniority("Software Engineer"), Seniority.UNKNOWN)

    def test_employment_mapping(self):
        self.assertEqual(classify_employment("full_time"), EmploymentType.FULL_TIME)
        self.assertEqual(classify_employment("contract"), EmploymentType.CONTRACT)
        self.assertEqual(classify_employment(None), EmploymentType.UNKNOWN)
        self.assertEqual(classify_employment("weird"), EmploymentType.UNKNOWN)


class TestNormalizeJob(unittest.TestCase):
    def test_full_normalization(self):
        raw = RawJob(
            source="adzuna",
            source_job_id="9",
            title="Senior Python Engineer",
            company="  Globex  ",
            apply_url="https://x/9",
            location="  London, UK ",
            country="GB",
            remote=True,
            salary_min=80000,
            salary_max=100000,
            currency="GBP",
            description="Python and Django role",
            employment_type="full_time",
        )
        job = normalize_job(raw, ApplyType.DEEPLINK)
        self.assertEqual(job.company, "Globex")  # trimmed
        self.assertEqual(job.location, "London, UK")  # trimmed
        self.assertEqual(job.seniority, Seniority.SENIOR)
        self.assertEqual(job.employment_type, EmploymentType.FULL_TIME)
        self.assertIn("python", job.skills)
        self.assertIn("django", job.skills)
        self.assertTrue(job.remote)
        # 90k GBP midpoint -> USD
        self.assertEqual(job.salary_normalized, 114300.0)

    def test_missing_salary_yields_none_normalized(self):
        raw = RawJob(
            source="adzuna",
            source_job_id="10",
            title="QA Tester",
            company="Initech",
            apply_url="https://x/10",
        )
        job = normalize_job(raw, ApplyType.DEEPLINK)
        self.assertIsNone(job.salary_normalized)


if __name__ == "__main__":
    unittest.main()
