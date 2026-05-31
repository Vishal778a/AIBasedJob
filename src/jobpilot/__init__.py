"""JobPilot — AI-powered global job search and apply portal.

This package contains the zero-dependency MVP core:

- ``shared``      : canonical domain models shared across services.
- ``connectors``  : pluggable per-source job connectors (e.g. Adzuna).
- ``ingestion``   : normalization, deduplication, and the ingestion pipeline.
- ``catalog``     : the searchable in-memory job store + query engine.
- ``api``         : a stdlib HTTP API exposing search and job detail.

The MVP intentionally relies only on the Python standard library so it runs
anywhere without network access. See ``.kiro/specs/smart-job-portal`` for the
full requirements, design, and task breakdown that this code implements.
"""

__version__ = "0.1.0"
