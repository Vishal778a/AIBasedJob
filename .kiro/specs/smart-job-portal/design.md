# Design — Smart Job Search Portal

## Overview

This document describes the architecture and design for the Smart Job Search
Portal defined in `requirements.md`. The system is composed of a frontend, a set
of backend services behind a gateway, an asynchronous ingestion pipeline with
pluggable source connectors, and a data layer combining relational storage,
a search index, a vector store, and object storage.

The design is driven by four principles:

1. **Pluggable sources** — adding a new job provider should be a self-contained
   connector, not a cross-cutting change.
2. **Legitimacy first** — only official APIs, licensed feeds, and public ATS
   endpoints; the apply engine keeps a human in the loop.
3. **Explainable AI** — match scores always carry a rationale.
4. **One source of truth** — the application tracker unifies all apply tiers.

---

## Architecture

```
                 ┌─────────────────────────────────────────────┐
                 │                 Frontend (Web/Mobile)         │
                 │   Search · Match feed · Profile · Apply UI    │
                 │            + Browser Extension (autofill)     │
                 └───────────────────────┬──────────────────────┘
                                         │ REST/GraphQL (BFF)
                 ┌───────────────────────▼──────────────────────┐
                 │                  API Gateway / BFF            │
                 └───┬───────────┬───────────┬───────────┬──────┘
                     │           │           │           │
            ┌────────▼──┐ ┌──────▼─────┐ ┌───▼──────┐ ┌──▼─────────┐
            │  Auth /   │ │  Search /  │ │ AI Match │ │ Application│
            │  Profile  │ │  Catalog   │ │ Service  │ │  Service   │
            └────┬──────┘ └──────┬─────┘ └───┬──────┘ └──┬─────────┘
                 │               │           │           │
        ┌────────▼───────────────▼───────────▼───────────▼────────┐
        │  Postgres · OpenSearch · Vector DB (pgvector) ·          │
        │  Object store (S3) · Redis (cache/queue)                 │
        └──────────────────────────▲──────────────────────────────┘
                                    │ writes normalized jobs
        ┌───────────────────────────┴─────────────────────────────┐
        │        Ingestion Pipeline (async workers + queue)         │
        │  Connector → Normalize → Dedup → Enrich → Index           │
        └──────────────────────────────────────────────────────────┘
              ▲ scheduled pollers (one per source)
   [Adzuna] [Arbeitnow] [Remotive] [USAJobs] [Greenhouse] [Lever] ...
```

### Request flows

- **Search:** Frontend → BFF → Search service → OpenSearch (+ Redis cache) →
  ranked results. If a profile exists, AI Match scores are merged in.
- **Match feed:** AI Match service reads profile embedding + candidate jobs from
  the vector store, ranks, and returns scored results with explanations.
- **Apply:** Application service resolves the job's `apply_type`, then routes to
  the correct tier handler (native ATS / assisted / deep-link) and records the
  outcome in the tracker.

---

## Components

### 1. Ingestion Pipeline
- **Scheduler** triggers per-source poll jobs (cron-like; configurable cadence).
- **Source connectors** implement a common interface:
  - `fetch(params) -> RawJob[]`
  - `normalize(RawJob) -> Job`
  - declares `apply_type` capability (ats | external | deeplink).
- **Normalizer** maps provider fields to the canonical `Job` schema, geocodes
  locations, and normalizes currency/salary.
- **Deduplicator** computes `hash = normalize(title|company|location)` and merges
  duplicates, keeping the best apply path (ATS > external > deeplink).
- **Enricher** runs skill extraction and seniority classification, and writes job
  embeddings to the vector store.
- **Indexer** writes to Postgres (system of record) and OpenSearch (search).

> Connectors run as isolated workers so one slow/failing source cannot block
> others (Requirement 1.4).

### 2. Search / Catalog Service
- Full-text + faceted queries over OpenSearch.
- Facets: location, remote, salary band, seniority, employment type, recency.
- Caches hot queries in Redis; exposes total counts per facet (Requirement 2).

### 3. AI Match Service
- **Embeddings:** jobs and profiles embedded with a sentence/embedding model.
- **Candidate retrieval:** vector similarity (pgvector) narrows to top-N jobs.
- **Re-ranking:** weighted scoring combining similarity + salary fit +
  location/remote fit + seniority fit + recency → 0–100 score.
- **Explanations:** an LLM produces a short rationale citing strengths/gaps.
- **Feedback loop:** "not relevant" signals adjust per-user ranking weights.
- **Degradation:** if AI is down, fall back to keyword/filter ranking and flag
  the degraded state (Requirement 4.5).

### 4. AI Assets Service
- Generates tailored cover letters and resume suggestions grounded strictly in
  the user's profile (no fabricated experience — Requirement 5.3).
- All generated content is editable and versioned before use.

### 5. Application Service (Apply Engine)
Tier handlers behind a common `apply(job, user, assets)` interface:
- **Tier 1 — Native ATS:** maps profile → ATS form fields via a field-mapping
  layer; submits after explicit confirmation; persists draft on failure.
- **Tier 2 — Assisted:** packages tailored assets; the browser extension fills
  external forms; the user performs the final submit.
- **Tier 3 — Deep-link:** opens original posting; user marks status manually.
Every apply writes an `Application` record with tier + assets used.

### 6. Profile / Auth Service
- Email/password + OAuth; secure sessions; password hashing; rate limiting.
- Resume upload → parser → structured profile (editable).
- Enforces per-user data scoping (Requirement 9.4) and data-subject rights.

### 7. Browser Extension
- Reads a signed, short-lived autofill payload from the app.
- Maps profile fields to detected form inputs on external boards.
- Keeps the human in the loop: never auto-submits (Requirement 6.4).

---

## Data Model

```sql
-- Core entities (simplified)
User(id, email, auth_provider, password_hash, locale, created_at)

Profile(user_id PK/FK, headline, skills jsonb, experience jsonb,
        education jsonb, preferences jsonb, profile_embedding vector)

Resume(id, user_id FK, file_url, parsed_json jsonb, is_default bool,
       created_at)

Job(id, source, source_job_id, title, company, location, country,
    remote bool, salary_min, salary_max, currency, salary_normalized,
    description, skills jsonb, seniority, employment_type,
    apply_type, apply_url, ats_provider, posted_at, last_seen_at,
    expired bool, hash, job_embedding vector)

JobMatch(user_id FK, job_id FK, score int, explanation text,
         generated_at, PRIMARY KEY(user_id, job_id))

Application(id, user_id FK, job_id FK, status, tier,
            resume_id FK, cover_letter_url, submitted_at, created_at)

ApplicationEvent(id, application_id FK, status, note, created_at)

SavedSearch(id, user_id FK, query, filters jsonb, alert_frequency,
            last_run_at)

AlertSent(saved_search_id FK, job_id FK, sent_at,
          PRIMARY KEY(saved_search_id, job_id))
```

- `Job.hash` powers cross-source dedup (Requirement 1.3).
- `salary_normalized` enables cross-currency comparison (Requirement 10.2).
- `*_embedding` columns use pgvector for semantic retrieval.
- `AlertSent` prevents duplicate alerts (Requirement 8.3).

---

## Technology Stack

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Frontend | Next.js + TypeScript + Tailwind | SSR for SEO on job pages, fast UI |
| Backend API/BFF | FastAPI (Python) | Strong AI/ML ecosystem alignment |
| Ingestion workers | Python + Celery (or Temporal) | Mature ETL/scraping tooling |
| Primary DB | PostgreSQL (+ pgvector) | Relational core + embeddings in one |
| Search | OpenSearch | Faceted full-text job search |
| Cache/queue | Redis | Sessions, rate limiting, job queues |
| Object storage | S3-compatible | Resumes, cover letters |
| AI/LLM | Pluggable provider (OpenAI/Anthropic/OSS) | Matching, generation, mapping |
| Infra | Docker + Kubernetes; Terraform | Scale crawlers independently |

> Embeddings start in **pgvector** to reduce moving parts; a dedicated vector DB
> (Qdrant/Pinecone) is a later optimization if scale demands it.

---

## Source Connectors (initial set)

| Source | Coverage | Apply tier |
|--------|----------|------------|
| Adzuna | Global, 50+ countries, salary data | Deep-link (Tier 3) |
| Greenhouse | Employer ATS boards | Native (Tier 1) |
| Lever | Employer ATS boards | Native (Tier 1) |
| Arbeitnow | Europe/remote (ATS-backed) | External/Deep-link |
| Remotive | Remote roles | Deep-link |
| USAJobs | US federal | Deep-link |

Additional/licensed feeds (e.g., for broader coverage) are added later behind the
same connector interface.

---

## Error Handling

- **Connector failures:** logged with source + cause; the run continues for other
  sources; repeated failures raise an alert (Requirement 1.4).
- **Rate limits:** per-source token-bucket limiter; backoff and reschedule.
- **AI outages:** circuit-breaker → keyword/filter fallback with a degraded flag.
- **Apply failures (Tier 1):** draft preserved; user shown actionable error and
  retry option (Requirement 6.5).
- **Resume parse failures:** user prompted to edit fields manually.

---

## Security, Privacy & Compliance

- Encrypt resumes and PII at rest; TLS in transit.
- Per-user data scoping enforced at the service layer.
- GDPR/CCPA: export and deletion workflows; documented retention windows.
- Store and render source attribution per provider terms (Requirement 10.1).
- Secrets via a managed secret store; least-privilege service credentials.

---

## Observability

- Per-source ingestion metrics: jobs fetched, dedup rate, failures, latency.
- Application funnel metrics: views → saves → applies → outcomes.
- Structured logs with correlation IDs across BFF → services → workers.
- Dashboards + alerts on connector failure spikes and AI degradation.

---

## Testing Strategy

- **Unit:** connector normalization, dedup hashing, scoring math, field mapping.
- **Contract:** recorded fixtures per source connector to detect schema drift.
- **Integration:** ingestion → index → search; apply tier routing end-to-end.
- **AI evaluation:** offline match-quality set with precision@k; guard against
  fabricated content in generated assets.
- **E2E:** search → match → generate assets → apply → tracker update.

---

## Key Design Decisions & Trade-offs

1. **Tiered apply over universal auto-apply** — preserves ToS compliance and
   user control at the cost of full automation on closed boards.
2. **pgvector before dedicated vector DB** — fewer components early; revisit at
   scale.
3. **Connector isolation** — resilience and easy onboarding of new sources, at
   the cost of more worker orchestration.
4. **LLM provider abstraction** — avoids vendor lock-in and enables cost/quality
   routing (cheap models for ranking, premium for generation).
