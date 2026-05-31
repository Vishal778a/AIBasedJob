"""Search and faceted filtering over the catalog (Requirement 2).

Implements keyword relevance scoring plus filters (location, remote, salary,
seniority, employment type, recency), pagination, and per-facet counts. This is
the MVP stand-in for OpenSearch; the query contract is kept narrow so it can be
backed by a real search engine later without changing callers.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from jobpilot.shared.models import Job


@dataclass
class SearchQuery:
    q: str | None = None
    location: str | None = None
    country: str | None = None
    remote: bool | None = None
    salary_min: float | None = None  # in base currency (normalized)
    seniority: str | None = None
    employment_type: str | None = None
    posted_within_days: int | None = None
    page: int = 1
    page_size: int = 20


@dataclass
class SearchResult:
    jobs: list[Job]
    total: int
    page: int
    page_size: int
    facets: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def total_pages(self) -> int:
        if self.page_size <= 0:
            return 0
        return math.ceil(self.total / self.page_size)

    def to_dict(self) -> dict:
        return {
            "total": self.total,
            "page": self.page,
            "page_size": self.page_size,
            "total_pages": self.total_pages,
            "facets": self.facets,
            "results": [j.to_dict() for j in self.jobs],
        }


def _relevance(job: Job, terms: list[str]) -> float:
    """Simple TF-style relevance: title matches weigh more than description."""
    if not terms:
        return 0.0
    title = job.title.lower()
    company = job.company.lower()
    skills = " ".join(job.skills)
    description = job.description.lower()
    score = 0.0
    for term in terms:
        if term in title:
            score += 3.0
        if term in company:
            score += 1.5
        if term in skills:
            score += 2.0
        if term in description:
            score += 1.0
    return score


def _matches_filters(job: Job, query: SearchQuery, now: datetime) -> bool:
    if query.remote is not None and job.remote != query.remote:
        return False
    if query.location:
        loc = (job.location or "").lower()
        if query.location.lower() not in loc:
            return False
    if query.country:
        if (job.country or "").lower() != query.country.lower():
            return False
    if query.salary_min is not None:
        if job.salary_normalized is None or job.salary_normalized < query.salary_min:
            return False
    if query.seniority:
        if job.seniority.value != query.seniority.lower():
            return False
    if query.employment_type:
        if job.employment_type.value != query.employment_type.lower():
            return False
    if query.posted_within_days is not None and job.posted_at is not None:
        cutoff = now - timedelta(days=query.posted_within_days)
        if job.posted_at < cutoff:
            return False
    return True


def _build_facets(jobs: list[Job]) -> dict[str, dict[str, int]]:
    facets: dict[str, dict[str, int]] = {
        "country": {},
        "seniority": {},
        "employment_type": {},
        "remote": {},
    }
    for job in jobs:
        if job.country:
            facets["country"][job.country] = facets["country"].get(job.country, 0) + 1
        facets["seniority"][job.seniority.value] = (
            facets["seniority"].get(job.seniority.value, 0) + 1
        )
        facets["employment_type"][job.employment_type.value] = (
            facets["employment_type"].get(job.employment_type.value, 0) + 1
        )
        key = "remote" if job.remote else "onsite"
        facets["remote"][key] = facets["remote"].get(key, 0) + 1
    return facets


def search_jobs(jobs: list[Job], query: SearchQuery) -> SearchResult:
    """Filter, rank, facet, and paginate ``jobs`` for ``query``."""
    now = datetime.now(timezone.utc)
    terms = [t for t in (query.q or "").lower().split() if t]

    filtered = [j for j in jobs if not j.expired and _matches_filters(j, query, now)]

    # Facets are computed over the full filtered set, before pagination
    # (Requirement 2.4: per-facet counts).
    facets = _build_facets(filtered)

    if terms:
        scored = [(j, _relevance(j, terms)) for j in filtered]
        scored = [(j, s) for (j, s) in scored if s > 0]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        ranked = [j for j, _ in scored]
    else:
        # No query: most recent first (Requirement 2.3 fallback feed).
        ranked = sorted(
            filtered,
            key=lambda j: j.posted_at or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )

    total = len(ranked)
    page = max(query.page, 1)
    size = max(query.page_size, 1)
    start = (page - 1) * size
    page_jobs = ranked[start : start + size]

    return SearchResult(
        jobs=page_jobs,
        total=total,
        page=page,
        page_size=size,
        facets=facets,
    )
