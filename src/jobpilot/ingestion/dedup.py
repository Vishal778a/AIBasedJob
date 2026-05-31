"""Deduplication across sources (Requirement 1.3).

The same role frequently appears on several boards. We collapse jobs that share
a normalized ``hash`` (title + company + location) into one logical posting,
keeping the *best* representative according to a clear precedence:

1. Best apply path wins  (ATS > external > deeplink) — Tier 1 is most valuable.
2. Then the record with more complete salary data.
3. Then the most recently posted.

The loser sources are retained on ``Job`` only implicitly; the pipeline reports
how many duplicates were merged for observability (Requirement 10.5).
"""

from __future__ import annotations

from datetime import datetime, timezone

from jobpilot.shared.models import Job


def _salary_completeness(job: Job) -> int:
    return sum(1 for v in (job.salary_min, job.salary_max) if v)


def _posted_sort_key(job: Job) -> datetime:
    return job.posted_at or datetime.min.replace(tzinfo=timezone.utc)


def _is_better(candidate: Job, incumbent: Job) -> bool:
    """Return True if ``candidate`` should replace ``incumbent``."""
    # 1. Lower apply tier number is better (ATS=1 beats deeplink=3).
    if candidate.apply_type.tier != incumbent.apply_type.tier:
        return candidate.apply_type.tier < incumbent.apply_type.tier
    # 2. More complete salary data.
    cand_salary = _salary_completeness(candidate)
    inc_salary = _salary_completeness(incumbent)
    if cand_salary != inc_salary:
        return cand_salary > inc_salary
    # 3. More recently posted.
    return _posted_sort_key(candidate) > _posted_sort_key(incumbent)


class Deduplicator:
    """Collapses duplicate jobs by their normalized hash."""

    def dedupe(self, jobs: list[Job]) -> tuple[list[Job], int]:
        """Return ``(unique_jobs, duplicates_removed)``.

        Insertion order of first-seen hashes is preserved for stable output.
        Remote-ness is OR'd across duplicates so it is never lost just because
        another source's record (with richer salary or a newer date) wins.
        """
        best_by_hash: dict[str, Job] = {}
        order: list[str] = []
        remote_seen: dict[str, bool] = {}
        duplicates = 0

        for job in jobs:
            key = job.hash
            remote_seen[key] = remote_seen.get(key, False) or job.remote
            existing = best_by_hash.get(key)
            if existing is None:
                best_by_hash[key] = job
                order.append(key)
            else:
                duplicates += 1
                if _is_better(job, existing):
                    best_by_hash[key] = job

        unique = []
        for h in order:
            job = best_by_hash[h]
            job.remote = remote_seen[h]
            unique.append(job)
        return unique, duplicates
