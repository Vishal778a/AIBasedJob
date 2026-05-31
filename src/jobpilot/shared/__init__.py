"""Shared domain models for JobPilot."""

from jobpilot.shared.models import (
    ApplyType,
    EmploymentType,
    Job,
    RawJob,
    Seniority,
)
from jobpilot.shared.money import (
    SUPPORTED_CURRENCIES,
    normalize_salary,
    to_base_currency,
)

__all__ = [
    "ApplyType",
    "EmploymentType",
    "Job",
    "RawJob",
    "Seniority",
    "SUPPORTED_CURRENCIES",
    "normalize_salary",
    "to_base_currency",
]
