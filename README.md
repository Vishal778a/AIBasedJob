# JobPilot

AI-powered global job search and apply portal. JobPilot aggregates jobs from
many sources worldwide into one normalized feed, ranks them against a user's
profile, and helps the user apply through a tiered apply engine.

This repository currently contains the **Phase 1 MVP core**: a fully working,
**zero-dependency** (Python standard library only) ingestion + search engine.
It runs anywhere with no installed packages and no network access, using
recorded fixtures, so the core logic is easy to run, test, and review.

> Full product requirements, architecture, and the phased task plan live in
> [`.kiro/specs/smart-job-portal`](.kiro/specs/smart-job-portal).

## What's implemented

| Capability | Status | Where |
|------------|--------|-------|
| Canonical `Job` model + dedup hashing | ✅ | `src/jobpilot/shared/models.py` |
| Currency / salary normalization | ✅ | `src/jobpilot/shared/money.py` |
| Pluggable source connector interface | ✅ | `src/jobpilot/connectors/base.py` |
| Adzuna connector (offline fixtures + live mode) | ✅ | `src/jobpilot/connectors/adzuna.py` |
| Normalizer (skills, seniority, employment) | ✅ | `src/jobpilot/ingestion/normalizer.py` |
| Cross-source deduplication w/ merge precedence | ✅ | `src/jobpilot/ingestion/dedup.py` |
| Ingestion pipeline (failure isolation, metrics) | ✅ | `src/jobpilot/ingestion/pipeline.py` |
| In-memory catalog + faceted search/pagination | ✅ | `src/jobpilot/catalog/` |
| HTTP API (`/health`, `/jobs/search`, `/jobs/{hash}`) | ✅ | `src/jobpilot/api/server.py` |
| CLI (`ingest`, `search`, `serve`) | ✅ | `src/jobpilot/cli.py` |
| 46 unit + e2e tests | ✅ | `tests/` |

AI matching, accounts, the tiered apply engine, and persistence are designed in
the spec and scheduled for later phases.

## Architecture (MVP)

```
connectors/ (Adzuna, ...)  ->  ingestion/ (normalize -> dedup -> index)
                                      |
                                      v
                              catalog/ (store + search)
                                      |
                                      v
                              api/ (HTTP) + cli/
```

The MVP maps 1:1 to the production design but swaps heavy infrastructure for
stdlib stand-ins: an in-memory catalog stands in for Postgres + OpenSearch, and
`http.server` stands in for the FastAPI BFF. Interfaces are kept narrow so each
piece can be replaced without touching callers.

## Quick start

No installation required (Python 3.10+):

```bash
# Run an ingestion pass (uses offline Adzuna fixtures)
make ingest

# Search the freshly-ingested catalog
PYTHONPATH=src python -m jobpilot.cli search "python"

# Start the HTTP API on :8080
make serve
# then: curl localhost:8080/jobs/search?q=python
```

### Using live Adzuna data

Get free credentials at [developer.adzuna.com](https://developer.adzuna.com/),
copy `.env.example` to `.env`, set `ADZUNA_APP_ID` / `ADZUNA_APP_KEY`, and the
connector will fetch live listings instead of fixtures.

## Development

```bash
make test    # run the full test suite (stdlib unittest)
make lint    # ruff static analysis
make fmt     # black + ruff --fix
```

CI runs the tests on Python 3.10–3.12 plus ruff on every push and PR
(`.github/workflows/ci.yml`).

## Project layout

```
src/jobpilot/
  shared/       canonical models + money helpers
  connectors/   pluggable per-source connectors (+ fixtures)
  ingestion/    normalizer, deduplicator, pipeline
  catalog/      in-memory store + search engine
  api/          stdlib HTTP API
  cli.py        command-line entrypoint
tests/          unit + e2e tests
docker-compose.yml   Postgres(pgvector) + OpenSearch + Redis (for later phases)
.kiro/specs/    requirements, design, and task plan
```

## License

MIT — see [LICENSE](LICENSE).
