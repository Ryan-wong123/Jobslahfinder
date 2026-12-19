# HTTP API Contract: Singapore Re-entry Companion

Routes follow the existing style (no `/api` prefix inside FastAPI; Nginx maps the public path). Earlier route groups
are delivered and unchanged: `/auth/*`, `/me`, `/me/profile`, `/me/ai-consent`, `/me/export`, `/resumes*`, `/applications*`,
`/applications/{id}/fit-checks*`, drafts, interview preparation, routine, guidance and `/admin/*` (users, audit logs, health,
guidance). Their details are in the delivered code and tests and in Git history of this file. Only new or amended routes are
specified here.

## Conventions (unchanged)

- **Authentication**: session cookie required unless marked `public`; otherwise `401 {"detail": "Not authenticated"}`.
- **Ownership**: user-owned resources are fetched by `(id, current user)`; missing or foreign id returns the same
  `404 {"detail": "Not found"}` and a foreign attempt is audited as `authz.denied`.
- **Validation**: `422 {"detail": "Invalid request", "fields": [names]}`; values are never echoed.
- **Rate limit**: `429 {"detail": "Too many requests"}` with `Retry-After`.
- **Suggestion responses** include `"is_suggestion": true` and `"disclaimer"`. Rule-based results include `"rules"`: a list of
  `{rule_key, source_url, verified_on, valid_until}` and `"disclaimer": "General information, not legal or financial advice."`.
- **Errors** never contain stack traces, SQL, paths or configuration.
- **Pagination**: `page` (1..10000), `page_size` (1..100, default 25) with `{items, page, page_size, total}`.

## Retrenchment Rights Check (`api/rights_check.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `POST /rights-check/evaluate` | Compute result | Auth required (abuse control); persists nothing. Body: `years_of_service_months` (0..720), `monthly_salary_cents` (0..10,000,000), `offered_benefit_cents?`, `contract_benefit_clause` (`none`,`amount`,`union_agreement`), `contract_benefit_cents?`, `company_size_band` (`lt10`,`gte10`), `last_day_of_employment`. Returns `norm_range_cents {min,max}`, `comparison` (`below_norm`,`within_norm`,`above_norm`,`not_comparable`), `notification` text block, `tadm_deadline`, `next_steps[]`, `rules[]`. Unverified or expired rule: that block is `{"available": false, "reason": "rule_unverified"}`. Limit 30 per hour. |
| `POST /rights-check/saved` | Save inputs and deadline | Same body plus `remind_enabled`. Max 5 per user (`409` beyond). Audit `rights_check.save`. |
| `GET /rights-check/saved` | List own saved checks | |
| `DELETE /rights-check/saved/{id}` | Delete | Ownership 404 plus `authz.denied` audit. Audit `rights_check.delete`. |

## Support Navigator and activity log (`api/support.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `POST /support/eligibility` | Evaluate all schemes | Persists nothing. Body: `residency` (`citizen`,`pr`,`other`), `age` (15..100), `last_monthly_income_cents?`, `employment_end_reason` (`retrenched`,`business_closure`,`dismissed_illness`,`resigned`,`contract_ended`,`other`), `property_annual_value_cents?`, `months_worked_past_year` (0..12), `graduated_within_months?`. Returns per scheme `{scheme_key, verdict: eligible\|not_eligible\|confirm_with_agency\|unavailable, failing_condition?, official_url, rules[]}`. |
| `GET /support/activities` | List own activities | Filters `from`, `to`, `type`; paginated. |
| `POST /support/activities` | Add | Body per `activity_log_entries`; `409`-free (no uniqueness). Audit `activity.create`. |
| `PATCH /support/activities/{id}`, `DELETE ...` | Edit, delete | Owner only. Audit `activity.update`, `activity.delete`. |
| `GET /support/activities/summary?month=YYYY-MM` | Monthly counts per type | Includes `points` and `payout_estimate_cents` only when a verified points rule exists, else `null` plus `"points_available": false`. |

## Insights (`api/insights.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `GET /insights/me` | Personal insights | Owner only. Returns `funnel`, `median_days_to_first_reply`, `no_reply_share`, `weekly_activity`, `fit_vs_outcome`, each with `n` and `too_few: bool` (n < 5 returns counts only). Limit 60 per hour. |
| `PATCH /insights/me/settings` | Set `no_reply_days` (7..60) | Audit `insight_settings.update`. |
| `GET /insights/labour-market` | `public` Marts overview | Returns series and metadata: `source`, `period`, `refreshed_at`, `method_note`. Cached; 60 per minute per IP. No user data. |
| `GET /insights/labour-market/{mart}` | `public` One mart | `mart` is an enum of mart names; unknown returns 404. |

## Benchmarks, offer and runway (`api/benchmarks.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `GET /benchmarks/occupations?q=` | Search official occupation names | `q` 2..60 chars; returns `{items: [name], limit: 20}` (official occupation names, current year, prefix matches first); auth not required; 60 per minute per IP; `503` until the pipeline has loaded the wage mart. |
| `POST /benchmarks/salary` | Percentile position | Body: `occupation` (official name), `gross_monthly_cents`. Returns `position` (below_p25, p25_to_median, median_to_p75, above_p75), `versus_median_pct`, `p25_cents`, `median_cents`, `p75_cents`, `dataset_year`, `refreshed_at`, `coverage_note`, `notice`, `explanation`. Unknown occupation: `404`. Authenticated, 120 per hour. |
| `POST /benchmarks/offer` | Compare offer and previous pay | Body: `offer_gross_monthly_cents`, `previous_gross_monthly_cents?`, `age`, `residency` (citizen, pr, other), `occupation?`. Returns change, `cpf` and `previous_cpf` (employee, employer, total, take-home before tax, cited rules; or `{"available": false, "reason", "message"}` for PR, work pass, wages of S$750 or less, or an unverified rate table), and `benchmark` when an occupation is given. No AI. |
| `POST /benchmarks/runway` | Runway months | Body: `liquid_savings_cents`, `monthly_expenses_cents`, `expected_monthly_support_cents?`, `include_cpf_cents?`. Persists nothing. |

## Email suggestions (`api/email_suggestions.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `POST /email-suggestions/analyze` | Analyse pasted email | JSON body `{text}` (1..20,000 characters, no NUL). Leading `From`, `Subject` and `Date` lines are read for the sender domain and date. Returns the stored suggestion `{id, predicted_stage, confidence, band: confident\|possible, suggested_status, sender_domain, received_on, excerpt, candidates[{application_id, score, reasons[]}], state, is_suggestion, disclaimer}`: `201` when new, `200` with the existing one when the same content hash was seen before. Raw text is processed in memory and not stored; the excerpt is at most 200 characters with links, addresses and long numbers masked. Limit 30 per hour, 150 per day. Audit `email_suggestion.analyze` (stage, model version, band only). |
| `POST /email-suggestions/analyze-file` | Analyse a saved email | Multipart field `file`: a `.eml` of at most 1 MB (name, header-like first line and absence of NUL bytes checked; attachments and non-text parts discarded unread; HTML reduced to text). Same response and limits as `analyze`. Failures are `422` with a generic message (`Upload an .eml file.`, `The file is empty or too large.`, `This does not look like an email file.`, `The email could not be read.`, `No readable text was found in the email.`). |
| `GET /email-suggestions` | List own pending and recent | Paginated; filter `state`. |
| `POST /email-suggestions/{id}/confirm` | Apply | Body: `application_id` (must be the owner's) and optional `to_status` override. In one transaction updates the application status, writes a status event with `source='email'`, sets the suggestion `confirmed`. Audit `email_suggestion.confirm`, `application.status_change`. |
| `POST /email-suggestions/{id}/dismiss` | Dismiss | Body: `reason` enum. Audit `email_suggestion.dismiss`. |

No route changes status without `confirm`.

## Admin data platform (`api/admin_data.py`, role ADMIN, two-factor and recent sign-in)

| Route | Purpose | Notes |
|-------|---------|-------|
| `GET /admin/data/runs` | Pipeline run history | Paginated; counts and outcomes only. |
| `GET /admin/data/quality` | Latest check results and source freshness | No user data. Flags stale sources. |
| `GET /admin/data/product-metrics` | Aggregate product counts | Returns `users_by_role`, `applications_by_status`, `email_suggestions_by_state`, `totals`, each cell `{count, suppressed}`; groups under 10 are `count: null`, and when exactly one group would be hidden the smallest other group is hidden too; never reads content columns. Audit `admin.product_metrics_view`. |

## Red-flag check (`api/redflags.py`)

| Route | Purpose | Notes |
|-------|---------|-------|
| `POST /redflags/check` | Check pasted posting text for warning wording | Authenticated. Body `{text}` (1..20,000 characters, no NUL, not blank, no extra fields). Returns `{rules_version, flags[{rule_id, category, phrase, why}], categories[], summary, note, is_suggestion}`; categories are `fee_request`, `off_platform_contact`, `missing_employer_identity`, `pressure_wording`; at most 12 flags, each phrase at most 120 characters (only the matched phrase is returned, never the surrounding text). With no flags `summary` is "No warning signs found by this check." and the response never says safe or legitimate (FR-089). Stateless: nothing stored or logged, no model, no link fetched. `Cache-Control: no-store`. 60 per hour per user. |

## Amended carried-forward behaviour

- `PATCH /applications/{id}`: a status change writes an `application_status_events` row in the same transaction (FR-063).
- `POST /me/export`: additionally exports the new user-owned entities (FR-039).
- Account deletion and the inactivity job: cascade through new tables (FR-029).
- Applications list and board: each item includes `no_reply: bool` derived per FR-066 (never stored).

## New audit events

`rights_check.save`, `rights_check.delete`, `activity.create`, `activity.update`, `activity.delete`,
`email_suggestion.analyze`, `email_suggestion.confirm`, `email_suggestion.dismiss`, `insight_settings.update`,
`admin.product_metrics_view`, `admin.data_view`. Details contain identifiers, stage and counts only, never text.

## Non-HTTP interfaces

- **Pipeline CLI** (`python -m pipelines ...`): `run [--source KEY ...] [--from-dir DIR] [--force]`, `batches [--limit N]` (ids of recent batches), `validate BATCH_ID` (read-only contract check; exit 1 if an error-level check fails), `promote BATCH_ID` (validate, then make live only if it passes; refuses a superseded batch), `report`, `analyse`, `sources`,
  `bench --rows N` (synthetic scale benchmark, clearly labelled). Exit code 1 on failed checks, 2 on usage or configuration errors. Not exposed over HTTP.
- **ML CLI** (`ml/`): `train`, `evaluate`, `export`, `report`; all take `--seed`; outputs under `ml/reports/`.

## Security tests required per route group

Success, `422` validation, `401` unauthenticated, foreign-owner `404` plus audit entry (user-owned routes), rate limit `429`,
hostile text stored and returned as inert data, absence of text and secrets in audit details, a check that public routes
return no user rows, and for pipeline code: a refusal test for every non-allowlisted host, redirect-off-allowlist, oversize
body, wrong content type and timeout.
