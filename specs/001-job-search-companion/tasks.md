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
- [x] T102 Update `AGENTS.md` addendum (A1, A3.4, A5), `README.md` product summary and `CHANGELOG.md` to match. Done 2026-12-18; documentation-only. [Also FR-098: AGENTS.md, README, CHANGELOG]
- [x] T103 Install backend and frontend dependencies, run the full backend test suite, frontend lint and build, and record the pass counts and coverage as the baseline in `docs/BASELINE.md`. Done 2026-12-18: backend 653 passed, 36 skipped, 0 failed, coverage 88.49%; lint, typecheck, build and 4 node test scripts pass; Selenium, Docker and CI scanners not run (listed in the file)
- [x] T104 Amend `backend/app/tests/test_no_outbound.py` (scans `pipelines/` and `ml/` when they exist): only `pipelines/pipelines/fetch.py` may import an HTTP client (`httpx`), `ml/` none, and backend code may not import either package (FR-096, SC-110). Done 2026-12-18: 23 passed and 1 skipped (stale-entry check skips until T130); a temporary violating `pipelines/` and `ml/` file made the new tests fail as intended, then was removed. The fetch module's own refusal tests remain T131
- [x] T105 [P] Add owner decision records to `docs/DECISIONS.md` for D-02 and D-04. Done 2026-12-18: owner confirmed D-02 (paste and upload only) and chose to run the 2-week pilot (D-04); the pilot's participants and consent text remain T190
- [x] T106 Verify the official datasets and record them in `pipelines/sources.yml` (D-01). Done 2026-12-18 by the agent on the owner's instruction, with real downloads: Singapore Open Data Licence v1.0 read; API host `api-open.data.gov.sg` and storage host `s3.ap-southeast-1.amazonaws.com` (bucket prefix `/table-downloads-ingest.data.gov.sg/`) allowlisted; verified datasets: resident occupational wages June 2025 (523 rows), re-entry 6-month quarterly (overall, by age, by occupation), re-entry 12-month quarterly overall, job vacancy to unemployed ratio quarterly. **Deviation from the owner's choice**: the MOM XLSX files (`isomer-user-content.by.gov.sg`, `stats.mom.gov.sg`) are NOT allowlisted because MOM's terms bar caching and commercial reuse without permission and no open licence was found; the same tables come from the data.gov.sg copy. Not found as open data: retrenchment counts and the unemployment rate. Three more datasets have ids but no column check yet. Real fixtures committed under `pipelines/tests/fixtures/`
- [x] T107 Retrenchment rules in `backend/app/data/rules/retrenchment.yml` (norm range, service threshold, notification, claim window). Done 2026-12-18: all nine rules quoted from the MOM pages and confirmed by the owner in chat; partial years pro-rated by month (owner decision, labelled an estimate) (D-03, research R-02)
- [x] T108 Scheme and CPF rules in `rules/schemes.yml` and `rules/cpf.yml` (D-03). Done 2026-12-18 by the agent on the owner's instruction: Jobseeker Support eligibility, payout schedule and points table (official List of Activities PDF), GRIT, CPF 2026 and 2027 tables and the wage ceiling read from official pages. Known gaps: one inconsistency in the source (coaching shows 4 points but "max 1 point"), two activity caps not visible, Level-Up and Mid-Career Pathways from a page last updated 2025-06-30, no Career Health SG eligibility page (pointer only)
- [x] T108a Add `e2i.com.sg`, `togetherforbetter.gov.sg` (owner-approved) and the two Jobseeker Support hosts on `mycareersfuture.gov.sg` (agent-added, flagged for owner) to the guide link allowlist in `backend/app/schemas/guidance.py` with tests. Done 2026-12-18: `test_guidance_api.py` passes
- [x] T109 [P] Verify and record licences for public ML datasets in `ml/data/DATASHEET.md`. Done 2026-12-18: EMSCAD Kaggle copy is CC0 per its Kaggle page (original site unreachable); Enron rejected (no formal licence)

**Checkpoint**: baseline green, allowlist and rules verified or explicitly marked unverified.

---

## Phase 2: Foundations (blocks user stories)

- [x] T110 Migration `0014a`: schemas `lake_raw`, `lake_staging`, `analytics`, role `jobapp_pipeline` and grants, pipeline metadata tables; infra init script and compose profile `pipeline` (data-model.md, plan Complexity Tracking). Partly done 2026-12-18: migration `0014a`, the pipeline role and grants in `infra/scripts/provision-db-roles.sh` (tested against PostgreSQL: the role cannot read user tables or write `public`, the runtime role can read `analytics` only, status events cannot be updated). Still open: the compose profile `pipeline` (needs the image from T130). Completed 2026-12-18: compose profile `pipeline` added (appears only with the profile; verified with `docker compose config --services`), `infra/scripts/run-pipeline.sh`, `PIPELINE_DB_PASSWORD` in `configure-env.sh` and `.env.example`
- [x] T111 Migration `0014b`: enums and user-owned tables (`application_status_events`, `rights_checks`, `activity_log_entries`, `email_suggestions`, `insight_settings`) and `rule_records`, implementing every row of data-model.md "Constrained field index"; models in `backend/app/models/`. Done 2026-12-18: models, enums and migration `0014_reentry_additive` (also `rights_checks.pre_cut_monthly_salary_cents` for the pre-cut salary rule); migration matches the models exactly (`compare_metadata` in `test_migration_0013.py`) [As built 2026-12-19: one revision `0014_reentry_additive` (there is no `0014b`); the `rule_records` table was dropped from it (T203). Constrained fields implemented: data-model.md application_status_events.to_status, data-model.md rights_checks.years_of_service_months, data-model.md rights_checks.monthly_salary_cents, data-model.md rights_checks.last_day_of_employment (schema validator), data-model.md activity_log_entries.activity_type, data-model.md activity_log_entries.note, data-model.md email_suggestions.confidence, data-model.md email_suggestions.excerpt, data-model.md email_suggestions.candidates, data-model.md insight_settings.no_reply_days]
- [x] T112 Migration `0014c`: backfill status events (one per application, `source='migration'`); tests `test_status_events_migration.py` (per-user counts equal, no cross-user rows, idempotent, rollback). Done 2026-12-18: `test_status_events_migration.py` (8 tests on a real PostgreSQL 16: per-user counts, no cross-user rows, idempotent re-run, downgrade, constraints, cascade, platform schemas hold no user column) [As built: the backfill is part of `0014_reentry_additive` (there is no `0014c`)]
- [x] T113 [P] `backend/app/services/rules.py`: loader and validators (source required, approved host, verified date not in future, expiry), plus `test_rules.py` (unverified, expired and unapproved-host cases return "unavailable"). Done 2026-12-18: `services/rules.py` and `test_rules.py` (25 tests incl. the shipped files all verified and the CPF table switching on 2027-01-01) [FR-047, FR-097; constrained fields: data-model.md rules/*.yml source_url and data-model.md rules/*.yml verified_on, checked by `services/rules.py` and `test_rules.py`]
- [x] T114 Write a status event in the same transaction as every status change; add derived `no_reply` to board and list items (FR-063, FR-066); tests including rollback atomicity and old-clients behaviour. Done 2026-12-18: `services/status_events.py`, status events written with every create and status change (`test_status_events.py`, 12 tests); `no_reply` derived on board, list and detail
- [x] T115 [P] Extend export, account deletion cascade and ownership tests to every new user-owned table (FR-029, FR-039, SC-109). Done 2026-12-18: erasure, export and helpers cover the five new tables (`test_reentry_privacy.py`)
- [x] T116 [P] Add audit event names and rate-limit presets listed in contracts/api.md; tests that audit details contain no text. Done 2026-12-18: 11 audit event names, content keys redacted, rate-limit presets (`test_reentry_presets.py`); the in-memory limiter now sends `Retry-After` like the Redis path [FR-095, FR-097]

**Checkpoint**: schema, helpers and tests green; existing routes unchanged.

---

## Phase 3: US1 Retrenchment Rights Check (P1) MVP

**Independent test**: quickstart Q-1.

- [x] T120 [P] [US1] Tests first `test_rights_check.py`: at least 10 hand-computed golden cases (short, typical, long service, partial years, below, within and above norm, union override, size under 10, last day edge), validation 422, 401, no persistence by `evaluate`, unverified rule returns `available: false`, no violation wording (SC-101). Done 2026-12-18: `test_rights_check.py` has 8 hand-computed golden cases plus boundary, union, contract, pre-cut, TADM date, notification, wording and unavailable-rule cases
- [x] T121 [US1] `services/rights_check.py`: norm range, comparison, notification block, TADM deadline from rule records only (FR-040 to FR-045). Done 2026-12-18 [Rules come from the YAML rule files via `services/rules.py`, not a table (T203)]
- [x] T122 [US1] `api/rights_check.py` and schemas: evaluate, saved list, save (max 5), delete with ownership 404 and `authz.denied` audit. Done 2026-12-18 (also adds the optional `pre_cut_monthly_salary_cents` input)
- [x] T123 [US1] Maintenance task for TADM deadline reminders (in-product always; email only if opted in) and tests. Done 2026-12-18: `send_deadline_reminders` plus a daily maintenance task and beat entry; tests for idempotence, opt-in only, inactive users and content-free email
- [x] T124 [P] [US1] Frontend `/rights` page: form, result with sources and verified dates, next-steps checklist, disclaimer; accessible and mobile-friendly. Done 2026-12-18: `/rights` page, nav and home links, `npm run test:rights` (8 tests); lint, typecheck and build pass
- [x] T125 [US1] Documentation: user-facing explanation and "how rules are verified" section in README and `docs/DATA_PLATFORM.md`. Done 2026-12-18: README table and `docs/DATA_PLATFORM.md`

---

## Phase 4: US2 Data platform and public insights (P2)

**Independent test**: quickstart Q-2. Needs T104, T106, T110.

- [x] T130 [US2] Create `pipelines/` package, CLI (`run`, `validate`, `promote`, `report`, `bench`), Dockerfile and lockfile (batch image only). Partly done 2026-12-18: package, CLI (`run`, `report`, `analyse`, `bench`, `sources`), hash-pinned locks, Dockerfile and `.dockerignore` written; the lock installs and the CLI runs in a clean virtual environment. `validate`, `promote` and `batches` implemented 2026-12-19 (T200). Completed 2026-12-19: a Docker daemon was available, the image built (280 MB) and `docker run` with the compose hardening (read-only filesystem, all capabilities dropped, no-new-privileges, 768 MB limit) completed a live run against the real data.gov.sg hosts: success, 6 batches promoted, 5 marts built, sampled memory about 53 MiB. In this sandbox the build only succeeded with the proxy's CA certificate injected into a copy of the build context (the committed Dockerfile is unchanged; the CA is a property of this sandbox)
- [x] T131 [P] [US2] Tests first for `fetch.py`: refuses non-allowlisted host, http scheme, redirect off allowlist, over-size body, wrong content type, timeout; no credentials sent (FR-053). Done 2026-12-18: `tests/test_fetch.py` (59 tests, scripted fake publisher; includes the live finding that the API answers HTTP 201) [FR-061]
- [x] T132 [US2] `fetch.py`: the only HTTP client; allowlist from `sources.yml`; size, time, redirect and content-type controls. Done 2026-12-18: `pipelines/pipelines/fetch.py` and `config.py`; `test_no_outbound.py` confirms it is the only module with an HTTP client
- [x] T133 [P] [US2] `land.py` and tests: immutable raw batch with address, time, SHA-256, row count; same checksum twice lands once (FR-054, FR-057). Done 2026-12-18: `db.land` (header kept in `batches.header`; idempotent by checksum), tested in `test_pipeline_e2e.py` [As built in `db.land` (no `land.py`); constrained field: data-model.md lake_raw.batches.sha256 (char(64), unique with source; DDL in `ddl.sql` and migration `0014a`)]
- [x] T134 [P] [US2] Data contracts (`pipelines/contracts/*.yml`) and `validate.py` with tests including at least 10 seeded fault files (missing column, text in numeric, percentile order, duplicate key, empty file, future period, encoding, extra column, header shift, truncated rows) (SC-102). Done 2026-12-18: six contracts and `contracts.py`; `test_contracts.py` (43 tests, 20 seeded faults on copies of the real files; the real files pass; found and handled the MOM suppression marker `s`) [As built: contracts in `pipelines/contracts/*.yml`, validation in `pipelines/contracts.py` (no `validate.py`); FR-052, FR-055, FR-061]
- [x] T135 [US2] `stage.py`: typed staging tables per contract. Done 2026-12-18: staging DDL is generated from the contract (`db.staging_ddl`) and loaded on promotion [As built in `db.ensure_staging` (no `stage.py`)]
- [x] T136 [US2] dbt project: staging models, marts (`wage_percentiles_by_occupation`, `retrenchment_series`, `reentry_by_age_or_sector`, `vacancy_ratio_series`), dbt tests, generated lineage docs (FR-058). Partly done 2026-12-18: the five marts exist as SQL files under `pipelines/marts/` and are built and tested; **dbt itself was not adopted** (could not be verified here; see research R-04). Owner decision needed: accept SQL marts as the deliverable, or schedule dbt Owner decision 2026-12-19: skip dbt. The SQL marts in `pipelines/marts/` stay as the transformation layer; no dbt tests are required (T194 reduced accordingly)
- [x] T137 [US2] `publish.py`: promote validated batches, quarantine failures, keep last good marts, record `pipeline_runs` and `pipeline_check_results` (FR-056, FR-057). Done 2026-12-18: promote, quarantine, supersede, `pipeline_runs` and `pipeline_check_results` (tested incl. last good data staying live) [As built in `runner.Pipeline._validate_and_promote` and `_promote` (no `publish.py`); `validate` and `promote` single-batch commands added 2026-12-19 (T200)]
- [x] T138 [US2] End-to-end test on committed fixtures with the network blocked; rerun yields identical counts (SC-102). Done 2026-12-18: `test_pipeline_e2e.py` (21 tests) on the real fixtures, no network, rerun identical, 0 duplicates
- [x] T139 [US2] Run once against the live allowlisted hosts; record batches, counts, duration and peak memory as evidence in `docs/DATA_PLATFORM.md`. Done 2026-12-18: two live runs against the real hosts, evidence in `docs/DATA_PLATFORM.md` (133.7 s, 63.8 MiB, 81 of 81 checks passed; the second run all `unchanged`)
- [x] T140 [P] [US2] `api/insights.py` public labour-market routes and tests (source, period and refresh time in every response; rate limit; no user data) (FR-060). Done 2026-12-18: `api/insights.py`, `services/labour_market.py`, `test_labour_market_api.py` (22 tests)
- [x] T141 [P] [US2] Frontend `/insights` page: charts with source, period, refresh and "method and limits". Done 2026-12-18: `/insights` page with dependency-free SVG charts, data tables, method notes and attribution; `npm run test:insights` (9 tests); lint, typecheck and build pass
- [x] T142 [US2] `api/admin_data.py` runs and quality routes; admin page; admin-only and two-factor tests; stale-source flag (FR-059). Partly done 2026-12-18: `api/admin_data.py` runs and quality routes with `test_admin_data.py` (16 tests incl. admin-only, stale sources, audit by name); web role granted read on pipeline metadata. Administrator page `/admin/data` added 2026-12-18 (quality, runs, product counts; node test `personal-insights.test.mjs`)
- [x] T143 [US2] Scheduled workflow `.github/workflows/data-refresh.yml` using OIDC and SSM, compose profile, free-memory preflight, memory cap (FR-062, SC-111). Done 2026-12-18: `.github/workflows/data-refresh.yml`, `infra/scripts/ssm-pipeline.sh` and `run-pipeline.sh` (memory floor 1 GB, container capped at 768 MiB); `infra/scripts/test-ssm-pipeline.py` passes 17 checks in dry run. **Not executed against AWS**
- [x] T144 [P] [US2] `bench` command: synthetic 10 million row load through the same layers; clearly labelled report with throughput and memory. Done 2026-12-18: `python -m pipelines bench`; 10,000,000 synthetic rows in 91.7 s on a development machine (not the production host); results in `docs/DATA_PLATFORM.md`
- [x] T145 [US2] Reproducible analysis `docs/ANALYSIS.md` (and notebook) answering: where is re-entry slowest, how do vacancies track retrenchments; a test regenerates each published figure from the marts (SC-103). Done 2026-12-18: `docs/ANALYSIS.md` is generated, and `test_analysis.py` (7 tests) regenerates it exactly and cross-checks every headline number against the raw files and the Ministry's reported figures
- [x] T146 [P] [US2] `docs/DATA_PLATFORM.md`: architecture diagram, lineage, contracts, runbook, failure handling (hand-written). Done 2026-12-18: `docs/DATA_PLATFORM.md` (diagram, lineage, contracts, runbook, failure handling, evidence, known limits)

---

## Phase 5: US3 Email status classifier (P3)

**Independent test**: quickstart Q-3. Needs T111, T114.

- [x] T150 [US3] Write `ml/data/LABELLING_GUIDE.md` v1 (class definitions, edge rules, examples) before labelling. Done 2026-12-18: `ml/data/LABELLING_GUIDE.md` v1, written before any data or training
- [x] T151 [P] [US3] Seeded synthetic email generator with Singapore portal phrasing, noise, signatures, mixed language; commit generated set and `DATASHEET.md` sections (FR-075, FR-094). Done 2026-12-18: `ml/data/generate_synthetic.py` (3,000 emails, 68 templates, 20% hard negatives, template-level splits, deterministic: a test proves the file equals the seed's output) and 100 hand-authored emails (`ml/data/handwritten/`, not real emails); datasheet updated
- [ ] T152 [US3] **Owner action**: collect and redact real emails from the owner and consenting classmates with written consent text; store only redacted text under `ml/data/labelled/`; never user-app data (FR-091). **Not done (owner action).** No real emails were collected; no claim about real-world accuracy is made
- [ ] T153 [US3] Label with the guide; second annotator labels 100 items; compute Cohen's kappa (or record test-retest and the reason) in the datasheet (FR-094). Partly done 2026-12-18: labels follow the guide (synthetic labels correct by construction; hand-authored set labelled by one reader). **Open: second annotator and Cohen's kappa (or test-retest agreement)**
- [x] T154 [US3] Rules baseline classifier and `evaluate.py` harness (per-class precision, recall, F1, macro-F1, confusion matrix, reliability table, Rejected precision at threshold). Done 2026-12-18: rules baseline `backend/app/services/email_rules.py` and `ml/evaluate.py` (per-class metrics, macro-F1 with bootstrap interval, confusion matrix, calibration, REJECTED precision at threshold, hard negatives)
- [x] T155 [US3] Train TF-IDF with logistic regression offline (seeded, pinned); choose threshold on validation; evaluate once on the held-out test set (FR-077, FR-093). Done 2026-12-18: `ml/train_email_classifier.py`; model and threshold chosen by leave-templates-out 5-fold cross-validation on train+validation; the test split and hand-authored set were evaluated once afterwards (honest outcome: model 0.724 macro-F1 vs rules 0.931 on unseen synthetic templates, but 0.911 vs 0.772 on the hand-authored set)
- [ ] T156 [P] [US3] Offline LLM comparator on synthetic and consented samples only; report cost and results as a comparator, not a shipped path (FR-092). **Not done**: no provider access or consent in the development environment; stated in the model card
- [x] T157 [US3] `export_model.py` to `backend/app/data/models/email_classifier.v1.json`; pure-Python scorer `services/email_classifier.py`; parity test against scikit-learn on 200 fixtures (FR-076). Done 2026-12-18: artefact `backend/app/data/models/email_classifier.v1.json` (368 KB, checksummed), stdlib-only scorer `services/email_classifier.py`; parity with scikit-learn proven on 200 emails and edge inputs (`ml/tests`), 40 backend tests (artefact checks, tamper refusal, stdlib-only imports) [As built: `ml/train_email_classifier.py` writes the artefact (no `export_model.py`); FR-076]
- [x] T158 [US3] Model card and report in `ml/model_cards/` and `ml/reports/` with synthetic-only and real-only results separate, failures and limits stated (FR-090, SC-104). Done 2026-12-18: `ml/model_cards/email_classifier_v1.md` and generated `ml/reports/` (a test fails if they go stale); synthetic and hand-authored results reported separately, failures stated
- [x] T159 [P] [US3] Tests first `test_email_suggestions.py`: success per class, 422 limits, 401, foreign application id rejected, no automatic status change, 20 hostile samples inert, raw body not stored, duplicate hash, rate limit (SC-105). Done 2026-12-18: `test_email_suggestions.py` (75 tests incl. 20 hostile samples, ownership, atomic confirm, no raw text stored, no AI or network import) [FR-069, FR-070, FR-072, FR-073, FR-074, FR-078, FR-095]
- [x] T160 [US3] `services/email_analysis.py`: parse text and `.eml` safely in memory, normalise, classify, match candidates by company, sender domain and title (at most 3, reasons), sanitise excerpt. Done 2026-12-18: `services/email_analysis.py` (stdlib MIME parsing, HTML to text, masking, content hash, candidate matching with reason codes)
- [x] T161 [US3] `api/email_suggestions.py`: analyze, list, confirm (single transaction with status event), dismiss with reason; audit events. Done 2026-12-18: `api/email_suggestions.py` (analyze, analyze-file, list, confirm in one transaction with a status event of source EMAIL, dismiss) [FR-071, FR-078]
- [x] T162 [US3] Frontend: paste or upload on the board, suggestion banner with confirm and correct, "possible" band without a pre-selected action, "no reply yet" badge. Done 2026-12-18: email panel on the board (paste or .eml, confirm or dismiss, no pre-selected action when only possible), `No reply yet` badge; `npm run test:email-suggestions` (6 tests)
- [x] T163 [P] [US3] Maintenance job deleting pending suggestions older than 30 days; test. Done 2026-12-18: `purge_stale_suggestions` plus daily maintenance task; routing test updated
- [x] T164 [US3] Write the D-02 decision record (forwarding address: region, cost, security) in `docs/DECISIONS.md`; implement nothing unless it passes. Done 2026-12-18: decision record in `docs/DECISIONS.md` (owner confirmed paste and upload only)

---

## Phase 6: US4 Support Navigator and US5 Salary, offer, runway (P4, P5)

- [x] T170 [P] [US4] Tests first `test_support_navigator.py`: six hand-prepared profiles, unverified rule gives no verdict, failing condition named (SC-106) [FR-046, FR-047, FR-048]
- [x] T171 [US4] `services/support_navigator.py` rule trees from `rule_records`; `api/support.py` eligibility route [As built: rules come from `rules/schemes.yml` via `services/rules.py`, not a `rule_records` table (T203); FR-046 to FR-048]
- [x] T172 [P] [US4] Activity log CRUD with ownership tests, monthly summary, points only when a verified points rule exists (FR-049 to FR-051)
- [x] T173 [US4] Frontend `/support`: questionnaire, scheme cards with sources, activity log and monthly view
- [x] T174 [P] [US5] Tests first `test_benchmarks.py`: ten hand-computed cases for percentile position, CPF, take-home, runway, unknown occupation (SC-107) [FR-081 to FR-085]
- [x] T175 [US5] `services/benchmarks.py`, `cpf.py`, `runway.py` and `api/benchmarks.py`; occupation search over the official names [As built 2026-12-19: CPF and runway are functions in `services/benchmarks.py` (no `cpf.py` or `runway.py`); FR-081 to FR-085]
- [x] T176 [US5] Frontend `/benchmarks`: salary position, offer comparison, runway, with coverage and limits notice (FR-086: no AI)

---

## Phase 7: US6 Personal insights and admin metrics (P6)

- [x] T180 [P] [US6] Tests first `test_insights.py`: seeded user with known history, every metric equals the hand calculation, small-sample rule, another user sees nothing (SC-108) [FR-064, FR-065, FR-067]
- [x] T181 [US6] `services/insights.py` per-user SQL aggregates and `GET /insights/me`, settings route [FR-064, FR-065]
- [x] T182 [US6] Frontend `/insights/me` panel: funnel, reply time, no-reply share, weekly activity, fit versus outcome, descriptive wording only
- [x] T183 [US6] Admin product metrics with small-cell suppression and a test that scans the queries for content columns (FR-068, FR-031)

---

## Phase 8: Pilot, documentation and acceptance

- [ ] T190 [US3] **Owner action** (if D-04 passes): pilot plan, consent text, onboarding and measurement sheet (acceptance rate, corrections, time to update board, usefulness). Drafted 2026-12-18 in `docs/PILOT.md` (plan, consent text, measurement sheet); needs the owner to approve and recruit
- [ ] T191 [US3] Run the pilot for 2 weeks and report results whatever they are in `docs/PILOT.md`; if not run, state "no pilot" (SC-112)
- [ ] T192 [P] Rewrite `README.md`: problem and evidence, architecture diagram, data sources, pipeline, models and results table, limits, how to reproduce, demo link (SC-113). Done 2026-12-18 in part: Direction table and results updated; `docs/ML.md` written; architecture diagram added 2026-12-19; only the public demo link is open (needs deployment)
- [ ] T193 [P] `docs/PRODUCT_RESEARCH.md`: metrics tree, user interview notes, hypothesis log (hypothesis, experiment, result, decision), ADR list. Drafted 2026-12-18 as `docs/PRODUCT_RESEARCH.md`; no user interviews exist and the file says so; stays open until research or the pilot adds real notes
- [x] T194 CI: pipeline tests, ML report regeneration on a fixture, dbt tests, plus existing Semgrep, Bandit, Gitleaks, Trivy and dependency scan (constitution pipeline rule). Workflow edited 2026-12-18 (new `data-and-ml` job, feature library tests, Bandit over pipelines; YAML parses; not yet run on GitHub; dbt tests N/A);   Closed 2026-12-19: workflow_dispatch run 50479164758 on this branch was green for all jobs (backend, migrations, frontend, security incl. Semgrep, Bandit and Gitleaks, pipeline and ML tests, image build and scan; publish and deploy are gated to `main` and did not run). The first two runs failed and found real problems, now fixed: the pipeline test fixtures were hidden by the `*.csv` ignore rule and never committed; Semgrep flagged f-string SQL in `labour_market.py` (now SQLAlchemy table constructs); Gitleaks flagged rule-key names (allowlisted by path and line pattern); the ML retraining check compared byte-exact checksums that differ in the last digits across machines (now tolerance-based)
- [ ] T195 Security pass: threat review of fetch module, email parsing and rules loading; update `checklists/security-privacy.md`. Agent self-review written to `docs/THREAT_REVIEW.md` 2026-12-18; the checklist stays unticked for the owner; open until owner review
- [x] T196 Run `speckit-analyze` and `speckit-converge`; reconcile spec, plan, tasks and code; reopen any task that fails Manual reconciliation done 2026-12-19: task IDs unique and well-formed, quickstart, contracts, README, CHANGELOG and AGENTS aligned with delivered behaviour. Run 2026-12-19: `speckit-analyze` found 0 critical, 1 high, 3 medium and 2 low items, none blocking; `speckit-converge` appended Phase 9 (T199 to T203)
- [ ] T197 Full acceptance run per quickstart.md; record results; confirm at least 1 GB host memory free in normal use (SC-111) Partial 2026-12-19, still open: on real PostgreSQL 16 `alembic upgrade head` ran through 0014 and 0014a; the pipeline image ran live; `infra/scripts/test-database-security.py` passed (restricted roles, concurrent reset token, encrypted backup restore); the labour-market, benchmark, admin quality and product-metric services returned correct results on real MOM data in real schemas (previously only SQLite stand-ins). Also 2026-12-19: new `infra/scripts/acceptance-live.py` ran 27 API-level steps of Q-1, Q-2 (admin view), Q-3 to Q-7 against a real uvicorn server with real PostgreSQL 16 and Redis, all passing (rights check golden range and 404 on another user's id, email suggestions inert and confirm-only, Support P1 verdicts, offer, CPF and runway, insights small-sample rule, admin metrics suppression, red-flag check, export and account deletion). A headless Chromium walk-through (Playwright, `next dev` proxying to the live API) signed a user in with two-factor, opened `/`, `/rights`, `/support`, `/benchmarks`, `/redflags`, `/insights`, `/insights/me` and `/board` (all rendered, no page errors), ran a red-flag check with a `<script>` payload (shown as text), searched an occupation and compared an offer on real MOM data, and saw the four insight charts render; it found a duplicate-flag counting bug in the red-flag check, fixed with a test. The script was not committed. Not done: full compose stack, a scripted browser test in CI, pilot-dependent checks, and the 1 GB free-memory measurement on the target t3.small
- [x] T198 [US7] Stretch: red-flag rules and optional classifier, Singapore-style labelled test set, domain-shift report, route and UI (FR-087 to FR-089) Done 2026-12-19 for the rules part: `services/redflags.py`, `POST /redflags/check`, `/redflags` page, 84 agent-written Singapore-style postings (`ml/data/redflags/`), report `ml/reports/redflags_report.md` (any-warning recall 0.767, false flags on 4 of 24 clean postings, 4 of 12 hard negatives), tests `test_redflags.py`, `ml/tests` freshness test, `redflags.test.mjs`. **No classifier was built** (optional; no real labelled postings exist, so no domain-shift measurement is possible and the report says so). Optimistic by construction: same author for rules and test set, one labeller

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

- 2026-12-18 (autonomous run, owner asked to keep working through the tasks): Phase 2, US1 and most of US2 delivered with tests:
  backend 24 new test files' worth of checks pass on real PostgreSQL (850 passed, 1 skipped before the pipeline work), pipelines 137 passed,
  frontend node tests and lint, typecheck and build pass. Network access to `data.gov.sg` was approved via a new personal environment.
  Not done yet: T130 image build, T136 dbt decision, T142 admin page, then US3 onward. Nothing is committed yet.
- 2026-12-18: T100 to T102 done (constitution 1.1.0, spec set rewritten, project docs aligned).
- 2026-12-18: T103 and T104 done (baseline in `docs/BASELINE.md`; outbound test extended). T105 to T109 started: drafts and
  findings are in `docs/DECISIONS.md`, `backend/app/data/rules/*.yml`, `pipelines/sources.yml` and `ml/data/DATASHEET.md`; all
  remain open because they need the owner's confirmation. Official pages were read through a web fetch tool, not a browser.
- 2026-12-18 (later): owner answered D-02 (confirmed), D-04 (pilot yes), confirmed the retrenchment rules and added link hosts.
  T105 to T109 and T108a done (see each task). The agent got network access to `data.gov.sg`, `api-open.data.gov.sg` and
  `stats.mom.gov.sg` through a new personal environment named `jobslahfinder` (owner approved the prompt). Next eligible work:
  Phase 2 (T110 onward).
- 2026-12-18 (end of run): US1 to US6 delivered and committed (T170 to T176 support and benchmarks; T180 to T183 personal insights, admin product metrics; T142 admin page).
  Last full runs: backend suite all passed on real PostgreSQL (no failures), pipelines 137 passed, ML tests 11 passed, all ten frontend node test files pass, lint, typecheck and build pass.
  Open: T130 (image build, no Docker daemon), T136 (dbt: owner decision), T152/T153/T156 (real emails, second annotator, LLM comparator), T190/T191 (owner recruits pilot),
  T192 (full README rewrite remaining: architecture diagram, demo link), T193 (no interviews exist), T194 (CI not yet run on GitHub), T195 (owner reviews checklist),
  T196 (`speckit-analyze` and `speckit-converge` not run; only a manual ID and format check), T197 (full acceptance run incl. host memory), T198 (stretch, not started).
- 2026-12-19: T130 closed (image built and run), T136 closed (dbt skipped), T198 delivered as rules only, DOCX parsing hardened with defusedxml, SC-110 corrected (code-level guarantee; images carry HTTP libraries via the Gemini SDK).

## Phase 9: Convergence

- [x] T199 Reconcile task, plan and data-model text with the code: migration names (`0014_reentry_additive` replaces `0014b`/`0014c`), files that were merged (`cpf.py` and `runway.py` into `services/benchmarks.py`; `land.py`, `stage.py`, `validate.py`, `publish.py`, `export_model.py` into `db.py`, `contracts.py`, `runner.py`, `ml/train_email_classifier.py`), and add `data-model.md Entity.field` citations for the 13 constrained fields to the tasks that implement them; add the missing FR IDs (FR-046 to FR-048, 052, 055, 061, 064, 065, 067, 069 to 074, 078, 081 to 085, 095, 097, 098) to the matching task lines per speckit-analyze C1, C2, I1, I2 (partial) Done 2026-12-19: `data-model.md` migration sequence, rules section and constrained-field index rewritten to what was built; each affected task line now carries an `[As built ...]` note, the 13 constrained-field citations and the missing FR IDs; `plan.md`, `research.md` and `contracts/api.md` aligned. Original task wording is kept, with the corrections appended
- [x] T200 Make the pipeline CLI match T130: either add `validate` and `promote` subcommands to `pipelines/pipelines/cli.py` (validate a landed batch against its contract without promoting; promote a validated batch) with tests, or amend T130 to the commands that exist (`run`, `report`, `analyse`, `bench`, `sources`) per T130 (partial) Done 2026-12-19: added `validate`, `promote` and `batches` to `pipelines/pipelines/cli.py`, backed by `Pipeline.validate_batch` and `Pipeline.promote_batch` (shared validation path with `run`); `validate` is read-only, `promote` makes a batch live only if every error-level check passes and refuses a superseded or unknown batch; 5 new tests in `pipelines/tests/test_validate_promote.py`; pipeline suite and full backend suite pass; documented in `docs/DATA_PLATFORM.md` and `contracts/api.md`
- [ ] T201 Finish the source registry for the datasets still marked `ids_verified_columns_pending` in `pipelines/sources.yml` (five wage breakdowns and the further re-entry and vacancy-rate datasets): fetch each, write its contract and mart, or record in the registry and `docs/DATA_PLATFORM.md` that they are intentionally deferred, per FR-052 and FR-055 (partial)
- [ ] T202 Resolve the two open points in the Jobseeker Support points table (coaching shown as 4 points but "max 1 point", and two activity caps not visible on the official list): confirm with the official source or SkillsFuture/SWDA, update `backend/app/data/rules/schemes.yml` and the activity-log summary, and update `test_support_navigator.py`, per FR-050 and FR-047 (partial)
- [x] T203 Decide the fate of the unused `rule_records` table and `RuleRecord` model (rules are loaded from YAML by `services/rules.py` and nothing reads the table): either load rules from the table with the YAML as seed data, or remove the table in a new migration and the model, and update `data-model.md`, per FR-097 and plan: rules-as-data decision (unrequested) Done 2026-12-19: removed the unused `rule_records` table (the YAML rule files are the source), its model and enum, its provisioning grants and its migration tests, by editing revision `0014_reentry_additive` in place because that revision has not been applied anywhere outside throwaway test databases (it is unmerged); if you ever applied it to a database you keep, drop the table by hand (`DROP TABLE IF EXISTS rule_records`); data-model, plan and research updated; full backend suite passes (1,144)
