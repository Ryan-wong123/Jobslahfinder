---

description: "Task list for the Singapore Re-entry Companion and Labour-Market Data Platform"
---

# Tasks: Singapore Re-entry Companion and Labour-Market Data Platform

**Input**: `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/api.md`, `quickstart.md`

**Tests**: REQUIRED (constitution V). A box is ticked only after code, tests and documentation are done and the tests were
actually run and passed. Tasks that need an owner action or an external check say so and stay open until it is recorded.

**Format**: `[ID] [P?] [Story] Description` where `[P]` means parallelisable and `[Story]` is US1 to US7 from the spec.
IDs start at T100 and never reuse earlier numbers.

## Baseline (delivered under the earlier specification, not re-planned)

The earlier task list (T001 to T070 and its follow-up fixes) delivered: tracker and board, duplicate warning, reminders,
fit check and ranking, drafts, interview preparation, routine and check-ins, guidance, AI consent, data export, inactivity
lifecycle, audit retention, migration of saved jobs, and the retirement of aggregation, scraping and the scraper services.
Its file recorded 84 ticked and 0 open tasks at commit `a117881` (history in Git). **This session could not re-run the
baseline tests** because backend dependencies are not installed here; T103 re-establishes the baseline before new work.

---

## Phase 1: Governance and verification (blocks everything)

- [x] T100 Amend `.specify/memory/constitution.md` to 1.1.0 (official open-data download allowlist, Principle VII, batch-job rule). Done 2026-12-18; documentation-only change, no tests applicable.
- [x] T101 Rewrite the spec set in place (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/api.md`, `quickstart.md`, `tasks.md`, `checklists/*`) and remove the stale `quickstart-results.md`. Done 2026-12-18; consistency check recorded in `checklists/requirements.md` notes.
- [x] T102 Update `AGENTS.md` addendum (A1, A3.4, A5), `README.md` product summary and `CHANGELOG.md` to match. Done 2026-12-18; documentation-only.
- [x] T103 Install backend and frontend dependencies, run the full backend test suite, frontend lint and build, and record the pass counts and coverage as the baseline in `docs/BASELINE.md`. Done 2026-12-18: backend 653 passed, 36 skipped, 0 failed, coverage 88.49%; lint, typecheck, build and 4 node test scripts pass; Selenium, Docker and CI scanners not run (listed in the file)
- [x] T104 Amend `backend/app/tests/test_no_outbound.py` (scans `pipelines/` and `ml/` when they exist): only `pipelines/pipelines/fetch.py` may import an HTTP client (`httpx`), `ml/` none, and backend code may not import either package (FR-096, SC-110). Done 2026-12-18: 23 passed and 1 skipped (stale-entry check skips until T130); a temporary violating `pipelines/` and `ml/` file made the new tests fail as intended, then was removed. The fetch module's own refusal tests remain T131
- [ ] T105 [P] Add owner decision records to `docs/DECISIONS.md` for D-02 (paste and upload only unless the gate passes) and D-04 (pilot yes or no). Partly done 2026-12-18: `docs/DECISIONS.md` written with D-02 as a proposed default and D-04 open; stays open until the owner confirms D-02 and answers D-04
- [ ] T106 **Owner-verified** (draft `pipelines/sources.yml` written 2026-12-18: MOM occupational wage landing page read, file links, licence and data.gov.sg ids NOT verified, `allowed_hosts` empty, retrenchment and vacancy datasets not yet located): for each candidate official dataset (MOM occupational wages, retrenchment, re-entry, vacancies and unemployment, any SingStat table) open the publisher page and record dataset id, exact host and path, licence text, cadence and column list in `pipelines/sources.yml`; add only verified hosts to the allowlist (D-01)
- [ ] T107 **Owner-verified** (draft `rules/retrenchment.yml` written 2026-12-18 with quotes from the MOM pages; every rule has `verified_by` and `verified_on` empty until the owner confirms; partial-year handling is an unsourced assumption): re-read the MOM, TAFEP and TADM pages and write `backend/app/data/rules/retrenchment.yml` (norm range, partial-year treatment, service threshold, notification days and size threshold, claim window) with `source_url` and `verified_on` (D-03, research R-02)
- [ ] T108 **Owner-verified** (drafts `rules/schemes.yml` and `rules/cpf.yml` written 2026-12-18: Jobseeker Support eligibility and 2026 CPF table read from official pages; Jobseeker Support points table, GRIT, Career Health SG, 2027 CPF rates and the wage ceiling NOT verified; the 2026 CPF table expires 2026-12-31): verify SkillsFuture Jobseeker Support (eligibility, income and property limits, points table, monthly targets), Level-Up, Career Conversion, GRIT, Career Health SG, and CPF rates and wage ceiling; write `rules/schemes.yml`, `rules/cpf.yml`; decide whether to add `e2i.com.sg` and `go.gov.sg` to approved link hosts (plan amendment)
- [ ] T109 [P] (draft `ml/data/DATASHEET.md` 2026-12-18: EMSCAD licence not found, Enron rejected for lack of a formal licence; owner must read the Kaggle and EMSCAD terms) Verify and record licences for public ML datasets (EMSCAD fake postings, any email corpus used for "Other" negatives) in `ml/data/DATASHEET.md` (D-01, FR-094)

**Checkpoint**: baseline green, allowlist and rules verified or explicitly marked unverified.

---

## Phase 2: Foundations (blocks user stories)

- [ ] T110 Migration `0014a`: schemas `lake_raw`, `lake_staging`, `analytics`, role `jobapp_pipeline` and grants, pipeline metadata tables; infra init script and compose profile `pipeline` (data-model.md, plan Complexity Tracking)
- [ ] T111 Migration `0014b`: enums and user-owned tables (`application_status_events`, `rights_checks`, `activity_log_entries`, `email_suggestions`, `insight_settings`) and `rule_records`, implementing every row of data-model.md "Constrained field index"; models in `backend/app/models/`
- [ ] T112 Migration `0014c`: backfill status events (one per application, `source='migration'`); tests `test_status_events_migration.py` (per-user counts equal, no cross-user rows, idempotent, rollback)
- [ ] T113 [P] `backend/app/services/rules.py`: loader and validators (source required, approved host, verified date not in future, expiry), plus `test_rules.py` (unverified, expired and unapproved-host cases return "unavailable")
- [ ] T114 Write a status event in the same transaction as every status change; add derived `no_reply` to board and list items (FR-063, FR-066); tests including rollback atomicity and old-clients behaviour
- [ ] T115 [P] Extend export, account deletion cascade and ownership tests to every new user-owned table (FR-029, FR-039, SC-109)
- [ ] T116 [P] Add audit event names and rate-limit presets listed in contracts/api.md; tests that audit details contain no text

**Checkpoint**: schema, helpers and tests green; existing routes unchanged.

---

## Phase 3: US1 Retrenchment Rights Check (P1) MVP

**Independent test**: quickstart Q-1.

- [ ] T120 [P] [US1] Tests first `test_rights_check.py`: at least 10 hand-computed golden cases (short, typical, long service, partial years, below, within and above norm, union override, size under 10, last day edge), validation 422, 401, no persistence by `evaluate`, unverified rule returns `available: false`, no violation wording (SC-101)
- [ ] T121 [US1] `services/rights_check.py`: norm range, comparison, notification block, TADM deadline from rule records only (FR-040 to FR-045)
- [ ] T122 [US1] `api/rights_check.py` and schemas: evaluate, saved list, save (max 5), delete with ownership 404 and `authz.denied` audit
- [ ] T123 [US1] Maintenance task for TADM deadline reminders (in-product always; email only if opted in) and tests
- [ ] T124 [P] [US1] Frontend `/rights` page: form, result with sources and verified dates, next-steps checklist, disclaimer; accessible and mobile-friendly
- [ ] T125 [US1] Documentation: user-facing explanation and "how rules are verified" section in README and `docs/DATA_PLATFORM.md`

---

## Phase 4: US2 Data platform and public insights (P2)

**Independent test**: quickstart Q-2. Needs T104, T106, T110.

- [ ] T130 [US2] Create `pipelines/` package, CLI (`run`, `validate`, `promote`, `report`, `bench`), Dockerfile and lockfile (batch image only)
- [ ] T131 [P] [US2] Tests first for `fetch.py`: refuses non-allowlisted host, http scheme, redirect off allowlist, over-size body, wrong content type, timeout; no credentials sent (FR-053)
- [ ] T132 [US2] `fetch.py`: the only HTTP client; allowlist from `sources.yml`; size, time, redirect and content-type controls
- [ ] T133 [P] [US2] `land.py` and tests: immutable raw batch with address, time, SHA-256, row count; same checksum twice lands once (FR-054, FR-057)
- [ ] T134 [P] [US2] Data contracts (`pipelines/contracts/*.yml`) and `validate.py` with tests including at least 10 seeded fault files (missing column, text in numeric, percentile order, duplicate key, empty file, future period, encoding, extra column, header shift, truncated rows) (SC-102)
- [ ] T135 [US2] `stage.py`: typed staging tables per contract
- [ ] T136 [US2] dbt project: staging models, marts (`wage_percentiles_by_occupation`, `retrenchment_series`, `reentry_by_age_or_sector`, `vacancy_ratio_series`), dbt tests, generated lineage docs (FR-058)
- [ ] T137 [US2] `publish.py`: promote validated batches, quarantine failures, keep last good marts, record `pipeline_runs` and `pipeline_check_results` (FR-056, FR-057)
- [ ] T138 [US2] End-to-end test on committed fixtures with the network blocked; rerun yields identical counts (SC-102)
- [ ] T139 [US2] Run once against the live allowlisted hosts; record batches, counts, duration and peak memory as evidence in `docs/DATA_PLATFORM.md`
- [ ] T140 [P] [US2] `api/insights.py` public labour-market routes and tests (source, period and refresh time in every response; rate limit; no user data) (FR-060)
- [ ] T141 [P] [US2] Frontend `/insights` page: charts with source, period, refresh and "method and limits"
- [ ] T142 [US2] `api/admin_data.py` runs and quality routes; admin page; admin-only and two-factor tests; stale-source flag (FR-059)
- [ ] T143 [US2] Scheduled workflow `.github/workflows/data-refresh.yml` using OIDC and SSM, compose profile, free-memory preflight, memory cap (FR-062, SC-111)
- [ ] T144 [P] [US2] `bench` command: synthetic 10 million row load through the same layers; clearly labelled report with throughput and memory
- [ ] T145 [US2] Reproducible analysis `docs/ANALYSIS.md` (and notebook) answering: where is re-entry slowest, how do vacancies track retrenchments; a test regenerates each published figure from the marts (SC-103)
- [ ] T146 [P] [US2] `docs/DATA_PLATFORM.md`: architecture diagram, lineage, contracts, runbook, failure handling (hand-written)

---

## Phase 5: US3 Email status classifier (P3)

**Independent test**: quickstart Q-3. Needs T111, T114.

- [ ] T150 [US3] Write `ml/data/LABELLING_GUIDE.md` v1 (class definitions, edge rules, examples) before labelling
- [ ] T151 [P] [US3] Seeded synthetic email generator with Singapore portal phrasing, noise, signatures, mixed language; commit generated set and `DATASHEET.md` sections (FR-075, FR-094)
- [ ] T152 [US3] **Owner action**: collect and redact real emails from the owner and consenting classmates with written consent text; store only redacted text under `ml/data/labelled/`; never user-app data (FR-091)
- [ ] T153 [US3] Label with the guide; second annotator labels 100 items; compute Cohen's kappa (or record test-retest and the reason) in the datasheet (FR-094)
- [ ] T154 [US3] Rules baseline classifier and `evaluate.py` harness (per-class precision, recall, F1, macro-F1, confusion matrix, reliability table, Rejected precision at threshold)
- [ ] T155 [US3] Train TF-IDF with logistic regression offline (seeded, pinned); choose threshold on validation; evaluate once on the held-out test set (FR-077, FR-093)
- [ ] T156 [P] [US3] Offline LLM comparator on synthetic and consented samples only; report cost and results as a comparator, not a shipped path (FR-092)
- [ ] T157 [US3] `export_model.py` to `backend/app/data/models/email_classifier.v1.json`; pure-Python scorer `services/email_classifier.py`; parity test against scikit-learn on 200 fixtures (FR-076)
- [ ] T158 [US3] Model card and report in `ml/model_cards/` and `ml/reports/` with synthetic-only and real-only results separate, failures and limits stated (FR-090, SC-104)
- [ ] T159 [P] [US3] Tests first `test_email_suggestions.py`: success per class, 422 limits, 401, foreign application id rejected, no automatic status change, 20 hostile samples inert, raw body not stored, duplicate hash, rate limit (SC-105)
- [ ] T160 [US3] `services/email_analysis.py`: parse text and `.eml` safely in memory, normalise, classify, match candidates by company, sender domain and title (at most 3, reasons), sanitise excerpt
- [ ] T161 [US3] `api/email_suggestions.py`: analyze, list, confirm (single transaction with status event), dismiss with reason; audit events
- [ ] T162 [US3] Frontend: paste or upload on the board, suggestion banner with confirm and correct, "possible" band without a pre-selected action, "no reply yet" badge
- [ ] T163 [P] [US3] Maintenance job deleting pending suggestions older than 30 days; test
- [ ] T164 [US3] Write the D-02 decision record (forwarding address: region, cost, security) in `docs/DECISIONS.md`; implement nothing unless it passes

---

## Phase 6: US4 Support Navigator and US5 Salary, offer, runway (P4, P5)

- [ ] T170 [P] [US4] Tests first `test_support_navigator.py`: six hand-prepared profiles, unverified rule gives no verdict, failing condition named (SC-106)
- [ ] T171 [US4] `services/support_navigator.py` rule trees from `rule_records`; `api/support.py` eligibility route
- [ ] T172 [P] [US4] Activity log CRUD with ownership tests, monthly summary, points only when a verified points rule exists (FR-049 to FR-051)
- [ ] T173 [US4] Frontend `/support`: questionnaire, scheme cards with sources, activity log and monthly view
- [ ] T174 [P] [US5] Tests first `test_benchmarks.py`: ten hand-computed cases for percentile position, CPF, take-home, runway, unknown occupation (SC-107)
- [ ] T175 [US5] `services/benchmarks.py`, `cpf.py`, `runway.py` and `api/benchmarks.py`; occupation search over the official names
- [ ] T176 [US5] Frontend `/benchmarks`: salary position, offer comparison, runway, with coverage and limits notice (FR-086: no AI)

---

## Phase 7: US6 Personal insights and admin metrics (P6)

- [ ] T180 [P] [US6] Tests first `test_insights.py`: seeded user with known history, every metric equals the hand calculation, small-sample rule, another user sees nothing (SC-108)
- [ ] T181 [US6] `services/insights.py` per-user SQL aggregates and `GET /insights/me`, settings route
- [ ] T182 [US6] Frontend `/insights/me` panel: funnel, reply time, no-reply share, weekly activity, fit versus outcome, descriptive wording only
- [ ] T183 [US6] Admin product metrics with small-cell suppression and a test that scans the queries for content columns (FR-068, FR-031)

---

## Phase 8: Pilot, documentation and acceptance

- [ ] T190 [US3] **Owner action** (if D-04 passes): pilot plan, consent text, onboarding and measurement sheet (acceptance rate, corrections, time to update board, usefulness)
- [ ] T191 [US3] Run the pilot for 2 weeks and report results whatever they are in `docs/PILOT.md`; if not run, state "no pilot" (SC-112)
- [ ] T192 [P] Rewrite `README.md`: problem and evidence, architecture diagram, data sources, pipeline, models and results table, limits, how to reproduce, demo link (SC-113)
- [ ] T193 [P] `docs/PRODUCT_RESEARCH.md`: metrics tree, user interview notes, hypothesis log (hypothesis, experiment, result, decision), ADR list
- [ ] T194 CI: pipeline tests, ML report regeneration on a fixture, dbt tests, plus existing Semgrep, Bandit, Gitleaks, Trivy and dependency scan (constitution pipeline rule)
- [ ] T195 Security pass: threat review of fetch module, email parsing and rules loading; update `checklists/security-privacy.md`
- [ ] T196 Run `speckit-analyze` and `speckit-converge`; reconcile spec, plan, tasks and code; reopen any task that fails
- [ ] T197 Full acceptance run per quickstart.md; record results; confirm at least 1 GB host memory free in normal use (SC-111)
- [ ] T198 [US7] Stretch: red-flag rules and optional classifier, Singapore-style labelled test set, domain-shift report, route and UI (FR-087 to FR-089)

---

## Dependencies and order

- Phase 1 blocks all. T106 blocks T130 to T139; T107 blocks T120 to T125 publication; T108 blocks T170 to T176 publication.
- Phase 2 blocks Phases 3 to 7. T114 blocks T161 and T180.
- US1 (Phase 3) is independent of the pipeline and is the MVP. US2 needs T104, T106, T110. US5 needs US2 marts.
- US3 model work (T150 to T158) can run in parallel with US2 once T109 is done; the endpoints (T159 to T162) need Phase 2.
- US6 needs T114 and, for the fit-versus-outcome metric, the existing fit checks.
- Priority and portfolio order: US1, US2, US3, then US4, US5, US6; US7 is optional.

## Implementation strategy

1. Finish Phase 1 (including owner verification) so nothing is published unverified.
2. Ship US1 first for a visible, useful result with no new infrastructure.
3. Build the pipeline and its evidence (US2) in small, tested steps; keep every run reproducible.
4. Build the email classifier as a measured experiment: guide, data, baseline, model, card, then the endpoint.
5. Add support, benchmark and insight features using the data and rules already in place.
6. Stop and report honestly at any point; each story is independently shippable and independently described in the README.

## Progress log

- 2026-12-18: T100 to T102 done (constitution 1.1.0, spec set rewritten, project docs aligned).
- 2026-12-18: T103 and T104 done (baseline in `docs/BASELINE.md`; outbound test extended). T105 to T109 started: drafts and
  findings are in `docs/DECISIONS.md`, `backend/app/data/rules/*.yml`, `pipelines/sources.yml` and `ml/data/DATASHEET.md`; all
  remain open because they need the owner's confirmation. Official pages were read through a web fetch tool, not a browser.
  Blocking for the next phase: T105 (D-02, D-04 answers), T106 (dataset links, licences, hosts), T107, T108 (including the
  Jobseeker Support points table and the 2027 CPF rates, which take effect 14 days from now), T109.
