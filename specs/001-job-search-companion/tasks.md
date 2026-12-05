---

description: "Task list for the Job Search Companion revamp"
---

# Tasks: Job Search Companion

**Input**: Design documents from `/specs/001-job-search-companion/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/api.md, quickstart.md

**Tests**: REQUIRED. Constitution principle V: every endpoint has validation, authorization and ownership tests.
A box is ticked only after code, tests and docs are done and the tests have been run and pass.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency)
- **[Story]**: US1 to US7 from spec.md
- Paths follow plan.md (`backend/app/...`, `frontend/src/app/...`)

---

## Phase 1: Setup

- [ ] T001 Create branch work plan: confirm `pivot-spec-kit` is merged or rebased before coding; no code change
- [ ] T002 [P] Add enums `ApplicationStatus`, `EventKind`, `DraftKind`, `GuidanceKind` in `backend/app/models/enums.py`
- [ ] T003 [P] Add backend config entries (AI caps, rate limits, reminder interval) in `backend/app/core/config.py` and `.env.example` (placeholders only)
- [ ] T004 [P] Add `backend/app/tests/test_no_outbound.py` that fails when HTTP-client or browser-automation imports appear outside the AI and mail client modules (R-04, SC-005)

---

## Phase 2: Foundational (blocks every story)

- [ ] T005 Create models `Application`, `ApplicationEvent`, `FitCheck`, `Draft`, `InterviewPrep`, `PracticeAnswer` in `backend/app/models/application.py`
- [ ] T006 [P] Create models `WeeklyGoal`, `CheckIn` in `backend/app/models/routine.py` and `GuidanceItem` in `backend/app/models/guidance.py`; export all in `backend/app/models/__init__.py`
- [ ] T007 Write additive migration `backend/alembic/versions/0012_companion_additive.py` creating the nine tables, CHECK constraints and indexes from data-model.md, and seeding unpublished guidance drafts
- [ ] T008 Add backfill to 0012 (saved_jobs, application_history, cover_letters into applications, events, drafts; user_id equality on every join; idempotent) per data-model.md
- [ ] T009 [P] Implement `require_owned()` ownership helper and audit of `authz.denied` in `backend/app/security/ownership.py`
- [ ] T010 [P] Implement URL validator (https only, no credentials, no private or loopback IP literals, 2,048 max, fragment stripped, SHA-256 `link_key`) in `backend/app/services/links.py`
- [ ] T011 [P] Implement `ai_gateway` (delimited untrusted blocks, caps, JSON schema validation, metadata-only logging) in `backend/app/services/ai_gateway.py`
- [ ] T012 [P] Add companion rate-limit presets using the existing Redis limiter in `backend/app/security/rate_limit.py`
- [ ] T013 Register new routers in `backend/app/main.py`; add new audit event names to `backend/app/services/audit.py`
- [ ] T014 [P] Tests: `backend/app/tests/test_migration_0012.py` (per-user counts, no cross-user rows, idempotent rerun), `test_ownership.py`, `test_links.py`, `test_ai_gateway.py` (delimiters, caps, injection text stays inside the data block, no prompt logging)

**Checkpoint**: schema, helpers and tests green; old routes still work.

---

## Phase 3: User Story 1 - Track every application (P1) MVP

**Goal**: add, move, note, remind and de-duplicate applications.
**Independent test**: quickstart Q-1 to Q-4.

### Tests (write first, confirm failing)
- [ ] T015 [P] [US1] `backend/app/tests/test_applications_api.py`: create, list filters and pagination limits, board, update, delete cascade, note add, 422 on bad enum or oversize, 401, foreign id returns 404 plus `authz.denied` audit
- [ ] T016 [P] [US1] `backend/app/tests/test_application_duplicates.py`: same link, same title and company, 409 then confirmed create
- [ ] T017 [P] [US1] `backend/app/tests/test_application_reminders.py`: Applied schedules +7 days, user override, terminal statuses clear reminder, idempotent send, email honours `email_reminders_enabled`
- [ ] T018 [P] [US1] `backend/app/tests/test_application_hostile_text.py`: markup, script and injection phrases round-trip as data

### Implementation
- [ ] T019 [P] [US1] Pydantic schemas in `backend/app/schemas/applications.py` (enums, trims, length limits, no `extra` fields)
- [ ] T020 [US1] Service `backend/app/services/applications.py`: create, update, status transitions, dedupe keys, event writing, transactions
- [ ] T021 [US1] Router `backend/app/api/applications.py` implementing contracts/api.md Applications table with audit events
- [ ] T022 [US1] Celery beat tasks `send_due_reminders` (every 15 min) in `backend/app/workers/tasks.py` and `celery_app.py`; reminder email template using the mail outbox
- [ ] T023 [P] [US1] Frontend board page `frontend/src/app/board/page.tsx` with six columns, status move control and filters
- [ ] T024 [P] [US1] Frontend `applications/new/page.tsx` (paste text, link, manual entry; duplicate warning dialog) and `applications/[id]/page.tsx` (details, notes, timeline, interview date, reminder)
- [ ] T025 [US1] Frontend API client `frontend/src/lib/applications.ts`; render all untrusted text as text nodes only; external link shown with warning before opening
- [ ] T026 [US1] Make `/board` the signed-in home and update navigation in `frontend/src/app/layout.tsx`

**Checkpoint**: Story 1 works alone and is demonstrable.

---

## Phase 4: User Story 7 - Keep existing data (P2)

**Goal**: migrated users see their data as applications.
**Independent test**: quickstart Q-7.

- [ ] T027 [US7] Run migration 0012 against a restored copy of production data and record per-user before and after counts in `docs/MIGRATION_NOTES.md` (no personal data)
- [ ] T028 [P] [US7] Tests that migrated applications appear through the Story 1 API for the owning user only
- [ ] T029 [US7] Frontend notice on first visit after migration explaining where saved jobs and cover letters went (dismissible, stored per user)

---

## Phase 5: User Story 2 - Fit check and ranking (P2)

**Independent test**: quickstart Q-5.

- [ ] T030 [P] [US2] Tests `backend/app/tests/test_fit_checks_api.py`: success, no profile 409, no text 409, ranking own jobs only, unranked list, rate limit on suggestions, AI down returns deterministic result
- [ ] T031 [P] [US2] Schemas `backend/app/schemas/fit.py`
- [ ] T032 [US2] Service `backend/app/services/fit.py`: deterministic skill matching reusing the resume extractor's skill list; optional AI suggestions via `ai_gateway` (max 5)
- [ ] T033 [US2] Router `backend/app/api/fit_checks.py` per contract; audit `fit_check.run` and `fit_check.rank`
- [ ] T034 [P] [US2] Frontend fit panel on the application page and ranking view `frontend/src/app/applications/ranking/page.tsx`; label every result as a suggestion

---

## Phase 6: User Story 3 - Cover letters and short answers (P3)

**Independent test**: quickstart Q-6.

- [ ] T035 [P] [US3] Tests `backend/app/tests/test_drafts_api.py`: generate both kinds, `generated_text` never changes on edit, ownership, rate limit, AI failure stores nothing final, no submit route exists
- [ ] T036 [P] [US3] Schemas `backend/app/schemas/drafts.py`
- [ ] T037 [US3] Service `backend/app/services/drafts.py` using `ai_gateway` with minimal profile summary
- [ ] T038 [US3] Router `backend/app/api/drafts.py`; audit `draft.generate`, `draft.edit`, `draft.delete`
- [ ] T039 [P] [US3] Frontend drafts panel with editor, copy button and suggestion label; no send or submit control

---

## Phase 7: User Story 4 - Interview preparation (P4)

**Independent test**: quickstart Q-8.

- [ ] T040 [P] [US4] Tests `backend/app/tests/test_interview_prep_api.py`: bounded questions, practice feedback, salary-figure post-check, ownership, rate limit, refresh behaviour
- [ ] T041 [P] [US4] Schemas `backend/app/schemas/interview_prep.py`
- [ ] T042 [US4] Service `backend/app/services/interview_prep.py` (question generation, feedback, negotiation notes with general-guidance guardrail)
- [ ] T043 [US4] Router `backend/app/api/interview_prep.py`; audit events per contract
- [ ] T044 [P] [US4] Frontend prep panel (questions, answer box, feedback, negotiation notes)

---

## Phase 8: User Story 5 - Routine and wellbeing (P5)

**Independent test**: quickstart Q-10.

- [ ] T045 [P] [US5] Tests `backend/app/tests/test_routine_api.py`: goal bounds, progress, streak reset wording, check-in rate limit, private check-ins, delete, nudges off blocks nudge but not follow-up reminders
- [ ] T046 [P] [US5] Schemas `backend/app/schemas/routine.py`
- [ ] T047 [US5] Service `backend/app/services/routine.py` (computed progress and streak in Singapore time)
- [ ] T048 [US5] Router `backend/app/api/routine.py`; beat task `weekly_nudges` (Monday 09:00 SGT) with supportive wording reviewed against FR-018
- [ ] T049 [P] [US5] Frontend `frontend/src/app/routine/page.tsx` (goal, progress, streak, check-in, nudge switches)

---

## Phase 9: User Story 6 - Guidance (P6)

**Independent test**: quickstart Q-11.

- [ ] T050 [P] [US6] Tests `backend/app/tests/test_guidance_api.py`: only published shown, admin-only writes, URL host allowlist, audit on admin change
- [ ] T051 [P] [US6] Schemas and service for guidance, with host allowlist (`cpf.gov.sg`, `mom.gov.sg`, `iras.gov.sg`, `workforcesingapore.gov.sg` and other `.gov.sg` hosts)
- [ ] T052 [US6] Routers `backend/app/api/guidance.py` and admin guidance routes in `backend/app/api/admin.py`
- [ ] T053 [US6] Write original summaries for notice periods, CPF, work passes and salary norms (in-house; mark `last_reviewed_on`); load via a seed migration and publish after owner review
- [ ] T054 [P] [US6] Frontend `frontend/src/app/guide/page.tsx` and topic page, plus nav links to existing roadmaps and salary trends; show the "general information, not advice" notice; admin guidance page under `frontend/src/app/admin/`

---

## Phase 10: Retirement and cleanup (last; needs owner go-ahead after Q-7)

**Purpose**: remove aggregation (FR-033, Principle II, SC-008).

- [ ] T055 Owner confirms Q-7 counts and a fresh backup exists (manual gate)
- [ ] T056 Remove routers and services: `api/jobs.py`, recommendation and saved-job parts of `api/activity.py`, scraping and job admin routes in `api/admin.py`, `services/jobs.py`, `services/scraping.py`, `services/recommendations.py`, `services/application_history.py`, `backend/app/scrapers/`, and their tests
- [ ] T057 Remove scraping tasks and beat entries from `backend/app/workers/tasks.py` and `celery_app.py`
- [ ] T058 Write destructive migration `0013_companion_retire_aggregation.py` dropping retired tables and enums
- [ ] T059 Remove frontend pages `jobs/`, `saved-jobs/`, `recommendations/`, `application-history/` and admin job and scraping screens; clean nav
- [ ] T060 Remove the `scraper` worker and `scraper-proxy` services, Selenium and Chromium from Dockerfiles, `docker-compose.yml`, `docker-compose.prod.yml`, `infra/squid/`, deploy and CI scripts, `.env.example` entries (`ALLOWED_JOB_SOURCE_DOMAINS`, proxy settings) and dependency files
- [ ] T061 Update `infra/scripts/deploy.sh` and `test-deployment.py` for the smaller service set; keep the image prune
- [ ] T062 Measure `docker stats` and `free -m` on the VM (Q-9); update `docs/deploymentarchitecture.md` by hand with the new numbers and services

---

## Phase 11: Documentation, hardening and polish

- [ ] T063 [P] Rewrite `README.md` features and architecture overview for the Companion
- [ ] T064 [P] Rewrite `AGENTS.md` and `docs/PRD.md`, `docs/ARCHITECTURE.md`, `docs/CODING_GUIDELINES.md` (replace the scraping section), `docs/TASKS.md` and `CHANGELOG.md` from this spec, plan and tasks; leave `docs/deploymentarchitecture.md` for T062
- [ ] T065 [P] Review `docs/DEPLOYMENT.md`, `DEPLOYMENT_COMMANDS.md`, `security-hardening.md`, `infra/ci/security-checks.md` and `infra/security/README.md` for scraper references and fix them
- [ ] T066 Run full CI suite (backend tests with at least 70% coverage on critical modules, frontend lint and build, Semgrep, Bandit, Gitleaks, Trivy, dependency scan) and fix findings
- [ ] T067 Run every scenario in quickstart.md (Q-1 to Q-14) and record the results; tick corresponding boxes only now
- [ ] T068 Privacy pass: confirm account deletion (Q-12) and admin visibility limits (Q-14); add the privacy note about backups and check-ins (R-11)

---

## Dependencies and order

- Phase 1 then Phase 2 block everything.
- US1 (Phase 3) is the MVP; US7 depends on 0012 and US1 read APIs; US2, US3, US4 each depend on US1 only; US5 depends on US1 (applied dates); US6 is independent after Phase 2.
- Phase 10 depends on US1 to US7 being live and the owner gate T055. Phase 11 documentation tasks T063 to T065 can start once the design is stable, but final numbers in T062 wait for Phase 10.
- Within a story: tests, schemas, service, router, then frontend. Tasks marked [P] touch different files and can run together.

## Parallel example (Phase 5)

T030, T031 and T034 together; then T032 and T033 in order.

## Implementation strategy

1. MVP: Phases 1 to 3, deploy, check Q-1 to Q-4.
2. Add US7 and US2 next, then US3, US4, US5, US6 one at a time, each deployable alone.
3. Retire aggregation only after the data gate; finish with docs and measurement.
