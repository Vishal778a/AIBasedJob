"""Greenhouse ATS connector (Tier 1 — native in-app apply).

Greenhouse exposes a public per-company job board API:
``https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true``.
Because these jobs are sourced directly from the employer's ATS, applications
can be submitted natively from within JobPilot (``ApplyType.ATS``), which is the
highest-value apply path.

Network note: like the Adzuna connector, this takes an injectable transport so
it runs offline against recorded fixtures.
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

_FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_sample.json"


def _fixture_transport(_url: str) -> bytes:
    return _FIXTURE.read_bytes()


def _urllib_transport(url: str) -> bytes:  # pragma: no cover - network path
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:
        raise ConnectorError(f"Greenhouse request failed: {exc}") from exc


class GreenhouseConnector(SourceConnector):
    name = "greenhouse"
    apply_type = ApplyType.ATS
    ats_provider = "greenhouse"

    BASE_URL = "https://boards-api.greenhouse.io/v1/boards"

    def __init__(
        self,
        board: str = "demo",
        company_name: str | None = None,
        transport: Transport | None = None,
        offline: bool = False,
    ) -> None:
        self.board = board
        self.company_name = company_name or board.title()
        if transport is not None:
            self._transport = transport
        elif offline:
            self._transport = _fixture_transport
        else:
            self._transport = _urllib_transport

    def fetch(self, _params: SearchParams) -> Iterable[dict]:
        url = f"{self.BASE_URL}/{self.board}/jobs?content=true"
        try:
            data = json.loads(self._transport(url))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Greenhouse invalid JSON: {exc}") from exc
        jobs = data.get("jobs")
        if not isinstance(jobs, list):
            raise ConnectorError("Greenhouse response missing a 'jobs' list")
        yield from jobs

    def normalize(self, payload: dict) -> RawJob:
        location = (payload.get("location") or {}).get("name")
        posted_at = None
        updated = payload.get("updated_at")
        if updated:
            try:
                posted_at = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None
        return RawJob(
            source=self.name,
            source_job_id=str(payload["id"]),
            title=payload["title"],
            company=payload.get("company_name") or self.company_name,
            apply_url=payload.get("absolute_url", ""),
            location=location,
            remote="remote" in (location or "").lower(),
            description=strip_html(payload.get("content", "")),
            employment_type="full_time",
            posted_at=posted_at,
            extra={"ats": "greenhouse", "board": self.board},
        )
