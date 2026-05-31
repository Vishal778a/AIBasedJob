"""In-memory metrics registry (Requirement 10.5).

Captures per-source ingestion metrics (fetched, normalized, failures, dedup
rate) and the application funnel (views -> saves -> applies -> outcomes). The
production system exports these to a real metrics backend; the registry's
``snapshot`` shape is what a dashboard/exporter would consume.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from jobpilot.ingestion.pipeline import IngestionReport

# Ordered funnel stages for application analytics.
FUNNEL_STAGES = ("view", "save", "apply", "interview", "offer", "rejected")


class MetricsRegistry:
    def __init__(self) -> None:
        self._counters: dict[str, float] = {}
        self._gauges: dict[str, float] = {}
        self._sources: dict[str, dict[str, float]] = {}

    def inc(self, name: str, value: float = 1.0) -> None:
        self._counters[name] = self._counters.get(name, 0.0) + value

    def gauge(self, name: str, value: float) -> None:
        self._gauges[name] = value

    def record_funnel(self, stage: str, value: float = 1.0) -> None:
        if stage not in FUNNEL_STAGES:
            raise ValueError(f"unknown funnel stage: {stage}")
        self.inc(f"funnel.{stage}", value)

    def record_ingestion(self, report: IngestionReport) -> None:
        self.gauge("ingestion.indexed", report.indexed)
        self.gauge("ingestion.duplicates_removed", report.duplicates_removed)
        self.gauge("ingestion.dedup_rate", report.dedup_rate)
        for source in report.sources:
            self._sources[source.source] = {
                "fetched": source.fetched,
                "normalized": source.normalized,
                "failed": float(source.failed),
            }
            if source.failed:
                self.inc("ingestion.source_failures")

    def conversion_rate(self, from_stage: str, to_stage: str) -> float:
        a = self._counters.get(f"funnel.{from_stage}", 0.0)
        b = self._counters.get(f"funnel.{to_stage}", 0.0)
        return round(b / a, 4) if a else 0.0

    def snapshot(self) -> dict:
        return {
            "counters": dict(self._counters),
            "gauges": dict(self._gauges),
            "sources": {k: dict(v) for k, v in self._sources.items()},
            "funnel": {
                stage: self._counters.get(f"funnel.{stage}", 0.0)
                for stage in FUNNEL_STAGES
            },
        }
