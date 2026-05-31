"""Alert service: saved searches, due-scheduling, and de-duplicated delivery.

Implements Requirement 8:
- save searches with a frequency,
- when due, find matching jobs and notify via a channel,
- never alert the same job twice for the same saved search (AlertSent dedup).
"""

from __future__ import annotations

import abc
from datetime import datetime, timezone

from jobpilot.alerts.models import AlertFrequency, Notification, SavedSearch
from jobpilot.catalog.search import SearchQuery, search_jobs
from jobpilot.catalog.store import JobCatalog


class NotificationChannel(abc.ABC):
    @abc.abstractmethod
    def send(self, notification: Notification) -> None: ...


class InMemoryChannel(NotificationChannel):
    """Default channel that records notifications (stands in for email/in-app)."""

    def __init__(self) -> None:
        self.sent: list[Notification] = []

    def send(self, notification: Notification) -> None:
        self.sent.append(notification)


class AlertService:
    def __init__(self, channel: NotificationChannel | None = None) -> None:
        self.channel = channel or InMemoryChannel()
        self._searches: dict[str, SavedSearch] = {}
        self._sent: dict[str, set[str]] = {}  # saved_search_id -> alerted job hashes
        self._seq = 0

    def save_search(
        self,
        user_id: str,
        name: str,
        query: SearchQuery,
        frequency: AlertFrequency = AlertFrequency.DAILY,
    ) -> SavedSearch:
        self._seq += 1
        search = SavedSearch(
            id=f"search_{self._seq}",
            user_id=user_id,
            name=name,
            query=query,
            frequency=frequency,
        )
        self._searches[search.id] = search
        self._sent[search.id] = set()
        return search

    def list_searches(self, user_id: str) -> list[SavedSearch]:
        return [s for s in self._searches.values() if s.user_id == user_id]

    def _is_due(self, search: SavedSearch, now: datetime) -> bool:
        if search.frequency is AlertFrequency.OFF:
            return False
        if search.last_run_at is None:
            return True
        elapsed_days = (now - search.last_run_at).total_seconds() / 86400.0
        return elapsed_days >= search.frequency.min_interval_days

    def run(self, catalog: JobCatalog, now: datetime | None = None) -> list[Notification]:
        """Run all due saved searches; return the notifications produced."""
        now = now or datetime.now(timezone.utc)
        jobs = catalog.all()
        notifications: list[Notification] = []

        for search in self._searches.values():
            if not self._is_due(search, now):
                continue
            result = search_jobs(jobs, _as_query(search.query))
            already = self._sent.setdefault(search.id, set())
            new_hashes = [j.hash for j in result.jobs if j.hash not in already]
            search.last_run_at = now
            if not new_hashes:
                continue
            already.update(new_hashes)
            notification = Notification(
                user_id=search.user_id,
                saved_search_id=search.id,
                saved_search_name=search.name,
                job_hashes=new_hashes,
                created_at=now,
            )
            self.channel.send(notification)
            notifications.append(notification)

        return notifications


def _as_query(query: object) -> SearchQuery:
    if isinstance(query, SearchQuery):
        return query
    if isinstance(query, dict):
        return SearchQuery(**query)
    raise TypeError("saved search query must be a SearchQuery or dict")
