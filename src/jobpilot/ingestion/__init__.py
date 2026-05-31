"""Ingestion pipeline: normalize -> dedup -> index."""

from jobpilot.ingestion.dedup import Deduplicator
from jobpilot.ingestion.normalizer import normalize_job
from jobpilot.ingestion.pipeline import IngestionPipeline, IngestionReport

__all__ = [
    "Deduplicator",
    "IngestionPipeline",
    "IngestionReport",
    "normalize_job",
]
