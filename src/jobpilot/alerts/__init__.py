"""Saved searches and job alerts (Requirement 8)."""

from jobpilot.alerts.models import AlertFrequency, Notification, SavedSearch
from jobpilot.alerts.service import AlertService, InMemoryChannel

__all__ = [
    "AlertFrequency",
    "AlertService",
    "InMemoryChannel",
    "Notification",
    "SavedSearch",
]
