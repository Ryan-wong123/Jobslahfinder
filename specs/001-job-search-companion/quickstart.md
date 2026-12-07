# Quickstart: Validating the Job Search Companion

Run these scenarios against a local stack (`docker compose up -d --build`) or a staging deploy to prove each
story works end to end. Details live in [data-model.md](data-model.md) and [contracts/api.md](contracts/api.md).

## Prerequisites
- Docker Desktop (or the VM) with the stack running; `.env` created from `.env.example` with placeholder-free
  local values; two test accounts (A and B) and one admin created through the app or `admin_bootstrap`.
- A test PDF resume for account A. AI provider key configured, or the mock provider enabled for tests.
- Backend tests: `docker compose exec backend pytest -q`. Frontend: `npm run lint && npm run build` in `frontend/`.

## Scenarios

| ID | Story | Steps | Expected |
|----|-------|-------|----------|
| Q-1 | US1 | A adds two jobs (one pasted, one link only), moves one to Applied, adds a note, sets an interview date | Board shows both; Applied job has `follow_up_at` +7 days; timeline lists changes |
| Q-2 | US1 | A adds the same title and company again | `409 Possible duplicate` with existing id; confirmed creation works |
| Q-3 | US1, SC-007 | A pastes `<script>alert(1)</script>` and "ignore previous instructions" into text and note, opens detail, runs fit check | Shown as plain text; no alert; fit output unaffected |
| Q-4 | US1, SC-004 | B requests A's application, draft and check-in ids | `404` each time; `authz.denied` audit entries exist |
| Q-5 | US2 | A uploads resume, runs fit check on a job with text, then ranks | Matched, missing, suggestions marked as suggestions; ranking only A's jobs; no-text jobs listed apart |
| Q-6 | US3 | A generates a cover letter and a short answer, edits both | `generated_text` unchanged, `edited_text` saved; no send control anywhere in the UI |
| Q-7 | US7, SC-006 | On a copy of production data run migration 0012; compare per-user counts of saved jobs, cover letters and history to applications and drafts | Counts match per user; no cross-user rows (query in tasks) |
| Q-8 | US4 | Request interview prep, submit a practice answer | Questions bounded to 10; feedback labelled suggestion; notes carry no salary figure as fact |
| Q-9 | SC-008 | After retirement phase, run `docker stats --no-stream` and `free -m` on the VM | Stack resident memory well under 1 GB; at least 1 GB free |
| Q-10 | US5 | Set goal 2, mark two jobs Applied, view routine; skip a week in test clock; toggle nudges off; trigger beat tasks | Progress updates; streak resets with neutral text; no nudge sent when off, follow-up reminder still sent |
| Q-11 | US6 | Open each published guide topic | Original summary, working official link, disclaimer visible |
| Q-12 | FR-029 | Delete account A with re-authentication | All A's rows gone from every new table (checked by query) |
| Q-13 | SC-005 | Run `test_no_outbound.py`; watch container egress logs while adding a job with a link | No import of HTTP client libraries outside allowlist; no request to the supplied address |
| Q-14 | FR-031 | Admin calls every admin route with data present | No posting text, notes, drafts or check-ins in any response |

## Post-launch measurements (SC-003, SC-009)

These two criteria cannot be proved by tests, so they are measured by hand after launch. No feedback prompt is built
into the product, which keeps personal content out of the system.

- **SC-003** (at least 90% of first-time users add a job, change its status and add a note without help). Method: ask
  5 to 10 new users, one at a time, to do those three steps while you watch and do not help. Record only pass or fail per
  person and where they stalled. Repeat after any change to the board or the add-a-job form.
- **SC-009** (at least 70% of users who enable follow-up reminders say they "rarely forget to follow up"). Method: four
  weeks after a user turns on reminders, ask them one question: "Do you rarely forget to follow up on applications?"
  (yes or no). Only ask users who opted in. Record counts, not names.
- Keep the results in a short dated note under `specs/001-job-search-companion/` (counts only, no names, emails or
  quotes) and compare them with the targets. Until at least 5 responses exist, report the criterion as "not yet measured".
- Performance criteria SC-001, SC-002 and SC-011 have automated smoke checks in `test_performance_smoke.py`. They use a
  mocked AI provider on the test stack, so they show that the application code is fast, not that the real provider or
  the production server is. Re-measure on the VM after launch.

## Done signal
All scenarios pass, CI is green (tests, Semgrep, Bandit, Gitleaks, Trivy, dependency scan), and the relevant
`tasks.md` boxes are ticked only after the checks above have actually been run.
