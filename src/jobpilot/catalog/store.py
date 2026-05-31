"""The job catalog: system-of-record for normalized jobs.

For the MVP this is an in-memory store keyed by the canonical dedup hash, which
mirrors how the production Postgres + OpenSearch layer behaves: upsert by hash,
refresh ``last_seen_at``, and expire stale postings (Requirement 1.6).

Swapping this for a real database is a contained change because callers only
use ``upsert_many`` / ``all`` / ``get``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from jobpilot.shared.models import Job


class JobCatalog:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}

    def upsert(self, job: Job) -> None:
        """Insert or refresh a job, keyed by its dedup hash."""
        existing = self._jobs.get(job.hash)
        if existing is not None:
            # Refresh the freshness marker; keep the richer record.
            job.last_seen_at = datetime.now(timezone.utc)
            job.expired = False
        self._jobs[job.hash] = job

    def upsert_many(self, jobs: list[Job]) -> None:
        for job in jobs:
            self.upsert(job)

    def get(self, job_hash: str) -> Job | None:
        return self._jobs.get(job_hash)

    def all(self, include_expired: bool = False) -> list[Job]:
        jobs = list(self._jobs.values())
        if include_expired:
            return jobs
        return [j for j in jobs if not j.expired]

    def __len__(self) -> int:
        return len(self._jobs)

    def expire_stale(self, max_age: timedelta) -> int:
        """Mark jobs not seen within ``max_age`` as expired (Requirement 1.6).

        Returns the number of jobs newly expired.
        """
        cutoff = datetime.now(timezone.utc) - max_age
        expired = 0
        for job in self._jobs.values():
            if not job.expired and job.last_seen_at < cutoff:
                job.expired = True
                expired += 1
        return expired
