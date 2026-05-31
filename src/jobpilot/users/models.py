"""User, Profile, and Resume models (Requirement 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from jobpilot.shared.models import Seniority


@dataclass
class Experience:
    title: str
    company: str = ""
    years: float = 0.0


@dataclass
class Education:
    degree: str
    field_of_study: str = ""
    institution: str = ""


@dataclass
class Profile:
    """Structured candidate profile used for matching and applications."""

    user_id: str
    headline: str = ""
    skills: list[str] = field(default_factory=list)
    titles: list[str] = field(default_factory=list)
    years_experience: float = 0.0
    seniority: Seniority = Seniority.UNKNOWN
    experience: list[Experience] = field(default_factory=list)
    education: list[Education] = field(default_factory=list)
    # Preferences (Requirement 3.4)
    preferred_locations: list[str] = field(default_factory=list)
    remote_preference: bool = False
    min_salary: float | None = None  # normalized base currency
    locale: str = "en"

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "headline": self.headline,
            "skills": list(self.skills),
            "titles": list(self.titles),
            "years_experience": self.years_experience,
            "seniority": self.seniority.value,
            "experience": [e.__dict__ for e in self.experience],
            "education": [e.__dict__ for e in self.education],
            "preferred_locations": list(self.preferred_locations),
            "remote_preference": self.remote_preference,
            "min_salary": self.min_salary,
            "locale": self.locale,
        }

    def profile_text(self) -> str:
        """A flat text blob used by the matcher's vectorizer."""
        parts = [self.headline, " ".join(self.titles), " ".join(self.skills)]
        parts += [f"{e.title} {e.company}" for e in self.experience]
        parts += [f"{e.degree} {e.field_of_study}" for e in self.education]
        return " ".join(p for p in parts if p)


@dataclass
class Resume:
    id: str
    user_id: str
    filename: str
    raw_text: str
    parsed: dict = field(default_factory=dict)
    is_default: bool = False
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "filename": self.filename,
            "parsed": self.parsed,
            "is_default": self.is_default,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class User:
    id: str
    email: str
    password_hash: str
    auth_provider: str = "password"
    locale: str = "en"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def public_dict(self) -> dict:
        """User view without secrets."""
        return {
            "id": self.id,
            "email": self.email,
            "auth_provider": self.auth_provider,
            "locale": self.locale,
            "created_at": self.created_at.isoformat(),
        }
