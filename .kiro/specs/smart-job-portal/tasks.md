# Implementation Plan — Smart Job Search Portal

This plan is organized into phases. Each task is incremental, builds on prior
tasks, and references the requirements it satisfies (see `requirements.md`).
Check off tasks as they are completed.

---

## Implementation status (zero-dependency MVP)

The full product surface across Phases 0–4 is implemented as a **zero-dependency,
stdlib-only MVP** so it runs and is tested without network access (127 tests).
The behavior of each task is realized; the production-grade *infrastructure* for
some tasks is deliberately stubbed behind narrow interfaces for later swap-in:

- **Implemented end-to-end:** source connectors (Adzuna, Greenhouse, Lever,
  Remotive, USAJobs, Arbeitnow), normalization, dedup, ingestion pipeline,
  search, accounts/sessions, resume parsing, AI matching + explanations +
  feedback, saved searches/alerts, cover letters + resume suggestions, tiered
  apply engine + tracker, browser extension, i18n, compliance (export/delete +
  attribution), observability metrics, full HTTP API + CLI.
- **Stubbed for later (interface-compatible):** Postgres/pgvector + OpenSearch
  (in-memory catalog stands in), learned embeddings (TF/cosine stands in), LLM
  generation (templates stand in), the FastAPI BFF (`http.server` stands in),
  real OAuth providers, PDF/DOCX resume extraction, and the Next.js web client.

See `README.md` for the feature-to-file map and how to run the `demo`.

---

## Phase 0 — Foundations

- [x] 1. Initialize monorepo and tooling
  - Create workspace structure: `apps/web`, `apps/api`, `apps/workers`,
    `packages/shared`, `infra`.
  - Add linting, formatting, type-checking, and a root README.
  - _Requirements: foundational (supports all)_

- [ ] 2. Set up local infrastructure with Docker Compose
  - Postgres (with pgvector), OpenSearch, Redis, and an S3-compatible store.
  - Provide `.env.example` and a single `make dev` / compose-up entrypoint.
  - _Requirements: foundational (supports 1, 2, 3, 4)_

- [ ] 3. Define the canonical data model and migrations
  - Implement schema for User, Profile, Resume, Job, JobMatch, Application,
    ApplicationEvent, SavedSearch, AlertSent (per design data model).
  - Add migration tooling and seed scripts.
  - _Requirements: 1.2, 3, 6.6, 7, 8_

- [ ] 4. Scaffold the API/BFF service and health checks
  - FastAPI app skeleton, config loading, structured logging with correlation
    IDs, and a `/health` endpoint.
  - _Requirements: foundational, 10.5_

- [ ] 5. CI pipeline
  - Lint, type-check, unit tests, and build on every push.
  - _Requirements: foundational_

---

## Phase 1 — MVP Aggregator

- [ ] 6. Define the source connector interface
  - `fetch`, `normalize`, and an `apply_type` capability declaration.
  - Shared `RawJob` and canonical `Job` types in `packages/shared`.
  - _Requirements: 1.1, 1.2, 6_

- [ ] 7. Implement the Adzuna connector
  - Fetch with pagination, map to canonical `Job`, declare Tier 3 apply.
  - Record-and-replay fixtures for contract tests.
  - _Requirements: 1.1, 1.2, 1.5, 10.1_

- [ ] 8. Implement the normalizer (location, currency, salary)
  - Geocode locations to country; normalize currency to a base for comparison.
  - _Requirements: 1.2, 10.2_

- [ ] 9. Implement the deduplicator
  - Compute `hash(title|company|location)`, merge duplicates, prefer best apply
    path (ATS > external > deeplink).
  - Unit tests for hashing and merge precedence.
  - _Requirements: 1.3_

- [ ] 10. Build the ingestion scheduler and worker orchestration
  - Per-source scheduled polls; isolate failures so one source can't block
    others; structured per-source logs.
  - _Requirements: 1.1, 1.4, 1.5, 10.5_

- [ ] 11. Indexer: write to Postgres + OpenSearch; expiry handling
  - Upsert jobs, update `last_seen_at`, mark stale jobs expired.
  - _Requirements: 1.1, 1.6_

- [ ] 12. Search/Catalog service with facets
  - Full-text query + filters (location, remote, salary, seniority, type,
    recency); pagination and per-facet counts; Redis caching.
  - _Requirements: 2.1, 2.2, 2.4_

- [ ] 13. Web app: search UI and job detail
  - Search page with filters and pagination; job detail with source attribution
    and original posting link.
  - _Requirements: 2.2, 2.4, 2.5, 10.1_

- [ ] 14. Saved jobs and manual application tracker (Tier 3 baseline)
  - Save jobs; deep-link apply; create Application records and update status
    (Saved/Applied/...); status-change history.
  - _Requirements: 6.3, 7.1, 7.2, 7.4_

---

## Phase 2 — Accounts & AI Matching

- [ ] 15. Authentication and accounts
  - Email/password + one OAuth provider; secure sessions; password hashing;
    auth rate limiting; per-user data scoping.
  - _Requirements: 9.1, 9.2, 9.3, 9.4_

- [ ] 16. Resume upload and parsing
  - Upload PDF/DOCX to object storage (encrypted); parse to structured profile;
    editable fields; multiple resumes with a default.
  - _Requirements: 3.1, 3.2, 3.3, 3.5_

- [ ] 17. Profile and search preferences
  - CRUD for profile and preferences; data-deletion workflow.
  - _Requirements: 3.2, 3.4, 3.6, 10.4_

- [ ] 18. Embeddings and vector retrieval
  - Generate job + profile embeddings (pgvector); top-N candidate retrieval.
  - _Requirements: 4.1_

- [ ] 19. Match scoring and explanations
  - Weighted re-ranking (similarity + salary + location/remote + seniority +
    recency) → 0–100; LLM-generated rationale.
  - _Requirements: 4.1, 4.2_

- [ ] 20. Recompute on profile change + AI fallback
  - Trigger recompute when profile changes; keyword/filter fallback with a
    degraded-state flag when AI is unavailable.
  - _Requirements: 4.3, 4.5_

- [ ] 21. Personalized match feed and relevance feedback
  - Default feed uses match scores when a profile exists; "not relevant"
    feedback adjusts ranking.
  - _Requirements: 2.3, 4.4_

- [ ] 22. Saved searches and alerts
  - Save searches with alert frequency; email/in-app notifications; dedupe via
    AlertSent.
  - _Requirements: 8.1, 8.2, 8.3_

---

## Phase 3 — AI Assets & Tiered Apply Engine

- [ ] 23. AI cover letter and resume suggestions
  - Generate tailored, editable, versioned content grounded in the profile (no
    fabricated experience).
  - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [ ] 24. Greenhouse and Lever ATS connectors (Tier 1 sources)
  - Fetch ATS-backed jobs; declare native apply capability.
  - _Requirements: 1.1, 1.2, 6.1_

- [ ] 25. Application service with tier routing
  - Resolve `apply_type` and route to the correct tier handler; record tier and
    assets used; require explicit confirmation before any submit.
  - _Requirements: 6.4, 6.6_

- [ ] 26. Tier 1 native apply with field mapping
  - Map profile → ATS form fields; submit on confirmation; preserve draft and
    show actionable error on failure.
  - _Requirements: 6.1, 6.5_

- [ ] 27. Browser extension for Tier 2 assisted autofill
  - Consume a signed, short-lived autofill payload; fill external forms; user
    performs final submit (never auto-submit).
  - _Requirements: 6.2, 6.4_

- [ ] 28. Application tracker dashboard
  - Summary counts by status; attach notes and the resume/cover letter used.
  - _Requirements: 7.3, 7.4_

---

## Phase 4 — Compliance, i18n, Scale & Polish

- [ ] 29. Internationalization
  - Localize UI strings and date/number formats; multi-currency display.
  - _Requirements: 10.2, 10.3_

- [ ] 30. Compliance workflows
  - Data export/deletion (GDPR/CCPA); persisted source attribution rendering.
  - _Requirements: 10.1, 10.4_

- [ ] 31. Observability dashboards and alerting
  - Per-source ingestion metrics and application funnel metrics; alerts on
    connector failure spikes and AI degradation.
  - _Requirements: 10.5_

- [ ] 32. Additional source connectors
  - Add Arbeitnow, Remotive, USAJobs (and licensed feeds) behind the connector
    interface; contract tests per source.
  - _Requirements: 1.1, 1.2, 1.4_

- [ ] 33. End-to-end and AI-quality test suites
  - E2E: search → match → generate assets → apply → tracker update.
  - Offline match-quality evaluation (precision@k) and anti-fabrication checks.
  - _Requirements: 2, 4, 5, 6, 7_

- [ ] 34. Hardening and performance
  - Load-test search and ingestion; tune caching, pagination, and rate limits.
  - _Requirements: 2.1, 1.5_
