"""Tests for the vectorizer, scorer, and match service."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from jobpilot.matching.scorer import compute_match
from jobpilot.matching.service import MatchService
from jobpilot.matching.vectorizer import cosine_similarity, vectorize
from jobpilot.shared.models import ApplyType, Job, Seniority
from jobpilot.users.models import Profile


def make_job(**overrides) -> Job:
    base = dict(
        source="adzuna",
        source_job_id="1",
        title="Senior Python Engineer",
        company="Globex",
        apply_url="https://x/1",
        apply_type=ApplyType.DEEPLINK,
        location="London, UK",
        remote=True,
        salary_normalized=120000.0,
        description="Python FastAPI PostgreSQL AWS role",
        skills=["python", "fastapi", "postgresql", "aws"],
        seniority=Seniority.SENIOR,
        posted_at=datetime(2026, 5, 25, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return Job(**base)


def make_profile(**overrides) -> Profile:
    base = dict(
        user_id="user_1",
        headline="Senior Python Engineer",
        skills=["python", "fastapi", "postgresql", "aws", "docker"],
        titles=["Senior Python Engineer"],
        seniority=Seniority.SENIOR,
        remote_preference=True,
        min_salary=100000.0,
    )
    base.update(overrides)
    return Profile(**base)


class TestVectorizer(unittest.TestCase):
    def test_identical_text_high_similarity(self):
        v = vectorize("python fastapi postgresql")
        self.assertAlmostEqual(cosine_similarity(v, v), 1.0, places=6)

    def test_disjoint_text_zero_similarity(self):
        a = vectorize("python backend")
        b = vectorize("graphic design illustrator")
        self.assertEqual(cosine_similarity(a, b), 0.0)

    def test_empty_is_zero(self):
        self.assertEqual(cosine_similarity({}, vectorize("python")), 0.0)


class TestScorer(unittest.TestCase):
    def test_strong_match_scores_high(self):
        result = compute_match(
            make_profile(), make_job(), now=datetime(2026, 5, 28, tzinfo=timezone.utc)
        )
        self.assertGreaterEqual(result.score, 80)
        self.assertIn("python", result.matched_skills)

    def test_missing_skills_reported(self):
        job = make_job(skills=["python", "kubernetes", "terraform"])
        result = compute_match(make_profile(), job)
        self.assertIn("kubernetes", result.missing_skills)
        self.assertIn("terraform", result.missing_skills)

    def test_poor_match_scores_low(self):
        profile = make_profile(
            skills=["photoshop"], seniority=Seniority.JUNIOR, min_salary=200000.0
        )
        job = make_job()
        result = compute_match(profile, job)
        self.assertLess(result.score, 60)

    def test_explanation_mentions_score(self):
        result = compute_match(make_profile(), make_job())
        self.assertIn("% match", result.explanation)


class TestMatchService(unittest.TestCase):
    def test_ranking_orders_by_score(self):
        svc = MatchService()
        good = make_job(source_job_id="1")
        bad = make_job(
            source_job_id="2",
            company="Other",
            skills=["cobol"],
            salary_normalized=40000.0,
        )
        ranked = svc.rank(make_profile(), [bad, good], user_id="user_1")
        self.assertEqual(ranked[0].job.source_job_id, "1")

    def test_feedback_dismisses_job(self):
        svc = MatchService()
        job = make_job()
        svc.record_feedback("user_1", job, relevant=False)
        ranked = svc.rank(make_profile(), [job], user_id="user_1")
        self.assertEqual(ranked, [])

    def test_company_penalty_lowers_similar(self):
        svc = MatchService()
        dismissed = make_job(
            source_job_id="1", company="Globex", title="Senior Python Engineer"
        )
        # Same company, different role -> different dedup hash, so it is ranked
        # (not excluded) but should carry the company penalty.
        another = make_job(
            source_job_id="2", company="Globex", title="Backend Python Engineer"
        )
        svc.record_feedback("user_1", dismissed, relevant=False)
        baseline = compute_match(make_profile(), another).score
        ranked = svc.rank(make_profile(), [another], user_id="user_1")
        self.assertLess(ranked[0].result.score, baseline)

    def test_degraded_fallback(self):
        svc = MatchService(ai_enabled=False)
        ranked = svc.rank(make_profile(), [make_job()], user_id="user_1")
        self.assertTrue(ranked[0].degraded)
        self.assertIn("degraded", ranked[0].result.explanation)


if __name__ == "__main__":
    unittest.main()
