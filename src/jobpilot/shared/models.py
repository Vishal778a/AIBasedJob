"""Canonical domain models shared across JobPilot services.

These are plain ``dataclasses`` (no third-party dependency) representing the
contract between connectors, the ingestion pipeline, the catalog, and the API.

Two job shapes exist on purpose:

- ``RawJob``  : the loosely-typed payload a connector extracts from a source.
              Fields are optional because every provider differs.
- ``Job``     : the canonical, normalized record the rest of the system uses
              (Requirement 1.2). Connectors map ``RawJob`` -> ``Job`` via the
              normalizer.
"""

from __future__ import annotations

import enum
import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


class ApplyType(str, enum.Enum):
    """How a user can apply to a job — drives the tiered apply engine (Req 6)."""

    ATS = "ats"            # Tier 1: native in-app submission (Greenhouse, Lever)
    EXTERNAL = "external"  # Tier 2: assisted autofill on an external form
    DEEPLINK = "deeplink"  # Tier 3: link out + manual status tracking

    @property
    def tier(self) -> int:
        return {"ats": 1, "external": 2, "deeplink": 3}[self.value]


class Seniority(str, enum.Enum):
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class EmploymentType(str, enum.Enum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"
    UNKNOWN = "unknown"


@dataclass
class RawJob:
    """A minimally-processed job as returned by a source connector."""

    source: str
    source_job_id: str
    title: str
    company: str
    apply_url: str
    location: str | None = None
    country: str | None = None
    remote: bool | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    salary_period: str | None = "year"
    description: str | None = None
    employment_type: str | None = None
    posted_at: datetime | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _slug(value: str | None) -> str:
    """Lowercase, collapse non-alphanumerics — used for stable dedup hashing."""
    if not value:
        return ""
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _title_key(title: str | None) -> str:
    """Normalize a title for dedup.

    The same role is often posted with cosmetic variations such as a trailing
    "(Remote)" qualifier. We strip parenthetical/bracketed segments and the
    standalone word "remote" (remote-ness is tracked separately on the job) so
    these collapse to one logical posting.
    """
    if not title:
        return ""
    without_parens = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", title)
    slugged = _slug(without_parens)
    tokens = [t for t in slugged.split() if t != "remote"]
    return " ".join(tokens)


@dataclass
class Job:
    """The canonical, normalized job record used across the system."""

    source: str
    source_job_id: str
    title: str
    company: str
    apply_url: str
    apply_type: ApplyType
    location: str | None = None
    country: str | None = None
    remote: bool = False
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    salary_normalized: float | None = None  # annual, base currency (Req 10.2)
    description: str = ""
    skills: list[str] = field(default_factory=list)
    seniority: Seniority = Seniority.UNKNOWN
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    ats_provider: str | None = None
    posted_at: datetime | None = None
    last_seen_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expired: bool = False

    @property
    def id(self) -> str:
        """Stable id scoped to the originating source."""
        return f"{self.source}:{self.source_job_id}"

    @property
    def hash(self) -> str:
        """Cross-source dedup key (Requirement 1.3).

        Built from normalized title + company + location so the same role
        posted on multiple boards collapses to one logical job.
        """
        basis = "|".join(
            (_title_key(self.title), _slug(self.company), _slug(self.location))
        )
        # blake2b is a fast, non-cryptographic-purpose digest used purely as a
        # stable dedup key (not for security).
        return hashlib.blake2b(basis.encode("utf-8"), digest_size=16).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable representation (enums -> values, dates -> ISO)."""
        data = asdict(self)
        data["apply_type"] = self.apply_type.value
        data["apply_tier"] = self.apply_type.tier
        data["seniority"] = self.seniority.value
        data["employment_type"] = self.employment_type.value
        data["id"] = self.id
        data["hash"] = self.hash
        data["posted_at"] = self.posted_at.isoformat() if self.posted_at else None
        data["last_seen_at"] = (
            self.last_seen_at.isoformat() if self.last_seen_at else None
        )
        return data
