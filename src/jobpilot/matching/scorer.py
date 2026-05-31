"""Match scoring with explanations (Requirement 4.1, 4.2).

Produces a 0-100 score from a weighted blend of interpretable components:

    skills overlap        0.35
    text similarity       0.20
    salary fit            0.15
    location / remote fit 0.15
    seniority fit         0.10
    recency               0.05

Each component is normalized to [0, 1]; the score is the weighted sum * 100.
A human-readable explanation cites the concrete strengths and gaps behind the
number so users can trust it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from jobpilot.matching.vectorizer import cosine_similarity, vectorize
from jobpilot.shared.models import Job, Seniority
from jobpilot.users.models import Profile

_WEIGHTS = {
    "skills": 0.35,
    "text": 0.20,
    "salary": 0.15,
    "location_remote": 0.15,
    "seniority": 0.10,
    "recency": 0.05,
}

_SENIORITY_ORDER = {
    Seniority.INTERN: 0,
    Seniority.JUNIOR: 1,
    Seniority.MID: 2,
    Seniority.SENIOR: 3,
    Seniority.LEAD: 4,
}


@dataclass
class MatchResult:
    score: int
    explanation: str
    components: dict[str, float] = field(default_factory=dict)
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "explanation": self.explanation,
            "components": {k: round(v, 3) for k, v in self.components.items()},
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
        }


def _skill_overlap(profile_skills: set[str], job_skills: set[str]) -> float:
    if not job_skills:
        return 0.0
    return len(profile_skills & job_skills) / len(job_skills)


def _salary_fit(profile: Profile, job: Job) -> float:
    if profile.min_salary is None or job.salary_normalized is None:
        return 0.5  # neutral when unknown
    if job.salary_normalized >= profile.min_salary:
        return 1.0
    return max(0.0, job.salary_normalized / profile.min_salary)


def _location_remote_fit(profile: Profile, job: Job) -> float:
    if profile.remote_preference and job.remote:
        return 1.0
    if profile.preferred_locations:
        loc = (job.location or "").lower()
        if any(p.lower() in loc for p in profile.preferred_locations):
            return 1.0
        return 0.3
    if not profile.remote_preference:
        return 0.5  # no strong preference expressed
    return 0.3


def _seniority_fit(profile: Profile, job: Job) -> float:
    p = _SENIORITY_ORDER.get(profile.seniority)
    j = _SENIORITY_ORDER.get(job.seniority)
    if p is None or j is None:
        return 0.5
    distance = abs(p - j)
    if distance == 0:
        return 1.0
    if distance == 1:
        return 0.7
    return max(0.2, 1.0 - 0.3 * distance)


def _recency(job: Job, now: datetime) -> float:
    if job.posted_at is None:
        return 0.5
    posted = job.posted_at
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    age_days = (now - posted).days
    if age_days <= 7:
        return 1.0
    if age_days <= 30:
        return 0.6
    return 0.3


def _build_explanation(
    score: int,
    matched: list[str],
    missing: list[str],
    salary: float,
    loc_remote: float,
    seniority: float,
) -> str:
    strengths: list[str] = []
    gaps: list[str] = []

    if matched:
        strengths.append(f"matches {len(matched)} key skill(s): {', '.join(matched[:5])}")
    if salary >= 1.0:
        strengths.append("salary meets your minimum")
    elif salary < 0.5:
        gaps.append("salary is below your target")
    if loc_remote >= 1.0:
        strengths.append("location/remote preference satisfied")
    elif loc_remote <= 0.3:
        gaps.append("location/remote preference not met")
    if seniority >= 1.0:
        strengths.append("seniority aligns")
    elif seniority <= 0.4:
        gaps.append("seniority level differs")
    if missing:
        gaps.append(f"missing skill(s): {', '.join(missing[:5])}")

    parts = [f"{score}% match."]
    if strengths:
        parts.append("Strengths: " + "; ".join(strengths) + ".")
    if gaps:
        parts.append("Gaps: " + "; ".join(gaps) + ".")
    return " ".join(parts)


def compute_match(profile: Profile, job: Job, now: datetime | None = None) -> MatchResult:
    now = now or datetime.now(timezone.utc)
    profile_skills = {s.lower() for s in profile.skills}
    job_skills = {s.lower() for s in job.skills}

    matched = sorted(profile_skills & job_skills)
    missing = sorted(job_skills - profile_skills)

    components = {
        "skills": _skill_overlap(profile_skills, job_skills),
        "text": cosine_similarity(
            vectorize(profile.profile_text()), vectorize(f"{job.title} {job.description}")
        ),
        "salary": _salary_fit(profile, job),
        "location_remote": _location_remote_fit(profile, job),
        "seniority": _seniority_fit(profile, job),
        "recency": _recency(job, now),
    }

    weighted = sum(components[k] * _WEIGHTS[k] for k in _WEIGHTS)
    score = round(weighted * 100)

    explanation = _build_explanation(
        score,
        matched,
        missing,
        components["salary"],
        components["location_remote"],
        components["seniority"],
    )

    return MatchResult(
        score=score,
        explanation=explanation,
        components=components,
        matched_skills=matched,
        missing_skills=missing,
    )
