# Implementation Plan: Job Search Companion

**Branch**: `001-job-search-companion` (spec directory; carried on git branch `pivot-spec-kit`) | **Date**: 2026-12-06 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-job-search-companion/spec.md`

## Summary

Turn the aggregation site into a non-scraping Job Search Companion. A new user-owned `applications`
table replaces the global `job_postings` as the primary job record. Fit checks, short-answer drafts,
interview preparation, weekly goals, check-ins and guidance items are added as small user-owned
tables behind new FastAPI routers. Existing `saved_jobs`, `cover_letters` and `application_history`
are migrated into applications by an additive migration first and a destructive migration last, so
production data is never at risk mid-way. AI calls reuse the existing provider/worker path with
untrusted text delimited and size-capped. Reminders use Celery beat and the existing mail outbox.
The scraper service, Squid scraper-proxy, Selenium/Chromium, `job_sources`, `scraping_runs` and
public `/jobs` browsing are removed in the final phase, which frees most of the memory the 2 GB host
needs (SC-008).

## Technical Context

**Language/Version**: Python 3.11+ (backend), TypeScript 5 on Node 20+ (frontend)

**Primary Dependencies**: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery 5, Redis client; Next.js 16,
React 19, Tailwind CSS 4. No new runtime dependencies are planned (see research R-01..R-03).

**Storage**: PostgreSQL 16 (all new entities), Redis 7 (queue, rate limits), protected volume for resume files
(unchanged)

**Testing**: pytest (backend, including ownership, validation, SSRF-absence and migration tests); frontend lint,
type-check and build; Semgrep, Bandit, Gitleaks, Trivy and dependency scans in CI (unchanged)

**Target Platform**: Linux containers via Docker Compose on one AWS EC2 t3.small (2 GB RAM, 30 GB disk), Nginx in
front

**Project Type**: Web application (frontend + backend + worker)

**Performance Goals**: Board and list endpoints p95 under 300 ms at 10k applications total; fit check or draft
visible within 20 s (SC-002); add-a-job flow under 30 s (SC-001)

**Constraints**: At least 1 GB RAM free in normal use (SC-008); no server request to a user-supplied address
(SC-005); AI input capped (posting text 20,000 chars, profile summary 4,000 chars); no new always-on service

**Scale/Scope**: Student-scale: hundreds of users, up to a few thousand applications each at the extreme; about
7 new endpoint groups (applications, fit checks, drafts, interview prep, routine, guidance, AI consent, data export), 10 new
tables, about 9 new frontend pages

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design |
|-----------|------|--------------|-------------|
| I Security and Privacy First | Ownership check on every new resource; schemas with enums and length limits; audit events; generic errors; PDPA deletion | PASS (planned) | PASS: `require_owned()` helper, cascade FKs from `users`, event list in contracts |
| II No Third-Party Scraping | No crawler, no fetch of user URLs, no scraping dependencies | PASS | PASS: scraper, proxy and Selenium removed in phase 6; links stored as inert text (R-04) |
| III Drafts and Suggestions Only | AI output labelled, editable, never submitted | PASS | PASS: every AI response carries `is_suggestion: true`; no outbound submit endpoint |
| IV Untrusted Content | Delimited prompts, caps, plain-text rendering, no server-side fetch | PASS | PASS: R-05 prompt envelope; React text rendering only; URL validated by syntax only |
| V Test-Backed Changes | Tests per endpoint for validation, auth, ownership | PASS | PASS: per-router test files listed in Project Structure |
| VI Simplicity and Reuse | No new service; remove more than is added | PASS | PASS: net services drop from 9 to 7; zero new dependencies |

Result: all gates pass; Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/001-job-search-companion/
├── plan.md              # This file
├── research.md          # Phase 0 decisions
├── data-model.md        # Phase 1 entities, constraints, migration sequence
├── quickstart.md        # Phase 1 validation scenarios
├── contracts/
│   └── api.md           # Phase 1 HTTP contract (routes, schemas, errors, audit events)
└── tasks.md             # Phase 2 (/speckit-tasks)
```

### Source Code (repository root)

```text
backend/
├── alembic/versions/
│   ├── 0012_companion_additive.py        # new tables + backfill from saved_jobs/cover_letters/history
│   └── 0013_companion_retire_aggregation.py  # destructive: drop old tables (last phase)
└── app/
    ├── api/
    │   ├── applications.py     # CRUD, notes/events, duplicate check, board
    │   ├── fit_checks.py       # run + list + rank
    │   ├── drafts.py           # cover letters + short answers (replaces cover-letter routes)
    │   ├── interview_prep.py   # questions, practice answers, negotiation notes
    │   ├── routine.py          # weekly goal, streak, check-ins, nudge preference
    │   ├── guidance.py         # guide topics (public read)
    │   ├── ai_consent.py       # GET/PUT /me/ai-consent (grant, withdraw, status)
    │   ├── data_export.py      # POST /me/export (PDPA access right, streamed ZIP)
    │   ├── admin.py            # users, audit logs, health, guidance management (jobs/scraping removed)
    │   └── (jobs.py, activity.py recommendation parts removed in phase 6)
    ├── models/
    │   ├── application.py      # Application, ApplicationEvent, FitCheck, Draft, InterviewPrep
    │   ├── routine.py          # WeeklyGoal, CheckIn
    │   └── guidance.py         # GuidanceItem
    ├── schemas/                # Pydantic request/response models per router
    ├── services/
    │   ├── applications.py     # duplicate detection, status transitions, reminder scheduling
    │   ├── fit.py              # profile vs posting comparison, prompt envelope
    │   ├── drafts.py
    │   ├── interview_prep.py
    │   ├── routine.py          # streak and progress maths
    │   └── ai_gateway.py       # single place that builds delimited, capped prompts
    ├── workers/tasks.py        # + send_due_reminders, weekly_nudges, warn_and_delete_inactive_accounts (beat); − scraping tasks
    └── tests/                  # one file per router + test_migration_0012.py + test_no_outbound.py

frontend/src/app/
├── board/                      # tracker board (new home page for signed-in users)
├── applications/[id]/          # detail: notes, timeline, fit, drafts, interview prep
├── applications/new/
├── routine/                    # goal, streak, check-in
├── guide/                      # Singapore job-search guide
├── resumes/ account/ login/ register/ reset-password/ two-factor/   # unchanged
├── admin/                      # users, audit, health, guidance (jobs/scraping pages removed)
└── (jobs/, saved-jobs/, recommendations/, application-history/ removed in phase 6)

infra/  # scraper-proxy (Squid) and scraper worker removed from compose files in phase 6
```

**Structure Decision**: Keep the existing `backend/` + `frontend/` + `infra/` layout and add new modules beside
the current ones. Nothing new is created at the top level; this honours Principle VI.

## Approved Guide Link Hosts

Guide topics (`guidance_items.official_url`) may link only to these exact hosts (https): `mom.gov.sg`,
`www.mom.gov.sg`, `stats.mom.gov.sg`, `cpf.gov.sg`, `www.cpf.gov.sg`, `iras.gov.sg`, `www.iras.gov.sg`,
`swda.gov.sg`, `www.swda.gov.sg`, `workforcesingapore.gov.sg`, `www.wsg.gov.sg`, `skillsfuture.gov.sg`,
`www.skillsfuture.gov.sg`, `singstat.gov.sg`, `www.singstat.gov.sg`, `tal.sg`, `www.tal.sg`. Added by owner decision:
`swda.gov.sg` (Workforce Singapore now redirects there) and `tal.sg` (TAFEP, not a `.gov.sg` host). Any other host
needs a plan amendment.

## Delivery Phases

1. **Foundations**: models, migration 0012 (additive, with backfill), `require_owned`, `ai_gateway`, audit events.
2. **US1 Tracker (P1)** and **US7 Migration check**: applications API and board UI, duplicate warning, reminders.
3. **US2 Fit check (P2)** and **US3 Drafts (P3)**.
4. **US4 Interview prep (P4)** and **US5 Routine (P5)**.
5. **US6 Guidance (P6)** and admin guidance management.
6. **Retirement**: remove jobs, scraping, recommendations, proxy and Selenium; migration 0013; compose, CI and
   Squid cleanup; documentation rewrite.

Phases 2 to 5 each ship independently behind the existing deploy pipeline. Phase 6 only runs after the user
has confirmed that migration 0012 left no stranded data (SC-006).

## Complexity Tracking

No constitution violations. One addition beyond the original stack needs justifying (AGENTS.md A2):

| Addition | Why it is needed | Simpler alternative rejected |
|----------|------------------|------------------------------|
| `maintenance` Celery service (same image, one process, 256 MiB cap) with database role `jobapp_maintenance` | Four scheduled jobs (due reminders, weekly nudges, inactivity deletion, audit retention) read or erase user data. The resume worker's role cannot (and should not) reach those tables, so on production they failed with permission errors. | Widening `jobapp_worker` would let the container that parses untrusted uploads and holds the AI and mail keys read and delete all user data. Running the jobs in the API container ties scheduled work to the web process and still needs an audit-retention grant. |
