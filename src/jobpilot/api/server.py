"""A dependency-free HTTP API for JobPilot.

Exposes the full MVP surface using only ``http.server``:

Public:
    GET  /health
    GET  /jobs/search
    GET  /jobs/{hash}
    POST /ingest
    GET  /metrics

Auth:
    POST /auth/register      {email, password}
    POST /auth/login         {email, password}  -> {token}

Authenticated (Authorization: Bearer <token>):
    GET   /profile
    PUT   /profile           {headline, skills, titles, ...}
    POST  /resume            {filename, text}
    GET   /jobs/matches
    POST  /jobs/{hash}/feedback           {relevant}
    POST  /jobs/{hash}/cover-letter
    GET   /jobs/{hash}/resume-suggestions
    POST  /jobs/{hash}/apply              {confirm, email, full_name, ...}
    GET   /applications
    PATCH /applications/{id}              {status, note}
    GET   /applications/dashboard
    POST  /saved-searches    {name, query, frequency}
    GET   /saved-searches
    POST  /alerts/run
    GET   /me/export
    DELETE /me

The production design replaces this with FastAPI; the routes/response shapes are
intentionally simple and stable.
"""

from __future__ import annotations

import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from jobpilot.alerts.models import AlertFrequency
from jobpilot.alerts.service import AlertService
from jobpilot.apply.models import ApplicationStatus
from jobpilot.apply.service import ApplyService
from jobpilot.assets import generate_cover_letter, suggest_improvements
from jobpilot.catalog.search import SearchQuery, search_jobs
from jobpilot.catalog.store import JobCatalog
from jobpilot.compliance.service import ComplianceService, attribution_for
from jobpilot.connectors.adzuna import AdzunaConnector
from jobpilot.connectors.base import SearchParams, SourceConnector
from jobpilot.ingestion.pipeline import IngestionPipeline
from jobpilot.matching.service import MatchService
from jobpilot.observability.metrics import MetricsRegistry
from jobpilot.shared.models import Seniority
from jobpilot.users.models import Profile
from jobpilot.users.store import AuthError, UserStore

logger = logging.getLogger("jobpilot.api")


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class App:
    """Holds shared state (catalog, services) for the request handlers."""

    def __init__(
        self,
        catalog: JobCatalog | None = None,
        connectors: list[SourceConnector] | None = None,
    ) -> None:
        self.catalog = catalog or JobCatalog()
        self.connectors = connectors or [AdzunaConnector(offline=True)]
        self.pipeline = IngestionPipeline(self.connectors, self.catalog)
        self.users = UserStore()
        self.matcher = MatchService()
        self.applier = ApplyService()
        self.alerts = AlertService()
        self.compliance = ComplianceService(self.users, self.applier.tracker)
        self.metrics = MetricsRegistry()

    # --- ingestion / search -------------------------------------------------
    def ingest(self, params: SearchParams | None = None) -> dict:
        report = self.pipeline.run(params or SearchParams(country="gb"))
        self.metrics.record_ingestion(report)
        return report.as_dict()

    def search(self, query: SearchQuery) -> dict:
        result = search_jobs(self.catalog.all(), query)
        for _ in result.jobs:
            self.metrics.record_funnel("view")
        return result.to_dict()

    def job_detail(self, job_hash: str) -> dict:
        job = self.catalog.get(job_hash)
        if job is None:
            raise ApiError(404, "job not found")
        self.metrics.record_funnel("view")
        data = job.to_dict()
        data["attribution"] = attribution_for(job)
        return data

    def _require_job(self, job_hash: str):
        job = self.catalog.get(job_hash)
        if job is None:
            raise ApiError(404, "job not found")
        return job

    # --- auth ---------------------------------------------------------------
    def register(self, body: dict) -> dict:
        try:
            user = self.users.register(
                body.get("email", ""),
                body.get("password", ""),
                locale=body.get("locale", "en"),
            )
        except AuthError as exc:
            raise ApiError(400, str(exc)) from exc
        return user.public_dict()

    def login(self, body: dict) -> dict:
        try:
            token = self.users.authenticate(
                body.get("email", ""), body.get("password", "")
            )
        except AuthError as exc:
            raise ApiError(401, str(exc)) from exc
        return {"token": token}

    def require_user(self, token: str | None):
        user = self.users.user_for_token(token)
        if user is None:
            raise ApiError(401, "authentication required")
        return user

    # --- profile / resume ---------------------------------------------------
    def get_profile(self, user) -> dict:
        profile = self.users.get_profile(user.id)
        return profile.to_dict() if profile else {}

    def update_profile(self, user, body: dict) -> dict:
        profile = self.users.get_profile(user.id) or Profile(user_id=user.id)
        profile.headline = body.get("headline", profile.headline)
        profile.skills = body.get("skills", profile.skills)
        profile.titles = body.get("titles", profile.titles)
        profile.years_experience = body.get("years_experience", profile.years_experience)
        profile.preferred_locations = body.get(
            "preferred_locations", profile.preferred_locations
        )
        profile.remote_preference = body.get(
            "remote_preference", profile.remote_preference
        )
        profile.min_salary = body.get("min_salary", profile.min_salary)
        if body.get("seniority"):
            try:
                profile.seniority = Seniority(body["seniority"])
            except ValueError as exc:
                raise ApiError(400, "invalid seniority") from exc
        self.users.save_profile(profile)
        return profile.to_dict()

    def add_resume(self, user, body: dict) -> dict:
        text = body.get("text", "")
        if not text:
            raise ApiError(400, "resume text required")
        resume = self.users.add_resume(user.id, body.get("filename", "resume.txt"), text)
        return resume.to_dict()

    # --- matching -----------------------------------------------------------
    def matches(self, user, limit: int | None) -> dict:
        profile = self.users.get_profile(user.id)
        if profile is None:
            raise ApiError(400, "create a profile first")
        ranked = self.matcher.rank(
            profile, self.catalog.all(), user_id=user.id, limit=limit
        )
        return {"total": len(ranked), "results": [m.to_dict() for m in ranked]}

    def feedback(self, user, job_hash: str, body: dict) -> dict:
        job = self._require_job(job_hash)
        self.matcher.record_feedback(user.id, job, bool(body.get("relevant", True)))
        return {"status": "recorded"}

    # --- assets -------------------------------------------------------------
    def cover_letter(self, user, job_hash: str) -> dict:
        profile = self.users.get_profile(user.id)
        if profile is None:
            raise ApiError(400, "create a profile first")
        job = self._require_job(job_hash)
        return {"cover_letter": generate_cover_letter(profile, job)}

    def resume_suggestions(self, user, job_hash: str) -> dict:
        profile = self.users.get_profile(user.id)
        if profile is None:
            raise ApiError(400, "create a profile first")
        job = self._require_job(job_hash)
        return suggest_improvements(profile, job).to_dict()

    # --- apply / tracker ----------------------------------------------------
    def apply(self, user, job_hash: str, body: dict) -> dict:
        profile = self.users.get_profile(user.id)
        if profile is None:
            raise ApiError(400, "create a profile first")
        job = self._require_job(job_hash)
        outcome = self.applier.apply(
            user.id,
            job,
            profile,
            confirm=bool(body.get("confirm", False)),
            email=body.get("email") or user.email,
            full_name=body.get("full_name"),
            phone=body.get("phone"),
            linkedin=body.get("linkedin"),
            resume_text=body.get("resume_text"),
            cover_letter=body.get("cover_letter"),
        )
        if outcome.application and outcome.status in (
            "submitted",
            "autofill_ready",
            "deeplink",
        ):
            self.metrics.record_funnel("apply")
        return outcome.to_dict()

    def save_job(self, user, job_hash: str) -> dict:
        job = self._require_job(job_hash)
        outcome = self.applier.save_job(user.id, job)
        self.metrics.record_funnel("save")
        return outcome.to_dict()

    def list_applications(self, user) -> dict:
        apps = self.applier.tracker.list_for_user(user.id)
        return {"total": len(apps), "applications": [a.to_dict() for a in apps]}

    def update_application(self, user, app_id: str, body: dict) -> dict:
        app = self.applier.tracker.get(app_id)
        if app is None or app.user_id != user.id:
            raise ApiError(404, "application not found")
        if body.get("status"):
            try:
                status = ApplicationStatus(body["status"])
            except ValueError as exc:
                raise ApiError(400, "invalid status") from exc
            self.applier.tracker.update_status(app_id, status, body.get("note", ""))
        elif body.get("note"):
            self.applier.tracker.add_note(app_id, body["note"])
        return self.applier.tracker.get(app_id).to_dict()

    def dashboard(self, user) -> dict:
        return self.applier.tracker.dashboard(user.id)

    # --- alerts -------------------------------------------------------------
    def save_search(self, user, body: dict) -> dict:
        freq = body.get("frequency", "daily")
        try:
            frequency = AlertFrequency(freq)
        except ValueError as exc:
            raise ApiError(400, "invalid frequency") from exc
        query = SearchQuery(**(body.get("query") or {}))
        search = self.alerts.save_search(
            user.id, body.get("name", "My search"), query, frequency
        )
        return search.to_dict()

    def list_saved_searches(self, user) -> dict:
        searches = self.alerts.list_searches(user.id)
        return {"total": len(searches), "saved_searches": [s.to_dict() for s in searches]}

    def run_alerts(self) -> dict:
        notes = self.alerts.run(self.catalog)
        return {"notifications": [n.to_dict() for n in notes]}

    # --- compliance ---------------------------------------------------------
    def export_me(self, user) -> dict:
        return self.compliance.export_user_data(user.id)

    def delete_me(self, user) -> dict:
        return self.compliance.delete_user_data(user.id)

    def metrics_snapshot(self) -> dict:
        return self.metrics.snapshot()


def _q(qs, key, default=None):
    got = qs.get(key)
    return got[0] if got else default


def build_query(qs: dict) -> SearchQuery:
    def i(key, d=None):
        v = _q(qs, key)
        return int(v) if v is not None else d

    def f(key):
        v = _q(qs, key)
        return float(v) if v is not None else None

    def b(key):
        v = _q(qs, key)
        return v.lower() in ("1", "true", "yes") if v is not None else None

    return SearchQuery(
        q=_q(qs, "q"),
        location=_q(qs, "location"),
        country=_q(qs, "country"),
        remote=b("remote"),
        salary_min=f("salary_min"),
        seniority=_q(qs, "seniority"),
        employment_type=_q(qs, "employment_type"),
        posted_within_days=i("posted_within_days"),
        page=i("page", 1),
        page_size=i("page_size", 20),
    )


def _make_handler(app: App) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "JobPilot/0.2"

        # -- helpers ----------------------------------------------------------
        def _send(self, status: int, payload) -> None:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", 0) or 0)
            if not length:
                return {}
            raw = self.rfile.read(length)
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ApiError(400, "invalid JSON body") from exc
            if not isinstance(data, dict):
                raise ApiError(400, "JSON object expected")
            return data

        def _token(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                return auth[len("Bearer ") :].strip()
            return None

        def log_message(self, *_args) -> None:
            logger.debug("%s %s", self.command, self.path)

        def _dispatch(self, handler) -> None:
            try:
                status, payload = handler()
                self._send(status, payload)
            except ApiError as exc:
                self._send(exc.status, {"error": exc.message})
            except Exception as exc:  # pragma: no cover - safety net
                logger.exception("request failed")
                self._send(500, {"error": "internal error", "detail": str(exc)})

        # -- routing ----------------------------------------------------------
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            qs = parse_qs(parsed.query)
            self._dispatch(lambda: self._route_get(path, qs))

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            self._dispatch(lambda: self._route_post(path))

        def do_PUT(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            self._dispatch(lambda: self._route_put(path))

        def do_PATCH(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            self._dispatch(lambda: self._route_patch(path))

        def do_DELETE(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            self._dispatch(lambda: self._route_delete(path))

        def _user(self):
            return app.require_user(self._token())

        def _route_get(self, path, qs):
            if path == "/health":
                return 200, {"status": "ok", "jobs_indexed": len(app.catalog)}
            if path == "/metrics":
                return 200, app.metrics_snapshot()
            if path == "/jobs/search":
                return 200, app.search(build_query(qs))
            if path == "/jobs/matches":
                limit = int(_q(qs, "limit", 0)) or None
                return 200, app.matches(self._user(), limit)
            if path == "/profile":
                return 200, app.get_profile(self._user())
            if path == "/applications":
                return 200, app.list_applications(self._user())
            if path == "/applications/dashboard":
                return 200, app.dashboard(self._user())
            if path == "/saved-searches":
                return 200, app.list_saved_searches(self._user())
            if path == "/me/export":
                return 200, app.export_me(self._user())
            if path.startswith("/jobs/") and path.endswith("/resume-suggestions"):
                job_hash = path[len("/jobs/") : -len("/resume-suggestions")]
                return 200, app.resume_suggestions(self._user(), job_hash)
            if path.startswith("/jobs/"):
                return 200, app.job_detail(path[len("/jobs/") :])
            raise ApiError(404, "not found")

        def _route_post(self, path):
            if path == "/ingest":
                return 200, app.ingest()
            if path == "/auth/register":
                return 201, app.register(self._read_json())
            if path == "/auth/login":
                return 200, app.login(self._read_json())
            if path == "/resume":
                return 201, app.add_resume(self._user(), self._read_json())
            if path == "/saved-searches":
                return 201, app.save_search(self._user(), self._read_json())
            if path == "/alerts/run":
                return 200, app.run_alerts()
            if path.endswith("/feedback") and path.startswith("/jobs/"):
                job_hash = path[len("/jobs/") : -len("/feedback")]
                return 200, app.feedback(self._user(), job_hash, self._read_json())
            if path.endswith("/cover-letter") and path.startswith("/jobs/"):
                job_hash = path[len("/jobs/") : -len("/cover-letter")]
                return 200, app.cover_letter(self._user(), job_hash)
            if path.endswith("/apply") and path.startswith("/jobs/"):
                job_hash = path[len("/jobs/") : -len("/apply")]
                return 200, app.apply(self._user(), job_hash, self._read_json())
            if path.endswith("/save") and path.startswith("/jobs/"):
                job_hash = path[len("/jobs/") : -len("/save")]
                return 200, app.save_job(self._user(), job_hash)
            raise ApiError(404, "not found")

        def _route_put(self, path):
            if path == "/profile":
                return 200, app.update_profile(self._user(), self._read_json())
            raise ApiError(404, "not found")

        def _route_patch(self, path):
            if path.startswith("/applications/"):
                app_id = path[len("/applications/") :]
                return 200, app.update_application(
                    self._user(), app_id, self._read_json()
                )
            raise ApiError(404, "not found")

        def _route_delete(self, path):
            if path == "/me":
                return 200, app.delete_me(self._user())
            raise ApiError(404, "not found")

    return Handler


def build_app(
    ingest_on_start: bool = True,
    connectors: list[SourceConnector] | None = None,
) -> App:
    app = App(connectors=connectors)
    if ingest_on_start:
        app.ingest()
    return app


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    connectors: list[SourceConnector] | None = None,
) -> ThreadingHTTPServer:
    app = build_app(ingest_on_start=True, connectors=connectors)
    server = ThreadingHTTPServer((host, port), _make_handler(app))
    logger.info("JobPilot API listening on http://%s:%s", host, port)
    return server
