"""Application tracker: the single source of truth across apply tiers (Req 7)."""

from __future__ import annotations

from datetime import datetime, timezone

from jobpilot.apply.models import Application, ApplicationEvent, ApplicationStatus
from jobpilot.shared.models import Job


class ApplicationTracker:
    def __init__(self) -> None:
        self._apps: dict[str, Application] = {}
        self._seq = 0

    def _next_id(self) -> str:
        self._seq += 1
        return f"app_{self._seq}"

    def create(
        self,
        user_id: str,
        job: Job,
        status: ApplicationStatus,
        tier: int,
        *,
        resume_id: str | None = None,
        cover_letter: str | None = None,
        note: str = "",
    ) -> Application:
        app = Application(
            id=self._next_id(),
            user_id=user_id,
            job_hash=job.hash,
            job_title=job.title,
            company=job.company,
            status=status,
            tier=tier,
            apply_url=job.apply_url,
            resume_id=resume_id,
            cover_letter=cover_letter,
        )
        if status in (ApplicationStatus.APPLIED, ApplicationStatus.DRAFT):
            app.submitted_at = (
                datetime.now(timezone.utc)
                if status is ApplicationStatus.APPLIED
                else None
            )
        app.events.append(ApplicationEvent(status=status, note=note))
        self._apps[app.id] = app
        return app

    def get(self, application_id: str) -> Application | None:
        return self._apps.get(application_id)

    def list_for_user(self, user_id: str) -> list[Application]:
        return [a for a in self._apps.values() if a.user_id == user_id]

    def find_by_job(self, user_id: str, job_hash: str) -> Application | None:
        for app in self._apps.values():
            if app.user_id == user_id and app.job_hash == job_hash:
                return app
        return None

    def update_status(
        self, application_id: str, status: ApplicationStatus, note: str = ""
    ) -> Application:
        app = self._apps.get(application_id)
        if app is None:
            raise KeyError("unknown application")
        app.status = status
        if status is ApplicationStatus.APPLIED and app.submitted_at is None:
            app.submitted_at = datetime.now(timezone.utc)
        app.events.append(ApplicationEvent(status=status, note=note))
        return app

    def add_note(self, application_id: str, note: str) -> Application:
        app = self._apps.get(application_id)
        if app is None:
            raise KeyError("unknown application")
        app.events.append(ApplicationEvent(status=app.status, note=note))
        return app

    def dashboard(self, user_id: str) -> dict[str, int]:
        """Counts by status for the user's pipeline (Requirement 7.4)."""
        counts = {status.value: 0 for status in ApplicationStatus}
        for app in self.list_for_user(user_id):
            counts[app.status.value] += 1
        counts["total"] = len(self.list_for_user(user_id))
        return counts

    def delete_for_user(self, user_id: str) -> int:
        """Remove all applications for a user (compliance). Returns count removed."""
        ids = [aid for aid, a in self._apps.items() if a.user_id == user_id]
        for aid in ids:
            self._apps.pop(aid, None)
        return len(ids)
