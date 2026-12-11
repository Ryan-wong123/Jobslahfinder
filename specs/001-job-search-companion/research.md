# Research: Job Search Companion

All Technical Context items were resolved from the existing repository and the user's design directions; no
`NEEDS CLARIFICATION` remains. Each entry: Decision, Rationale, Alternatives considered.

## R-01 Where the new data lives

- **Decision**: Add tables to the existing PostgreSQL database with SQLAlchemy models and Alembic migrations.
- **Rationale**: Principle VI; transactions and foreign keys give the cascade deletion that PDPA and FR-029
  require.
- **Alternatives**: A document store or a second database (rejected: new service, no benefit at this scale).

## R-02 Application as the primary record

- **Decision**: New `applications` table owned by a user. It copies what it needs from a job; it does not
  reference the global `job_postings`.
- **Rationale**: The global table is being retired, and a user's job text is private, so it must not live in a
  shared table. Copying avoids dangling references after migration 0013.
- **Alternatives**: Keep `job_postings` as a private per-user table (rejected: carries scraper-era columns and
  constraints, invites confusion); soft-link to postings (rejected: breaks when postings are dropped).

## R-03 Migration sequence

- **Decision**: Two migrations. 0012 is additive: create new tables and backfill from `saved_jobs`,
  `cover_letters` and `application_history` joined to `job_postings`, keeping the old tables intact. 0013 is
  destructive and runs only in the retirement phase after verification. Migration 0011 (already merged) only
  removed rows for the discontinued FastJobs and JobStreet portals and aborts if any user-owned row still
  references them; 0012 and 0013 build on that state.
- **Rationale**: Reversible until 0013; counts can be compared before and after (test_migration_0012).
- **Alternatives**: One big migration (rejected: no rollback point); manual export and import (rejected: error
  prone).
- **Backfill rules**: one application per (user, saved job); status `Saved`; `application_history` rows with a
  recorded applied status become `Applied` with their date; each cover letter attaches to the application for
  the same (user, job), creating a `Saved` application if none exists. Jobs are matched on user id, so nothing
  crosses users.

## R-04 User-supplied links

- **Decision**: Accept only `https://` URLs of at most 2,048 characters, parsed and normalised with the standard
  library; strip fragments; reject credentials in the URL, private/loopback IP literals and non-https schemes.
  Store as text, never fetch. Display as plain text with an external-link warning; `rel="noopener noreferrer
  nofollow"` and `target="_blank"` only after the user clicks through.
- **Rationale**: Principle IV and FR-026; SSRF is impossible because no code path performs a request to it.
  Syntax validation still blocks `javascript:` and similar.
- **Alternatives**: Fetch the page to fill fields (rejected: scraping and SSRF); allow `http` (rejected).
- **Guard**: `test_no_outbound.py` fails if application code imports `requests`, `httpx`, `urllib.request`,
  `selenium` or `aiohttp` outside an allowlisted AI/mail client module.

## R-05 Prompt envelope for AI features

- **Decision**: One `ai_gateway` module builds every prompt as: trusted instruction text, then untrusted blocks
  inside labelled delimiters such as `<<<UNTRUSTED_JOB_TEXT>>> ... <<<END>>>`, with the instruction stating that
  anything inside delimiters is data. Inputs are truncated to caps (posting 20,000 chars, profile summary 4,000,
  practice answer 4,000). The profile summary is built from extracted fields (skills, education, years), not the
  raw resume. Outputs are parsed as structured JSON with a schema, rejected if malformed, and stored as plain
  text. Prompts and outputs are never logged; only metadata (feature, size, latency, outcome) is.
- **Rationale**: Principles III and IV; FR-028; SC-007.
- **Alternatives**: Send raw resume (rejected: minimisation); free-form output (rejected: harder to validate).

## R-06 Reminders and nudges

- **Decision**: Celery beat task `send_due_reminders` every 15 minutes finds applications whose
  `follow_up_at <= now` and `follow_up_sent_at IS NULL`, writes an `application_events` row and queues an email
  through the existing mail outbox only if the user opted in to reminder email (FR-037; off by default, offered the
  first time a job is marked Applied). A weekly task `weekly_nudges` (Monday
  09:00 Singapore time) sends one supportive summary to users with nudges on and a goal set. Reminders the user
  set are independent of the nudge switch (FR-017).
- **Rationale**: Reuses beat and the outbox; no new infrastructure; idempotent via `follow_up_sent_at`.
- **Alternatives**: External scheduler or push service (rejected: new dependency); client-side timers (rejected:
  not reliable offline, FR edge case).
- **Wording**: templates reviewed against FR-018: supportive, no streak-loss threats.

## R-07 Fit check method

- **Decision**: Two layers. (1) Deterministic skill matching: normalise user's profile skills and skills extracted
  from the posting by keyword/phrase match against a curated skills list already in the resume extractor;
  produce matched and missing sets with no AI. (2) Optional AI step produces up to 5 suggested resume edits from
  the gaps. Ranking sorts by matched ratio only, so it is cheap and available when AI is down.
- **Rationale**: Predictable, explainable, fast, and keeps AI spend low; satisfies the "AI unavailable" edge case.
- **Alternatives**: Embedding similarity (rejected: new dependency, memory); fully AI scoring (rejected: cost,
  inconsistency).

## R-08 Memory budget after removal

- **Decision**: Remove the `scraper` worker (Selenium and Chromium), `scraper-proxy` (Squid) and their images.
  Keep `backend`, `worker` (concurrency 1 to 2), `beat`, `frontend`, `postgres`, `redis`, `nginx`.
- **Rationale**: Chromium and Selenium were the dominant resident cost; the target in SC-008 is at least 1 GB
  free and the user's direction is well under 1 GB resident for the stack. Measure with `docker stats` and
  `free -m` in quickstart scenario Q-9 and record the numbers in `docs/deploymentarchitecture.md` by hand.
- **Alternatives**: Keep the scraper idle (rejected: constitution II and memory).

## R-09 Guidance content

- **Decision**: Store guide topics as `guidance_items` rows (kind: `guide`, `roadmap`, `salary_trend` reserved;
  existing roadmap and salary trend tables remain untouched in v1). Each guide item has an original summary,
  `official_url` (https, exact-host allowlist defined in plan.md "Approved Guide Link Hosts"), a
  `last_reviewed_on` date, a computed re-review due date (12 months later) and a `published` flag that cannot be set
  without a review date. Draft summaries live in `content/guide-drafts.md` for owner review before publishing. Admin can edit,
  publish and unpublish; the first batch is seeded by migration from in-house text.
- **Rationale**: FR-019 to FR-021, FR-032; linking avoids copying official text; review date keeps content honest.
- **Alternatives**: Static markdown in the frontend (rejected: admin cannot manage it, FR-032).

## R-10 Admin visibility limits

- **Decision**: Admin endpoints return user account fields and audit metadata only; no admin schema includes
  application text, notes, drafts or check-ins, and a test asserts those fields are absent from every admin
  response.
- **Rationale**: FR-031; least privilege.
- **Alternatives**: Admin impersonation or support view (rejected).

## R-11 Backups and check-ins

- **Decision**: Check-ins stay in the normal encrypted database backup (default from the spec's open question).
  Account deletion removes live rows immediately; backups age out under the existing retention (documented in the
  privacy notes). If the owner decides to exclude check-ins, move them to a separate table dump later.
- **Rationale**: Simplicity; the backup is already encrypted and access-restricted.

## R-13 AI consent

- **Decision**: A `user_ai_consents` row per user records the notice version, `consented_at` and `withdrawn_at`.
  `ai_gateway` refuses every call (HTTP 403 `{"detail":"AI consent required"}`) unless a current, non-withdrawn
  consent for the current notice version exists, so no code path can reach the provider without it. Non-AI features
  and the deterministic fit match never call the gateway. Withdrawal stops future calls; existing drafts and
  results stay visible to the owner and can be deleted by them. A material notice change bumps the version and
  requires re-consent.
- **Rationale**: FR-035, SC-010, PDPA transparency; enforcing at the single gateway makes it testable.
- **Alternatives**: per-endpoint checks (rejected: easy to miss one); per-request consent (rejected by the owner).

## R-14 Inactive account deletion

- **Decision**: Beat task `warn_and_delete_inactive_accounts` runs daily. Users whose `last_login_at` is older than
  12 months and `inactivity_warned_at IS NULL` get a warning email and `inactivity_warned_at = now()`. Users warned
  more than 30 days ago whose `last_login_at` is still older than the warning are deleted through the same account
  deletion service as FR-029. A sign-in clears `inactivity_warned_at`. Admin accounts are never auto-deleted.
  Deactivated accounts follow the same rule. If no valid address exists the account is deleted after the 30 days
  without email. Audit events: `account.inactivity_warned`, `account.inactivity_deleted` (no personal content).
  Sign-in means a completed login (password and any two-factor); password reset or API use does not count.
- **Rationale**: FR-038, PDPA retention limitation; reuses existing deletion.
- **Alternatives**: no purge (rejected by the owner); purge without warning (rejected).

## R-15 Audit retention after deletion and data export

- **Decision (owner)**: audit rows about a deleted account keep only the numeric user id; IP address, user agent and
  details are removed at deletion; rows are purged 12 months after deletion (`subject_deleted_at`). The existing
  `ON DELETE SET NULL` foreign key is dropped so the id survives. The 12-month period is the agent's proposal for
  the "set period" the owner asked for; the owner may change it.
- **Decision (owner)**: PDPA access right is in v1 as `POST /me/export` (FR-039): password re-entry, 3 per day, ZIP
  of `data.json` plus the user's resume files, streamed, audited without content.
- **Rationale**: keeps a security trail without personal detail; export reuses existing models and needs no new
  table or service.
- **Alternatives**: anonymise the id (rejected by owner); asynchronous export through the worker (rejected for v1:
  data volume is small, streaming avoids memory spikes); emailing the export (rejected: sends personal data by
  email).

## R-12 Rate limits

- **Decision**: Reuse the existing Redis rate limiter. Defaults: AI endpoints (fit suggestions, drafts, interview
  prep, practice feedback) 20 per hour per user and 100 per day; application create 60 per hour; check-in 10 per
  day; list endpoints 120 per minute.
- **Rationale**: FR-028; the previous cover-letter limit is the same order of magnitude.

## R-16 Which process runs the data-maintenance jobs

Decision: a separate `maintenance` service (same image, `-Q private-maintenance`, solo pool, no outbound network, no resume
parsing) running as database role `jobapp_maintenance`. Beat routes due reminders, weekly nudges, inactivity deletion and
audit retention to that queue; the resume worker keeps its narrow role and refuses those tasks.
Rationale: found on 2026-12-11 by running the tasks as the real restricted roles on PostgreSQL: all four failed under
`jobapp_worker` (permission denied on applications, weekly_goals, users and audit_logs). Widening the worker would break
the rule that it cannot read users, sessions or tokens, and it is the process exposed to untrusted file parsing.
Consequences: one more container (about 100 MiB), one more secret (`MAINTENANCE_DB_PASSWORD`, generated by
`configure-env.sh` and, for an existing server, once by `deploy.sh`). `jobapp_maintenance` may delete audit rows (retention)
but update only the four erasure columns, so who did what stays unchangeable.

## R-17 Removing the placeholder user row (decision 2026-12-11)

Erasure keeps an anonymised user row (`deleted-user-<id>@deleted.invalid`) so audit rows and `re-erase-users` have an id to
point at. The owner chose a real delete eventually: the daily retention job (`purge_expired_tombstones`, after the audit
purge) deletes a placeholder when it is anonymised, inactive, not an admin, last changed more than 365 days ago and no audit
row names it any more. Backups expire after 14 days (30 in S3), so a restore cannot resurrect a removed account and
`re-erase-users` never needs an id older than that. Admin deletion now also writes the target's own `account.deletion` row
(like self-service and re-erase) so the clock and the audit trail have the same anchor.
