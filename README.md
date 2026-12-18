# Job Search Companion

> **Security upgrade (10 November 2026):** follow [the remediation and upgrade runbook](docs/SECURITY_REMEDIATION.md) before using older build/migration examples below. Production deploys scanned image digests, uses restricted database/Redis roles and requires encrypted backups. Administrator credentials belong only in one-shot migration processes.

Job Search Companion helps people in Singapore manage, prepare for and cope with a job search. It does **not**
scrape or crawl any website: users bring their own jobs by pasting a posting, keeping a link as a plain reference or
typing the details. It uses a Next.js frontend, FastAPI backend, PostgreSQL, Redis, Celery workers and an Nginx
reverse proxy, deployed with Docker Compose on one small AWS VM.

## Direction (specified 2026-12-18)

The product is being refocused on a real Singapore problem: slow re-employment after retrenchment, silence from
employers and hard-to-navigate support. The full specification is in
[`specs/001-job-search-companion/`](specs/001-job-search-companion/spec.md) and replaces the earlier one. Progress is the
checklist in [`tasks.md`](specs/001-job-search-companion/tasks.md); only ticked tasks are delivered.

| Capability | State (2026-12-18) |
|------------|--------------------|
| **Retrenchment Rights Check** (`/rights`): advisory benefit range, MOM notification, TADM deadline, from verified official rules, with optional saved checks and deadline reminders | Delivered (backend, tests, frontend) |
| Append-only application status history and a derived "no reply yet" flag | Delivered |
| **Labour-market data platform**: allowlisted download of official open data, raw/staging/analytics layers, data contracts, quarantine, idempotent runs, marts, public insights (`/insights`), admin quality view (`/admin/data`) | Delivered; live run against the real sources passed 81/81 checks ([`docs/DATA_PLATFORM.md`](docs/DATA_PLATFORM.md)); image build and dbt not verified |
| **Email-to-status suggestions** with a small model trained offline and scored in pure Python, and a documented labelled dataset | Delivered; synthetic and hand-authored data only, real-world accuracy unknown ([`docs/ML.md`](docs/ML.md)) |
| **Support Navigator** and Jobseeker Support activity log (`/support`) | Delivered; six hand-prepared profiles ([`docs/support-cases.md`](docs/support-cases.md)) |
| **Offer, salary and runway tools** (`/benchmarks`): percentile position from official MOM wages, CPF and take-home estimate, runway | Delivered; no AI |
| **Personal search insights** (`/insights/me`) with small-sample rules | Delivered |
| 2-week pilot with real users | Chosen (D-04), not yet run; no pilot results exist |

Rules shown to users carry an official source and a verified date (see [`docs/DATA_PLATFORM.md`](docs/DATA_PLATFORM.md)); no user
content will be used to train models; the website still does not scrape or crawl.

## What The Website Can Do

The backend enforces authentication, ownership checks, admin RBAC, validation, safe errors and audit logging for
every protected workflow.

### Job Seeker Features

| Priority | Feature | What it does |
|----------|---------|--------------|
| P1 | Application tracker | Board with Saved, Applied, Interviewing, Offer, Rejected, Withdrawn; notes; interview dates; follow-up reminders (default 7 days after applying); duplicate warning |
| P2 | Fit check | Compares the user's extracted resume profile with a pasted posting: matched skills, gaps, suggested resume edits; ranks the user's own tracked jobs |
| P3 | Cover letters and short answers | Editable drafts for a tracked job; never submitted anywhere automatically |
| P4 | Interview preparation | Likely questions, practice answers with feedback, general negotiation notes |
| P5 | Routine and wellbeing | Weekly application goal, streak, optional check-ins, gentle nudges that can be switched off |
| P6 | Career guidance | Singapore job-search guide (notice periods, CPF, work passes, salary norms) linking to official sources |

Carried forward unchanged: registration, login, two-factor sign-in, password change and reset, profile management,
account deletion with re-authentication, PDF and DOCX resume upload with validation, resume extraction and the
editable extracted profile.

Normal users cannot access another user's applications, notes, drafts, fit checks, goals, check-ins, resumes or
profile, cannot reach admin pages or APIs, and cannot submit anything to an external site through the product. All
AI output is a labelled, editable suggestion.

### Administrator Features

Administrators can use `/admin` to:

- View safe platform health for the backend, database, Redis and worker.
- View users (safe fields only), and activate or deactivate them, with safeguards against self-lockout and removing
  the last active admin.
- Manage Singapore guide content (create, edit, publish, unpublish).
- View and filter audit log metadata.

Administrators cannot impersonate users, set passwords, or read application text, notes, drafts, check-ins, resume
contents, prompts, secrets or stack traces through admin APIs, and every admin action is audit logged.

### Authentication Risk Engine

The authentication risk engine is integrated into the login flow. `/auth/login` evaluates the real login context
before creating a full session:

- `block` - the login is rejected with a safe generic error or rate-limit message.
- `challenge` - users with two-factor authentication must complete TOTP verification before a session is created.
- `allow` - users with confirmed two-factor authentication receive a normal session.

New users receive a limited setup session after their first successful password login that can only reach two-factor
setup, confirmation and logout. The two-factor flow uses Microsoft Authenticator-compatible TOTP codes. Trusted device
cookies are issued only after successful two-factor setup or verification. Pending login challenges are stored in
Redis with a short TTL and consumed after verification to prevent replay.

The risk engine has a separate admin surface under `/risk-engine/admin/*`. Access uses the main application's admin
session: sign in at `/login` as an `ADMIN` user with two-factor enabled (and a login less than
`ADMIN_SESSION_MAX_AGE_MINUTES` old), then open `/risk-engine/admin/dashboard`.

The main application calls the risk engine in-process, so login scoring works without extra setup. Initializing the
engine is only needed for the separate machine-to-machine API (protected by an API key):

```powershell
Invoke-RestMethod -Method Post http://localhost:8080/risk-engine/setup
```

Store the returned API key in a protected deployment secret or password manager. Do not commit it.

### Main Pages

Target pages (new pages arrive phase by phase; see `tasks.md`):

- `/board` - application board (signed-in home); `/applications/new`; `/applications/[id]` (notes, timeline, fit
  check, drafts, interview preparation); `/applications/ranking`
- `/routine` - weekly goal, streak, check-ins
- `/guide` - career guidance
- `/register`, `/login`, `/forgot-password`, `/reset-password`, `/two-factor` - account access
- `/account` - account and profile management
- `/resumes`, `/resumes/[resumeId]`, `/resumes/[resumeId]/profile`, `/resumes/[resumeId]/profile/edit` - resumes
- `/admin`, `/admin/users/[userId]`, `/risk-engine/admin` - administration

The earlier job-aggregator pages (`/jobs`, `/saved-jobs`, `/recommendations`, `/cover-letters`, `/application-history`,
`/salary-trends`, `/roadmaps` and the admin scraping pages) were removed in Phase 10. Nothing in the product fetches jobs
from other websites.

### Documentation Map

| Document | Purpose |
|----------|---------|
| `.specify/memory/constitution.md` | Governing principles (outranks other docs) |
| `specs/001-job-search-companion/` | Spec, plan, research, data model, API contract, quickstart, tasks |
| `AGENTS.md`, `CLAUDE.md`, `.agent/` | Agent instructions, policies and prompts |
| `docs/CODING_GUIDELINES.md` | Coding, security, testing and deployment standards |
| `docs/deploymentarchitecture.md` | Hand-maintained AWS deployment and cost record |

## Prerequisites

Install Docker Desktop before running the project:

- Docker Desktop for Windows: https://docs.docker.com/installation/windows/

Docker Desktop includes Docker Compose. You do not need to install PostgreSQL or Redis separately because they run inside Docker containers.

Check Docker is available:

```powershell
docker --version
docker compose version
```

## Start The Project

Start and show logs in the terminal:

```powershell
docker compose up --build
```

Or start in the background:

```powershell
docker compose up --build -d
```

Open the app:

```text
http://localhost:8080
```

Backend health check:

```text
http://localhost:8080/health
```

Authenticated user check after login:

```text
http://localhost:8080/api/me
```

Admin RBAC check:

```text
http://localhost:8080/api/admin/health
```

## Local HTTPS With Self-Signed Certificate

Use this to test TLS termination in the Dockerized Nginx reverse proxy on your local Windows machine. The browser will show a certificate warning because the certificate is self-signed.

Create the local certificate:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\scripts\create-local-cert.ps1
```

Start the app with the local TLS override:

```powershell
docker compose -f docker-compose.yml -f docker-compose.local-tls.yml up -d --build
```

Open:

```text
https://localhost
```

Verify through Nginx:

```powershell
curl.exe -k -I https://localhost
curl.exe -k -I https://localhost/health
curl.exe -k -I https://localhost/api/me
```

Expected results:

- `/` returns `200`.
- `/health` returns `200`.
- `/api/me` returns `401` when you are not logged in, which means Nginx reached the backend.

## Resume Extraction

Resume skill, education, and experience extraction uses Gemini suggestions plus deterministic backend verification. Raw Gemini output is never stored directly: suggested skills must match the local JSON skill taxonomy in `backend/app/data/skills.json` or its aliases and be grounded in the uploaded resume text before they are saved.

```text
RESUME_EXTRACTION_PROVIDER=gemini
GEMINI_RESUME_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=replace-with-your-google-ai-api-key
```

For offline development or tests, set `RESUME_EXTRACTION_PROVIDER=local` to use the built-in deterministic parser only. The user can still review and edit extracted fields before fit checks or drafts use them.

## AI Features (fit check, drafts, interview prep)

Fit-check suggestions, cover letters and short answers, and interview preparation go through one gateway
(`backend/app/services/ai_gateway.py`). Each request needs the user's recorded AI consent, is rate limited, and sends only
bounded, delimited fields. Output is a labelled, editable suggestion that is never submitted anywhere.

```text
AI_PROVIDER=gemini            # or local for offline development and tests
GEMINI_AI_MODEL=gemini-3.5-flash-lite
GEMINI_API_KEY=replace-with-your-google-ai-api-key
```

The tuning limits (`AI_MAX_OUTPUT_TOKENS`, `AI_TIMEOUT_SECONDS`, `AI_MAX_POSTING_CHARS`, `AI_RATE_LIMIT_PER_HOUR` and the
rest) are listed with placeholders in `.env.example`. Prompts and generated text are never logged. If the provider fails,
nothing is stored and the user is asked to try again; the fit check still returns its deterministic result.

## Worker Queue Safety

Background work uses Celery with Redis for resume extraction, account mail and scheduled reminders. The worker has task time limits, fair scheduling, late acknowledgements, and a small concurrency setting for the coursework VM.

Resume extraction enqueueing also checks the Celery queue length before adding new extraction tasks. Configure this limit with:

```text
CELERY_QUEUE_MAX_LENGTH=1000
CELERY_RESULT_EXPIRES_SECONDS=3600
```

## Database Setup

After the containers are running, apply database migrations:

```powershell
docker compose run --rm backend alembic upgrade head
```

## Initial Admin Account

Create the first administrator only after migrations have been applied:

```powershell
docker compose run --rm backend python -m app.cli create-initial-admin --email admin@example.com
```

The command prompts for the password twice. Do not pass the admin password on the command line, commit it to `.env`, or store it in documentation. The backend validates the password strength, stores only an Argon2id password hash, creates an audit log entry, and refuses to create another initial admin after an admin already exists.

Login with:

- Email / username: `admin@example.com`
- Password: the password you entered twice when running the command

There is no default admin password. If you forget the password in a local development database, reset the Docker database volume and recreate the initial admin, or use the password reset flow if configured.

## Check Running Services

Show container status:

```powershell
docker compose ps
```

Show logs for all services:

```powershell
docker compose logs
```

Show logs for one service:

```powershell
docker compose logs backend
docker compose logs frontend
docker compose logs worker
docker compose logs beat
docker compose logs maintenance
```

## Stop The Project

Stop containers but keep database/upload volumes:

```powershell
docker compose down
```

Stop and remove volumes, including local PostgreSQL data:

```powershell
docker compose down -v
```

Only use `docker compose down -v` when you are okay deleting the local database data.

## Commands By Change Scenario

Use this section when deciding what to run after changing code. Run commands from the repository root unless a section says otherwise:


### First Setup Or Fresh Database

Use this after cloning the project, after `docker compose down -v`, or whenever the database volume has been deleted.

```powershell
docker compose up -d --build
docker compose run --rm backend alembic upgrade head
docker compose ps
```

Create the first admin after migrations:

```powershell
docker compose run --rm backend python -m app.cli create-initial-admin --email admin@example.com
```

This creates an admin login for `admin@example.com`. The password is not generated by the command; it is the password you type twice when prompted.

### Backend Python Code Only

Use this for changes under `backend/app/` that do not add dependencies or migrations.

```powershell
docker compose build backend worker maintenance beat
docker compose up -d backend worker maintenance beat nginx
docker compose logs --tail=80 backend
```

Run backend tests:

```powershell
cd backend
python -m pip install -e ".[dev]"
python -m pytest --cov=app --cov-fail-under=70
```

### Backend API Or Model Change With Migration

Use this when SQLAlchemy models or Alembic migrations changed.

```powershell
docker compose build backend worker maintenance beat
docker compose run --rm backend alembic upgrade head
docker compose up -d backend worker maintenance beat nginx
docker compose run --rm backend alembic current
```

### Worker Or Scheduled Task Change

Use this for resume extraction, Celery task, or beat schedule changes.

```powershell
docker compose build worker beat
docker compose up -d worker beat nginx
docker compose logs --tail=120 worker
docker compose logs --tail=120 beat
```

### Frontend Code Only

Use this for changes under `frontend/src/`.

```powershell
cd frontend
npm run lint
npm run build
cd ..
docker compose build frontend nginx
docker compose up -d frontend nginx
```

### Frontend Dependency Or Dockerfile Change

Use this when `frontend/package.json`, `package-lock.json`, or `frontend/Dockerfile` changed.

```powershell
docker compose build frontend nginx
docker compose up -d frontend nginx
```

### Backend Dependency Or Dockerfile Change

Use this when `backend/pyproject.toml` or `backend/Dockerfile` changed.

```powershell
docker compose build backend worker maintenance beat
docker compose up -d backend worker maintenance beat nginx
docker compose up -d --build backend worker beat frontend nginx
```

### Nginx Or Docker Compose Change

Use this when `docker-compose.yml` or files under `infra/nginx/` changed.

```powershell
docker compose up -d --build nginx frontend backend worker beat
docker compose ps
```

### Full Rebuild Without Deleting Data

Use this when several services changed but you want to keep local PostgreSQL data and uploaded files.

```powershell
docker compose up -d --build
docker compose ps
```

### Full Reset And Rebuild

This deletes local PostgreSQL, Redis, and uploaded resume volumes. Use only when you are okay losing local data.

```powershell
docker compose down -v
docker compose up -d --build
docker compose run --rm backend alembic upgrade head
```

### Verify Running App

```powershell
docker compose ps
docker compose logs --tail=80 backend
docker compose run --rm backend alembic current
```

Open:

```text
http://localhost:8080
```

## Backup And Restore

Phase 12 adds practical backup/restore scripts under `infra/scripts/`:

- `infra/scripts/backup.sh` backs up PostgreSQL, protected resume storage, and application logs when those directories are mounted.
- `infra/scripts/restore.sh` restores a selected PostgreSQL dump and optional resume-storage archive.

Backups should be written to a protected directory such as `/var/backups/jobapp`, not to `frontend/public`, `.next`, `infra/nginx/html`, or any other public web directory. The scripts set owner-only permissions on backup directories and files where the host allows it.

Example environment variables for a maintenance container or VM shell:

```sh
export POSTGRES_DB=job_platform
export POSTGRES_USER=job_platform_app
export BACKUP_DIR=/var/backups/jobapp
export UPLOAD_DIR=/var/lib/jobapp/uploads
export LOG_DIR=/var/log/jobapp
```

Run a backup:

```sh
sh infra/scripts/backup.sh
```

Run a restore against a selected backup directory:

```sh
export BACKUP_PATH=/var/backups/jobapp/20260502T120000Z
sh infra/scripts/restore.sh
```

Test restore on a non-production database before relying on a backup for production recovery.

## Security Hardening

The backend uses response schemas, strict query/path validation, ORM-based queries, generic error handling, metadata-only audit logs, and log redaction for sensitive values. Audit/runtime logs must not include passwords, session tokens, reset tokens, API keys, full AI prompts, raw resume contents, generated cover letter text, edited cover letter text, or environment variables.

Pasted job text, notes, resume text, profile fields and AI output are treated as untrusted data. They are stored and returned as plain text, and the frontend renders them as text, never as HTML. Links are checked by syntax only (https), kept as inert text, and never fetched by the server.

Password reset tokens, resource IDs, external job URLs, AI-generated structured responses, and uploaded files all require backend allowlist validation.

Resume upload validation should compare the declared MIME type with content-derived validation and enforce DOCX archive limits to reduce forged MIME and archive-bomb risk. Do not print raw extracted resume text during local Gemini extraction debugging.

Nginx provides security headers, CSP, frame protection, referrer policy, request body size limits, and local HTTPS/TLS testing with a self-signed certificate. Standard local development still uses:

```powershell
docker compose up --build
```

To test HTTPS locally through the Dockerized Nginx reverse proxy:

```powershell
powershell -ExecutionPolicy Bypass -File .\infra\scripts\create-local-cert.ps1
docker compose -f docker-compose.yml -f docker-compose.local-tls.yml up -d --build
```

Open:

```text
https://localhost
```

The certificate is self-signed, so a browser warning is expected during local testing.

Repeatable security scan commands are documented in `infra/ci/security-checks.md`. The practical commands are:

```powershell
python -m pip install bandit semgrep pip-audit
bandit -r backend/app -x backend/app/tests
semgrep --config p/python --config p/owasp-top-ten backend/app
pip-audit --path backend
gitleaks detect --source . --no-git --redact
trivy config .
```

For frontend dependencies:

```powershell
cd frontend
npm audit --audit-level=high
cd ..
```

For container images, build first and then scan the produced images with Trivy.

## Production Deployment

See `docs/DEPLOYMENT.md` for the full guide: domain + Let's Encrypt HTTPS (`docker-compose.prod.yml`), required `.env` values, encrypted/off-box backups, restore testing, and rollback-capable deploys. In production the backend validates its configuration at startup and refuses placeholder secrets.

## CI/CD

GitHub Actions workflows live under `.github/workflows/`:

- `ci-cd.yml` is the consolidated CI/CD workflow for backend tests, migration checks, frontend quality gates, security scanning, Docker validation/builds, and production deployment.
- The `Backend Tests` job installs the backend with dev dependencies, starts CI PostgreSQL and Redis services, and runs `pytest` with coverage.
- The `Database Migration Check` job inspects Alembic heads, applies migrations to a CI-only PostgreSQL service using placeholder credentials, and verifies the current migration.
- The `Frontend Checks` job installs frontend dependencies with `npm ci`, runs lint, typecheck, source/flow frontend tests, builds the app, and runs the Selenium smoke suite against a local Next server.
- The `Security Checks` job runs Bandit, Python dependency auditing, `npm audit`, Gitleaks, and Trivy filesystem/config/security scanning.
- The `Docker Build` job validates the Docker Compose configuration and builds the backend, frontend, worker, and beat images.
- The `Deploy To EC2` job runs only for manual workflow dispatch or pushes to `main` after all required jobs pass, then deploys to the configured EC2 host using repository secrets.

The workflows use read-only repository permissions and run on `push` and `pull_request` without `pull_request_target`, so untrusted pull request code is not executed with write tokens. CI is configured to fail closed on backend test failures, frontend lint/type/build failures, migration errors, committed secrets, and high or critical dependency/security findings.

Local equivalents:

```powershell
cd backend
python -m pip install -e ".[dev]"
python -m pytest --cov=app --cov-report=term-missing
alembic upgrade head
cd ..

cd frontend
npm ci
npm run lint
npm run typecheck
npm run test:auth-pages
npm run test:frontend-flows
npm run build
npm audit --audit-level=high
cd ..

bandit -r backend/app -x backend/app/tests --severity-level high
pip-audit backend --strict
gitleaks detect --source . --no-git --redact --exit-code 1
trivy fs --scanners vuln,secret,config --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 .
```

Use `.env.example` for placeholder variable names only. Keep real `.env` files local and untracked.

## Backend Development

From the `backend/` directory:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

Run the backend directly after configuring environment variables:

```powershell
python -m uvicorn app.main:app --reload
```

## Database Migrations

From the `backend/` directory:

```powershell
alembic revision --autogenerate -m "initial schema"
alembic upgrade head
```

Do not run migrations against production without reviewing generated SQL.

When using Docker, prefer:

```powershell
docker compose run --rm backend alembic upgrade head
```

## Frontend Development

From the `frontend/` directory:

```powershell
npm install
npm run dev
```

The frontend expects API traffic to go through the reverse proxy in deployment.

Frontend tests:

```powershell
npm run test:auth-pages
npm run test:frontend-flows
npm run test:selenium
```

`test:frontend-flows` checks route composition, expected API endpoint wiring, protected-flow login redirects, upload constraints, and frontend security guardrails without requiring a live backend. `test:selenium` is a browser smoke test for every `src/app/**/page.tsx` route and the public auth forms. Install Selenium support from the backend directory with `python -m pip install -e ".[scrapers]"`, then start the frontend with `npm run dev`, or set `SELENIUM_BASE_URL` to a running frontend such as `http://localhost:8080`. The script skips when Selenium or the frontend is unavailable; set `SELENIUM_REQUIRE_BROWSER=1` or `SELENIUM_REQUIRE_SERVER=1` to make those hard failures.

## Security Notes

- Use `.env.example` only for variable names and placeholders.
- Store uploaded resumes outside public web roots.
- PostgreSQL and Redis are internal Docker services and are not exposed through host ports.
- Backend routes must enforce authentication, authorization, validation, safe errors, and audit logging when implemented.
- Store logs and backups outside public web directories.
- Do not commit real `.env` files, API keys, database credentials, session secrets, or certificate private keys.
- Do not log raw AI prompts, resume contents, generated cover letters, passwords, reset tokens, session tokens, or API keys.
- Never fetch a user-supplied URL and never add a crawler or scraper (constitution II; `test_no_outbound.py` enforces it).
- Validate resume content type from file content/signature and protect DOCX parsing from archive bombs.
- Validate structured AI output with response schemas before returning it to the frontend.
