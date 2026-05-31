"""The ingestion pipeline: connectors -> normalize -> dedup -> index.

Design guarantees implemented here:

- A failing or rate-limited source is logged and skipped without aborting the
  run (Requirement 1.4).
- Per-source metrics (fetched, normalized, failures) are returned for
  observability (Requirement 10.5).
- Output is deduplicated across all sources before indexing (Requirement 1.3).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.base import ConnectorError, SearchParams, SourceConnector
from jobpilot.ingestion.dedup import Deduplicator
from jobpilot.ingestion.normalizer import normalize_job
from jobpilot.shared.models import Job

logger = logging.getLogger("jobpilot.ingestion")


@dataclass
class SourceResult:
    source: str
    fetched: int = 0
    normalized: int = 0
    failed: bool = False
    error: str | None = None


@dataclass
class IngestionReport:
    """Summary of an ingestion run (per-source metrics + totals)."""

    sources: list[SourceResult] = field(default_factory=list)
    total_normalized: int = 0
    duplicates_removed: int = 0
    indexed: int = 0

    @property
    def dedup_rate(self) -> float:
        if self.total_normalized == 0:
            return 0.0
        return round(self.duplicates_removed / self.total_normalized, 4)

    def as_dict(self) -> dict:
        return {
            "sources": [s.__dict__ for s in self.sources],
            "total_normalized": self.total_normalized,
            "duplicates_removed": self.duplicates_removed,
            "dedup_rate": self.dedup_rate,
            "indexed": self.indexed,
        }


class IngestionPipeline:
    def __init__(
        self,
        connectors: list[SourceConnector],
        catalog: JobCatalog,
        deduplicator: Deduplicator | None = None,
    ) -> None:
        self.connectors = connectors
        self.catalog = catalog
        self.deduplicator = deduplicator or Deduplicator()

    def run(self, params: SearchParams) -> IngestionReport:
        report = IngestionReport()
        all_jobs: list[Job] = []

        for connector in self.connectors:
            result = SourceResult(source=connector.name)
            try:
                raw_jobs = connector.fetch_normalized(params)
                result.fetched = len(raw_jobs)
                for raw in raw_jobs:
                    job = normalize_job(raw, connector.apply_type, connector.ats_provider)
                    all_jobs.append(job)
                    result.normalized += 1
            except ConnectorError as exc:
                # Isolate the failure; keep ingesting other sources.
                result.failed = True
                result.error = str(exc)
                logger.warning("Source %s failed: %s", connector.name, exc)
            except Exception as exc:  # defensive: never let one source crash all
                result.failed = True
                result.error = repr(exc)
                logger.exception("Unexpected error in source %s", connector.name)
            report.sources.append(result)

        report.total_normalized = len(all_jobs)
        unique, duplicates = self.deduplicator.dedupe(all_jobs)
        report.duplicates_removed = duplicates

        self.catalog.upsert_many(unique)
        report.indexed = len(unique)

        logger.info(
            "Ingestion complete: %s indexed, %s duplicates removed (%.1f%%)",
            report.indexed,
            report.duplicates_removed,
            report.dedup_rate * 100,
        )
        return report
