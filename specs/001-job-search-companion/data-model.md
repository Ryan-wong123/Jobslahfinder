# Data Model: Singapore Re-entry Companion and Labour-Market Data Platform

Migrations are additive. The latest delivered revision is `0013_companion_retire_aggregation`; this work adds
`0014_reentry_additive` (and later small revisions per phase). All user-owned tables have `user_id` with
`ON DELETE CASCADE` from `users` and are included in account deletion, data export and the ownership helper.

## Retained from the earlier spec (unchanged)

`users` (+ `inactivity_warned_at`, `migration_notice_dismissed_at`), `sessions`, `password_reset_tokens`, `user_profiles`,
`resumes`, `resume_extractions`, `email_change_tokens`, `email_deliveries`, `audit_logs`, `applications`,
`application_events`, `fit_checks`, `drafts`, `interview_preps`, `practice_answers`, `weekly_goals`, `check_ins`,
`guidance_items`, `user_ai_consents`, `job_role_roadmaps` (retained only for deletion and export). Definitions are in the
delivered migrations 0012 to 0013 and the Git history of this file.

## New user-owned tables (schema `public`)

### application_status_events (FR-063)
| Column | Type | Notes |
|--------|------|-------|
| id | bigserial PK | |
| user_id | int NOT NULL FK users ON DELETE CASCADE | indexed |
| application_id | int NOT NULL FK applications ON DELETE CASCADE | |
| from_status | enum application_status NULL | NULL for the first event |
| to_status | enum application_status NOT NULL | |
| occurred_at | timestamptz NOT NULL | when the change happened |
| source | enum status_event_source NOT NULL | `manual`, `email`, `migration` |
| email_suggestion_id | int NULL FK email_suggestions ON DELETE SET NULL | |

Append-only: the application and maintenance roles have no UPDATE grant (tested on PostgreSQL). DELETE stays granted only so that account erasure (which keeps an anonymised user row, so the foreign-key cascade does not fire) and application deletion can remove the user's own history; no application code path edits or deletes an event otherwise. Index `(user_id, occurred_at)` and
`(application_id, occurred_at)`. Backfill: one row per existing application with `source='migration'`, `occurred_at =
applications.updated_at`, `to_status = applications.status` (documented as approximate).

### rights_checks (FR-043, FR-044; optional, only when the user saves)
| Column | Type | Notes |
|--------|------|-------|
| id, user_id | | |
| years_of_service_months | smallint NOT NULL | 0 to 720 |
| monthly_salary_cents | int NOT NULL | 0 to 10,000,000 |
| offered_benefit_cents | int NULL | |
| contract_benefit_clause | enum `none`,`amount`,`union_agreement` NOT NULL | |
| contract_benefit_cents | int NULL | required when `amount` |
| company_size_band | enum `lt10`,`gte10` NOT NULL | |
| last_day_of_employment | date NOT NULL | |
| tadm_deadline | date NOT NULL | derived and stored for the reminder |
| rules_version | varchar(40) NOT NULL | which rule set produced the result |
| remind_enabled | boolean NOT NULL DEFAULT false | |
| created_at | timestamptz | |

The calculation route persists nothing; only an explicit save writes this row. Max 5 saved checks per user.

### activity_log_entries (FR-049 to FR-051)
| Column | Type | Notes |
|--------|------|-------|
| id, user_id | | |
| activity_type | enum | allowlist mirroring the official Jobseeker Support activity list: `careers_finder_quiz`, `career_coaching_or_advisory`, `browse_career_content`, `update_resume_online`, `submit_job_application`, `register_employment_agency`, `career_event_workshop_seminar`, `careers_skills_community_workshop`, `network_with_industry_professional`, `apply_job_attachment_programme`, `attend_training_course`, `employment_related_volunteer_programme`, `attend_job_interview`, `other` |
| occurred_on | date NOT NULL | not in the future by more than 1 day |
| note | varchar(200) NULL | plain text |
| application_id | int NULL FK applications ON DELETE SET NULL | |
| created_at | timestamptz | |

Index `(user_id, occurred_on)`. No proof files are stored.

### email_suggestions (FR-069 to FR-078)
| Column | Type | Notes |
|--------|------|-------|
| id, user_id | | |
| content_hash | char(64) NOT NULL | SHA-256 of normalised text; unique per `(user_id, content_hash)` |
| sender_domain | varchar(255) NULL | lower-cased, validated |
| received_on | date NULL | |
| predicted_stage | enum `applied`,`interview`,`offer`,`rejected`,`other` NOT NULL | |
| confidence | numeric(4,3) NOT NULL | 0.000 to 1.000 |
| model_version | varchar(40) NOT NULL | |
| excerpt | varchar(200) NULL | sanitised first matching sentence; never the full body |
| candidates | jsonb NOT NULL | at most 3 `{application_id, score, reason}`; ids verified as the owner's |
| state | enum `pending`,`confirmed`,`dismissed` NOT NULL | |
| confirmed_application_id | int NULL FK applications ON DELETE SET NULL | |
| dismiss_reason | enum NULL `wrong_stage`,`wrong_application`,`not_job_related` | |
| created_at, decided_at | timestamptz | |

Raw email text is never persisted (R-07). Retention: pending suggestions older than 30 days are deleted by the maintenance job.

### insight_settings
| Column | Type | Notes |
|--------|------|-------|
| user_id | int PK FK users CASCADE | |
| no_reply_days | smallint NOT NULL DEFAULT 14 | 7 to 60 |

## System and public tables

### Rules (FR-040 to FR-048, FR-083, FR-097): reviewed YAML, no table

Rules are **data files, not a database table** (decision T203, 2026-12-19: an earlier draft had a `rule_records` table that nothing read, so it was removed from migration `0014`).
They live in `backend/app/data/rules/{retrenchment,schemes,cpf}.yml` and are loaded and validated by `backend/app/services/rules.py`. Each rule has:

| Field | Constraint |
|-------|-----------|
| `rule_key` | string, unique per `valid_from`; e.g. `retrench.norm.weeks_per_year_min` |
| `kind` | `retrenchment`, `scheme`, `cpf` or `threshold` |
| `value` | structured value validated per rule |
| `source_url` | https and an approved host (`schemas/guidance.py` allowlist) |
| `verified_on`, `verified_by` | required; `verified_on` not in the future |
| `valid_from`, `valid_until` | `valid_until` null or after `valid_from`; a rule outside its window is not usable |

A rule that fails any of these is reported as unavailable, never guessed. Changes go through a reviewed pull request; admin routes cannot edit rules.

### pipeline metadata (schema `lake_raw`)
- `sources`: `id`, `key` unique, `publisher`, `licence`, `host`, `path`, `format`, `cadence_days`, `verified_on`.
- `batches`: `id`, `source_id` FK, `source_url`, `fetched_at`, `sha256` char(64), `bytes`, `row_count`, `header` (the CSV header, in
  order, because `jsonb` rows do not keep column order), `status` (`landed`, `quarantined`, `promoted`, `superseded`), unique
  `(source_id, sha256)` for idempotent reruns.
- `raw_rows`: `batch_id` FK, `row_number`, `payload` jsonb or text columns per source; immutable.
- `pipeline_runs`: `id`, `started_at`, `finished_at`, `outcome` (`success`,`partial`,`failed`), `git_sha`, `rows_by_layer` jsonb.
- `pipeline_check_results`: `run_id` FK, `batch_id`, `check_name`, `severity`, `passed` bool, `observed` jsonb (counts only).

### Staging (schema `lake_staging`)
Typed tables per dataset, for example `occupational_wages(ssoc_code, occupation, year, basic_p25, basic_median, basic_p75,
gross_p25, gross_median, gross_p75, batch_id)`; `retrenchments(period, age_band, sector, count, rate, batch_id)`;
`vacancies_unemployment(period, vacancies, unemployed, ratio, batch_id)`. Exact columns are set by each contract after T106.

### Analytics (schema `analytics`)
Materialised marts, rebuilt by dbt from promoted batches: `wage_percentiles_by_occupation`, `retrenchment_series`,
`reentry_by_age_or_sector`, `vacancy_ratio_series`, plus `mart_refresh` (last refresh and source batch ids). No user data.

### model_versions (documentation table; may live as a committed JSON instead)
`version`, `trained_on` date, `artifact_sha256`, `metrics_json`, `card_path`, `data_sheet_path`.

## Constrained field index (cite in tasks as `data-model.md Entity.field`)

| Entity.field | Constraint |
|--------------|------------|
| application_status_events.to_status | enum NOT NULL; append-only |
| rights_checks.years_of_service_months | smallint 0 to 720 |
| rights_checks.monthly_salary_cents | int 0 to 10,000,000 |
| rights_checks.last_day_of_employment | date within -10 years to +1 year of today |
| activity_log_entries.activity_type | enum allowlist |
| activity_log_entries.note | varchar(200) |
| email_suggestions.confidence | numeric(4,3), 0 to 1 |
| email_suggestions.excerpt | varchar(200), sanitised |
| email_suggestions.candidates | jsonb, at most 3 items |
| insight_settings.no_reply_days | smallint 7 to 60 |
| rules/*.yml `source_url` | https and approved host (checked by `services/rules.py`, tested in `test_rules.py`) |
| rules/*.yml `verified_on` | date, required, not in the future (same loader and tests) |
| lake_raw.batches.sha256 | char(64), unique with source |

## Roles and grants

- `jobapp_pipeline` (new, NOLOGIN until enabled): INSERT/UPDATE/SELECT on `lake_raw`, `lake_staging`, `analytics`; CREATE
  only inside those schemas; no privileges on `public` user tables.
- `jobapp_runtime` (the web role): SELECT on `analytics.*` (no write); read/write on new user-owned tables; on
  `application_status_events` INSERT, SELECT and DELETE only (no UPDATE).
- `jobapp_maintenance` (existing): delete expired pending email suggestions; read counts for admin metrics through views
  that expose no content columns.

## Deletion, export and retention

- Account deletion cascades through every new user-owned table (test extends `test_account_deletion_cascade`).
- Export (FR-039) adds: status events, rights checks, activity log, email suggestions (excerpt, no raw body), insight settings.
- Public and pipeline tables hold no user data and are untouched by account deletion.
- Raw batches are kept for 24 months, then pruned (monthly datasets are small).

## Migration sequence

1. `0014_reentry_additive`: create the user-owned tables and constraints (`application_status_events`, `rights_checks`, `activity_log_entries`, `email_suggestions`, `insight_settings`) and backfill `application_status_events`
   (one row per application, `source='MIGRATION'`); a test asserts per-user counts equal the application counts, that no row crosses users, and that a re-run adds nothing. (Shipped as one revision, not the earlier plan of `0014b` and `0014c`.)
2. `0014a_data_platform_schemas`: create the schemas `lake_raw`, `lake_staging`, `analytics` and the pipeline metadata tables (no user data). The `jobapp_pipeline` role and its grants are created by `infra/scripts/provision-db-roles.sh`, not by a migration.
3. Rules load from reviewed YAML at runtime; unverified rules are reported unavailable (T107, T108).
4. Application writes status events in the same transaction as the status change (service change in T120).

Rollback: steps 1 and 2 drop only the objects they created (the status-event backfill goes with its table); nothing in existing tables changes.
