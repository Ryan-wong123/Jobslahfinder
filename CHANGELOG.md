# Changelog

## Re-entry companion and data platform (2026-12-18 to 2026-12-19)

### Added
- **Rights Check** (`/rights`, `/rights-check/*`): advisory retrenchment benefit range, MOM notification and TADM deadlines from verified rules; optional saved checks (max 5) with deadline reminders.
- **Status history and "no reply yet"**: append-only `application_status_events` (migration 0014) and a derived, never-stored no-reply flag with a per-user threshold.
- **Data platform** (`pipelines/`): allowlisted download from data.gov.sg into `lake_raw`, `lake_staging` and `analytics` (migration 0014a), data contracts, quarantine, idempotent runs, five SQL marts, CLI, `data-refresh` workflow, `pipeline` Compose profile and database role; public `/insights/labour-market` routes and `/insights` page; `/admin/data/*` routes and `/admin/data` page.
- **Email suggestions** (`/email-suggestions/*`): pasted text or `.eml`, TF-IDF + logistic regression trained offline in `ml/` and scored in pure Python, keyword baseline, model card, data sheet, labelling guide. Suggestions never change an application without confirmation.
- **Support Navigator and Jobseeker Support activity log** (`/support`, `/support/*`).
- **Benchmarks** (`/benchmarks`, `/benchmarks/*`): salary percentile position from official MOM wages, offer comparison with CPF and take-home estimate, runway. No AI.
- **Posting check** (`/redflags`, `POST /redflags/check`): documented rules for fee requests, off-platform contact, unnamed employers and pressure wording; quotes the matching phrase; never says safe or legitimate. Evaluated on 84 agent-written Singapore-style postings (`ml/reports/redflags_report.md`); no trained component.
- **Personal insights** (`/insights/me`, `/insights/me/settings`) and administrator product metrics (`/admin/data/product-metrics`, groups under 10 hidden).
- Documents: `docs/DATA_PLATFORM.md`, `docs/ML.md`, `docs/ANALYSIS.md`, `docs/BASELINE.md`, `docs/DECISIONS.md`, `docs/support-cases.md`, `docs/insight-cases.md`, `docs/PILOT.md`, `docs/PRODUCT_RESEARCH.md`, `docs/THREAT_REVIEW.md`.

### Changed
- `test_no_outbound.py` now allows an HTTP client only in `pipelines/pipelines/fetch.py` and scans `pipelines/` and `ml/`.
- Account erasure and data export cover every new user-owned table. Audit log has new events and redacted keys.
- CI: new `data-and-ml` job, feature library tests, Bandit over `pipelines/`.

### Security
- DOCX resume parsing uses `defusedxml` (new pinned dependency) instead of the standard-library XML parser.

### Verified on real infrastructure (2026-12-19)
- Pipeline Docker image built and run hardened against the live hosts; database-security script passed; migrations and read services exercised on PostgreSQL 16 with real MOM data.
- `infra/scripts/acceptance-live.py`: 27 API-level acceptance steps passed against a live server with real PostgreSQL and Redis.
- Corrected SC-110: the images contain HTTP libraries (Gemini SDK dependencies); the guarantee is that no web, worker or maintenance code makes outbound requests to user-supplied or non-allowlisted addresses.

### Changed after the specification analysis (2026-12-19)
- Pipeline CLI gains `batches`, `validate` and `promote` for single batches.
- Removed the unused `rule_records` table from migration `0014` (rules are YAML files); if you applied `0014` to a database you keep, run `DROP TABLE IF EXISTS rule_records`.
- Task, data-model and contract text reconciled with what was built.

- Jobseeker Support points table re-read from the current official list (version 8): coaching is 4 points, max 4; new Careers & Skills for Community workshop activity (replaces the separate SkillsFuture Singapore advisory type in the activity allowlist).
- Eight further MOM datasets verified (columns, rows, checksums) and recorded as deferred in `pipelines/sources.yml`.

- Data-refresh workflow gains a `min_free_mb` input (default 512, was a fixed 1,024) after the first production run was refused with 673 MB available (decision D-06; SC-111 is not met on the t3.small).

- The pipeline no longer tries to create schemas and indexes that migration `0014a` already created (decision D-09); found by the first live run, with a test using a limited role.
- Production compose: the pipeline service is now on the `data` and `outbound` networks (decision D-08); before this it could not reach postgres.
- Pipeline database role created on the production host through a one-time Systems Manager workflow, which was then removed (decision D-07).
- **Production data refresh succeeded on 2026-12-19**: 6 sources promoted and 5 marts built (decisions D-06, D-08, D-09 record the problems found on the way).

- `infra/scripts/acceptance-live.py` now sends an `Origin` header (production's CSRF check needs it), makes the administrator steps optional and always deletes its throwaway accounts; it passed 24 steps against the production site.

- Read-only `host-memory-report.yml` workflow (`infra/scripts/ssm-memory.sh`): prints free memory, swap, container usage against limits, largest processes and recent out-of-memory kills from the production host, to diagnose the memory headroom (SC-111).

- Memory tuning for the 2 GB host (decision D-10): worker concurrency 1 with a per-child memory cap, `MALLOC_ARENA_MAX=2`, the celery beat scheduler now runs inside the maintenance worker (the separate `beat` container is gone; its health check is folded into the maintenance one), and idle host services stopped through a one-time workflow (deleted after use). Measured result: available memory 698 MB to about 898 MB; SC-111 still about 125 MB short.

- Front end: a real landing page (what the product is for, a live official re-entry figure, every tool grouped by purpose, how data is treated, where the numbers come from, disclaimer) replacing the old generic "Secure Job Platform" screen; a signed-in dashboard at `/dashboard` listing all tools with descriptions; a "Home" link in the navigation; a small public header for visitors on public pages; product name in the page title. One catalogue (`frontend/src/lib/features.ts`) feeds the landing page and the dashboard, with tests that every card has a page. Signed-in job seekers still land on the board (T026).

### Fixed
- Found by the first CI run on this branch: pipeline test fixtures were never committed (hidden by `*.csv` in `.gitignore`); f-string SQL in the labour-market service replaced with SQLAlchemy table constructs; Gitleaks false positives on rule-key names allowlisted; ML retraining check made tolerant of solver rounding. A later full run was green.
- Red-flag check counted a phrase and a longer phrase containing it ("registration fee" and "pay a registration fee") as two warning signs; the longer one is now kept.
- Email suggestion responses serialised `suggested_status` as a plain string into an enum field (a pydantic serializer warning in the server log); it now returns the enum.

### Known limits
- No pilot with real users; email model never evaluated on real mail; dbt not adopted; 

## Specification rewrite and constitution 1.1.0 (2026-12-18, documentation only)

### Changed
- `specs/001-job-search-companion/` fully rewritten: the product is refocused on Singapore job loss and re-entry
  (Retrenchment Rights Check, Support Navigator, labour-market data platform, email-to-status suggestions, salary and
  offer tools, personal insights). Earlier requirement IDs that still apply are preserved; new ones start at FR-040 and
  new tasks at T100. The earlier task history (84 ticked tasks) is in Git history at commit `a117881`.
- Constitution amended to 1.1.0: downloads from an exact-host allowlist of official Singapore open-data hosts are
  allowed for the offline pipeline only; new Principle VII (data integrity and responsible ML); batch-job rule added to
  Principle VI. `AGENTS.md` and `README.md` updated to match.
- Removed the stale `specs/001-job-search-companion/quickstart-results.md`.

### Not changed
- No application code, migration, infrastructure or test was changed. `backend/app/tests/test_no_outbound.py` still
  forbids every HTTP client; task T104 amends it before any pipeline code is added.

## Retirement of the aggregator (Phase 10, deployed 2026-12)

### Removed
- Everything that collected jobs from other websites: the scraper and scraper-proxy services, the Chromium image, the
  Squid allowlist, the scraping Celery queue, the job, recommendation, saved-job, cover-letter, application-history,
  salary-trend, job-role catalogue and scraping-run routes and pages, and their settings and dependency lock.
- Migration `0013_retire_aggregation` drops the old tables (`job_postings`, `job_sources`, `scraping_runs`, `saved_jobs`,
  `recommendations`, `cover_letters`, `application_history`). It first checks that every saved job and cover letter was copied
  into an application and draft by migration 0012, and refuses to drop anything otherwise (counts only in the message). The scraper database role is locked and set to NOLOGIN rather than dropped, so old backups still restore.
- Frontend: `AdminScrapingPanel` became `AdminDashboardPanel` (health, users, audit logs).

### Changed
- The stack is now postgres, redis, backend, worker, beat, frontend and nginx. Selenium is a test-only dependency with its
  own audited lock (`frontend/requirements-selenium.lock`).
- Measured on 2026-12-11: containers use about 489 MiB, the host 1.06 GB of 1.9 GB. Stay on `t3.small`.
- README, coding guidelines, LLM guides (`llms.txt`) and deployment documents describe the Companion only.

## Deploy disk hygiene (branch `fix/deploy-disk-hygiene`)

- `deploy.sh` now checks free disk (default 4096 MB on `/` and the Docker data root, `DEPLOY_MIN_FREE_MB` to override) before
  pulling. If short it first removes images of older releases, then stops with a clear message before changing anything.
- After a successful deploy only the new release and the one it replaced (the rollback target) are kept; every other image
  that no container uses is removed, instead of keeping seven days of images. Images in use are never removed.
- `infra/scripts/test-deployment.py` covers low disk, recovery by pruning, and which images are kept.

## Job Search Companion pivot (branch `pivot-spec-kit`, merged)

- Adopted GitHub Spec Kit and the Spec-template agent layer (`.specify/`, `.claude/skills/speckit-*`, `.agent/`,
  `CLAUDE.md`). Ratified constitution v1.0.0 (no third-party scraping, drafts only, untrusted content, test-backed
  changes, simplicity).
- Added `specs/001-job-search-companion/` (spec, plan, research, data model, API contract, quickstart, tasks).
- Rewrote `README.md`, `AGENTS.md` and the scraping, job-test and API sections of `docs/CODING_GUIDELINES.md`
  for the new product.
- Removed `docs/PRD.md`, `docs/ARCHITECTURE.md` and `docs/TASKS.md`; their content now lives only in the Spec Kit
  files under `specs/001-job-search-companion/` (spec, plan, data model, contracts, tasks).
- Switched Spec Kit from PowerShell to bash scripts (`.specify/scripts/bash/`) so Linux and cloud sessions can run
  it, and added `.claude/settings.json` that blanks AI commit and pull request attribution (per `AGENTS.md` 10.1).
- Implementation followed `specs/001-job-search-companion/tasks.md`; see the Phase 10 entry above for the retirement.

## Security remediation (unreleased)

- Added atomic password recovery, verified email changes, encrypted asynchronous
  mail, shared Redis rate limits, upload quotas, and sensitive-log suppression.
- Restricted database/Redis roles and container environments; separated scraping
  from private processing and isolated resume parsers and Chromium.
- Fixed Nginx header inheritance, disabled public risk-engine initialization,
  and added dependency locks, image scanning, protected backups, readiness,
  monitoring, and guarded digest-based releases/rollback.
- Added application and real infrastructure regression tests. See
  `docs/SECURITY_REMEDIATION.md` for verification and required host configuration.

## Production readiness (branch `production`)

### Added
- `docker-compose.prod.yml`: ports 80/443, log rotation, memory limits, worker/beat healthchecks, narrowed trusted-proxy subnet.
- `infra/nginx/templates/production.conf.template`: Let's Encrypt TLS, HTTP->HTTPS redirect, HSTS, auth/API rate limiting, gzip, timeouts, static caching.
- Scripts: `init-letsencrypt.sh`, `renew-certs.sh`, `backup-prod.sh` (encrypted, S3 off-box), `restore-test.sh`, `deploy.sh` (backup, migrate, smoke test, rollback), `download-geolite.sh`.
- CI: 70% coverage gate, production compose and Nginx config validation, script syntax checks.
- Startup validation tests for production configuration.

### Changed
- Deploy job now uses AWS Systems Manager with GitHub OIDC (`infra/scripts/ssm-deploy.sh`) instead of SSH, so port 22 stays restricted to a trusted IP.
- `FRONTEND_BASE_URL` no longer defaults to a public IP; production requires an https, non-localhost URL.
- Production refuses placeholder secrets and identical session/reset secrets.
- Deploy job now uses `infra/scripts/deploy.sh` with automatic code rollback.
- `.env.example` and deployment docs rewritten for the domain + TLS flow.

### Removed
- Tracked `cookies.txt`, `frontend/.env.local`, `tsconfig.tsbuildinfo`, `GeoLite2-City.mmdb`, `railway-preview.json`.
