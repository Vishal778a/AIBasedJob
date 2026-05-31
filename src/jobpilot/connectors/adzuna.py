"""Adzuna source connector.

Adzuna aggregates listings across 50+ countries and exposes a documented JSON
search API (https://developer.adzuna.com/). It is our global breadth backbone
for the MVP. Applications happen on the originating site, so jobs are Tier 3
(deep-link) by default.

Network note: this sandbox has no outbound internet, and unit tests must not
depend on a live API. The connector therefore takes an injectable ``transport``
callable. The default transport uses ``urllib`` for real deployments; tests and
offline runs inject a transport that returns recorded fixtures.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path

from jobpilot.connectors.base import ConnectorError, SearchParams, SourceConnector
from jobpilot.shared.models import ApplyType, RawJob

Transport = Callable[[str], bytes]

# Adzuna reports salaries in each country's local currency; map the common ones.
_COUNTRY_CURRENCY: dict[str, str] = {
    "gb": "GBP",
    "us": "USD",
    "ca": "CAD",
    "au": "AUD",
    "de": "EUR",
    "fr": "EUR",
    "es": "EUR",
    "it": "EUR",
    "nl": "EUR",
    "pl": "PLN",
    "in": "INR",
    "sg": "SGD",
    "br": "BRL",
    "za": "ZAR",
}

_FIXTURE = Path(__file__).parent / "fixtures" / "adzuna_sample.json"


def _urllib_transport(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:  # noqa: S310
            return resp.read()
    except Exception as exc:  # pragma: no cover - network path
        raise ConnectorError(f"Adzuna request failed: {exc}") from exc


def _fixture_transport(_url: str) -> bytes:
    """Offline transport returning the recorded sample payload."""
    return _FIXTURE.read_bytes()


class AdzunaConnector(SourceConnector):
    name = "adzuna"
    apply_type = ApplyType.DEEPLINK

    BASE_URL = "https://api.adzuna.com/v1/api/jobs"

    def __init__(
        self,
        app_id: str | None = None,
        app_key: str | None = None,
        transport: Transport | None = None,
        offline: bool = False,
    ) -> None:
        self.app_id = app_id or os.environ.get("ADZUNA_APP_ID", "")
        self.app_key = app_key or os.environ.get("ADZUNA_APP_KEY", "")
        if transport is not None:
            self._transport = transport
        elif offline or not (self.app_id and self.app_key):
            # Fall back to fixtures when credentials are absent (e.g. CI/offline).
            self._transport = _fixture_transport
        else:
            self._transport = _urllib_transport

    def build_url(self, params: SearchParams, page: int = 1) -> str:
        query = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "results_per_page": min(params.max_results, 50),
            "content-type": "application/json",
        }
        if params.what:
            query["what"] = params.what
        if params.where:
            query["where"] = params.where
        country = (params.country or "gb").lower()
        return (
            f"{self.BASE_URL}/{country}/search/{page}?"
            + urllib.parse.urlencode(query)
        )

    def fetch(self, params: SearchParams) -> Iterable[dict]:
        url = self.build_url(params)
        raw = self._transport(url)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConnectorError(f"Adzuna returned invalid JSON: {exc}") from exc
        results = data.get("results")
        if results is None or not isinstance(results, list):
            raise ConnectorError("Adzuna response missing a 'results' list")
        country = (params.country or "gb").lower()
        for item in results:
            # Stash the country so normalize() can infer the currency.
            item.setdefault("_country", country)
            yield item

    def normalize(self, payload: dict) -> RawJob:
        country = (payload.get("_country") or "gb").lower()
        location = payload.get("location") or {}
        company = payload.get("company") or {}

        posted_at = None
        created = payload.get("created")
        if created:
            try:
                posted_at = datetime.fromisoformat(created.replace("Z", "+00:00"))
            except ValueError:
                posted_at = None

        return RawJob(
            source=self.name,
            source_job_id=str(payload["id"]),
            title=payload["title"],
            company=company.get("display_name", "Unknown"),
            apply_url=payload.get("redirect_url", ""),
            location=location.get("display_name"),
            country=country.upper(),
            remote=_looks_remote(payload),
            salary_min=_as_float(payload.get("salary_min")),
            salary_max=_as_float(payload.get("salary_max")),
            currency=_COUNTRY_CURRENCY.get(country, "USD"),
            salary_period="year",
            description=payload.get("description", ""),
            employment_type=payload.get("contract_time"),
            posted_at=posted_at,
            extra={"category": (payload.get("category") or {}).get("label")},
        )


def _as_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _looks_remote(payload: dict) -> bool:
    haystack = " ".join(
        str(payload.get(k, "")) for k in ("title", "description")
    ).lower()
    return "remote" in haystack or "work from home" in haystack
