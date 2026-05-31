"""Normalization: ``RawJob`` -> canonical ``Job`` (Requirement 1.2).

This is where provider-specific shapes become uniform, including:

- salary normalization to an annual base-currency figure (Requirement 10.2),
- lightweight skill extraction from the description,
- seniority and employment-type classification,
- country/remote tidy-up.

The skill/seniority logic here is deliberately simple and rule-based so the
MVP has zero dependencies; the design replaces it with an ML enricher later.
"""

from __future__ import annotations

import re
from datetime import timezone

from jobpilot.shared.models import (
    ApplyType,
    EmploymentType,
    Job,
    RawJob,
    Seniority,
)
from jobpilot.shared.money import normalize_salary

# A small, extensible skills dictionary for rule-based extraction.
_SKILL_VOCAB: tuple[str, ...] = (
    "python",
    "java",
    "javascript",
    "typescript",
    "go",
    "rust",
    "c++",
    "c#",
    "react",
    "vue",
    "angular",
    "node",
    "fastapi",
    "django",
    "flask",
    "spring",
    "postgresql",
    "mysql",
    "mongodb",
    "redis",
    "elasticsearch",
    "opensearch",
    "aws",
    "gcp",
    "azure",
    "docker",
    "kubernetes",
    "terraform",
    "sql",
    "scikit-learn",
    "tensorflow",
    "pytorch",
    "pandas",
    "spark",
    "css",
    "html",
    "graphql",
    "rest",
    "kafka",
)

_SENIORITY_RULES: tuple[tuple[Seniority, tuple[str, ...]], ...] = (
    (Seniority.INTERN, ("intern", "internship")),
    (Seniority.LEAD, ("lead", "principal", "staff", "head of", "director")),
    (Seniority.SENIOR, ("senior", "sr.", "sr ")),
    (
        Seniority.JUNIOR,
        ("junior", "jr.", "jr ", "graduate", "entry-level", "entry level"),
    ),
)

_EMPLOYMENT_MAP: dict[str, EmploymentType] = {
    "full_time": EmploymentType.FULL_TIME,
    "fulltime": EmploymentType.FULL_TIME,
    "part_time": EmploymentType.PART_TIME,
    "parttime": EmploymentType.PART_TIME,
    "contract": EmploymentType.CONTRACT,
    "contractor": EmploymentType.CONTRACT,
    "internship": EmploymentType.INTERNSHIP,
    "temporary": EmploymentType.TEMPORARY,
    "temp": EmploymentType.TEMPORARY,
}


def extract_skills(text: str) -> list[str]:
    """Return the known skills mentioned in ``text`` (order-stable, unique)."""
    if not text:
        return []
    lowered = text.lower()
    found: list[str] = []
    for skill in _SKILL_VOCAB:
        # Word-boundary match, but allow symbols like c++ / c#.
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def classify_seniority(title: str, description: str = "") -> Seniority:
    haystack = f"{title} {description}".lower()
    for level, markers in _SENIORITY_RULES:
        if any(marker in haystack for marker in markers):
            return level
    return Seniority.UNKNOWN


def classify_employment(raw_value: str | None) -> EmploymentType:
    if not raw_value:
        return EmploymentType.UNKNOWN
    return _EMPLOYMENT_MAP.get(raw_value.strip().lower(), EmploymentType.UNKNOWN)


def normalize_job(
    raw: RawJob, apply_type: ApplyType, ats_provider: str | None = None
) -> Job:
    """Convert a :class:`RawJob` into a canonical :class:`Job`."""
    description = raw.description or ""

    salary_normalized = normalize_salary(
        raw.salary_min, raw.salary_max, raw.currency, raw.salary_period
    )

    # Ensure posted_at is timezone-aware (some sources emit date-only/naive values).
    posted_at = raw.posted_at
    if posted_at is not None and posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=timezone.utc)

    return Job(
        source=raw.source,
        source_job_id=raw.source_job_id,
        title=raw.title.strip(),
        company=raw.company.strip(),
        apply_url=raw.apply_url,
        apply_type=apply_type,
        location=raw.location.strip() if raw.location else None,
        country=raw.country,
        remote=bool(raw.remote),
        salary_min=raw.salary_min,
        salary_max=raw.salary_max,
        currency=raw.currency,
        salary_normalized=salary_normalized,
        description=description,
        skills=extract_skills(f"{raw.title} {description}"),
        seniority=classify_seniority(raw.title, description),
        employment_type=classify_employment(raw.employment_type),
        ats_provider=ats_provider,
        posted_at=posted_at,
    )
