"""Offline match-quality evaluation and anti-fabrication guard (Req 4, 5)."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from jobpilot.assets import generate_cover_letter
from jobpilot.matching.scorer import compute_match
from jobpilot.matching.service import MatchService
from jobpilot.shared.models import ApplyType, Job, Seniority
from jobpilot.users.models import Profile


def job(
    jid, title, skills, *, remote=True, salary=110000, seniority=Seniority.SENIOR
) -> Job:
    return Job(
        source="test",
        source_job_id=jid,
        title=title,
        company=f"Co{jid}",
        apply_url=f"https://x/{jid}",
        apply_type=ApplyType.DEEPLINK,
        remote=remote,
        salary_normalized=salary,
        description=" ".join(skills),
        skills=skills,
        seniority=seniority,
        posted_at=datetime(2026, 5, 25, tzinfo=timezone.utc),
    )


class TestMatchQuality(unittest.TestCase):
    def setUp(self):
        self.profile = Profile(
            user_id="u1",
            headline="Senior Python Backend Engineer",
            skills=["python", "fastapi", "postgresql", "aws", "docker"],
            titles=["Senior Python Engineer"],
            seniority=Seniority.SENIOR,
            remote_preference=True,
            min_salary=90000,
        )
        # 3 relevant (backend/python) and 3 irrelevant jobs.
        self.relevant = {
            "r1": job(
                "r1", "Senior Python Engineer", ["python", "fastapi", "postgresql"]
            ),
            "r2": job("r2", "Backend Engineer", ["python", "aws", "docker"]),
            "r3": job("r3", "Platform Engineer", ["python", "kubernetes", "aws"]),
        }
        self.irrelevant = {
            "i1": job("i1", "Graphic Designer", ["photoshop", "illustrator"]),
            "i2": job("i2", "Sales Manager", ["crm", "negotiation"]),
            "i3": job("i3", "Accountant", ["excel", "audit"]),
        }
        self.jobs = list(self.relevant.values()) + list(self.irrelevant.values())
        self.relevant_ids = set(self.relevant)

    def test_precision_at_3(self):
        ranked = MatchService().rank(self.profile, self.jobs, user_id="u1")
        top3 = [m.job.source_job_id for m in ranked[:3]]
        hits = sum(1 for jid in top3 if jid in self.relevant_ids)
        self.assertEqual(hits, 3)  # precision@3 == 1.0

    def test_relevant_outrank_irrelevant(self):
        ranked = MatchService().rank(self.profile, self.jobs, user_id="u1")
        scores = {m.job.source_job_id: m.result.score for m in ranked}
        worst_relevant = min(scores[j] for j in self.relevant_ids)
        best_irrelevant = max(scores[j] for j in self.irrelevant)
        self.assertGreater(worst_relevant, best_irrelevant)

    def test_cover_letter_never_fabricates_skills(self):
        # Across every job, the letter must not mention a skill absent from the
        # profile (Requirement 5.3).
        profile_skills = {s.lower() for s in self.profile.skills}
        for j in self.jobs:
            letter = generate_cover_letter(self.profile, j).lower()
            for skill in j.skills:
                if skill.lower() not in profile_skills:
                    self.assertNotIn(skill.lower(), letter)

    def test_score_is_bounded(self):
        for j in self.jobs:
            score = compute_match(self.profile, j).score
            self.assertGreaterEqual(score, 0)
            self.assertLessEqual(score, 100)


if __name__ == "__main__":
    unittest.main()
