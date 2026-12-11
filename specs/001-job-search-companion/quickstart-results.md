# Quickstart results (T067)

Run on 2026-12-11 against `main` at `6ee08f1`. Counts only; no personal data.

**How it was run.** Each scenario's automated tests ran in a `python:3.12-slim` container (hash-locked
`requirements-dev.lock`, as CI does) against disposable PostgreSQL 16 and Redis 7 containers, with the mock AI provider.
The whole backend suite also ran: **no failures, 88.50% coverage** (gate: 70%).

| ID | Result | Evidence |
|----|--------|----------|
| Q-1 | Pass (API) | 30 tests: `test_applications_api.py`, `test_application_reminders.py` (follow-up +7 days at 09:00 Singapore, timeline, notes, interview date) |
| Q-2 | Pass | 6 tests: `test_application_duplicates.py` (409 with existing id; confirmed create works) |
| Q-3 | Pass (API and source) | 6 tests: hostile text round-trips as data, hostile fit-check posting, no raw-HTML rendering in frontend sources. Not exercised in a live browser |
| Q-4 | Pass | 9 tests: foreign ids give the same 404 and an `authz.denied` audit entry for applications, drafts, check-ins and interview prep |
| Q-5 | Pass | 52 tests: `test_fit_checks_api.py`, `test_resumes_phase7.py` (suggestions labelled, ranking only own jobs, no-text jobs apart) |
| Q-6 | Pass (API) | 19 tests: `generated_text` kept, `edited_text` saved; a test asserts no route sends, submits or exports a draft. "No send control in the UI" was not checked in a browser |
| Q-7 | Pass | 38 tests (0012, 0012a, 0012b, 0013, Q-7 SQL check, migrated applications) and the production-copy rehearsal recorded in `docs/MIGRATION_NOTES.md` (T027, PASS, 2026-12-11) |
| Q-8 | Pass | 30 tests: questions bounded, feedback labelled, salary figures rejected from negotiation notes |
| Q-9 | Measured | VM, 2026-12-11 (T062): containers about 489 MiB, host 1057 of 1905 MB used, 848 MB available. Resident container memory is well under 1 GB, but "at least 1 GB free" is **not** met on a 2 GB host; the owner should review that wording |
| Q-10 | Pass | 30 tests: goal, streak reset with neutral text, nudges off, follow-up reminder still sent, schedule Monday 09:00 |
| Q-11 | Pass (API) | 66 tests: published topics only, review date, disclaimer, approved hosts. Official links were not opened |
| Q-12 | Pass | 5 tests: account deletion removes every user-owned row and file |
| Q-13 | Partly done | 89 tests pass (`test_no_outbound.py`, `test_links.py`: no HTTP client outside the allowlist, validator makes no network or DNS call). **Not done:** watching container egress logs while adding a job with a link |
| Q-14 | Pass | 25 tests: no admin response contains posting text, notes, drafts or check-ins |

## Not covered, so T067 stays open
- Q-13 egress-log watch on a running stack.
- Browser checks on a live stack (Q-1 board display, Q-3 no alert, Q-6 no send control, Q-11 links open).
- Q-9 wording (see above).
