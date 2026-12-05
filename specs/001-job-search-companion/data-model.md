# Data Model: Job Search Companion

PostgreSQL 16, SQLAlchemy 2, Alembic. All primary keys are integer identity columns to match `users.id`.
Every user-owned table has `user_id` with `ON DELETE CASCADE` to `users.id`, so account deletion removes all of a
user's data (FR-029). Timestamps are `timestamptz`. All text columns have length limits enforced both by Pydantic
and by a `CHECK (char_length(...) <= N)` constraint.

## New tables

### applications
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| user_id | int FK users, cascade | indexed |
| title | varchar(200) NOT NULL | plain text |
| company | varchar(200) NOT NULL | plain text |
| link_url | varchar(2048) NULL | https only, never fetched (R-04) |
| link_key | char(64) NULL | SHA-256 of normalised URL, for duplicate detection |
| posting_text | text NULL | max 20,000 chars, untrusted |
| location | varchar(120) NULL | |
| salary_text | varchar(120) NULL | free text, not parsed |
| source_label | varchar(80) NULL | where the user found it, free text |
| status | enum application_status NOT NULL | SAVED, APPLIED, INTERVIEWING, OFFER, REJECTED, WITHDRAWN |
| dedupe_key | char(64) NOT NULL | SHA-256 of lower-cased `title|company` normalised |
| applied_on | date NULL | |
| interview_at | timestamptz NULL | |
| follow_up_at | timestamptz NULL | default `applied_on + 7 days` when status becomes APPLIED |
| follow_up_sent_at | timestamptz NULL | makes reminders idempotent |
| migrated_from_job_id | int NULL | audit trail for 0012 backfill, no FK |
| created_at, updated_at | timestamptz | |

Indexes: `(user_id, status)`, `(user_id, created_at DESC)`, `(user_id, link_key)`, `(user_id, dedupe_key)`,
`(follow_up_at) WHERE follow_up_sent_at IS NULL`. No unique constraint on duplicates: the product warns and the
user decides (FR-005), so duplicate detection is a service check, not a hard constraint.

State transitions: any status may move to any other (FR-002). Entering APPLIED sets `applied_on` (default today)
and `follow_up_at` (default +7 days) unless supplied. Entering OFFER, REJECTED or WITHDRAWN clears a pending
`follow_up_at`. Each change writes an `application_events` row.

### application_events
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| application_id | int FK applications, cascade | indexed |
| user_id | int FK users, cascade | repeated for fast ownership checks |
| kind | enum event_kind | STATUS_CHANGE, NOTE, REMINDER_SENT, INTERVIEW_SET |
| body | varchar(2000) NULL | note text or short machine description, plain text |
| from_status, to_status | enum application_status NULL | for STATUS_CHANGE |
| created_at | timestamptz | |

### fit_checks
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| application_id | int FK applications, cascade | |
| user_id | int FK users, cascade | |
| resume_id | int NULL FK resumes, SET NULL | which resume produced the profile used |
| matched_skills | jsonb NOT NULL | list of up to 50 short strings |
| missing_skills | jsonb NOT NULL | list of up to 50 short strings |
| match_ratio | numeric(4,3) NOT NULL | 0.000 to 1.000, deterministic |
| suggestions | jsonb NULL | up to 5 strings from the optional AI step |
| ai_used | boolean NOT NULL | |
| created_at | timestamptz | derived results only; no resume or posting text stored |

### drafts
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| application_id | int FK applications, cascade | |
| user_id | int FK users, cascade | |
| kind | enum draft_kind | COVER_LETTER, SHORT_ANSWER |
| prompt_label | varchar(300) NULL | the question for SHORT_ANSWER, plain text |
| generated_text | text NOT NULL | max 8,000, original generation, never overwritten |
| edited_text | text NULL | max 8,000, the user's saved edit |
| created_at, updated_at | timestamptz | |

The two columns satisfy Story 3 scenario 2: the original generation is kept and only an explicit save changes
`edited_text`.

### interview_preps
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| application_id | int FK applications, cascade | unique per application |
| user_id | int FK users, cascade | |
| questions | jsonb NOT NULL | up to 10 `{id, text}` |
| negotiation_notes | text NULL | general guidance only (FR-014), max 4,000 |
| created_at, updated_at | timestamptz | |

### practice_answers
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| prep_id | int FK interview_preps, cascade | |
| user_id | int FK users, cascade | |
| question_id | int NOT NULL | refers to an id inside `questions` |
| answer_text | text NOT NULL | max 4,000 |
| feedback_text | text NULL | max 4,000, labelled suggestion |
| created_at | timestamptz | |

### weekly_goals
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| user_id | int FK users, cascade | unique |
| target_per_week | smallint NOT NULL | CHECK 1..50 |
| nudges_enabled | boolean NOT NULL default true | wellbeing nudges only (FR-017) |
| email_reminders_enabled | boolean NOT NULL default true | follow-up emails |
| week_starts_on | smallint NOT NULL default 1 | Monday |
| created_at, updated_at | timestamptz | |

Progress and streak are computed from `applications.applied_on` and `application_events`; they are not stored,
so they cannot drift. A streak is the count of consecutive past weeks meeting the target; a missed week resets it
to 0 with neutral wording (FR-018).

### check_ins
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| user_id | int FK users, cascade | indexed with `created_at` |
| rating | smallint NOT NULL | CHECK 1..5 |
| note | varchar(1000) NULL | private plain text |
| created_at | timestamptz | |

### guidance_items
| Column | Type | Notes |
|--------|------|-------|
| id | int PK | |
| slug | varchar(80) UNIQUE | e.g. `notice-periods` |
| kind | enum guidance_kind | GUIDE (v1); ROADMAP, SALARY_TREND reserved |
| title | varchar(160) | |
| summary | text | original text, max 4,000 |
| official_url | varchar(2048) | https, host allowlist enforced in the schema |
| last_reviewed_on | date | |
| published | boolean default false | |
| created_at, updated_at | timestamptz | |

Not user-owned; readable by any signed-in user when `published`, writable by `ADMIN` only, every write audited.

## Tables retained unchanged
`users`, `sessions`, `password_reset_tokens`, `user_profiles`, `resumes`, `resume_extractions`,
`email_change_tokens`, `email_deliveries`, `audit_logs`, `job_role_roadmaps`.

## Tables retired in migration 0013
`job_postings`, `job_sources`, `scraping_runs`, `saved_jobs`, `recommendations`, `cover_letters`,
`application_history`. Enum `scraping_run_status` and any `job_*` enums are dropped with them.

## Migration sequence

1. **0012 (additive)**: create enums and the nine tables above; create indexes; seed `guidance_items` as
   unpublished drafts; backfill `applications`, `application_events` and `drafts` from the old tables:
   - one `applications` row per `saved_jobs` row, same `user_id`, `status = SAVED`, title, company, link and text
     copied from the matched `job_postings` row, `migrated_from_job_id` set;
   - for each `application_history` row with an applied state, create or update the application as `APPLIED`
     with `applied_on` from the history row;
   - for each `cover_letters` row, create a `COVER_LETTER` draft on the application for the same
     (`user_id`, job), creating a `SAVED` application when none exists, with `generated_text` and `edited_text`
     copied;
   - all joins include `user_id` equality, so data never crosses users (Story 7 scenario 3).
   The backfill is idempotent (guarded by `migrated_from_job_id` per user) and `downgrade()` only drops the new
   tables.
2. **Verify (manual gate)**: compare row counts per user before and after (`test_migration_0012` covers the
   logic; a production count query is in quickstart Q-7).
3. **0013 (destructive, last phase)**: drop retired tables and enums. Its `downgrade()` is documented as a no-op;
   rollback means restoring the pre-deploy backup.

## Validation rules summary (Pydantic mirrors these)
- `title`, `company`: trimmed, 1 to 200 chars, no control characters.
- `posting_text`: at most 20,000 chars; empty string stored as NULL.
- `link_url`: see R-04; max 2,048 chars.
- `status`, `kind`, `rating`: enum or range allowlists.
- Pagination: `page_size` 1 to 100, default 25; `page` 1 to 10,000.
