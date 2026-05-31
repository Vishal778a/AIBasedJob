"""Lever ATS connector (Tier 1 — native in-app apply).

Lever exposes a public postings API per company:
``https://api.lever.co/v0/postings/{company}?mode=json`` which returns a JSON
list of postings. As an employer ATS source, applications are Tier 1
(``ApplyType.ATS``).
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

_FIXTURE = Path(__file__).parent / "fixtures" / "lever_sample.json"


def _fixture_transport(_url: str) -> bytes:
    return _FIXTURE.read_bytes()


def _urllib_transport(url: str) -> bytes:  # pragma: no cover - network path
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:
        raise ConnectorError(f"Lever request failed: {exc}") from exc


class LeverConnector(SourceConnector):
    name = "lever"
    apply_type = ApplyType.ATS
    ats_provider = "lever"

    BASE_URL = "https://api.lever.co/v0/postings"

    def __init__(
        self,
        company: str = "demo",
        company_name: str | None = None,
        transport: Transport | None = None,
        offline: bool = False,
    ) -> None:
        self.company = company
        self.company_name = company_name or company.title()
        if transport is not None:
            self._transport = transport
        elif offline:
            self._transport = _fixture_transport
        else:
            self._transport = _urllib_transport

    def fetch(self, _params: SearchParams) -> Iterable[dict]:
        url = f"{self.BASE_URL}/{self.company}?mode=json"
        try:
            data = json.loads(self._transport(url))
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Lever invalid JSON: {exc}") from exc
        if not isinstance(data, list):
            raise ConnectorError("Lever response must be a JSON list")
        yield from data

    def normalize(self, payload: dict) -> RawJob:
        categories = payload.get("categories") or {}
        location = categories.get("location")
        posted_at = None
        created = payload.get("createdAt")
        if isinstance(created, (int, float)):
            posted_at = datetime.fromtimestamp(created / 1000, tz=timezone.utc)
        commitment = (categories.get("commitment") or "").lower()
        employment = "full_time" if "full" in commitment else commitment or None
        return RawJob(
            source=self.name,
            source_job_id=str(payload["id"]),
            title=payload["text"],
            company=self.company_name,
            apply_url=payload.get("hostedUrl", ""),
            location=location,
            remote="remote" in (location or "").lower(),
            description=payload.get("descriptionPlain", ""),
            employment_type=employment,
            posted_at=posted_at,
            extra={"ats": "lever", "team": categories.get("team")},
        )
