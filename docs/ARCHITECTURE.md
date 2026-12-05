# Architecture: Job Search Companion

Derived from `specs/001-job-search-companion/plan.md`, `data-model.md` and `contracts/api.md`. For the deployed AWS
resources and costs see `docs/deploymentarchitecture.md` (hand-maintained; not generated).

## 1. Goals

- Keep every user's job-search data private and under backend-enforced ownership.
- Never contact third-party job sites or user-supplied addresses.
- Fit on one small AWS VM with at least 1 GB of memory free.
- Reuse the existing stack; add no new always-on service.

## 2. Physical architecture (target, after retirement)

```text
Internet --443/80--> Nginx --> frontend (Next.js)
                        |----> backend (FastAPI) --> PostgreSQL 16
                                   |  \--> Redis 7 (rate limits, queue)
                                   \-----> AI provider (outbound, allowlisted)
worker (Celery) --> PostgreSQL, Redis, AI provider, mail provider
beat (Celery)   --> schedules reminders, nudges, mail delivery, cleanup
```

Services: `nginx`, `frontend`, `backend`, `worker`, `beat`, `postgres`, `redis` (seven; down from nine). Removed:
`scraper` worker (Selenium and Chromium) and `scraper-proxy` (Squid). One EC2 t3.small, ports 22, 80 and 443 only;
PostgreSQL and Redis are internal. Resume files live on a protected volume outside any web root.

## 3. Logical architecture

| Layer | Modules | Responsibility |
|-------|---------|----------------|
| Presentation | `frontend/src/app/*` | Pages: board, application detail, new application, ranking, routine, guide, roadmaps, salary trends, resumes, account, admin. Text rendered as text; no tokens in localStorage |
| API | `backend/app/api/*` | Routers with Pydantic schemas; authentication, ownership and role dependencies; audit calls |
| Services | `backend/app/services/*` | `applications`, `fit`, `drafts`, `interview_prep`, `routine`, `links`, `ai_gateway`, plus carried-forward `auth`, `resumes`, `audit`, `mail_outbox`, `two_factor`, `risk_engine` |
| Security | `backend/app/security/*` | `require_authenticated_user`, `require_admin`, `require_owned`, rate limiter |
| Workers | `backend/app/workers/*` | Resume parsing, mail delivery, `send_due_reminders`, `weekly_nudges`, backup-risk tasks |
| Data | `backend/app/models/*`, Alembic | SQLAlchemy models, migrations |

## 4. Level 0 data flow

| Flow | From | To | Data | Control |
|------|------|----|------|---------|
| F1 | User | Backend | Credentials, two-factor code | Rate limit, generic errors, hashed sessions |
| F2 | User | Backend | Application fields, pasted text, link text | Schema validation, caps, link syntax check |
| F3 | Backend | PostgreSQL | Applications, events, drafts, fit checks, goals, check-ins | ORM, ownership columns, transactions |
| F4 | User | Backend | Resume file | Type, size, signature checks; stored randomised; worker parsing |
| F5 | Backend/worker | AI provider | Delimited, capped, minimal prompt | `ai_gateway`; no prompt logging; rate limit |
| F6 | AI provider | Backend/worker | Structured suggestion | Schema validated; stored as plain text |
| F7 | Worker | Mail provider | Reminder and security emails | Mail outbox, encrypted at rest |
| F8 | Admin | Backend | User status changes, guidance edits | `ADMIN` role, audit log |

There is no flow from the system to any job site or user-supplied URL.

## 5. Trust boundaries

1. Internet to Nginx (TLS, headers, request limits).
2. Nginx to services (internal network only).
3. Backend to AI and mail providers (the only outbound destinations; allowlisted, documented).
4. Untrusted content (pasted text, resume text, AI output) to rendering and prompts: encoded on display, delimited in
   prompts.
5. Admin plane to user content: admins have no read path to private content.

## 6. Key flows

- **Add application**: validate, normalise link, check duplicate, insert application and event, audit.
- **Reminder**: beat runs every 15 minutes, selects due unsent reminders, writes event, queues email through the
  outbox only if the user opted in (off by default), sets `follow_up_sent_at` (idempotent).
- **AI consent**: every AI call goes through `ai_gateway`, which refuses unless the user has current consent for the
  live notice version (403 `AI consent required`); non-AI features never call it.
- **Inactive accounts**: a daily beat task warns users after 12 months without sign-in and deletes the account 30
  days later if there is still no sign-in, reusing the account deletion service.
- **Fit check**: load own application and own profile, deterministic match; optional AI suggestions through
  `ai_gateway`; save derived results only.
- **Draft**: build minimal profile summary, call `ai_gateway`, store `generated_text`; edits go to `edited_text`.
- **Account deletion**: re-authenticate, delete user row; cascade removes all user-owned rows; audit event kept
  without content.

## 7. Data model

Authoritative definition: `specs/001-job-search-companion/data-model.md`. Tables: `applications`,
`application_events`, `fit_checks`, `drafts`, `interview_preps`, `practice_answers`, `weekly_goals`, `check_ins`,
`guidance_items`, `user_ai_consents` (new), plus `users.inactivity_warned_at` and `users.migration_notice_dismissed_at`; `users`, `sessions`, `password_reset_tokens`, `user_profiles`, `resumes`,
`resume_extractions`, `email_change_tokens`, `email_deliveries`, `audit_logs`, `job_role_roadmaps` (retained).
Retired by migration 0013: `job_postings`, `job_sources`, `scraping_runs`, `saved_jobs`, `recommendations`,
`cover_letters`, `application_history`.

## 8. API

Authoritative definition: `specs/001-job-search-companion/contracts/api.md`.

## 9. Threats and controls

| Threat | Control |
|--------|---------|
| Broken access control | `require_owned` on every user-owned fetch; 404 for foreign ids; denial audited; tests per router |
| Account takeover | Hashed sessions, two-factor, rate limits, generic errors, risk engine |
| Stored XSS | Text-only rendering; CSP via Nginx; hostile-text tests |
| SSRF and scraping | No code path fetches user URLs; import guard test; Squid and Selenium removed |
| Prompt injection | Delimited untrusted blocks, caps, schema-validated output, suggestion labelling |
| Data leakage in logs | Metadata-only logging; no text, prompts or tokens |
| Malicious upload | Allowlist, signature checks, size limit, worker parsing with timeouts |
| Resource exhaustion | Rate limits, caps, pagination limits, worker timeouts, memory limits |
| Migration data loss | Additive then destructive migrations, per-user count tests, backup, owner gate |
| Admin overreach | Admin schemas exclude private content; test asserts absence |
| Backup exposure | Encrypted backups outside public paths; restore tested |

## 10. Decisions

- Application copies job data it needs rather than referencing a shared table (privacy, simple deletion).
- Fit ranking is deterministic so it works when AI is unavailable and costs nothing.
- Progress and streak are computed, not stored, so they cannot drift.
- Duplicate detection warns and lets the user decide instead of a hard constraint.
