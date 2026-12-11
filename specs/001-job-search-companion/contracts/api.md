# HTTP API Contract: Job Search Companion

Routes follow the existing style (no `/api` prefix inside FastAPI; Nginx maps the public path). Unchanged routes
(`/auth/*`, `/me`, `/me/profile`, `/resumes*`, `/admin/users*`, `/admin/audit-logs`, `/admin/health`)
are not repeated here.

## Conventions

- **Authentication**: every route below requires a valid session cookie unless marked `public`. Missing or invalid
  session: `401 {"detail": "Not authenticated"}`.
- **Ownership**: user-owned resources are looked up by `(id, user_id = current user)`. A missing or foreign id
  returns the same `404 {"detail": "Not found"}` so existence is not revealed; foreign access is audit logged as
  `authz.denied`.
- **Validation errors**: `422` with a generic body `{"detail": "Invalid request"}` plus a field list of names only,
  never echoing submitted values.
- **Rate limit**: `429 {"detail": "Too many requests"}` with `Retry-After`.
- **AI responses** always include `"is_suggestion": true` and a `"disclaimer"` string.
- **Errors never include** stack traces, SQL, paths or configuration.
- **Pagination**: `page` (1..10000, default 1), `page_size` (1..100, default 25); response
  `{items, page, page_size, total}`.

## AI consent (`api/ai_consent.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `GET /me/ai-consent` | Status | Returns `{consented: bool, notice_version, current_notice_version, consented_at, withdrawn_at, notice_text}`. |
| `PUT /me/ai-consent` | Grant or withdraw | Body: `{"consent": bool, "notice_version": "<current>"}`. Granting with a stale version: `409`. |

Every AI route (fit suggestions, drafts, interview prep, practice feedback) returns
`403 {"detail":"AI consent required"}` without current consent, and makes no provider request. Audit:
`ai_consent.grant`, `ai_consent.withdraw`.

## Applications (`api/applications.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `POST /applications` | Create | Body: `title`, `company`, optional `link_url`, `posting_text`, `location`, `salary_text`, `source_label`, `status` (default SAVED), `confirm_duplicate` (bool), optional `applied_on`, `follow_up_at`, `interview_at`, `email_reminders_opt_in` (bool). If a likely duplicate exists and `confirm_duplicate` is false: `409 {"detail":"Possible duplicate","existing_id":N}`. |
| `GET /applications` | List and search | Query: `status`, `company`, `q` (text over title, company, notes; max 100 chars), pagination. Returns summaries without `posting_text`. |
| `GET /applications/board` | Board | Counts and the most recent 50 per status as summaries. |
| `GET /applications/{id}` | Detail | Includes `posting_text`, events (latest 200), latest fit check id. |
| `PATCH /applications/{id}` | Update fields and status | Entering APPLIED schedules `follow_up_at`; body may set `applied_on`, `follow_up_at` (or null to remove) and `interview_at`, and may carry `email_reminders_opt_in` (bool). Responses include `reminder_due` and, on create and update, `email_opt_in_prompt` (true once, the first time a job becomes APPLIED; FR-037). |
| `DELETE /applications/{id}` | Delete | Cascades events, fit checks, drafts, prep. |
| `POST /applications/{id}/notes` | Add note | Body: `body` (1..2000). Creates a NOTE event. |
| `POST /applications/duplicate-check` | Pre-check | Body: `title`, `company`, `link_url`; returns `{duplicate: bool, existing_id}`. No data stored. |

Audit events: `application.create`, `application.update`, `application.status_change`, `application.delete`,
`application.note_add`, `application.duplicate_blocked`. Details contain ids and status names only.

## Fit checks (`api/fit_checks.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `POST /applications/{id}/fit-check` | Run | Body: `{"include_suggestions": bool}`. `409` if the user has no extracted profile (`{"detail":"Upload a resume first"}`) or the application has no posting text. Rate limited when `include_suggestions` is true. |
| `GET /applications/{id}/fit-checks` | History | Latest 20 for that application. |
| `GET /applications/ranking` | Rank | Own applications with text, ordered by `match_ratio` descending; applications without text listed in `unranked`. Uses the deterministic layer only. |

Response fields: `matched_skills`, `missing_skills`, `match_ratio`, `suggestions` (optional), `is_suggestion`, `disclaimer`, `suggestions_unavailable` (true when suggestions were requested but the AI step failed; the deterministic result is still returned). `409` details: `Upload a resume first`, `Add the job's text first`. Ranking returns `{ranked: [{application, match_ratio, matched_count, missing_count}], unranked, is_suggestion}`.
Audit: `fit_check.run`, `fit_check.rank`.

## Drafts (`api/drafts.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `POST /applications/{id}/drafts` | Generate | Body: `kind` (COVER_LETTER or SHORT_ANSWER), `prompt_label` (required for SHORT_ANSWER, max 300), optional `tone` (enum: FORMAL, FRIENDLY, CONCISE). Rate limited. |
| `GET /applications/{id}/drafts` | List | Newest first. |
| `GET /drafts/{draft_id}` | Read | Ownership checked. |
| `PATCH /drafts/{draft_id}` | Save edit | Body: `edited_text` (1..8000). Never changes `generated_text`. |
| `DELETE /drafts/{draft_id}` | Delete | |

There is deliberately no route that sends, submits or exports a draft to a third party.
Audit: `draft.generate`, `draft.edit`, `draft.delete` (no text in details).

## Interview preparation (`api/interview_prep.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `POST /applications/{id}/interview-prep` | Generate questions and negotiation notes | Needs posting text. Rate limited. Idempotent per application: regenerates only with `?refresh=true`. |
| `GET /applications/{id}/interview-prep` | Read | Includes questions, notes, practice answers. |
| `POST /applications/{id}/interview-prep/answers` | Submit practice answer | Body: `question_id`, `answer_text` (1..4000). Returns feedback (rate limited). |
| `DELETE /applications/{id}/interview-prep` | Delete | |

Negotiation notes are general guidance and never state a specific salary as fact (FR-014); the generation prompt
and a post-check enforce this. Audit: `interview_prep.generate`, `interview_prep.feedback`, `interview_prep.delete`.

Response shapes and status codes:

- `POST` returns `201` when preparation is first created and `200` when an existing one is served (no AI call) or refreshed.
  Body: `id`, `application_id`, `questions` (`[{id, text}]`, ids 1..n, at most 10, each at most 300 characters),
  `negotiation_notes`, `practice_answers` (newest first), timestamps, `is_suggestion`, `disclaimer`.
- `409 {"detail": "Add the job's text first"}` when the job has no posting text; `403 AI consent required`; `429` on the AI rate
  limit (a stored preparation is still readable); `422` for `refresh` other than a boolean.
- `POST .../answers` returns `201` with the new practice answer and its labelled feedback. Each submission creates a new row
  (revisions keep earlier versions). `409 {"detail": "Generate interview preparation first"}` when none exists; `422
  {"detail": "Invalid request."}` for an unknown `question_id`.
- Unusable AI output (not JSON, wrong question count, over-long text, outcome promise, specific salary in the notes) returns
  `503 {"detail": "Interview preparation is unavailable right now. Please try again later."}`, stores nothing and writes no
  success audit entry. `refresh=true` replaces the questions and deletes the old practice answers.
- The salary post-check is best effort: it rejects currency amounts, `8k` style figures and large grouped numbers but cannot
  catch amounts spelled out in words.

## Routine and wellbeing (`api/routine.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `GET /routine` | Goal, current week progress, streak, preferences | Computed, not stored. |
| `PUT /routine/goal` | Set goal and preferences | Body: `target_per_week` (1..50), `nudges_enabled`, `email_reminders_enabled` (default false; opt-in per FR-037), `email_opt_in_prompted`. |
| `POST /routine/check-ins` | Record check-in | Body: `rating` (1..5), optional `note` (max 1000). Rate limited to 10 per day. |
| `GET /routine/check-ins` | List own | Pagination. |
| `DELETE /routine/check-ins/{id}` | Delete own | |

Audit: `routine.goal_set`, `checkin.create`, `checkin.delete`. Check-in notes are never logged.

Response shapes and behaviour:

- `GET /routine` returns `goal_set`, `target_per_week`, `nudges_enabled`, `email_reminders_enabled`, `email_opt_in_prompted`,
  `week_start`, `week_end` (Singapore dates, Monday to Sunday), `applied_this_week`, `goal_met`, `streak_weeks`,
  `streak_message` and `nudge` (null when nudges are off). It stores nothing; without a goal row it reports the default of 5
  and `goal_set: false`.
- Progress counts the user's applications whose `applied_on` falls in the current Singapore week. The streak is the number of
  consecutive weeks that reached the target, ending with this week if already met and otherwise last week (capped at 52); a
  missed week resets it to 0 with neutral wording.
- `PUT /routine/goal`: `target_per_week` is required (strict integer 1..50); the three flags are optional strict booleans and
  an omitted flag is left unchanged. Setting `email_reminders_enabled` also marks `email_opt_in_prompted`.
- `POST /routine/check-ins` returns `201 {id, rating, note, created_at}`; a blank note is stored as null. `GET` takes `page`
  (1..10000) and `page_size` (1..100, default 25) and returns newest first. A foreign or missing id on `DELETE` returns the
  identical 404 plus an `authz.denied` entry; success is `204`.
- Beat task `weekly_nudges` runs Monday 09:00 Singapore time (01:00 UTC). It sends one supportive email per user per week, only
  to users with nudges on **and** reminder email on (a nudge email is still email, FR-037). It is idempotent per week through a
  Redis claim (no extra audit event; the audit event list is unchanged). It never affects follow-up reminders (FR-017).

## Guidance (`api/guidance.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `GET /guidance` | List published topics | Signed-in users. Fields: `slug`, `title`, `summary`, `official_url`, `last_reviewed_on`, `disclaimer`. |
| `GET /guidance/{slug}` | One topic | Unpublished: `404`. |
| `GET /admin/guidance` | Admin list (all) | `ADMIN` only. Each item includes `next_review_due` and `overdue` (bool); supports `?overdue=true`. |
| `POST /admin/guidance` | Create | `ADMIN`; `official_url` must be https and on the host list in plan.md "Approved Guide Link Hosts". |
| `PATCH /admin/guidance/{id}` | Edit, publish, unpublish, mark reviewed | `ADMIN`; body may set `last_reviewed_on`. Publishing without a review date: `422`. Audited as `admin.guidance_update`. |

Response shapes and behaviour:

- `GET /guidance` and `GET /guidance/{slug}` return only published topics: `slug`, `title`, `summary`, `official_url`,
  `last_reviewed_on`, `disclaimer` (fixed text: general information, not legal or financial advice, FR-021). An unpublished,
  missing or malformed slug returns the same `404 {"detail": "Not found"}` (no audit entry: topics are not user-owned).
- Admin items add `id`, `kind`, `published`, `next_review_due` (`last_reviewed_on` plus 12 months; 29 February moves to 28
  February) and `overdue`. A reviewed topic is overdue the day after its due date; a never-reviewed topic is a draft and is not
  flagged. `?overdue=true|false` filters.
- `POST /admin/guidance` returns `201`; duplicate slug `409 {"detail": "A topic with this slug already exists"}`; `published:
  true` without `last_reviewed_on` is `422`. `slug` must match `[a-z0-9]+(-[a-z0-9]+)*` and cannot be changed afterwards.
  `PATCH` accepts `title`, `summary`, `official_url`, `last_reviewed_on`, `published`; the merged result must not be published
  without a review date (`422`), and a review date cannot be in the future (Singapore date). Marking a topic reviewed is a
  `PATCH` with today's date.
- `official_url` must be `https`, on the exact host list in plan.md "Approved Guide Link Hosts" (so `mom.gov.sg.evil.com`,
  `sub.mom.gov.sg`, credentials and ports are all rejected); the fragment is dropped. It is stored as inert text and never
  fetched.
- Every admin write is audited as `admin.guidance_update` with `action` (`create` or `update`), `slug`, `published` and the names
  of the changed fields, never the text.

The `/roadmaps*` routes, `GET /salary-trends`, `GET /job-roles*`, `/jobs*`, `/recommendations*`,
`/cover-letters*`, `/application-history` and the `/admin/jobs*`, `/admin/job-sources*`, `/admin/scraping-runs*` routes were
removed in Phase 10 (PR A); they were built on scraped job postings.

## Data export (`api/data_export.py`)

| Method and path | Purpose | Notes |
|-----------------|---------|-------|
| `POST /me/export` | Download my data | Body: `{"password": "..."}` (re-authentication). Streams a ZIP containing `data.json` (account and profile, resume metadata and extracted profiles, applications with events, fit checks, drafts, interview preparation, goals, check-ins, AI consent) and the user's own resume files. Limited to 3 per day per user (`429`). Wrong password: generic `403`. |

The export never includes password hashes, session or reset tokens, other users' data or internal paths, and is audited
as `account.export` (no content). The ZIP is streamed so it does not sit in memory.

## Account lifecycle (worker, no HTTP route)

Daily task `warn_and_delete_inactive_accounts` (FR-038, research R-14). Audit events `account.inactivity_warned` and
`account.inactivity_deleted`. A completed sign-in clears the warning. `GET /me` additionally returns
`migration_notice_dismissed` and `show_migration_notice` (true while the user has migrated applications and has not dismissed the notice), and `PATCH /me` accepts `dismiss_migration_notice: true`.

## Removed in the retirement phase

`GET/POST /jobs*`, `GET /saved-jobs`, `POST/DELETE /jobs/{id}/save`, `POST /recommendations/refresh`,
`GET /recommendations`, `POST /jobs/{id}/cover-letter`, `GET/PATCH /cover-letters*`,
`GET /application-history`, `GET/PATCH/DELETE /admin/jobs*`, `GET/PATCH/POST /admin/job-sources*`,
`GET/POST /admin/scraping-runs*`. Until migration 0013 ships these continue to work so the frontend can be switched
over page by page; after it they return `404`.

## Security tests required per route group
Each group has tests for: success, validation failure (length, enum, malformed link), unauthenticated `401`,
foreign-owner `404` with audit entry, rate limit `429` where listed, hostile text stored and returned verbatim as
data (no execution, no HTML interpretation), and absence of sensitive values in audit details.

## Admin account deletion

`DELETE /admin/users/{user_id}` (ADMIN only) — 204. Runs the same erasure as self-service deletion (FR-029): all
user-owned rows, resume files and tokens are removed, the user row is anonymised, sessions are revoked and the user's
own audit rows are stripped of IP, user agent and details. Refused with 400 for the caller's own account and for any
admin account; 404 for unknown or already-erased ids. Audited as `admin.user.delete` (actor = admin, target = user id,
details `{strategy: soft_delete}`, no email).
