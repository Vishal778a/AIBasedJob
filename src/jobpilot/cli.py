"""Command-line entrypoint for JobPilot.

Usage::

    python -m jobpilot.cli ingest            # multi-source offline ingestion
    python -m jobpilot.cli search "python"   # search the catalog
    python -m jobpilot.cli serve --port 8080 # run the HTTP API
    python -m jobpilot.cli demo              # full end-to-end walkthrough
"""

from __future__ import annotations

import argparse
import json
import logging

from jobpilot.api.server import build_app, create_server
from jobpilot.catalog.search import SearchQuery
from jobpilot.connectors import build_all_offline_connectors
from jobpilot.shared.models import Seniority
from jobpilot.users.models import Profile


def _app_all_sources(ingest: bool = True):
    return build_app(ingest_on_start=ingest, connectors=build_all_offline_connectors())


def _cmd_ingest(_args: argparse.Namespace) -> int:
    app = build_app(ingest_on_start=False, connectors=build_all_offline_connectors())
    print(json.dumps(app.ingest(), indent=2, default=str))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    app = _app_all_sources()
    result = app.search(
        SearchQuery(
            q=args.query, remote=True if args.remote else None, page_size=args.limit
        )
    )
    print(f"{result['total']} result(s) for {args.query!r}:\n")
    for job in result["results"]:
        salary = (
            f" ~${job['salary_normalized']:,.0f}/yr"
            if job.get("salary_normalized")
            else ""
        )
        tier = job["apply_tier"]
        remote = " [remote]" if job["remote"] else ""
        print(
            f"- [{job['source']}] {job['title']} @ {job['company']} "
            f"({job['location']}){salary}{remote}  apply-tier={tier}"
        )
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    server = create_server(
        host=args.host, port=args.port, connectors=build_all_offline_connectors()
    )
    print(f"Serving on http://{args.host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    return 0


def _cmd_demo(_args: argparse.Namespace) -> int:
    """Run a scripted end-to-end scenario across all features."""
    app = _app_all_sources()
    print(
        f"1. Ingested {len(app.catalog)} jobs from " f"{len(app.connectors)} sources.\n"
    )

    user = app.users.register("demo@example.com", "password123")
    token = app.users.authenticate("demo@example.com", "password123")
    print(f"2. Registered + logged in as {user.email} (session ok: {bool(token)}).")

    profile = Profile(
        user_id=user.id,
        headline="Senior Python Engineer",
        skills=["python", "fastapi", "postgresql", "aws", "docker"],
        titles=["Senior Python Engineer"],
        years_experience=8,
        seniority=Seniority.SENIOR,
        remote_preference=True,
        min_salary=90000,
    )
    app.users.save_profile(profile)
    print("3. Saved profile (Senior Python Engineer, remote, $90k+).\n")

    ranked = app.matcher.rank(profile, app.catalog.all(), user_id=user.id, limit=5)
    print("4. Top matches:")
    for m in ranked:
        app.metrics.record_funnel("view")
        print(
            f"   {m.result.score:3d}%  {m.job.title} @ {m.job.company} "
            f"(tier {m.job.apply_type.tier})"
        )
        print(f"        {m.result.explanation}")
    print()

    top = ranked[0].job
    from jobpilot.assets import generate_cover_letter

    letter = generate_cover_letter(profile, top)
    print(f"5. Cover letter for '{top.title}' (first line): {letter.splitlines()[0]}\n")

    outcome = app.applier.apply(
        user.id, top, profile, confirm=True, email=user.email, full_name="Demo User"
    )
    app.metrics.record_funnel("apply")
    print(f"6. Applied to top match -> tier {outcome.tier}, status '{outcome.status}'.")
    print(f"   Dashboard: {app.applier.tracker.dashboard(user.id)}\n")

    app.alerts.save_search(user.id, "python remote", SearchQuery(q="python", remote=True))
    notes = app.alerts.run(app.catalog)
    total_new = sum(len(n.job_hashes) for n in notes)
    print(f"7. Saved a search and ran alerts -> {total_new} new job(s) notified.\n")

    print("8. Metrics snapshot:")
    print(json.dumps(app.metrics.snapshot()["funnel"], indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s"
    )
    parser = argparse.ArgumentParser(prog="jobpilot", description="JobPilot MVP CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Run a multi-source ingestion pass").set_defaults(
        func=_cmd_ingest
    )

    p_search = sub.add_parser("search", help="Search the catalog")
    p_search.add_argument("query", help="Keywords to search for")
    p_search.add_argument("--remote", action="store_true", help="Only remote jobs")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.set_defaults(func=_cmd_search)

    p_serve = sub.add_parser("serve", help="Run the HTTP API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.set_defaults(func=_cmd_serve)

    sub.add_parser("demo", help="Run an end-to-end walkthrough").set_defaults(
        func=_cmd_demo
    )

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
