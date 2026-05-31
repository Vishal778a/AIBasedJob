"""Tests for cover letter generation and resume suggestions."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from jobpilot.assets import generate_cover_letter, suggest_improvements
from jobpilot.shared.models import ApplyType, Job, Seniority
from jobpilot.users.models import Profile


def make_job(**overrides) -> Job:
    base = dict(
        source="greenhouse",
        source_job_id="1",
        title="Senior Python Engineer",
        company="Globex",
        apply_url="https://x/1",
        apply_type=ApplyType.ATS,
        description="Python FastAPI Kubernetes role",
        skills=["python", "fastapi", "kubernetes"],
        seniority=Seniority.SENIOR,
        posted_at=datetime(2026, 5, 25, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return Job(**base)


def make_profile(**overrides) -> Profile:
    base = dict(
        user_id="u1",
        headline="Senior Python Engineer",
        skills=["python", "fastapi", "aws"],
        titles=["Senior Python Engineer"],
        years_experience=7,
        seniority=Seniority.SENIOR,
    )
    base.update(overrides)
    return Profile(**base)


class TestCoverLetter(unittest.TestCase):
    def test_mentions_company_and_title(self):
        letter = generate_cover_letter(make_profile(), make_job())
        self.assertIn("Globex", letter)
        self.assertIn("Senior Python Engineer", letter)

    def test_only_mentions_overlapping_skills_no_fabrication(self):
        # Job wants kubernetes but profile lacks it -> must NOT be claimed.
        letter = generate_cover_letter(make_profile(), make_job()).lower()
        self.assertIn("python", letter)
        self.assertIn("fastapi", letter)
        self.assertNotIn("kubernetes", letter)

    def test_handles_no_overlap_gracefully(self):
        profile = make_profile(skills=["cobol"])
        letter = generate_cover_letter(profile, make_job())
        self.assertIn("Globex", letter)
        # No fabricated skills; falls back to a general statement.
        self.assertNotIn("kubernetes", letter.lower())

    def test_mentions_experience(self):
        letter = generate_cover_letter(make_profile(years_experience=7), make_job())
        self.assertIn("7+ years", letter)


class TestResumeSuggestions(unittest.TestCase):
    def test_emphasize_and_missing(self):
        s = suggest_improvements(make_profile(), make_job())
        self.assertIn("python", s.emphasize)
        self.assertIn("fastapi", s.emphasize)
        self.assertIn("kubernetes", s.missing)

    def test_tips_present(self):
        s = suggest_improvements(make_profile(), make_job())
        self.assertTrue(s.tips)

    def test_aligned_profile_message(self):
        job = make_job(skills=["python"], seniority=Seniority.SENIOR)
        s = suggest_improvements(make_profile(skills=["python"]), job)
        self.assertTrue(any("align" in t.lower() for t in s.tips))


if __name__ == "__main__":
    unittest.main()
