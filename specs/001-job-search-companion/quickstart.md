# Quickstart: validation scenarios

Run these after the matching phase is implemented. Record results (date, commit, pass or fail, notes) in the Progress log of
`tasks.md`; nothing here has been run yet (2026-12-18). Earlier scenarios Q-1 to Q-7 of the previous spec (tracker, migration,
fit, drafts, interview, routine, guide) remain valid for the delivered baseline and are in Git history.

## Setup

1. `cp .env.example .env` and fill placeholders locally (never commit real values).
2. `docker compose up -d postgres redis backend worker beat frontend nginx` and apply migrations through the existing runbook.
3. Create a user and an administrator through the normal flows; sign in with two-factor for the admin.

## Q-1 Retrenchment Rights Check (US1, SC-101)

1. Open `/rights`. Enter 6 years, S$5,000 salary, no offer, no clause, 10 or more staff, a last day 10 days ago.
2. Expect norm range S$15,000 to S$30,000 labelled "advisory norm", the MOM notification block, the TADM deadline (last day
   plus 6 months), next steps, each rule with source and verified date, and the "not legal advice" notice.
3. Enter an offer of S$8,000: expect "below the advisory norm" with neutral wording.
4. Temporarily mark the notification rule unverified in the test database: expect that block to show "unavailable".
5. Save the check, confirm it appears only for this user, then delete it. Another user opening its id gets 404 and an audit entry.

## Q-2 Data platform (US2, SC-102, SC-103)

1. `docker compose --profile pipeline run --rm pipeline run --dry-run`: lists sources and allowlisted hosts, downloads nothing.
2. Run against fixtures (network blocked): expect raw, staging and analytics populated; rerun: identical counts, 0 duplicates.
3. Replace one fixture with a faulty file (percentile order broken): expect quarantine, run outcome `failed`, previous marts still served.
4. Run against live hosts: expect batches with address, checksum, row count; peak memory and duration recorded.
5. Open `/insights`: each chart shows source, period, refresh time and the method note. Open `/admin/data` as admin: run history,
   failed checks and freshness appear; no user data.
6. Run `test_no_outbound.py`: it passes, so no web, worker or maintenance source imports an HTTP client or fetches a user-supplied address (the images still contain HTTP libraries pulled in by the Gemini SDK, so the guarantee is at code level).

## Q-3 Email suggestions (US3, SC-104, SC-105)

1. On the board, paste one email per class (applied, interview, offer, rejected, other).
2. Expect a stage, confidence and candidate application; nothing changes until Confirm; after Confirm a timeline entry with
   source "email" appears.
3. Paste an email with `<script>`, markup and "ignore previous instructions": expect inert text in the UI and no behaviour change.
4. Paste the same email twice: one suggestion. Paste an unrelated email: "Other" or no candidate; nothing guessed.
5. Run `python ml/evaluate.py --seed 7`: the report matches the committed one and shows baseline versus model.
6. Run the parity test: runtime scorer equals scikit-learn on 200 fixtures.

## Q-4 Support Navigator (US4, SC-106)

1. Submit each of six prepared profiles at `/support`; compare verdicts with `docs/support-cases.md`.
2. Mark a scheme rule expired in the test database: expect "check the official page", no verdict.
3. Log three activities, edit one, delete one; confirm the monthly counts; confirm points and the official monthly caps come from the verified points table, and that the one inconsistency in the official list (coaching: 4 points but a maximum of 1) is flagged rather than hidden.

## Q-5 Salary, offer, runway (US5, SC-107)

1. Search an occupation, enter a salary: expect the percentile band, the p25, median and p75 figures, dataset year, refresh time and coverage note (the occupation list is empty with a 503 until the pipeline has run).
2. Enter previous pay and an offer: expect percentage change and estimated take-home; for a Permanent Resident or work-pass holder, or when no verified CPF table covers the date, expect "not available" with the reason.
3. Enter savings, expenses and expected support: expect runway months and the listed assumptions; nothing persisted.

## Q-6 Personal insights and admin metrics (US6, SC-108)

1. Load the seeded user with the known history: compare funnel, reply time, no-reply share with the hand calculation in `docs/insight-cases.md` (the same as `test_insights.py`).
2. With 3 applications: expect counts and "too few to judge" instead of percentages.
3. Sign in as another user: sees none of it. As admin: product metrics show counts, groups under 10 suppressed, no content.

## Q-7 Privacy and lifecycle (SC-109, SC-110, SC-111)

1. Export data (password confirmed): includes status events, saved rights checks, activity log, email suggestions (excerpt only), settings.
2. Delete the account: all new tables empty for that user; public and pipeline tables unchanged.
3. Check `docker stats` and `free -m` during a pipeline run: at least 1 GB host memory free.
4. Run the hostile sample sets and the outbound test; both pass.
