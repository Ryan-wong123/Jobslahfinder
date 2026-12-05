# Tasks

The authoritative, detailed checklist is `specs/001-job-search-companion/tasks.md` (task IDs T001 to T081, each
with exact file paths). This file only summarises phase status so readers of `docs/` can see where the work stands.

A task is marked `[x]` in the spec checklist only after code, tests and documentation are done and the tests have
been run and pass. Status legend here: `[ ]` not started, `[~]` in progress, `[x]` complete and verified.

| Phase | Scope | Tasks | Status |
|-------|-------|-------|--------|
| 0 | Specification: constitution, spec, plan, research, data model, contracts, quickstart, task list | n/a | `[x]` written; not implemented |
| 1 | Setup | T001 to T004 | `[ ]` |
| 2 | Foundations: models, migration 0012, ownership, link validation, `ai_gateway`, AI consent | T005 to T014, T069 to T071 | `[ ]` |
| 3 | US1 Application tracker (MVP) | T015 to T026, T072 | `[ ]` |
| 4 | US7 Existing data carry-over check | T027 to T029 | `[ ]` |
| 5 | US2 Fit check and ranking | T030 to T034 | `[ ]` |
| 6 | US3 Cover letters and short answers | T035 to T039 | `[ ]` |
| 7 | US4 Interview preparation | T040 to T044 | `[ ]` |
| 8 | US5 Routine and wellbeing | T045 to T049 | `[ ]` |
| 9 | US6 Guidance | T050 to T054, T073 | `[ ]` |
| 10 | Retirement of aggregation (needs owner gate) | T055 to T062 | `[ ]` |
| 11 | Documentation, hardening, polish | T063 to T068 | `[~]` T063 to T065 documentation drafted in the pivot branch; verification pending |
| 12 | Account lifecycle, privacy and measurement (inactivity deletion, cascade and admin-privacy tests, privacy notice, checklist review) | T074 to T081 | `[ ]` |

Already done on `main` before this pivot (for context): scraper hardening, removal of the FastJobs and JobStreet
portals, migration 0011 and `docs/deploymentarchitecture.md`.
