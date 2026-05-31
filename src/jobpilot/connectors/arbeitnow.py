"""Arbeitnow connector — Europe/remote, ATS-backed (Tier 2 assisted apply).

Arbeitnow exposes ``https://www.arbeitnow.com/api/job-board-api`` returning
``{"data": [...]}``. Because postings originate from employer ATS systems, we
treat them as Tier 2 (external assisted apply).
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime, timezone
from pathlib import Path

from jobpilot.connectors.base import ConnectorError, SearchParams, SourceConnector
from jobpilot.shared.models import ApplyType, RawJob

Transport = Callable[[str], bytes]
_FIXTURE = Path(__file__).parent / "fixtures" / "arbeitnow_sample.json"


def _fixture_transport(_url: str) -> bytes:
    return _FIXTURE.read_bytes()


def _urllib_transport(url: str) -> bytes:  # pragma: no cover - network path
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:
        raise ConnectorError(f"Arbeitnow request failed: {exc}") from exc


class ArbeitnowConnector(SourceConnector):
    name = "arbeitnow"
    apply_type = ApplyType.EXTERNAL

    BASE_URL = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, transport: Transport | None = None, offline: bool = False) -> None:
        self._transport = transport or (
            _fixture_transport if offline else _urllib_transport
        )

    def fetch(self, _params: SearchParams) -> Iterable[dict]:
        try:
            data = json.loads(self._transport(self.BASE_URL))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Arbeitnow invalid JSON: {exc}") from exc
        rows = data.get("data")
        if not isinstance(rows, list):
            raise ConnectorError("Arbeitnow response missing a 'data' list")
        yield from rows

    def normalize(self, payload: dict) -> RawJob:
        posted_at = None
        created = payload.get("created_at")
        if isinstance(created, (int, float)):
            posted_at = datetime.fromtimestamp(created, tz=timezone.utc)
        job_types = payload.get("job_types") or []
        return RawJob(
            source=self.name,
            source_job_id=str(payload.get("slug")),
            title=payload["title"],
            company=payload.get("company_name", "Unknown"),
            apply_url=payload.get("url", ""),
            location=payload.get("location"),
            remote=bool(payload.get("remote")),
            description=payload.get("description", ""),
            employment_type=job_types[0] if job_types else None,
            posted_at=posted_at,
            extra={"tags": payload.get("tags")},
        )
