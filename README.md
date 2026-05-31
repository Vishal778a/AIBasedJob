# JobPilot

AI-powered global job search and apply portal. JobPilot aggregates jobs from
many sources worldwide into one normalized feed, ranks them against a user's
profile with explainable AI matching, and helps the user apply through a tiered
apply engine — from native in-app submission to assisted autofill and tracked
deep-links.

The entire MVP is **zero-dependency** (Python standard library only). It runs
anywhere with no installed packages and no network access, using recorded
fixtures, so every feature is easy to run, test, and review. The production
stack (FastAPI, Postgres/pgvector, OpenSearch, Redis, an embedding model, and an
LLM) is documented in the design and swaps in behind the same interfaces.

> Full product requirements, architecture, and the phased task plan live in
> [`.kiro/specs/smart-job-portal`](.kiro/specs/smart-job-portal).

## What's implemented

**Phase 1 — Aggregation & search**

| Capability | Where |
|------------|-------|
| Canonical `Job` model + cross-source dedup hashing | `src/jobpilot/shared/models.py` |
| Currency / salary normalization to a base currency | `src/jobpilot/shared/money.py` |
| Pluggable connector interface | `src/jobpilot/connectors/base.py` |
| 6 source connectors: Adzuna, Greenhouse, Lever, Remotive, USAJobs, Arbeitnow | `src/jobpilot/connectors/` |
| Normalizer (skills, seniority, employment) | `src/jobpilot/ingestion/normalizer.py` |
| Deduplication with merge precedence (ATS > external > deeplink) | `src/jobpilot/ingestion/dedup.py` |
| Ingestion pipeline (per-source failure isolation, metrics) | `src/jobpilot/ingestion/pipeline.py` |
| In-memory catalog + faceted, paginated search | `src/jobpilot/catalog/` |

**Phase 2 — Accounts & AI matching**

| Capability | Where |
|------------|-------|
| Accounts: pbkdf2 hashing, sessions, rate limiting, per-user scoping | `src/jobpilot/users/` |
| Resume parsing (skills/titles/years/seniority) | `src/jobpilot/users/resume.py` |
| Embedding-style vectorizer + cosine similarity | `src/jobpilot/matching/vectorizer.py` |
| Weighted 0–100 match scoring with explanations + gaps | `src/jobpilot/matching/scorer.py` |
| Match service: ranking, relevance feedback, AI-degraded fallback | `src/jobpilot/matching/service.py` |
| Saved searches + de-duplicated alerts | `src/jobpilot/alerts/` |

**Phase 3 — AI assets & tiered apply engine**

| Capability | Where |
|------------|-------|
| Cover letters grounded in profile facts (no fabrication) | `src/jobpilot/assets/cover_letter.py` |
| Resume suggestions (emphasize / gaps / tips) | `src/jobpilot/assets/resume_suggest.py` |
| Tiered apply engine: ATS native / assisted / deep-link | `src/jobpilot/apply/service.py` |
| Profile→form field mapping; HMAC-signed autofill payloads | `src/jobpilot/apply/` |
| Application tracker (status history + dashboard) | `src/jobpilot/apply/tracker.py` |
| Browser extension (assisted autofill; never auto-submits) | `extension/` |

**Phase 4 — Compliance, i18n, observability**

| Capability | Where |
|------------|-------|
| i18n: 4-locale messages + currency/number/date formatting | `src/jobpilot/i18n/` |
| Compliance: data export/deletion + source attribution | `src/jobpilot/compliance/` |
| Observability: ingestion + application-funnel metrics | `src/jobpilot/observability/` |
| Full HTTP API + CLI wiring | `src/jobpilot/api/server.py`, `src/jobpilot/cli.py` |
| **127 unit / e2e / match-quality tests** | `tests/` |

## Architecture (MVP)

```
6 connectors  ->  ingestion (normalize -> dedup -> index)  ->  catalog (store + search)
                                                                     |
        users / matching / assets / apply / alerts / compliance / metrics
                                                                     |
                                          api/ (HTTP + auth)  +  cli/ (incl. `demo`)
```

The MVP maps 1:1 to the production design but swaps heavy infrastructure for
stdlib stand-ins: an in-memory catalog for Postgres + OpenSearch, a TF/cosine
vectorizer for a learned embedding model, template generation for an LLM, and
`http.server` for the FastAPI BFF. Interfaces are narrow so each piece can be
replaced without touching callers.

## Quick start

No installation required (Python 3.10+):

```bash
# End-to-end walkthrough: ingest 6 sources, register, profile, match, apply, alerts
PYTHONPATH=src python -m jobpilot.cli demo

# Multi-source ingestion report
make ingest

# Search the catalog
PYTHONPATH=src python -m jobpilot.cli search "python"

# Run the HTTP API on :8080
make serve
```

### Try the API

```bash
curl localhost:8080/health
curl "localhost:8080/jobs/search?q=python&remote=true"

# Register, log in, build a profile, get AI matches
curl -XPOST localhost:8080/auth/register -d '{"email":"me@x.com","password":"password123"}'
TOKEN=$(curl -s -XPOST localhost:8080/auth/login -d '{"email":"me@x.com","password":"password123"}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -XPUT localhost:8080/profile -H "Authorization: Bearer $TOKEN" \
  -d '{"skills":["python","fastapi","aws"],"seniority":"senior","remote_preference":true}'
curl localhost:8080/jobs/matches -H "Authorization: Bearer $TOKEN"
```

### Using live data

Connectors fall back to recorded fixtures offline. Provide credentials (e.g.
`ADZUNA_APP_ID` / `ADZUNA_APP_KEY` from [developer.adzuna.com](https://developer.adzuna.com/),
copied into `.env`) to fetch live listings instead.

## The tiered apply engine

| Tier | Source type | Behavior |
|------|-------------|----------|
| 1 | ATS (Greenhouse, Lever) | Native in-app submission after explicit confirmation; preserves a draft on failure |
| 2 | External (Arbeitnow, …) | Generates a signed, short-lived autofill payload for the browser extension; **you** click submit |
| 3 | Deep-link (Adzuna, Remotive, USAJobs) | Opens the original posting; tracked manually |

No application is ever submitted without explicit confirmation, and every
application records the tier and assets used.

## Development

```bash
make test    # run the full test suite (stdlib unittest, 127 tests)
make lint    # ruff static analysis
make fmt     # black + ruff --fix
```

CI runs the tests on Python 3.10–3.12 plus ruff on every push and PR
(`.github/workflows/ci.yml`).

## Project layout

```
src/jobpilot/
  shared/        canonical models + money helpers
  connectors/    6 pluggable source connectors (+ fixtures)
  ingestion/     normalizer, deduplicator, pipeline
  catalog/       in-memory store + search engine
  users/         accounts, sessions, profiles, resume parsing
  matching/      vectorizer, scorer, match service
  assets/        cover letters + resume suggestions
  apply/         tiered apply engine, field mapping, signing, tracker
  alerts/        saved searches + alerts
  i18n/          messages + locale formatting
  compliance/    export/delete + source attribution
  observability/ metrics registry
  api/           stdlib HTTP API (auth + all endpoints)
  cli.py         command-line entrypoint (ingest/search/serve/demo)
extension/       browser extension for Tier-2 assisted autofill
tests/           127 unit / e2e / match-quality tests
docker-compose.yml   Postgres(pgvector) + OpenSearch + Redis (production stack)
.kiro/specs/     requirements, design, and task plan
```

## License

MIT — see [LICENSE](LICENSE).
