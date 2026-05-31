"""Remotive connector — remote jobs (Tier 3 deep-link).

Remotive exposes a public API at ``https://remotive.com/api/remote-jobs``
returning ``{"jobs": [...]}``. All jobs are remote.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path

from jobpilot.connectors.base import (
    ConnectorError,
    SearchParams,
    SourceConnector,
    strip_html,
)
from jobpilot.shared.models import ApplyType, RawJob

Transport = Callable[[str], bytes]
_FIXTURE = Path(__file__).parent / "fixtures" / "remotive_sample.json"


def _fixture_transport(_url: str) -> bytes:
    return _FIXTURE.read_bytes()


def _urllib_transport(url: str) -> bytes:  # pragma: no cover - network path
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:
        raise ConnectorError(f"Remotive request failed: {exc}") from exc


class RemotiveConnector(SourceConnector):
    name = "remotive"
    apply_type = ApplyType.DEEPLINK

    BASE_URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, transport: Transport | None = None, offline: bool = False) -> None:
        self._transport = transport or (
            _fixture_transport if offline else _urllib_transport
        )

    def fetch(self, _params: SearchParams) -> Iterable[dict]:
        try:
            data = json.loads(self._transport(self.BASE_URL))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Remotive invalid JSON: {exc}") from exc
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            raise ConnectorError("Remotive response missing a 'jobs' list")
        yield from jobs

    def normalize(self, payload: dict) -> RawJob:
        posted_at = None
        pub = payload.get("publication_date")
        if pub:
            try:
                posted_at = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None
        return RawJob(
            source=self.name,
            source_job_id=str(payload["id"]),
            title=payload["title"],
            company=payload.get("company_name", "Unknown"),
            apply_url=payload.get("url", ""),
            location=payload.get("candidate_required_location") or "Remote",
            remote=True,
            description=strip_html(payload.get("description", "")),
            employment_type=payload.get("job_type"),
            posted_at=posted_at,
            extra={"category": payload.get("category")},
        )
