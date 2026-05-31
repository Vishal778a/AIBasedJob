"""The common interface every source connector implements.

Keeping a single small interface (Requirement 1.1, 6) means the ingestion
pipeline never needs to know which provider it is talking to, and one failing
or slow source cannot block the others (Requirement 1.4 is handled by the
pipeline catching ``ConnectorError`` per source).
"""

from __future__ import annotations

import abc
import re
from collections.abc import Iterable
from dataclasses import dataclass

from jobpilot.shared.models import ApplyType, RawJob

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(text: str | None) -> str:
    """Crudely strip HTML tags and collapse whitespace (ATS feeds return HTML)."""
    if not text:
        return ""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", text)).strip()


class ConnectorError(RuntimeError):
    """Raised when a connector fails to fetch or parse data from its source."""


@dataclass(frozen=True)
class SearchParams:
    """Provider-agnostic search inputs for a fetch run."""

    what: str | None = None  # keywords
    where: str | None = None  # location text
    country: str = "gb"  # ISO-ish country code used by some providers
    max_results: int = 50
    remote_only: bool = False


class SourceConnector(abc.ABC):
    """Base class for all job source connectors."""

    #: Stable identifier stored on every job (e.g. "adzuna").
    name: str = "base"

    #: The apply mechanism this source supports (drives the apply tier).
    apply_type: ApplyType = ApplyType.DEEPLINK

    #: For ATS sources, the provider name recorded on each job (e.g. "greenhouse").
    ats_provider: str | None = None

    @abc.abstractmethod
    def fetch(self, params: SearchParams) -> Iterable[dict]:
        """Return raw provider payloads (one dict per job).

        Implementations should raise :class:`ConnectorError` on transport or
        protocol failures so the pipeline can isolate the failure.
        """

    @abc.abstractmethod
    def normalize(self, payload: dict) -> RawJob:
        """Map a single provider payload into a :class:`RawJob`."""

    def fetch_normalized(self, params: SearchParams) -> list[RawJob]:
        """Convenience: fetch then normalize, skipping unparseable records."""
        results: list[RawJob] = []
        for payload in self.fetch(params):
            try:
                results.append(self.normalize(payload))
            except (KeyError, ValueError, TypeError):
                # A single malformed record must not abort the whole source.
                continue
        return results
