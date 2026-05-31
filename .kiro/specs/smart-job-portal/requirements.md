# Requirements — Smart Job Search Portal

## Introduction

The Smart Job Search Portal is an AI-powered application that aggregates job
listings from many sources worldwide into a single normalized feed, uses AI to
match and rank opportunities against a user's profile, and helps users apply
through a tiered apply engine — ranging from native in-app submission (for
direct ATS sources) to assisted autofill and tracked deep-links for external
boards.

The product is intentionally scoped around **legitimate data sources** (official
APIs, licensed feeds, and public ATS endpoints) and a **human-in-the-loop apply
model** to remain compliant with third-party terms of service.

### Goals
- One profile + resume drives discovery and application everywhere.
- Worldwide coverage through pluggable source connectors.
- AI matching with transparent, explainable scores.
- A unified application tracker as the single source of truth.

### Non-Goals (initial release)
- Automated mass-submission to boards that prohibit it (e.g., LinkedIn/Indeed).
- Employer-side / ATS product features (posting jobs, managing candidates).
- Headless-browser scraping of sources that forbid it.

### Glossary
- **Source connector**: a pluggable module that fetches jobs from one provider.
- **ATS**: Applicant Tracking System (e.g., Greenhouse, Lever, Workable, Ashby).
- **Apply tier**: the mechanism used to apply (native / assisted / deep-link).
- **Match score**: AI-generated 0–100 fit rating between a user and a job.

---

## Requirements

### Requirement 1 — Job Aggregation & Ingestion

**User Story:** As a job seeker, I want jobs gathered from many sources into one
place, so that I don't have to search multiple sites.

#### Acceptance Criteria
1. WHEN a scheduled ingestion run executes, THE SYSTEM SHALL fetch jobs from each
   enabled source connector and store them in a normalized schema.
2. WHEN a job is ingested, THE SYSTEM SHALL normalize title, company, location,
   salary range, currency, remote flag, description, and posting date.
3. IF the same job is present from multiple sources, THEN THE SYSTEM SHALL
   deduplicate it using a normalized hash of title, company, and location.
4. WHEN a source connector fails or rate-limits, THE SYSTEM SHALL log the error,
   skip that source for the run, and continue ingesting other sources.
5. THE SYSTEM SHALL respect each source's documented rate limits and terms of
   service during ingestion.
6. WHEN a job has not been re-seen for a configurable period, THE SYSTEM SHALL
   mark it as expired and exclude it from default search results.

### Requirement 2 — Job Search & Discovery

**User Story:** As a job seeker, I want to search and filter the aggregated feed,
so that I can find relevant roles quickly.

#### Acceptance Criteria
1. WHEN a user submits a search query, THE SYSTEM SHALL return matching jobs
   ranked by relevance within 2 seconds for typical queries.
2. THE SYSTEM SHALL support filtering by location, remote status, salary range,
   seniority, employment type, and posting recency.
3. WHEN a user has no query, THE SYSTEM SHALL show a personalized match feed if a
   profile exists, otherwise a recent-jobs feed.
4. THE SYSTEM SHALL paginate results and expose total result counts per facet.
5. WHEN a job listing is opened, THE SYSTEM SHALL display full details including
   source attribution and the original posting link.

### Requirement 3 — User Profile & Resume

**User Story:** As a job seeker, I want to create a profile and upload my resume,
so that the system can personalize matches and assist applications.

#### Acceptance Criteria
1. WHEN a user uploads a resume (PDF or DOCX), THE SYSTEM SHALL parse it into a
   structured profile (skills, work history, education, titles, years).
2. THE SYSTEM SHALL allow the user to review and edit all parsed fields.
3. THE SYSTEM SHALL allow a user to store multiple resumes and set a default.
4. THE SYSTEM SHALL store search preferences (locations, remote, salary, roles).
5. THE SYSTEM SHALL encrypt resume files and personal data at rest.
6. WHEN a user requests deletion of their data, THE SYSTEM SHALL remove their
   profile, resumes, and personal data within the documented retention window.

### Requirement 4 — AI Matching & Ranking

**User Story:** As a job seeker, I want AI to rank jobs by how well they fit me
and explain why, so that I can focus on the best opportunities.

#### Acceptance Criteria
1. WHEN a profile exists, THE SYSTEM SHALL compute a 0–100 match score for jobs
   using semantic similarity plus weighted signals (salary, location/remote,
   seniority, recency).
2. WHEN a match score is shown, THE SYSTEM SHALL provide a human-readable
   explanation citing strengths and gaps.
3. WHEN the user updates their profile, THE SYSTEM SHALL recompute match scores
   for the affected jobs.
4. THE SYSTEM SHALL allow users to give feedback (e.g., "not relevant") and SHALL
   incorporate that feedback into future ranking.
5. IF AI services are unavailable, THEN THE SYSTEM SHALL fall back to keyword and
   filter-based ranking and inform the user that AI matching is degraded.

### Requirement 5 — AI Application Assets

**User Story:** As a job seeker, I want tailored cover letters and resume
suggestions per job, so that my applications are stronger.

#### Acceptance Criteria
1. WHEN a user requests a cover letter for a job, THE SYSTEM SHALL generate a
   tailored draft using the user's profile and the job description.
2. THE SYSTEM SHALL allow the user to edit and save generated content before use.
3. WHEN generating content, THE SYSTEM SHALL not fabricate experience absent from
   the user's profile.
4. THE SYSTEM SHALL surface optional resume improvement suggestions relative to a
   specific job's requirements.

### Requirement 6 — Tiered Apply Engine

**User Story:** As a job seeker, I want to apply from within the app wherever
possible, so that I don't repeat data entry across sites.

#### Acceptance Criteria
1. WHEN a job originates from a supported ATS (Tier 1), THE SYSTEM SHALL render a
   native application form and submit it on the user's behalf after explicit
   confirmation.
2. WHEN a job is on an external board (Tier 2), THE SYSTEM SHALL produce a
   ready-to-use tailored resume and cover letter and SHALL support browser-
   extension autofill where the user performs the final submit.
3. WHEN neither Tier 1 nor Tier 2 applies (Tier 3), THE SYSTEM SHALL deep-link to
   the original posting and let the user mark the application status manually.
4. THE SYSTEM SHALL never submit an application without explicit user
   confirmation.
5. IF a Tier 1 submission fails, THEN THE SYSTEM SHALL preserve the drafted
   application and surface a clear error with retry guidance.
6. THE SYSTEM SHALL record which tier and assets were used for each application.

### Requirement 7 — Application Tracking

**User Story:** As a job seeker, I want to track every application in one place,
so that I always know my pipeline status.

#### Acceptance Criteria
1. THE SYSTEM SHALL maintain an application record per applied job with a status
   among: Saved, Applied, Interviewing, Offer, Rejected, Withdrawn.
2. WHEN an application's status changes, THE SYSTEM SHALL timestamp the event and
   retain a history of transitions.
3. THE SYSTEM SHALL allow the user to attach notes and the resume/cover letter
   used to each application.
4. THE SYSTEM SHALL provide a dashboard summarizing counts by status.

### Requirement 8 — Alerts & Saved Searches

**User Story:** As a job seeker, I want to be notified of new matching jobs, so
that I can apply early.

#### Acceptance Criteria
1. THE SYSTEM SHALL allow a user to save a search with filters and an alert
   frequency (immediate, daily, weekly, or off).
2. WHEN new jobs match a saved search at its frequency, THE SYSTEM SHALL notify
   the user via their chosen channel (email and/or in-app).
3. THE SYSTEM SHALL deduplicate alerts so a user is not notified of the same job
   twice for the same saved search.

### Requirement 9 — Authentication & Accounts

**User Story:** As a user, I want a secure account, so that my data and
applications are protected.

#### Acceptance Criteria
1. THE SYSTEM SHALL support email/password and at least one OAuth provider.
2. THE SYSTEM SHALL enforce secure session management and password hashing.
3. WHEN authentication fails repeatedly, THE SYSTEM SHALL apply rate limiting.
4. THE SYSTEM SHALL scope all profile, resume, and application data to the owning
   user and prevent cross-user access.

### Requirement 10 — Compliance, Internationalization & Observability

**User Story:** As the product owner, I want the system to be compliant,
global-ready, and observable, so that it operates safely at scale.

#### Acceptance Criteria
1. THE SYSTEM SHALL store and display source attribution as required by each
   provider's terms.
2. THE SYSTEM SHALL handle multiple currencies and normalize salaries for
   comparison and filtering.
3. THE SYSTEM SHALL support localization of UI strings and date/number formats.
4. THE SYSTEM SHALL comply with GDPR/CCPA data subject rights (access, deletion,
   export).
5. THE SYSTEM SHALL emit per-source ingestion metrics (jobs fetched, dedup rate,
   failures) and application funnel metrics for monitoring.
