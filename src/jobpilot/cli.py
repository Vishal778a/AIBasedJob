"""Command-line entrypoint for JobPilot.

Usage::

    python -m jobpilot.cli ingest          # run an offline ingestion pass
    python -m jobpilot.cli search "python" # search the freshly-ingested catalog
    python -m jobpilot.cli serve --port 8080
"""

from __future__ import annotations

import argparse
import json
import logging

from jobpilot.api.server import build_app, create_server
from jobpilot.catalog.search import SearchQuery


def _cmd_ingest(_args: argparse.Namespace) -> int:
    app = build_app(ingest_on_start=False)
    report = app.ingest()
    print(json.dumps(report, indent=2, default=str))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    app = build_app(ingest_on_start=True)
    result = app.search(
        SearchQuery(
            q=args.query,
            remote=True if args.remote else None,
            page_size=args.limit,
        )
    )
    print(f"{result['total']} result(s) for {args.query!r}:\n")
    for job in result["results"]:
        salary = (
            f" ~${job['salary_normalized']:,.0f}/yr"
            if job.get("salary_normalized")
            else ""
        )
        remote = " [remote]" if job["remote"] else ""
        print(f"- {job['title']} @ {job['company']} ({job['location']}){salary}{remote}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    server = create_server(host=args.host, port=args.port)
    print(f"Serving on http://{args.host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="jobpilot", description="JobPilot MVP CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Run an ingestion pass").set_defaults(func=_cmd_ingest)

    p_search = sub.add_parser("search", help="Search the catalog")
    p_search.add_argument("query", help="Keywords to search for")
    p_search.add_argument("--remote", action="store_true", help="Only remote jobs")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.set_defaults(func=_cmd_search)

    p_serve = sub.add_parser("serve", help="Run the HTTP API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8080)
    p_serve.set_defaults(func=_cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
