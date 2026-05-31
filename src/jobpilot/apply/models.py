"""Application tracking models (Requirement 7)."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone


class ApplicationStatus(str, enum.Enum):
    SAVED = "saved"
    DRAFT = "draft"  # a Tier-1 submission was prepared but not completed
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


# Valid user-facing pipeline statuses (Requirement 7.1).
PIPELINE_STATUSES = frozenset(
    {
        ApplicationStatus.SAVED,
        ApplicationStatus.APPLIED,
        ApplicationStatus.INTERVIEWING,
        ApplicationStatus.OFFER,
        ApplicationStatus.REJECTED,
        ApplicationStatus.WITHDRAWN,
    }
)


@dataclass
class ApplicationEvent:
    status: ApplicationStatus
    note: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "note": self.note,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class Application:
    id: str
    user_id: str
    job_hash: str
    job_title: str
    company: str
    status: ApplicationStatus
    tier: int
    apply_url: str = ""
    resume_id: str | None = None
    cover_letter: str | None = None
    events: list[ApplicationEvent] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    submitted_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "job_hash": self.job_hash,
            "job_title": self.job_title,
            "company": self.company,
            "status": self.status.value,
            "tier": self.tier,
            "apply_url": self.apply_url,
            "resume_id": self.resume_id,
            "has_cover_letter": bool(self.cover_letter),
            "events": [e.to_dict() for e in self.events],
            "created_at": self.created_at.isoformat(),
            "submitted_at": self.submitted_at.isoformat() if self.submitted_at else None,
        }


@dataclass
class ApplyOutcome:
    """Result of an apply attempt across any tier."""

    tier: int
    status: str  # outcome label, e.g. "submitted", "needs_confirmation"
    application: Application | None = None
    autofill_token: str | None = None  # Tier 2 signed payload for the extension
    apply_url: str | None = None  # Tier 3 deep-link
    error: str | None = None
    message: str = ""

    def to_dict(self) -> dict:
        return {
            "tier": self.tier,
            "status": self.status,
            "application": self.application.to_dict() if self.application else None,
            "autofill_token": self.autofill_token,
            "apply_url": self.apply_url,
            "error": self.error,
            "message": self.message,
        }
