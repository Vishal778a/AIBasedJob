"""A dependency-free HTTP API exposing search and job detail.

Endpoints (Requirement 2):

- ``GET /health``               liveness + catalog size.
- ``GET /jobs/search``          faceted, paginated search.
- ``GET /jobs/{hash}``          full job detail with source attribution.
- ``POST /ingest``              run an ingestion pass (offline fixtures by default).

This uses ``http.server`` so it runs anywhere with no installed packages. The
production design replaces it with FastAPI, but the routing/response contract is
intentionally simple and stable.
"""

from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from jobpilot.catalog.search import SearchQuery, search_jobs
from jobpilot.catalog.store import JobCatalog
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SearchParams, SourceConnector
from jobpilot.ingestion.pipeline import IngestionPipeline

logger = logging.getLogger("jobpilot.api")


class App:
    """Holds shared state (catalog + pipeline) for the request handlers."""

    def __init__(
        self,
        catalog: JobCatalog | None = None,
        connectors: list[SourceConnector] | None = None,
    ) -> None:
        self.catalog = catalog or JobCatalog()
        self.connectors = connectors or [AdzunaConnector(offline=True)]
        self.pipeline = IngestionPipeline(self.connectors, self.catalog)

    def ingest(self, params: SearchParams | None = None) -> dict:
        report = self.pipeline.run(params or SearchParams(country="gb"))
        return report.as_dict()

    def search(self, query: SearchQuery) -> dict:
        return search_jobs(self.catalog.all(), query).to_dict()

    def job_detail(self, job_hash: str) -> dict | None:
        job = self.catalog.get(job_hash)
        return job.to_dict() if job else None


def _first(values: dict[str, list[str]], key: str) -> str | None:
    got = values.get(key)
    return got[0] if got else None


def _as_bool(value: str | None) -> bool | None:
    if value is None:
        return None
    return value.lower() in ("1", "true", "yes", "on")


def _as_int(value: str | None) -> int | None:
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _as_float(value: str | None) -> float | None:
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def build_query(qs: dict[str, list[str]]) -> SearchQuery:
    return SearchQuery(
        q=_first(qs, "q"),
        location=_first(qs, "location"),
        country=_first(qs, "country"),
        remote=_as_bool(_first(qs, "remote")),
        salary_min=_as_float(_first(qs, "salary_min")),
        seniority=_first(qs, "seniority"),
        employment_type=_first(qs, "employment_type"),
        posted_within_days=_as_int(_first(qs, "posted_within_days")),
        page=_as_int(_first(qs, "page")) or 1,
        page_size=_as_int(_first(qs, "page_size")) or 20,
    )


def _make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "JobPilot/0.1"

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args) -> None:  # quieter test output
            logger.debug("%s - %s", self.address_string(), _args)

        def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"

            if path == "/health":
                self._send(200, {"status": "ok", "jobs_indexed": len(app.catalog)})
                return

            if path == "/jobs/search":
                qs = parse_qs(parsed.query)
                self._send(200, app.search(build_query(qs)))
                return

            if path.startswith("/jobs/"):
                job_hash = path.split("/jobs/", 1)[1]
                detail = app.job_detail(job_hash)
                if detail is None:
                    self._send(404, {"error": "job not found", "hash": job_hash})
                else:
                    self._send(200, detail)
                return

            self._send(404, {"error": "not found", "path": path})

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path == "/ingest":
                self._send(200, app.ingest())
                return
            self._send(404, {"error": "not found", "path": path})

    return Handler


def build_app(ingest_on_start: bool = True) -> App:
    """Create an App and optionally seed the catalog via offline ingestion."""
    app = App()
    if ingest_on_start:
        app.ingest()
    return app


def create_server(host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    app = build_app(ingest_on_start=True)
    handler = _make_handler(app)
    server = ThreadingHTTPServer((host, port), handler)
    logger.info("JobPilot API listening on http://%s:%s", host, port)
    return server
