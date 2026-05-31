"""Models for saved searches and alerts (Requirement 8)."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime

from jobpilot.catalog.search import SearchQuery


class AlertFrequency(str, enum.Enum):
    OFF = "off"
    IMMEDIATE = "immediate"
    DAILY = "daily"
    WEEKLY = "weekly"

    @property
    def min_interval_days(self) -> float:
        return {"immediate": 0.0, "daily": 1.0, "weekly": 7.0, "off": float("inf")}[
            self.value
        ]


@dataclass
class SavedSearch:
    id: str
    user_id: str
    name: str
    query: SearchQuery
    frequency: AlertFrequency = AlertFrequency.DAILY
    last_run_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "query": self.query.__dict__,
            "frequency": self.frequency.value,
            "last_run_at": self.last_run_at.isoformat() if self.last_run_at else None,
        }


@dataclass
class Notification:
    user_id: str
    saved_search_id: str
    saved_search_name: str
    job_hashes: list[str] = field(default_factory=list)
    created_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "saved_search_id": self.saved_search_id,
            "saved_search_name": self.saved_search_name,
            "job_count": len(self.job_hashes),
            "job_hashes": self.job_hashes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
