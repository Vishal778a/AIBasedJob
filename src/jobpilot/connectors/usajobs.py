"""USAJOBS connector — US federal jobs (Tier 3 deep-link).

USAJOBS exposes ``https://data.usajobs.gov/api/search`` returning a nested
``SearchResult.SearchResultItems[].MatchedObjectDescriptor`` structure.
Salaries are in USD.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path

from jobpilot.connectors.base import ConnectorError, SearchParams, SourceConnector
from jobpilot.shared.models import ApplyType, RawJob

Transport = Callable[[str], bytes]
_FIXTURE = Path(__file__).parent / "fixtures" / "usajobs_sample.json"


def _fixture_transport(_url: str) -> bytes:
    return _FIXTURE.read_bytes()


def _urllib_transport(url: str) -> bytes:  # pragma: no cover - network path
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:
        raise ConnectorError(f"USAJOBS request failed: {exc}") from exc


def _as_float(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


class USAJobsConnector(SourceConnector):
    name = "usajobs"
    apply_type = ApplyType.DEEPLINK

    BASE_URL = "https://data.usajobs.gov/api/search"

    def __init__(self, transport: Transport | None = None, offline: bool = False) -> None:
        self._transport = transport or (
            _fixture_transport if offline else _urllib_transport
        )

    def fetch(self, _params: SearchParams) -> Iterable[dict]:
        try:
            data = json.loads(self._transport(self.BASE_URL))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"USAJOBS invalid JSON: {exc}") from exc
        items = (data.get("SearchResult") or {}).get("SearchResultItems")
        if not isinstance(items, list):
            raise ConnectorError("USAJOBS response missing SearchResultItems")
        yield from items

    def normalize(self, payload: dict) -> RawJob:
        d = payload.get("MatchedObjectDescriptor") or {}
        remuneration = (d.get("PositionRemuneration") or [{}])[0]
        details = (d.get("UserArea") or {}).get("Details") or {}
        posted_at = None
        start = d.get("PublicationStartDate")
        if start:
            try:
                posted_at = datetime.fromisoformat(start)
            except ValueError:
                posted_at = None
        return RawJob(
            source=self.name,
            source_job_id=str(d.get("PositionID") or payload.get("MatchedObjectId")),
            title=d.get("PositionTitle", ""),
            company=d.get("OrganizationName", "US Federal Government"),
            apply_url=d.get("PositionURI", ""),
            location=d.get("PositionLocationDisplay"),
            country="US",
            salary_min=_as_float(remuneration.get("MinimumRange")),
            salary_max=_as_float(remuneration.get("MaximumRange")),
            currency="USD",
            description=details.get("JobSummary", ""),
            employment_type="full_time",
            posted_at=posted_at,
        )
