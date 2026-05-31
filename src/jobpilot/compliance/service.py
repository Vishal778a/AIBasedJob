"""Compliance workflows: export, deletion, and source attribution.

- Source attribution (Requirement 10.1): each provider's required credit line
  is rendered with the job and preserved in exports.
- Data subject rights (Requirement 10.4): export and delete a user's data
  across the user store and the application tracker.
"""

from __future__ import annotations

from jobpilot.shared.models import Job

# Required/expected attribution per source (Requirement 10.1).
_ATTRIBUTION: dict[str, dict[str, str]] = {
    "adzuna": {"label": "Jobs data provided by Adzuna", "url": "https://www.adzuna.com/"},
    "greenhouse": {
        "label": "Sourced via Greenhouse",
        "url": "https://www.greenhouse.io/",
    },
    "lever": {"label": "Sourced via Lever", "url": "https://www.lever.co/"},
    "remotive": {"label": "Sourced via Remotive", "url": "https://remotive.com/"},
    "usajobs": {"label": "Sourced via USAJOBS", "url": "https://www.usajobs.gov/"},
    "arbeitnow": {"label": "Sourced via Arbeitnow", "url": "https://www.arbeitnow.com/"},
}


def attribution_for(job: Job) -> dict[str, str]:
    """Return the attribution ``{label, url, original}`` for a job's source."""
    base = _ATTRIBUTION.get(job.source, {"label": f"Sourced via {job.source}", "url": ""})
    return {**base, "original": job.apply_url}


class ComplianceService:
    def __init__(self, user_store, tracker=None) -> None:
        self.user_store = user_store
        self.tracker = tracker

    def export_user_data(self, user_id: str) -> dict:
        """Full export of a user's data (Requirement 10.4)."""
        data = self.user_store.export_user(user_id)
        if not data:
            return {}
        if self.tracker is not None:
            data["applications"] = [
                a.to_dict() for a in self.tracker.list_for_user(user_id)
            ]
        return data

    def delete_user_data(self, user_id: str) -> dict:
        """Erase a user's data everywhere (Requirement 10.4). Returns a summary."""
        apps_removed = 0
        if self.tracker is not None:
            apps_removed = self.tracker.delete_for_user(user_id)
        user_removed = self.user_store.delete_user(user_id)
        return {"user_removed": user_removed, "applications_removed": apps_removed}
