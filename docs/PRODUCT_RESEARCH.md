# Product research record

Honest record of what is known, assumed and untested. Nothing here is invented evidence: where no research was done, the section says so.

## Problem and evidence

Evidence gathered from official sources (read 2026-12-18, cited in `docs/DATA_PLATFORM.md` and `docs/ANALYSIS.md`):

- MOM reports the six-month re-entry rate of retrenched residents falling from 60.7% to 54.9% between 2026 Q1 and Q2, and for those in their 50s from 51.8% to 41.9% (reproduced from the pipeline).
- Retrenchment benefits, notification and TADM mediation deadlines, Jobseeker Support and other schemes exist but are spread over several agency pages with different conditions.
- Employer silence ("ghosting") is widely reported anecdotally; this project has **no measured Singapore figure** for it and claims none. The product derives "no reply yet" from the user's own history instead.

## Metrics tree

North star (proposed, not yet measured): *people who know their rights and next step within one session*.

| Branch | Metric | How measured | State |
|--------|--------|--------------|-------|
| Rights | Share of Rights Check runs that end with a saved result or reminder | Product counts (admin, aggregate, groups under 10 hidden) | Not measured (no users) |
| Support | Share of Support Navigator runs with at least one "appears to qualify" scheme | Not collected on purpose (questionnaire answers are not stored) | Not measurable by design |
| Tracking | Median days from applying to first reply, per user | `/insights/me`, shown only from 5 replies | Per user only |
| Email suggestions | Acceptance rate and correction rate | Pilot measurement sheet (`docs/PILOT.md`) | Pilot not run |
| Data platform | Run success, checks passed, source freshness | `/admin/data`, `pipeline_runs` | Measured (live run 81/81) |

## Interviews and user research

**None conducted.** No user interviews, surveys or usability tests exist for this project. The pilot (D-04) is the first planned contact with real users; its plan
and consent text are drafted in `docs/PILOT.md` and need the owner to recruit participants.

## Hypothesis log

| ID | Hypothesis | Experiment | Result | Decision |
|----|-----------|------------|--------|----------|
| H1 | Retrenched workers cannot easily tell what benefit they are owed or when to act | Build the Rights Check from verified rules; test on golden cases | Calculator matches hand-computed cases; user value untested | Keep; validate in pilot |
| H2 | A small model can suggest the stage of a recruiter email well enough to save a manual board update | Train on synthetic data, evaluate on unseen templates and hand-authored emails | Model worse than rules on unseen synthetic templates (0.724 vs 0.931), better on hand-authored (0.911 vs 0.772); real mail unknown | Ship both; never auto-move; test on real consented emails first |
| H3 | People will not paste email if it feels risky | Paste/upload only, no mailbox access, no raw email stored (D-02) | Untested | Revisit after the pilot |
| H4 | Showing "no reply yet" as neutral wording lowers anxiety versus "rejected" | None yet | Untested | Pilot question |

## Architecture decision records

| Record | Decision |
|--------|----------|
| Constitution 1.1.0 | Official open-data downloads allowed only from an exact-host allowlist, by the offline pipeline only |
| D-01, D-03 | Rules are data with an official source and a verified date; unverified means "could not be checked" |
| D-02 | Email by paste or `.eml` upload only; no forwarding address, no mailbox OAuth |
| D-04 | Run a 2-week pilot with at least 10 consenting people (not yet run) |
| Plan R-series | SQL marts over dbt (dbt not adopted; T136 open); pure-Python model scoring; no new services on the t3.small |
