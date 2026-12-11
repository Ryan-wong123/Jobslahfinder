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

- [x] T001 Create a working branch from `main` (which now contains the specs and docs) for implementation, and confirm the baseline test suite and CI are green before any change
- [x] T002 [P] Add enums `ApplicationStatus`, `EventKind`, `DraftKind`, `GuidanceKind` in `backend/app/models/enums.py`
- [x] T003 [P] Add backend config entries (AI caps, rate limits, reminder interval) in `backend/app/core/config.py` and `.env.example` (placeholders only)
- [x] T004 [P] Add `backend/app/tests/test_no_outbound.py` that fails when HTTP-client or browser-automation imports appear outside the AI and mail client modules (R-04, SC-005)

---

## Phase 2: Foundational (blocks every story)

- [x] T005 Create models `Application`, `ApplicationEvent`, `FitCheck`, `Draft`, `InterviewPrep`, `PracticeAnswer` in `backend/app/models/application.py`, implementing every constraint listed for these entities in data-model.md "Constrained field index" (for example `applications.title`, `applications.posting_text`, `fit_checks.match_ratio`, `drafts.generated_text`, `practice_answers.answer_text`)
- [x] T006 [P] Create models `WeeklyGoal`, `CheckIn` in `backend/app/models/routine.py`, `GuidanceItem` in `backend/app/models/guidance.py` and `UserAiConsent` in `backend/app/models/consent.py`; add `users.inactivity_warned_at` and `users.migration_notice_dismissed_at` to `backend/app/models/account.py`; export all in `backend/app/models/__init__.py`; implement data-model.md `weekly_goals.target_per_week`, `weekly_goals.email_reminders_enabled` (default false), `check_ins.rating`, `check_ins.note`, `guidance_items.slug`, `guidance_items.summary`, `guidance_items.official_url` and `user_ai_consents.notice_version`
- [x] T007 Write additive migration `backend/alembic/versions/0012_companion_additive.py` creating the ten tables and the two `users` columns, with CHECK constraints (including `guidance_items` publish-needs-review-date) and indexes from data-model.md; it creates the empty guidance table only (content is seeded in T053)
- [x] T008 Add backfill to 0012 (saved_jobs, application_history, cover_letters into applications, events, drafts; user_id equality on every join; idempotent) per data-model.md
- [x] T009 [P] Implement `require_owned()` ownership helper and audit of `authz.denied` in `backend/app/security/ownership.py`
- [x] T010 [P] Implement URL validator (https only, no credentials, no private or loopback IP literals, 2,048 max, fragment stripped, SHA-256 `link_key`) in `backend/app/services/links.py`
- [x] T011 [P] Implement `ai_gateway` (delimited untrusted blocks, caps, JSON schema validation, metadata-only logging) in `backend/app/services/ai_gateway.py`
- [x] T012 [P] Add companion rate-limit presets using the existing Redis limiter in `backend/app/security/rate_limit.py`
- [x] T013 Register new routers in `backend/app/main.py`; add new audit event names to `backend/app/services/audit.py`
- [x] T069 Implement AI consent: `backend/app/services/ai_consent.py`, router `backend/app/api/ai_consent.py` (`GET/PUT /me/ai-consent`), and a hard check in `ai_gateway` that raises 403 `AI consent required` unless current, non-withdrawn consent for the current notice version exists (FR-035, research R-13); audit `ai_consent.grant` and `ai_consent.withdraw`
- [x] T070 [P] Tests `backend/app/tests/test_ai_consent.py`: no provider request without consent (SC-010), grant, withdraw, stale notice version, re-consent after version bump, non-AI features and deterministic fit still work, ownership of consent row, audit entries contain no content
- [x] T071 [P] Frontend consent dialog shown at first AI use and a settings toggle in `frontend/src/app/account/` using `frontend/src/lib/consent.ts`; the notice states what data is sent, to which kind of provider and why
- [x] T014 [P] Tests: `backend/app/tests/test_migration_0012.py` (per-user counts, no cross-user rows, idempotent rerun), `test_ownership.py`, `test_links.py`, `test_ai_gateway.py` (delimiters, caps, injection text stays inside the data block, no prompt logging)

**Checkpoint**: schema, helpers and tests green; old routes still work.

---

## Phase 3: User Story 1 - Track every application (P1) MVP

**Goal**: add, move, note, remind and de-duplicate applications.
**Independent test**: quickstart Q-1 to Q-4.

### Tests (write first, confirm failing)
- [x] T015 [P] [US1] `backend/app/tests/test_applications_api.py`: create, list filters and pagination limits, board, update, delete cascade, note add, 422 on bad enum or oversize, 401, foreign id returns 404 plus `authz.denied` audit
- [x] T016 [P] [US1] `backend/app/tests/test_application_duplicates.py`: same link, same title and company, 409 then confirmed create
- [x] T017 [P] [US1] `backend/app/tests/test_application_reminders.py`: Applied schedules +7 days, user override, terminal statuses clear reminder, idempotent send, email is sent only when the user opted in (`email_reminders_enabled` defaults to false) and the in-app reminder is always created
- [x] T018 [P] [US1] `backend/app/tests/test_application_hostile_text.py`: markup, script and injection phrases round-trip as data

### Implementation
- [x] T019 [P] [US1] Pydantic schemas in `backend/app/schemas/applications.py` mirroring data-model.md `applications.title`, `applications.company`, `applications.link_url`, `applications.posting_text`, `applications.location`, `applications.salary_text`, `applications.source_label`, `applications.status` and `application_events.body` (enums, trims, length limits, no `extra` fields)
- [x] T020 [US1] Service `backend/app/services/applications.py`: create, update, status transitions, dedupe keys, event writing, transactions
- [x] T021 [US1] Router `backend/app/api/applications.py` implementing contracts/api.md Applications table with audit events
- [x] T022 [US1] Celery beat tasks `send_due_reminders` (every 15 min) in `backend/app/workers/tasks.py` and `celery_app.py`; reminder email template using the mail outbox
- [x] T023 [P] [US1] Frontend board page `frontend/src/app/board/page.tsx` with six columns, status move control and filters
- [x] T024 [P] [US1] Frontend `applications/new/page.tsx` (paste text, link, manual entry; duplicate warning dialog) and `applications/[id]/page.tsx` (details, notes, timeline, interview date, reminder)
- [x] T025 [US1] Frontend API client `frontend/src/lib/applications.ts`; render all untrusted text as text nodes only; external link shown with warning before opening
- [x] T026 [US1] Make `/board` the signed-in home and update navigation in `frontend/src/app/layout.tsx`
- [x] T072 [US1] First-Applied email opt-in prompt: the first time a user marks a job Applied, show a tick box "email me this reminder" (unticked), save `email_opt_in_prompted` and `email_reminders_enabled`; test that the prompt appears once and that declining sends no email (FR-037)

**Checkpoint**: Story 1 works alone and is demonstrable.

---

## Phase 4: User Story 7 - Keep existing data (P2)

**Goal**: migrated users see their data as applications.
**Independent test**: quickstart Q-7.

- [x] T027 [US7] Run migration 0012 against a restored copy of production data and record per-user before and after counts in `docs/MIGRATION_NOTES.md` (no personal data)
- [x] T028 [P] [US7] Tests that migrated applications appear through the Story 1 API for the owning user only
- [x] T029 [US7] Frontend notice on first visit after migration explaining where saved jobs and cover letters went and that old recommendations are retired; dismissal stored in `users.migration_notice_dismissed_at` via `PATCH /me` (`dismiss_migration_notice`)

---

## Phase 5: User Story 2 - Fit check and ranking (P2)

**Independent test**: quickstart Q-5.

- [x] T030 [P] [US2] Tests `backend/app/tests/test_fit_checks_api.py`: success, no profile 409, no text 409, ranking own jobs only, unranked list, rate limit on suggestions, AI down returns deterministic result
- [x] T031 [P] [US2] Schemas `backend/app/schemas/fit.py` mirroring data-model.md `fit_checks.matched_skills`, `fit_checks.missing_skills`, `fit_checks.suggestions` and `fit_checks.match_ratio`
- [x] T032 [US2] Service `backend/app/services/fit.py`: deterministic skill matching reusing the resume extractor's skill list; optional AI suggestions via `ai_gateway` (max 5)
- [x] T033 [US2] Router `backend/app/api/fit_checks.py` per contract; audit `fit_check.run` and `fit_check.rank`
- [x] T034 [P] [US2] Frontend fit panel on the application page and ranking view `frontend/src/app/applications/ranking/page.tsx`; label every result as a suggestion

---

## Phase 6: User Story 3 - Cover letters and short answers (P3)

**Independent test**: quickstart Q-6.

- [x] T035 [P] [US3] Tests `backend/app/tests/test_drafts_api.py`: generate both kinds, `generated_text` never changes on edit, ownership, rate limit, AI failure stores nothing final, no submit route exists
- [x] T036 [P] [US3] Schemas `backend/app/schemas/drafts.py` mirroring data-model.md `drafts.prompt_label`, `drafts.generated_text` and `drafts.edited_text`
- [x] T037 [US3] Service `backend/app/services/drafts.py` using `ai_gateway` with minimal profile summary
- [x] T038 [US3] Router `backend/app/api/drafts.py`; audit `draft.generate`, `draft.edit`, `draft.delete`
- [x] T039 [P] [US3] Frontend drafts panel with editor, copy button and suggestion label; no send or submit control

---

## Phase 7: User Story 4 - Interview preparation (P4)

**Independent test**: quickstart Q-8.

- [x] T040 [P] [US4] Tests `backend/app/tests/test_interview_prep_api.py`: bounded questions, practice feedback, salary-figure post-check, ownership, rate limit, refresh behaviour
- [x] T041 [P] [US4] Schemas `backend/app/schemas/interview_prep.py` mirroring data-model.md `interview_preps.questions`, `interview_preps.negotiation_notes`, `practice_answers.answer_text` and `practice_answers.feedback_text`
- [x] T042 [US4] Service `backend/app/services/interview_prep.py` (question generation, feedback, negotiation notes with general-guidance guardrail)
- [x] T043 [US4] Router `backend/app/api/interview_prep.py`; audit events per contract
- [x] T044 [P] [US4] Frontend prep panel (questions, answer box, feedback, negotiation notes)

---

## Phase 8: User Story 5 - Routine and wellbeing (P5)

**Independent test**: quickstart Q-10.

- [x] T045 [P] [US5] Tests `backend/app/tests/test_routine_api.py`: goal bounds, progress, streak reset wording, check-in rate limit, private check-ins, delete, nudges off blocks nudge but not follow-up reminders
- [x] T046 [P] [US5] Schemas `backend/app/schemas/routine.py` mirroring data-model.md `weekly_goals.target_per_week`, `weekly_goals.email_reminders_enabled`, `check_ins.rating` and `check_ins.note`
- [x] T047 [US5] Service `backend/app/services/routine.py` (computed progress and streak in Singapore time)
- [x] T048 [US5] Router `backend/app/api/routine.py`; beat task `weekly_nudges` (Monday 09:00 SGT) with supportive wording reviewed against FR-018
- [x] T049 [P] [US5] Frontend `frontend/src/app/routine/page.tsx` (goal, progress, streak, check-in, nudge switches)

---

## Phase 9: User Story 6 - Guidance (P6)

**Independent test**: quickstart Q-11.

- [x] T050 [P] [US6] Tests `backend/app/tests/test_guidance_api.py`: only published shown, admin-only writes, exact-host allowlist (including `swda.gov.sg` and `tal.sg`, rejecting other hosts), publishing without `last_reviewed_on` rejected (422), overdue flag after 12 months, audit on admin change
- [x] T051 [P] [US6] Schemas and service for guidance mirroring data-model.md `guidance_items.slug`, `title`, `summary`, `official_url`, with the exact-host allowlist from plan.md "Approved Guide Link Hosts"
- [x] T052 [US6] Routers `backend/app/api/guidance.py` and admin guidance routes in `backend/app/api/admin.py`, including `overdue` filtering and `next_review_due`
- [~] T053 [US6] Seed the five guide topics from `specs/001-job-search-companion/content/guide-drafts.md` (notice-periods, cpf-basics, work-passes, salary-norms, job-seeker-support) through a seed migration as unpublished; the owner reviews each topic against its official page, sets `last_reviewed_on`, then publishes (FR-036)
- [x] T073 [US6] Admin page listing guide topics with an "overdue for review" badge and a "mark reviewed" action (FR-036)
- [x] T054 [P] [US6] Frontend `frontend/src/app/guide/page.tsx` and topic page, plus nav links to existing roadmaps and salary trends; show the "general information, not advice" notice; admin guidance page under `frontend/src/app/admin/`

---

## Phase 10: Retirement and cleanup (last; needs owner go-ahead after Q-7)

**Purpose**: remove aggregation (FR-033, Principle II, SC-008).

- [x] T055 Owner confirms Q-7 counts and a fresh backup exists (manual gate)
- [x] T056 Remove routers and services: `api/jobs.py`, recommendation and saved-job parts of `api/activity.py`, scraping and job admin routes in `api/admin.py`, `services/jobs.py`, `services/scraping.py`, `services/recommendations.py`, `services/application_history.py`, `backend/app/scrapers/`, and their tests
- [x] T057 Remove scraping tasks and beat entries from `backend/app/workers/tasks.py` and `celery_app.py`
- [x] T058 Write destructive migration `0013_companion_retire_aggregation.py` dropping retired tables and enums
- [x] T059 Remove frontend pages `jobs/`, `saved-jobs/`, `recommendations/`, `application-history/` and admin job and scraping screens; clean nav
- [x] T060 Remove the `scraper` worker and `scraper-proxy` services, Selenium and Chromium from Dockerfiles, `docker-compose.yml`, `docker-compose.prod.yml`, `infra/squid/`, deploy and CI scripts, `.env.example` entries (`ALLOWED_JOB_SOURCE_DOMAINS`, proxy settings) and dependency files
- [x] T061 Update `infra/scripts/deploy.sh` and `test-deployment.py` for the smaller service set; keep the image prune
- [x] T062 Measure `docker stats` and `free -m` on the VM (Q-9); update `docs/deploymentarchitecture.md` by hand with the new numbers and services

---

## Phase 11: Documentation, hardening and polish

- [x] T063 [P] Rewrite `README.md` features and architecture overview for the Companion (top sections done in the pivot branch; operations sections after "Prerequisites" still describe the legacy scraper stack)
- [x] T064 [P] (drafted in the pivot branch; update again when design changes) Rewrite `AGENTS.md`, `docs/CODING_GUIDELINES.md` (replace the scraping section) and `CHANGELOG.md` from this spec, plan and tasks; `docs/PRD.md`, `docs/ARCHITECTURE.md` and `docs/TASKS.md` were deleted because Spec Kit files replace them; leave `docs/deploymentarchitecture.md` for T062
- [x] T065 [P] Review `docs/DEPLOYMENT.md`, `DEPLOYMENT_COMMANDS.md`, `security-hardening.md`, `infra/ci/security-checks.md` and `infra/security/README.md` for scraper references and fix them
- [x] T066 Run full CI suite (backend tests with at least 70% coverage on critical modules, frontend lint and build, Semgrep, Bandit, Gitleaks, Trivy, dependency scan) and fix findings
- [~] T067 Run every scenario in quickstart.md (Q-1 to Q-14) and record the results; tick corresponding boxes only now
- [x] T068 Privacy pass: confirm account deletion (Q-12) and admin visibility limits (Q-14); add the privacy note about backups and check-ins (R-11)

---

## Phase 12: Account lifecycle, privacy and measurement (added after clarify and analyze)

- [x] T074 Implement `warn_and_delete_inactive_accounts` in `backend/app/workers/tasks.py` and `backend/app/services/inactivity.py` (FR-038, research R-14): 12 months since `users.last_login_at` sends a warning email and sets `users.inactivity_warned_at`; 30 days later with no sign-in the account is deleted through the existing account deletion service; admin accounts are never auto-deleted; audit `account.inactivity_warned` and `account.inactivity_deleted`
- [x] T075 [P] Tests `backend/app/tests/test_inactivity.py`: warning at 12 months, no early warning, sign-in clears warning, deletion only after 30 days, undeliverable address, deactivated and admin accounts, all user-owned rows removed, audit entries without personal content
- [x] T076 [P] Tests `backend/app/tests/test_account_deletion_cascade.py`: every new user-owned table (applications, events, fit checks, drafts, interview preps, practice answers, weekly goals, check-ins, AI consents) is empty for a deleted user; add a documented post-restore re-deletion procedure to `docs/DEPLOYMENT.md` and note the 14-day backup retention (FR-029)
- [x] T077 [P] Tests `backend/app/tests/test_admin_privacy.py`: no admin response contains posting text, notes, drafts, check-ins, resume text or prompts (FR-031, research R-10)
- [x] T078 [P] Performance smoke checks for SC-001 and SC-002 (add-a-job round trip, fit-check response time with a mocked provider) in `backend/app/tests/test_performance_smoke.py`
- [x] T079 Record SC-003 and SC-009 as post-launch measurements: add a short optional feedback prompt (no personal content stored) or document the manual survey method in `specs/001-job-search-companion/quickstart.md`
- [x] T080 Write the user-facing privacy notice (what is stored, AI consent text and version, 14-day backup retention, 12-month inactivity rule, deletion) as a page under `frontend/src/app/privacy/` and link it from registration and the consent dialog
- [x] T082 Audit retention after deletion (FR-029, research R-15): migration step in `0012` dropping the `audit_logs.user_id` foreign key and adding `audit_logs.subject_deleted_at`; in the account deletion service strip `ip_address`, `user_agent` and `details_json` and set `subject_deleted_at` in the same transaction; daily beat task purging rows 12 months after deletion
- [x] T083 [P] Tests `backend/app/tests/test_audit_retention.py`: user id kept and personal fields removed after deletion, rows purged only after 12 months, other users' rows untouched, deletion is atomic
- [x] T084 Data export (FR-039, R-15): service `backend/app/services/data_export.py` and router `backend/app/api/data_export.py` (`POST /me/export`) streaming a ZIP with `data.json` and the user's resume files; password re-entry, 3 per day, audit `account.export`
- [x] T085 [P] Tests `backend/app/tests/test_data_export.py`: only the requester's data, no password hashes, tokens or internal paths, wrong password gives a generic 403, rate limit 429, content matches stored records, audit entry without content (SC-011)
- [x] T086 [P] Frontend "Download my data" button with password confirmation on `frontend/src/app/account/`
- [x] T081 Review `specs/001-job-search-companion/checklists/security-privacy.md` item by item, fix or record a decision for every unchecked item, and tick it only after review

---

## Dependencies and order

- T069 to T071 (AI consent) must be done before any AI task: US2 suggestions, US3, US4.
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

---

## Implementation notes (Phase 1 and 2, branch `impl/phase-1-foundations`)

Evidence and deviations for T001 to T014 and T069 to T071. Details and commands are in the pull request description.

- **T001**: baseline 295 backend tests passed before any change; CI/CD on `main` (f120e0e) was green.
- **T008 finding**: `application_history` never records an "applied" action (its allowed actions are `job_saved`,
  `job_unsaved`, `cover_letter_generated`, `cover_letter_edited`, `recommendations_refreshed`), so no legacy row maps to
  `APPLIED`. The rule exists as an empty `APPLIED_HISTORY_ACTIONS` set in 0012 and is tested with a synthetic action.
  All migrated applications are `SAVED`.
- **T008 finding**: a legacy cover letter may hold up to 20,000 characters but `drafts` allows 8,000. 0012 stops with a
  count (and changes nothing) if any letter is longer rather than truncating the user's own writing. Fields copied from
  the shared posting (title, company, location, text, link) are fitted to the new limits; a link that is not plain https
  is left empty. Owner decision needed before production if the pre-deploy count query finds any such letter (T027).
- **T004**: the scrapers still exist until T056 to T060, so `app/scrapers` is on an explicit `LEGACY_UNTIL_RETIREMENT`
  list in `test_no_outbound.py`; the test fails when that path disappears so the list cannot be left behind.
- **T005/T006/T007**: enumerations are `VARCHAR` plus `CHECK` allowlists (the existing convention) rather than native
  PostgreSQL enum types, so 0013 has no enum types to drop for them. Length checks use `length()`, equivalent to
  `char_length()` on PostgreSQL and also valid on the SQLite test engine. `audit_logs` changes in data-model.md belong to
  T082 and are not in 0012; T082 shipped as the new revision `0012b` instead (0012 was already deployed).
- **T009**: `require_owned` uses the contract wording (`404 Not found`, audit event `authz.denied`). The older
  `assert_owner_or_admin` and `log_authorization_denied` keep their existing wording (`authorization.denied`); they are
  retired or aligned as their routes are replaced.
- **T012**: presets live in `backend/app/security/rate_limit.py` as listed in the task and wrap the existing limiter in
  `backend/app/core/rate_limit.py`.
- **T013**: only the routers that exist so far are registered (`/me/ai-consent`); each later story registers its own
  router in its own task. The audit event names for all later stories are defined now in `AuditEvent`.
- **T069**: the AI provider setting is new (`AI_PROVIDER`, `GEMINI_AI_MODEL`, ...) so the gateway does not depend on the
  cover-letter settings that retire with the old feature. Consent grants are `StrictBool`, so values such as `"yes"` or
  `1` are rejected rather than treated as consent. The AI provider's terms on retention and training (spec
  Assumptions) still need to be verified by the owner before AI features go live.
- **Not run here**: Docker Compose, Redis (tests use fakeredis, as before), Semgrep, Gitleaks, Trivy and the Selenium
  smoke test. CI covers them on the pull request.

## Implementation notes (Phase 3, branch `impl/phase-3-tracker`)

- **T072 storage**: the contract puts reminder preferences in `weekly_goals`, whose `PUT /routine/goal` endpoint only
  arrives with US5 (T048), and `target_per_week` is NOT NULL. Rather than add an endpoint outside the contract,
  `POST` and `PATCH /applications` accept an optional boolean `email_reminders_opt_in`, and the application response
  carries `email_opt_in_prompt` (true once, the first time a job is marked Applied). Both flags are stored on the user's
  `weekly_goals` row, which is created on first need with `target_per_week = 5` (`DEFAULT_WEEKLY_TARGET`). US5 must treat
  that row as existing and let the user change the target. The prompt is recorded as shown when it is returned, so it
  never appears twice; declining leaves email off.
- **Reminder semantics**: `follow_up_at` defaults to `applied_on + 7 days` at 09:00 Singapore time (fixed UTC+8 offset).
  Changing `follow_up_at` clears `follow_up_sent_at`, which re-arms it; entering OFFER, REJECTED or WITHDRAWN clears a
  pending date; sending is idempotent through `follow_up_sent_at`. The in-app reminder is the `REMINDER_SENT` event plus
  `reminder_due` on the application; dismissing it means removing `follow_up_at`. Email opt-in is read at send time, so
  turning it off applies before the next email.
- **Duplicates** are a service check on `(user, link_key)` or `(user, dedupe_key)`; editing an application never raises a
  duplicate warning (only creation does), and `duplicate-check` stores nothing.
- **Instants** (`follow_up_at`, `interview_at`) are normalised to UTC in the schema; a value without an offset is read as UTC.
- **T026**: sign-in, two-factor confirmation and `/` for a signed-in user now land on `/board`. Two existing assertions
  that pinned the post-sign-in redirect to `/account` were updated to `/board`; no other assertion was changed.
- **Verification**: 40 new backend tests and the full backend suite; frontend lint, build, `test:tracker` (new),
  `test:frontend-flows`, `test:auth-pages`, `test:consent`. The UI was also driven in Chromium (Playwright) against a
  local API on PostgreSQL and Redis: hostile markup rendered as text and executed nothing, the link needed a click-through
  warning, the duplicate warning appeared, and the email prompt appeared once and started unticked.
- **Not run here**: Docker Compose, Semgrep, Gitleaks, Trivy and the Selenium smoke test (CI covers them on the pull request).

## Implementation notes (Phase 4, branch `impl/phase-4-migrated-data`)

- **T027 is still open** (not ticked): it needs a restored copy of production data, which this environment does not
  have. Nothing in T028 or T029 depends on it, but if the counts or the over-8,000-character cover letter check turn up
  a problem, migration 0012 (and possibly the T028 expectations) must be revisited before first deploy.
- **T028**: `test_migrated_applications_api.py` runs the real 0012 migration on a throw-away PostgreSQL schema, then
  signs users in through the real endpoints and checks the Story 1 API: per-user counts (5, 1, 0), detail text and trail,
  fitted title and company, a non-https link left empty, foreign access returning the identical 404 with `authz.denied`
  entries on every route, duplicate detection against migrated dedupe keys, and moving a migrated job to Applied. It is
  skipped, never faked, when PostgreSQL is unreachable (CI provides it).
- **T029**: `PATCH /me` accepts `dismiss_migration_notice` (strict boolean; only `true` acts; the first timestamp is
  kept) and `GET`/`PATCH /me` return `show_migration_notice`, true while the user has any application with
  `migrated_from_job_id` and has not dismissed. The notice is shown at the top of the board. Its wording says cover
  letters were kept and attached to the matching job (true in the data); revisit it when the drafts screen (T039) and
  the retirement phase land.
- **Verification**: full backend suite and Bandit pass; frontend lint, build and all four test scripts pass; the notice
  was driven in Chromium (shown, dismissed, stays hidden after reload). Not run here: Docker Compose, Semgrep, Gitleaks,
  Trivy and the Selenium smoke test (CI covers them on the pull request).

## Implementation notes (Phase 5, branch `impl/phase-5-fit-check`)

- **Matching** (`services/fit.py`) is deterministic: taxonomy skills (names and aliases from `app/data/skills.json`) that
  occur as whole words in the posting, compared with the skills of the user's latest `COMPLETED` extraction on a `STORED`
  resume. `match_ratio = matched / skills found in the posting`, rounded to 3 places; a posting with no known skills gives
  empty lists and a ratio of 0 (the UI says there is nothing to compare). Taxonomy terms of one or two letters (`go`, `r`,
  `hr`, `pr`, ...) are not matched because they hit ordinary words; `c#` is the only exception. The result is that those
  skills are not detected from posting text. Prompt-injection-looking profile entries are ignored.
- **Suggestions** go through `ai_gateway` only when `include_suggestions` is true: consent first (403 `AI consent
  required`), then the AI rate limit (429), both before anything is stored. Only skills, years of experience and the
  matched and missing lists are sent about the user, plus the posting in an untrusted block. Output must be at most five
  strings; promise language ("guarantee", "you will get", ...) is dropped, markup stripped. Any other AI failure (provider
  down, bad JSON, more than five items) keeps the deterministic result with `suggestions: null` and
  `suggestions_unavailable: true`; nothing is invented.
- **Ranking** recomputes the deterministic match on the fly for the user's most recent 200 applications with text (and lists
  up to 200 without text as `unranked`); it stores nothing and never calls the gateway. It returns 409 `Upload a resume
  first` without a profile. `fit_check.rank` is audited with counts only.
- **Route order**: `fit_checks_router` is registered before `applications_router` so `/applications/ranking` is not read
  as an application id.
- **Bug found by the tests**: a nullable JSON column stored Python `None` as the JSON value `null`, which fails the array
  CHECK on `fit_checks.suggestions` on both SQLite and PostgreSQL. `FitCheck.suggestions` now uses
  `none_as_null=True` (`JSON_NULLABLE_TYPE`); interview prep and any later nullable JSON column must do the same.
- **Response additions** to the contract: `disclaimer`, `suggestions_unavailable` on a run; ranking returns
  `{ranked: [{application, match_ratio, matched_count, missing_count}], unranked, is_suggestion}`; `409` details are
  `Upload a resume first` and `Add the job's text first`.
- **Verification**: 17 new backend tests and the full backend suite, Bandit; frontend lint, build, `test:tracker`,
  `test:frontend-flows`, `test:auth-pages`, `test:consent`. Chromium against a local API on PostgreSQL: fit check shows
  matched and gap skills with the label, the consent dialog appears for AI suggestions, and with no provider configured the
  deterministic result stays with the "not available right now" message; ranking lists own jobs and the text-less one apart.
  **Not run**: a real AI provider call (none configured here; provider terms still need owner verification), Docker
  Compose, Semgrep, Gitleaks, Trivy and the Selenium smoke test (CI).

## Implementation notes (Phase 6, branch `impl/phase-6-drafts`)

- **Generation** (`services/drafts.py`): resume profile required (409 `Upload a resume first`), then consent (403) and the AI
  rate limit (429) inside `ai_gateway`, all before anything is stored. A job without posting text still works from its title,
  company and location. The profile summary is skills (at most 50) and years of experience only: no name, contact detail,
  file name or raw resume text. The job and, for short answers, the question each travel as separate untrusted blocks; the
  tone is a fixed enum mapped to constant wording.
- **Failure behaviour**: a provider error, unusable JSON, an empty or over-8,000-character reply, or a reply containing outcome
  promises ("guarantee", "you will get", ...) stores nothing, writes no `draft.generate` audit entry and returns
  `503 {"detail": "Drafts are unavailable right now. Please try again later."}`. Because the promise check applies to the whole
  letter, a letter that says "I guarantee my commitment" is rejected and the user can simply retry; this follows FR-010.
- **Editing**: `PATCH /drafts/{id}` accepts only `edited_text` (1 to 8,000, no NUL); `generated_text` is not an accepted field and
  is never written after creation. The UI offers "Back to original", which only resets the text box until the user saves.
- **Contract**: `kind` and `prompt_label` are cross-checked (a short answer needs the question, a cover letter must not have
  one). Draft responses always carry `is_suggestion` and `disclaimer`. `GET /applications/{id}/drafts` returns the latest 50.
- **No submit route**: a test lists every OpenAPI path containing `draft` and fails if any other method or path (send, submit,
  export, email, share) appears; a frontend test checks the panel has no send, submit, mailto or window.open control.
- **Shared helper**: `contains_outcome_promise` now lives in `ai_gateway` and is used by both fit suggestions and drafts (the
  standalone `100%` phrase was dropped from the list, since it is ordinary wording in a cover letter). Test helpers
  `add_profile` and `consent` moved to `app/tests/application_helpers.py`.
- **Verification**: 19 new backend tests and the full backend suite, Bandit; frontend lint, build and all four test scripts.
  Chromium against a local API on PostgreSQL with the provider call replaced by a stand-in outside the repository: consent
  dialog, cover letter and short answer creation, edit saved and kept after reload, back to original, copy to clipboard, and a
  hostile question shown as text with no element created. **Not run**: a real AI provider (none configured here; provider
  retention and training terms still need owner verification before AI goes live), Docker Compose, Semgrep, Gitleaks, Trivy and
  the Selenium smoke test (CI).

## Implementation notes (Phase 7, branch `impl/phase-7-interview-prep`)

- **Generation** (`services/interview_prep.py`): needs the job's posting text (409 `Add the job's text first`); consent (403) and
  the AI rate limit (429) are checked in `ai_gateway` before anything is stored. No resume data is sent: only job title,
  company and posting text, each in a delimited untrusted block. Questions are limited to 10 of at most 300 characters and get ids
  1..n; negotiation notes are at most 4,000 characters.
- **Idempotent**: a repeat `POST` serves the stored preparation (200, no AI call). `?refresh=true` replaces the questions and
  deletes the old practice answers (the UI asks for confirmation first).
- **Guardrails** (FR-014, FR-010): notes containing a specific salary figure or any outcome promise are rejected, as are
  feedback replies with promises; rejection returns the generic 503, stores nothing and writes no success audit entry. The
  salary check is best effort (currency amounts, `8k`, large grouped numbers) and cannot catch amounts spelled out in words.
- **Practice answers**: each submission creates a new row (earlier versions kept, newest first); only the question and answer
  are sent. Hostile answer text is stored verbatim and shown as text.
- **Audit**: `interview_prep.generate` (refresh flag and question count), `interview_prep.feedback` (question id),
  `interview_prep.delete`; no content in any entry. Foreign ids return the identical 404 plus `authz.denied`.
- **Frontend**: `InterviewPrepPanel` in the application detail page: consent dialog, questions, answer boxes with labelled
  feedback, negotiation notes with a general-guidance note, refresh and delete confirmations; text nodes only.
- **Verification**: 30 new backend tests; the full backend suite passes (exit 0, no failures); Bandit at the CI threshold
  (`--severity-level high` is what CI uses; the existing High findings are all in older files: `config.py`, scrapers,
  `resumes.py`, `celery_app.py`, none in Phase 7 code); frontend lint, build and all four test scripts pass.
  **Not run**: a Chromium check of the new panel, a real AI provider (none configured; provider retention and training terms
  still need owner verification before AI goes live), Docker Compose, Semgrep, Gitleaks, Trivy and the Selenium smoke test (CI).

## Implementation notes (Phase 8, branch `impl/phase-8-routine`)

- **Decision (nudge delivery)**: the spec says nudges are "sent" but only reminder email is opted in (FR-037). To avoid
  emailing anyone who did not opt in, the weekly nudge email goes only to users with nudges on and reminder email on; every
  user with nudges on also sees the nudge text on the routine page. Say if you want nudge email to be separate from the reminder
  switch (that needs a new column and migration, which this phase does not add).
- **Idempotency without a new audit event**: `contracts/api.md` and a test pin the audit event list at 24 names, so
  `weekly_nudges` claims each goal and week with a Redis key (8-day expiry) instead. A repeat run or second worker sends
  nothing; if Redis is unreachable the send is skipped rather than duplicated.
- **Where things live**: `services/routine.py` (computed progress and streak in Singapore time, goal and check-in helpers,
  `send_weekly_nudges`), `api/routine.py`, `schemas/routine.py`, beat entry `weekly-wellbeing-nudges` in `celery_app.py`, task
  `weekly_nudges` in `workers/tasks.py`. `PUT /routine/goal` now exists; the T072 workaround (`email_reminders_opt_in` on
  applications) still works and writes the same `weekly_goals` row.
- **Privacy**: check-in notes are never in audit entries, emails or logs; only the rating is audited. Nudge emails carry
  counts and the weekly target only.
- **Wording (FR-018)**: all nudge, streak and email text is checked in tests against a list of shaming or pressuring words;
  the streak at zero reads "No streak right now, and that is completely fine."
- **Verification**: 30 new backend tests and the full backend suite pass (exit 0); frontend lint, build and all four test
  scripts pass; Chromium against a local API on a throwaway PostgreSQL database: progress, goal save, out-of-range message,
  nudge text hidden when off, email switch kept after reload, check-in with hostile markup shown as text (no element created),
  delete. **Not run**: Docker Compose, Semgrep, Gitleaks, Trivy and the Selenium smoke test (CI); an actual Monday run of the
  beat schedule and real email delivery (the task is tested by calling the service with a fixed clock and by checking the
  schedule entry).

## Implementation notes (Phase 9, branch `impl/phase-9-guidance`)

- **T053 is `[~]`, deliberately**: the seed migration is written and tested, but the task also says the owner reviews each topic
  against its official page, sets `last_reviewed_on` and publishes (FR-036). That cannot be done by the agent, so all five topics
  ship **unpublished with no review date** and the guide is empty for users until the owner publishes from `/admin/guidance`.
  Tick T053 once that has been done in production.
- **Migration name**: `0012a_companion_guidance_seed` (revision chain 0012 -> 0012a), so the name `0013` stays reserved for the
  destructive retirement migration (T058), which will chain after it. The seed inserts only slugs that do not already exist, so a
  re-run or an owner-edited topic is never overwritten; its downgrade removes only never-reviewed, unpublished seed rows.
- **Summaries and links**: the five summaries are copied verbatim from `content/guide-drafts.md`. Each draft lists extra official
  URLs and reviewer notes, but `guidance_items` has one `official_url`, so only the main URL is seeded; the extra URLs and the open
  questions in the reviewer notes (for example the CPF remark on pay in lieu, whether to mention the Shortage Occupation List,
  and the dated occupational-wages link) remain in the drafts file for the owner. The seeded hosts (`www.mom.gov.sg`,
  `www.cpf.gov.sg`, `stats.mom.gov.sg`, `www.swda.gov.sg`) are all on the approved list; a test checks this.
- **Allowlist** (`schemas/guidance.py`): exact hostname match on the parsed URL, https only, no credentials or port. Tests cover
  every approved host, `swda.gov.sg` and `tal.sg`, and rejection of look-alikes (`mom.gov.sg.evil.com`, `evilmom.gov.sg`,
  subdomains, `@` tricks, backslashes, IP addresses, other schemes).
- **Review rules (FR-036)**: publishing needs a review date (API 422 and the existing database CHECK); the review date cannot be in
  the future; overdue and `next_review_due` are computed, not stored.
- **Where things live**: `services/guidance.py`, `api/guidance.py`, admin routes in `api/admin.py`, `schemas/guidance.py`; frontend
  `/guide`, `/guide/[slug]`, `/admin/guidance` (linked from the admin dashboard), nav links Guide, Roadmaps and Salary trends.
  The official link opens through the existing click-through warning component, and the notice is shown on the list and topic.
- **Verification**: 70 new backend tests (66 for the guidance API, allowlist and review rules, and 4 PostgreSQL seed-migration tests; the 0012
  migration tests still pass); the full backend suite; Bandit on the new modules; frontend lint, build and all four test scripts;
  Chromium against a local API on a throwaway PostgreSQL database after `alembic upgrade head`: users see an empty guide until
  publishing, an ordinary user gets 403 from the admin API, the admin page shows five topics with publish disabled until reviewed,
  mark reviewed then publish, the user then sees the topic with the review date, notice, roadmap and salary-trend links, the
  official link only becomes an anchor after the warning, and an unpublished topic page shows "not available".
  **Not run**: checking the official pages themselves (owner task), Docker Compose, Semgrep, Gitleaks, Trivy and the Selenium
  smoke test (CI).

## Implementation notes (Phase 12, part 1, branch `impl/phase-12-lifecycle`)

- **T076 (found a real bug)**: account deletion is a soft delete, so foreign-key cascades never fire and the companion
  tables (applications, events, fit checks, drafts, interview preps, practice answers, check-ins, goals, consents,
  user roadmaps) were not being emptied. `services/accounts.py` now has `erase_account` and `purge_user_data`; user
  deletion and inactivity deletion both use them. `re_erase_users` plus `python -m app.cli re-erase-users --user-ids ... --yes`
  support the post-restore procedure documented in `docs/DEPLOYMENT.md` section 12.3a (also states 14-day backup retention).
- **T082**: new migration `0012b_companion_audit_retention` (chains after `0012a`; **Phase 10's 0013 must use it as
  `down_revision`**). Drops the `audit_logs.user_id` foreign key, adds `subject_deleted_at` + index. Deletion strips
  `ip_address`, `user_agent`, `details_json` and sets the marker in the same transaction as the deletion; the beat task
  `purge_deleted_account_audit_rows` removes rows 12 months later. Migration test runs on PostgreSQL (upgrade, rows with
  an unknown id, downgrade, re-upgrade). `test_migrated_applications_api.py` now upgrades its throw-away schema to 0012b
  because the models describe the current schema.
- **T074/T075**: `services/inactivity.py`; beat at 03:20 SGT. "Sign-in" is the existing `last_login_at` assignment at
  password success (before two-factor), so a completed password step cancels the warning. Undeliverable addresses
  (tombstones, no `@`) get no email but the flag and audit still apply. The audit entry for a warning records only
  `email_queued`; deletion records no details.
- **T077**: every `GET /admin*` route (taken from the OpenAPI document) is called with an admin session against a user with
  sentinel text in every content table; none of the sentinel text or content field names appear.
- **Verified**: full backend suite (exit 0), Bandit on the changed services and CLI (clean). **Not run**: frontend (no
  frontend change), Docker Compose, Semgrep, Gitleaks, Trivy (CI).

## Implementation notes (Phase 12, part 2, branch `impl/phase-12-export`)

- **T084**: `services/data_export.py` exports an explicit column allowlist per table (so hashes, tokens, `file_path`,
  `stored_filename` and `file_hash` cannot appear) and adds resume files only when they resolve inside `UPLOAD_DIR`. The ZIP is
  built in a spooled temporary file (disk above 2 MB) and streamed in 64 KB chunks, then closed. `POST /me/export`
  counts the 3-per-day limit before checking the password so guesses are limited; a wrong password gives `403` and an
  `account.export` FAILURE audit row; success writes one row with no details.
- **T085**: 6 tests (only the requester's data, no secrets or paths, generic 403, auth/validation, 3 then 429, no audit
  content and a file outside the upload directory is skipped).
- **T086/T080**: `DataExportPanel` on the account page; `/privacy` page linked from registration and the AI consent
  dialog. The privacy text states only what the system does (stored data, no scraping, admins cannot see content, AI
  consent, 12-month inactivity + 30-day grace, 14-day backups, 12-month audit purge, export and deletion).
- **Open for the owner**: the privacy page says nothing about the AI provider's own retention or training terms (still
  to be verified by the owner); add it once confirmed.
- **Verified**: full backend suite (exit 0), Bandit on the new modules (clean), frontend `npm run lint` and `npm run build`
  (clean), and a Playwright run against `next start` with mocked API responses: privacy page renders, registration link
  present, wrong password shows the error, correct password downloads `my-job-search-data.zip`. **Not run**: the export
  through a real browser against the real backend and Nginx (large-response buffering untested), Docker Compose,
  Semgrep, Gitleaks, Trivy (CI).

## Implementation notes (Phase 12, part 3, branch `impl/phase-12-verification`)

- **T078**: `test_performance_smoke.py` measures add-a-job plus board (SC-001, 30 s), a fit check with a mocked provider
  that sleeps 0.3 s (SC-002, 20 s) and a 1,000-application export (SC-011, 120 s). Observed on the in-memory test stack:
  0.07 s, 0.34 s and 0.18 s. These prove the application code adds no meaningful delay; they say nothing about the real
  provider, PostgreSQL under load or the t3.small. Real-server numbers are still to be taken after launch.
- **T079**: chose the manual survey method (no feedback prompt, so no personal content is stored); method written in
  `quickstart.md`. SC-003 and SC-009 stay "not yet measured" until real users exist.
- **T081**: review recorded in `checklists/security-privacy.md` (evidence per item group). No item was unticked. Open:
  CHK016 (owner must verify the AI provider's retention and training terms); full enforcement of CHK031-035 and
  verification of CHK044, CHK045 and CHK047 wait for Phase 10. The owner should still confirm the ticks.

## Implementation notes (T068, branch `impl/phase-12-privacy-pass`)

- **Q-12 (deletion)**: confirmed by `test_account_deletion_cascade.py` (every user-owned table and resume file empty for
  the deleted user, other users untouched, no sentinel text left in text columns) and `test_inactivity.py`.
- **Q-14 (admin limits)**: confirmed by `test_admin_privacy.py` (every `GET /admin*` route from the OpenAPI document,
  no private text or content field names).
- **R-11 note**: `/privacy` now says backups are encrypted, are not edited, last 14 days, and may hold check-ins and
  their notes for up to 14 days after deletion; `docs/DEPLOYMENT.md` 12.3a says the same for operators.
- **Verified**: the four test modules above (26 passed), frontend lint and build. The Q-12/Q-14 scenarios were run as
  automated tests on the test stack, not by hand on a deployed instance. The owner decision in R-11 (keep check-ins in
  backups) is unchanged; it can be revisited if the owner wants check-ins excluded.

## Implementation notes (T066, branch `impl/t066-ci-evidence`)

Evidence: CI/CD run 47830005469 on `main` (merge of PR #106, commit 2c0cad9), all jobs green including the EC2 deploy.

- **Passed in that run**: backend tests with `--cov-fail-under=70` (total coverage 86.28%), frontend lint, typecheck, auth
  and flow tests, build and Selenium smoke test, Bandit, Python dependency audit (pip-audit), `npm audit`, Gitleaks,
  Trivy (vulnerability, secret and config scan), Trivy scans of the three built images, migration check
  (single Alembic head, upgrade and verify).
- **Gaps found, then closed**: Semgrep was not a CI step (only documented). It is now in the Security Checks job
  (`p/python`, `p/owasp-top-ten`, `--error`, metrics off), with `semgrep==1.188.0` in the hash-locked
  `infra/ci/requirements-scanners.lock` (installs with `--require-hashes` on Python 3.12). Local run on `backend/app`: 0
  findings (160 rules, 103 files); the step also passed on the PR run (Security Checks green, "Run Semgrep" success).
  The coverage gate is a single total (86%); per-module figures from the same report: auth 89%, accounts 95%,
  ownership 100%, ai_gateway 97%, links 95%, data_export 100%, inactivity 100%, security/auth 98%, security/text 92%,
  all at or above 70%.
- **Limits**: Semgrep skips files matched by its default ignore patterns (tests, 60 files) and covers `backend/app` only,
  not `backend/risk_engine` or the frontend. The Deploy job is skipped on PR runs, as designed.

## Implementation notes (T027 preparation, branch `docs/t027-runbook`)

- T027 stays open: it needs the owner to run the rehearsal on the server. Added `docs/MIGRATION_NOTES.md` (procedure,
  result table, T055 gate checklist) and `infra/scripts/q7-migration-check.sql` (read-only, per-user, anonymised).
- The script was run through `psql` on a PostgreSQL database built from the migration test seed (all users OK, totals
  6 expected = 6 migrated, 0 problems; after deleting one migrated application it reported PROBLEM with 2 problems), and
  `test_q7_check_sql.py` covers the same on every CI run. It has not been run on real production data.
- Finding: 0012 is already applied in production (the deploy runs `alembic upgrade head`), so the rehearsal restores a
  backup into a throwaway container, rewinds that copy to 0011, re-runs 0012 and compares.

## Implementation notes (T027 rehearsal result, branch `docs/t027-result`)

- **T027 ticked.** Rehearsal run on 2026-12-11 against backup `20261210T223720Z`, restored into a throwaway container and
  rewound to 0011, then 0012 re-applied: totals OK, 0 problems, 0 cover letters over 8,000 characters. Counts are in
  `docs/MIGRATION_NOTES.md`.
- **Limit:** production has 2 users and no saved jobs or cover letters, so the real-data check is nearly vacuous; the
  saved-job and cover-letter paths rest on the synthetic migration tests.
- **Fix found on the way:** `infra/scripts/restore-test.sh` failed on current backups (missing application roles in the
  scratch database). It now creates the three NOLOGIN roles first. The server run used an equivalent temporary copy; the
  repository on the server is unchanged until this is deployed.
- **T055 not ticked:** the three owner gate boxes in `docs/MIGRATION_NOTES.md` are left for the owner.

## Implementation notes (Phase 10, PR A: backend code removal, branch `impl/phase10-a-backend-removal`)

- **T055 ticked** after the owner's go-ahead and the merged gate (PR #111).
- **Removed (T056):** routers `api/jobs.py`, `api/job_roles.py`, `api/activity.py` (recommendations, cover letters and
  application history, which also depended on the retired job services); the job, job-source and scraping-run routes in
  `api/admin.py`; services `jobs`, `scraping`, `recommendations`, `application_history`, `activity`, `job_roles`; schemas
  `jobs`, `activity`, `job_roles` and `AdminJobUpdateRequest`; the `scrapers/` package; and the tests that only covered them.
- **Removed (T057):** the three scraping tasks and their beat entries and queue routes. Kept: `deliver_mail`, `healthcheck`,
  `extract_resume`, reminders, weekly nudges, inactivity warn/delete and audit purge.
- **Owner decision (2026-12-11):** `/salary-trends` and `/job-roles*` were computed from scraped postings, so they are removed
  too; FR-020, the spec and `contracts/api.md` now say so. `/roadmaps*` (the user's own roadmaps) is unchanged. The frontend
  salary and role pages still call the removed routes until PR C.
- **Kept on purpose for PR B:** the models for the old tables (`models/job.py`, `models/activity.py`), the old-table lines in
  `purge_user_data`, and the old-table counts in the admin user detail, so account deletion still covers every table that
  exists until 0013 is deployed. `app/core/pagination.py` now holds the shared page-size constants.
- **Infra pieces needed to keep CI green:** removed the "Verify native Chromium sandbox" step and
  `infra/scripts/test-scraper-sandbox.py` (it imported `app.scrapers`), and the restricted-scraper block in
  `infra/scripts/test-database-security.py` (it imported `app.services.scraping`). The scraper container, role and proxy stay for PR D.
- **Tests:** `test_no_outbound.py` no longer has a legacy exemption list (the whole tree is scanned; `app/scrapers` must not
  return); audit event names stay at 24 (`test_audit_events.py` unchanged and passing). Edited `test_admin_phase11.py`,
  `test_security_phase12.py`, `test_business_logic_rules_extra.py`, `test_unit_core_helpers_extra.py`,
  `test_backend_api_contracts_extra.py` (now uses `/auth/login`) and `test_authorization.py`.
- **Verified locally** (PostgreSQL 16 in Docker, Windows): backend suite with `--cov=app --cov-fail-under=70` reaches 88%.
  Six tests fail identically on unmodified `origin/main` on this machine (two timezone assertions in
  `test_application_reminders.py`, three resume-parser tests, one rate-limit test), so they are local environment issues, not regressions.
- **Not run locally:** Bandit, Semgrep, Gitleaks, Trivy, pip-audit (not installed here); CI runs them on the pull request. Reopen T056/T057 if CI disagrees.

## Implementation notes (Phase 10, PR B: destructive migration, branch `impl/phase10-b-retire-migration`)

- **T058 ticked.** `backend/alembic/versions/0013_companion_retire_aggregation.py`, revision id `0013_retire_aggregation`
  (the requested id `0013_companion_retire_aggregation` has 33 characters and `alembic_version.version_num` is varchar(32);
  the migration test caught it), `down_revision = "0012b_companion_audit_retention"`. `alembic heads` shows one head.
- **Drops** (foreign-key order, each `IF EXISTS`): `application_history`, `recommendations`, `saved_jobs`,
  `cover_letters`, `scraping_runs`, `job_postings`, `job_sources`, plus the enum `scraping_run_status` and any `job_*`
  enum in the schema. The real schema has no such enums (status columns use CHECK constraints), so that step is a guard.
  Untouched: users, resumes, resume_extractions, `job_role_roadmaps`, audit_logs and every companion table.
- **Safety check before any drop:** every saved job and cover letter must have its migrated application (matched on user and
  `migrated_from_job_id`) and every cover letter its migrated draft; otherwise it raises with counts only and drops nothing.
  Limit to know: a user who deleted a migrated application after 0012 makes that pair fail the check, and the operator
  must decide. The 2026-12-11 rehearsal found 0 saved jobs and 0 cover letters in production, so it passes there.
- **Downgrade** is a documented no-op; rollback means restoring the pre-deploy backup.
- **Code removed with the tables:** models `job.py` and `activity.py`, the `User` relationships, `ScrapingRunStatus`, the old-table
  deletes in `purge_user_data`, and the four old-table counts in the admin user detail response (`saved_job_count`,
  `recommendation_count`, `cover_letter_count`, `application_history_count`; the admin frontend reads them until PR C).
- **Deploy order matters:** `deploy.sh` runs `alembic upgrade head` and then `provision-db-roles.sh`. The script granted the
  scraper role on `job_sources`, `job_postings` and `scraping_runs`; those grants are removed here, otherwise the deploy
  would stop at the first GRANT on a dropped table. The scraper role itself stays for PR D.
- **Tests:** new `test_migration_0013.py` (11 tests, PostgreSQL): drops exactly the retired tables and enums, per-user counts
  unchanged for resumes, extractions, roadmaps, audit rows, applications, events and drafts, refusal when a saved job has no
  application, a cover letter has no draft or no application, partial earlier run completes, drop step repeats safely,
  downgrade is a no-op, models match the schema (no table drift), id length and parent. The 0012, 0012a and 0012b
  migration tests still pass unchanged. `test_models.py` now asserts the retired tables are gone from the metadata.
- **Verified locally** (PostgreSQL 16 in Docker): `alembic upgrade head` on an empty database ends at
  `0013_retire_aggregation`; full backend suite 88% coverage, with the same six Windows-only failures as `origin/main`.
  Not run locally: Bandit, Semgrep, Gitleaks, Trivy, pip-audit (CI runs them).
- **Not changed:** `infra/scripts/q7-migration-check.sql` still reads the old tables; it is only for rehearsals before 0013.

## Implementation notes (Phase 10, PR C: frontend removal, branch `impl/phase10-c-frontend`)

- **T059 ticked.** Removed pages `jobs/`, `saved-jobs/`, `recommendations/`, `application-history/`, `cover-letters/`,
  `salary-trends/`, `roadmaps/` and `admin/scraping-runs/`, and their components (job browser and detail, saved jobs,
  recommendations, cover letters panel and editor, application history, scraping run detail, role catalogue and detail,
  salary trend panel and chart). `lib/api.ts` lost the job, source, scraping run, salary, role, saved job, recommendation, cover
  letter and history types plus the four old counts on `AdminUserDetail`.
- **Admin:** `AdminScrapingPanel` became `AdminDashboardPanel` and now shows health, users, and the audit log with filters (the
  jobs, sources and scraping sections, and the scraping and job audit filter options, are gone). The user detail pages show
  the resume count only.
- **Nav and links:** `AppNav` drops Roadmaps and Salary trends; `HomeHub` cards now point to the board, add a job, ranking,
  routine, guide and resume (the admin card says Manage); the guide list no longer links to roadmaps or salary trends; the
  resume page lost its "Browse jobs" link. A search finds no remaining link to a removed route.
- **Decision to confirm:** the `/roadmaps` pages were the job-role catalogue (they read `/job-roles`), so they went with it.
  The backend `/roadmaps*` API stays (FR-020) but has no page now. Spec FR-020 and the contract say so.
- **Tests:** `frontend-flows.test.mjs`, `tracker.test.mjs` and the Selenium route list updated to the remaining pages; the
  admin test now also asserts no scraping or job-source calls.
- **Verified locally:** `npm run lint` (0 warnings), `npm run typecheck`, `test:auth-pages`, `test:frontend-flows`,
  `test:consent`, `test:tracker` all pass, `npm run build` succeeds (20 pages). Selenium smoke not run (needs a running stack);
  CI runs it where configured.
- **Left for PR D:** the `[scrapers]` extra name in the Selenium script's install hint.

## Implementation notes (Phase 10, PR D: infrastructure, branch `impl/phase10-d-infra`)

- **T060 and T061 ticked.** Removed the `scraper` worker and `scraper-proxy` services (both compose files), the `scrape` network,
  the `scraper` Docker stage (Chromium and chromedriver), `infra/squid/`, `infra/security/chromium-seccomp.json`,
  `backend/requirements-scraper.lock` and the `scrapers` extra in `pyproject.toml`. `requirements-dev.lock` was recompiled with
  `uv`: the only change is these eleven scraper packages going out (fake-useragent, numpy, outcome, pandas, pysocks, selenium, trio,
  trio-websocket, webdriver-manager, websocket-client, wsproto); no other pin moved.
- **Settings removed:** `ALLOWED_JOB_SOURCE_DOMAINS`, `SCRAPING_REQUEST_TIMEOUT_SECONDS`, `SCRAPING_MAX_RETRIES`,
  `SCRAPER_DB_PASSWORD`, `SCRAPER_DATABASE_URL` from `.env.example`, compose, `config.py` (settings, validators, the `scraper` service role),
  `configure-env.sh`, CI and the test scripts. `config.py` ignores unknown variables, so a server `.env` that still has them is harmless.
- **Selenium stays for the frontend smoke test** but no longer comes from the scraper lock: new `frontend/requirements-selenium.in`
  and `.lock` (hash-pinned, 15 packages, test-only). CI installs it in the Frontend job and `pip-audit` now audits it in place of the
  scraper lock. Not done: `selenium-app-smoke.py` still names the old extra in its install hint (text only).
- **Beat** ran with the scraper database login. It now uses `WORKER_DATABASE_URL` (the existing least-privilege `jobapp_worker` role);
  beat does not query the database.
- **Database role:** `provision-db-roles.sh` no longer creates or grants `jobapp_scraper`. If the role exists (production has it) the
  script revokes all its privileges and sets NOLOGIN; the role is kept so older backups, whose grants name it, still restore
  (`restore-test.sh` still creates it for that reason). `test-database-security.py` now creates a legacy role with a login and an
  audit grant, runs provisioning, and asserts the role cannot sign in and holds no privilege.
- **Redis:** the broker ACL no longer allows the `scraping*` key pattern.
- **Deploy scripts:** `deploy.sh` (pull list, image checks, release env, prune keep-list, rollback stops, no more squid recreate),
  `ssm-deploy.sh`, `backup-prod.sh`, `restore-prod.sh`, `monitor.sh`, `verify-deploy.sh`. The disk check, the image prune
  (keeps this release and the one it replaces) and `--remove-orphans` stay; the orphan flag removes the old scraper containers on the
  first deploy. `deploy.sh` also deletes the stale `SCRAPER_IMAGE` line from the server `.env` and ignores it in an older release file.
  `test-deployment.py` covers all of this (the old env line is dropped, no scraper reference in any docker call).
- **CI:** no scraper image build, scan or publish, no `SCRAPER_IMAGE` in the deploy step, no `ALLOWED_JOB_SOURCE_DOMAINS`.
- **Verified locally:** `test-deployment.py` (7 decisions, in a Linux container), `test-database-security.py` and
  `test-redis-security.py` (PostgreSQL and Redis in Docker), `bash -n` on every shell script, `docker compose config` for the dev and
  production file sets (services: postgres, redis, worker, backend, beat, frontend, nginx), a backend image build (no selenium in it),
  backend suite 88% coverage with the same six Windows-only failures as `origin/main`. Not run locally: Semgrep, Bandit, Trivy,
  Gitleaks, pip-audit, and the Selenium smoke test (CI runs them).
- **Not changed:** `docs/deploymentarchitecture.md` (hand-maintained; T062 is the owner's). `docs/DEPLOYMENT.md` still recommends a
  `t3.medium` "because the worker bundles Chromium" and `docs/SECURITY_REMEDIATION.md` still describes the scraper; both are history
  or sizing for the owner to revisit with the T062 measurements. `frontend/public/llms*.txt` still list removed pages.

## Implementation notes (T062, measurements after Phase 10)

- **T062 ticked.** Measured on the production instance on 2026-12-11 through Session Manager, read-only (`free -m`, `docker stats
  --no-stream`, `docker ps`, `docker system df`, `df -h /`, `uptime`). Seven services healthy: backend, beat, frontend, nginx,
  postgres, redis, worker; no scraper or scraper-proxy. Containers use about 489 MiB in total; the host uses 1057 of 1905 MB with
  316 MB of 2047 MB swap in use; load average 0.00; disk 8.2 GB of 29 GB used.
- `docs/deploymentarchitecture.md` was updated by hand (services, memory table, networks, diagram, risks); the cost tables were not
  re-checked and still carry their 2026-12-05 sources. This was a quiet sample, not a load test.
- **Sizing:** the instance is already a `t3.small`. A `t3.micro` (1 GB) is not recommended: the OS and Docker alone take about 0.55 GB.
  `docs/DEPLOYMENT.md` now says `t3.small`.

## Implementation notes (T063 to T065 and T067)

- **T063, T064, T065 ticked.** README (removed the pivot banner, the stale "current prompt" block and the unused cover-letter
  settings section; added the AI settings that exist), `AGENTS.md`, `docs/CODING_GUIDELINES.md`, `CHANGELOG.md` and
  `docs/security-hardening.md` updated; `docs/SECURITY_REMEDIATION.md` marked as a historical record. `DEPLOYMENT.md`,
  `DEPLOYMENT_COMMANDS.md`, `infra/ci/security-checks.md` and `infra/security/README.md` were checked and needed no further change.
  `COVER_LETTER_GENERATION_PROVIDER` and related settings still exist in `config.py` but no code reads them; left in place.
- **T067 left as `[~]`.** Every scenario was run or traced to a recorded result; see `quickstart-results.md`. Not done: the
  Q-13 egress-log watch and live-browser checks. Full backend suite: no failures, 88.50% coverage. Windows lacks `tzdata` here,
  so the tests ran in a Linux container.

## Roadmaps API removal (owner request, 2026-12-11)

- Removed the `/roadmaps*` routes (`api/roadmaps.py`), `services/roadmaps.py`, `schemas/roadmaps.py`, the `roadmap-create`
  rate-limit action, the frontend `JobRoleRoadmap*` types and their tests (`test_roadmaps.py`, `test_business_logic_rules_extra.py`).
  FR-020, `contracts/api.md`, `plan.md` and AGENTS.md A1 updated.
- **Kept on purpose:** the `JobRoleRoadmap` model and `job_role_roadmaps` table, plus their purge in `purge_user_data` and entry
  in the data export, because existing rows may hold user data that account deletion (FR-029) and export must still cover.
  Dropping the table is a separate destructive migration (0014, after 0013) awaiting an owner decision.

## Admin delete user account (owner request, 2026-12-11)

- `DELETE /admin/users/{user_id}` and a confirmed "Delete account" button on the admin users table. Reuses `erase_account`
  and `strip_audit_trail`, so it removes exactly what self-service deletion removes. Admins and the caller cannot be
  deleted. Tests in `test_admin_phase11.py`; contract and CODING_GUIDELINES updated.

## Fix: account erasure failed under the restricted database role (2026-12-11)

- **Diagnosis:** the runtime role `jobapp_runtime` has only `SELECT, INSERT` on `audit_logs` (deliberate, append-only). The
  Phase 12 erasure (`strip_audit_trail`, used by self-service and admin deletion) runs an `UPDATE` on it, which Postgres
  refused ("permission denied for table audit_logs"), so every deletion returned "Database operation failed" and rolled back.
  The SQLite test suite has no roles, so it did not see this.
- **Fix:** `provision-db-roles.sh` now also grants `UPDATE (ip_address, user_agent, details_json, subject_deleted_at)` on
  `audit_logs` to the runtime role. Identity, event, target, outcome and time columns stay immutable and `DELETE` stays denied.
  `infra/scripts/test-database-security.py` asserts both (the strip succeeds; `event_type`, `user_id`, `outcome`,
  `created_at` updates and `DELETE` are refused). `deploy.sh` re-runs the provisioning script, so the grant applies on deploy.
- **Evidence:** on a local PostgreSQL 16 with the real provisioning SQL, the admin delete endpoint run as `jobapp_runtime`
  returned 500 before the grant and 204 after (account anonymised, applications gone, audit IP/user agent/details blanked,
  `admin.user.delete` recorded); the five tamper statements were refused. The Docker-based security script was not run here.
- **Still open (not verified, not changed):** the Celery worker role has no `DELETE` on `audit_logs` and no access to the
  user tables, so the daily inactivity-deletion and audit-retention tasks very likely fail the same way. Needs an owner
  decision on which role runs them.

## Fix: scheduled data jobs failed under the worker role (2026-12-11)

- **Diagnosis (PostgreSQL 16, real `provision-db-roles.sh`, tasks run as `jobapp_worker`):** `send_due_reminders`,
  `weekly_nudges`, `warn_and_delete_inactive_accounts` and `purge_deleted_account_audit_rows` all failed with permission
  denied; only `deliver_mail` worked. So reminders, nudges, inactivity deletion and audit retention had not been running
  in production. See research.md R-16 and the plan's Complexity Tracking row.
- **Change:** new `maintenance` service and `jobapp_maintenance` role; beat routes the four tasks to the `maintenance` queue;
  tasks accept only `api`/`maintenance` service roles. `provision-db-roles.sh`, `configure-env.sh`, `.env.example`,
  both compose files, `deploy.sh` (creates the credentials once on an existing server and lists the service for
  start/stop/rollback), `verify-deploy.sh`, `monitor.sh`, `backup-prod.sh`, `restore-prod.sh` and CI image build updated.
- **Evidence:** on local PostgreSQL the provisioning SQL ran twice without error; as `jobapp_maintenance` the four tasks
  succeeded on seeded data (1 reminder created, 1 inactive account erased, 1 expired audit row purged); as the worker role
  they now refuse with `PermissionError`. New `test_maintenance_routing.py`; `test-deployment.py` passes and checks the
  credentials are created once. `docker compose config` validates for base and production files.
- **Not run here (CI/production only):** `test-database-security.py` (needs Docker), building and starting the new container,
  the live deploy. `docs/deploymentarchitecture.md` is hand-maintained and was not touched; it needs a `maintenance` row.

## Incident: deploys of the maintenance service took the site down (2026-12-11)

- **What happened:** the deploys of PR #124 and #125 failed with "container jobslahfinder-maintenance-1 is unhealthy". The
  rollback then also failed (an old image cannot run the new `maintenance` service role), so `deploy.sh` stopped backend,
  worker, maintenance and beat "for recovery". With the API stopped, nobody, admins included, could sign in.
- **Likely cause of the unhealthy container (not proven, no container logs were available):** the new service had a 256 MiB limit,
  prefork concurrency 1 and a health check that starts a second Python process. Measured locally: worker about 100 MiB plus a
  prefork child plus a 61 MiB ping process is over 256 MiB, so the kernel would kill it.
- **Fix:** the maintenance service now uses `--pool=solo`, a 512 MiB limit and a longer health-check start period. More
  important, a fault in it can no longer cause an outage: `deploy.sh` starts it after the user-facing services and only warns,
  `verify-deploy.sh` reports it as a warning, and a rollback never includes it (it is stopped first). `test-deployment.py`
  has a new `maintenance-unhealthy` mode that asserts the release stands and nothing is rolled back.
- **Recovery:** after this merges, the next deploy brings backend, worker, beat and frontend back up.

## Remove placeholder user rows after retention (owner decision, 2026-12-11)

- `purge_expired_tombstones` in `services/audit_retention.py`, run by the daily `purge_deleted_account_audit_rows` task right
  after the audit purge; admin deletion also writes the target's `account.deletion` row. Privacy page, DEPLOYMENT 12.3a and
  research R-17 updated. FR-029 wording ("entries permanently deleted 12 months after") is unchanged; the user row now follows.
- Tests: placeholder kept when recent, audited, admin, live or merely deactivated; removed only when all conditions hold;
  full cycle (delete, +366 days, audit rows and user row gone).

- **Follow-up (2026-12-11):** the PR #126 deploy succeeded but still reported `maintenance` unhealthy, so memory was not the
  whole cause. `deploy.sh` now prints the container's state (exit code, OOM flag, restarts), its last health-check results
  and its last 40 log lines (connection strings masked) whenever maintenance is not healthy, so the cause is visible in the
  deploy output. Open until that output is read and the real cause is fixed.

- **Root cause found (2026-12-11, from the deploy diagnostics):** the maintenance worker died at start-up with Redis
  `NoPermissionError`. The Redis `broker` user may only touch keys matching `private*`, `celery*`, `_kombu*`, `unacked*` and
  `*pidbox*` (`infra/redis/start.sh`), and the queue was named `maintenance`. The queue is now `private-maintenance`, which the
  ACL already allows, so Redis needs no change. `test_maintenance_routing.py` now checks every queue name against the ACL
  patterns in `start.sh`. The memory change in the previous fix was not the cause but is harmless.

## Read-only service log workflow (owner request, 2026-12-11)

- `.github/workflows/service-logs.yml` (manual, `main` only, `production` environment) runs `infra/scripts/ssm-logs.sh`, which
  prints `docker compose ps` and recent logs for one allowlisted service over Systems Manager, masked by
  `infra/scripts/mask-logs.sh`. It reuses the deploy role's existing `ssm:SendCommand` and `GetCommandInvocation`
  permissions, so no IAM change is needed. `test-ssm-logs.py` (run in CI) checks the input allowlist, the fixed remote command
  and the masking. Not yet run against the live server; the first run needs the workflow to exist on `main`.

## Fix: erased accounts offered Activate (2026-12-11)

- An erased account (anonymised placeholder) showed Activate in the admin list and `PATCH /admin/users/{id}` accepted it.
  Re-activating one would also stop the retention job from ever removing it (it only removes inactive placeholders).
  `PATCH` now answers 404 for erased accounts; the admin list shows a "Deleted" badge and no action buttons, and the user detail
  page says "Deleted". Tests: `test_admin_cannot_reactivate_or_change_an_erased_account`, frontend flow assertion.
