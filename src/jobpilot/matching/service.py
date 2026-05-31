"""Match service: ranking, relevance feedback, and graceful degradation.

- Ranks catalog jobs for a profile using :func:`compute_match` (Requirement 4.1).
- Incorporates "not relevant" feedback so dismissed jobs disappear and similar
  ones are down-weighted (Requirement 4.4).
- Falls back to keyword/skill ranking and flags a degraded state when AI is
  unavailable (Requirement 4.5).
"""

from __future__ import annotations

from dataclasses import dataclass

from jobpilot.matching.scorer import MatchResult, compute_match
from jobpilot.shared.models import Job
from jobpilot.users.models import Profile

_COMPANY_PENALTY = 15  # score points removed per prior dismissal of a company


@dataclass
class RankedMatch:
    job: Job
    result: MatchResult
    degraded: bool = False

    def to_dict(self) -> dict:
        data = {"job": self.job.to_dict(), **self.result.to_dict()}
        if self.degraded:
            data["degraded"] = True
        return data


class MatchService:
    def __init__(self, ai_enabled: bool = True) -> None:
        self.ai_enabled = ai_enabled
        self._dismissed_jobs: dict[str, set[str]] = {}
        self._dismissed_companies: dict[str, dict[str, int]] = {}

    def record_feedback(self, user_id: str, job: Job, relevant: bool) -> None:
        if relevant:
            return
        self._dismissed_jobs.setdefault(user_id, set()).add(job.hash)
        companies = self._dismissed_companies.setdefault(user_id, {})
        companies[job.company] = companies.get(job.company, 0) + 1

    def _fallback_rank(self, profile: Profile, jobs: list[Job]) -> list[RankedMatch]:
        """Keyword/skill ranking used when AI matching is unavailable."""
        profile_skills = {s.lower() for s in profile.skills}
        ranked: list[RankedMatch] = []
        for job in jobs:
            overlap = sorted(profile_skills & {s.lower() for s in job.skills})
            score = min(100, len(overlap) * 20)
            result = MatchResult(
                score=score,
                explanation=(
                    "AI matching is degraded; showing keyword-based relevance. "
                    + (f"Shared skills: {', '.join(overlap)}." if overlap else "")
                ).strip(),
                matched_skills=overlap,
            )
            ranked.append(RankedMatch(job=job, result=result, degraded=True))
        ranked.sort(key=lambda m: m.result.score, reverse=True)
        return ranked

    def rank(
        self,
        profile: Profile,
        jobs: list[Job],
        user_id: str | None = None,
        limit: int | None = None,
        min_score: int = 0,
    ) -> list[RankedMatch]:
        if not self.ai_enabled:
            ranked = self._fallback_rank(profile, jobs)
            return ranked[:limit] if limit else ranked

        dismissed = self._dismissed_jobs.get(user_id or "", set())
        companies = self._dismissed_companies.get(user_id or "", {})

        ranked: list[RankedMatch] = []
        for job in jobs:
            if job.hash in dismissed:
                continue  # user said this exact job is not relevant
            result = compute_match(profile, job)
            penalty = _COMPANY_PENALTY * companies.get(job.company, 0)
            if penalty:
                result.score = max(0, result.score - penalty)
            if result.score >= min_score:
                ranked.append(RankedMatch(job=job, result=result))

        ranked.sort(key=lambda m: m.result.score, reverse=True)
        return ranked[:limit] if limit else ranked
