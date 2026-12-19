# Feature Specification: Singapore Re-entry Companion and Labour-Market Data Platform

**Spec directory**: `specs/001-job-search-companion/` (path kept because code, migrations and CI refer to it; the
content below fully replaces the earlier "Job Search Companion" specification, whose history is in Git)

**Created**: 2026-12-06 | **Rewritten**: 2026-12-18 | **Status**: Draft (awaiting owner review)

**Input**: "Make the project solve a real problem in Singapore's weak job market, using real data, and show data
engineering, analytics and machine-learning skills for a data internship application. Singapore only. Do not
crawl or scrape. Use the download allowlist for official open data."

## Why this product exists (evidence, checked 2026-12-18)

- Retrenchments reached 4,620 in 2Q 2026 (highest since late 2020) and 4,800 in 3Q (advance). The six-month
  re-entry rate of retrenched residents fell from 60.7% to 54.9%, and for those in their 50s from 51.8% to 41.9%.
  One in five retrenched PMETs is still unemployed after two years; four in ten who return take a median 25% pay cut
  (MOM, Parliament 6 Oct 2026, reported by CNA and The Independent Singapore).
- Fresh graduates take longer: 74.4% of 2025 university graduates held full-time jobs against 87.5% for 2022.
- Silence is the daily pain: ghosting is at a multi-year high (US surveys), and Singapore job seekers report that most
  applications get no reply.
- Help exists but is hard to navigate: of about 10,000 SkillsFuture Jobseeker Support applications in 2025, about 4,000
  were placed on the scheme, the commonest rejection being "not involuntarily unemployed".
- Retrenched workers rarely know their entitlements (retrenchment benefit norm, notification, TADM claim window).

Source links are kept in `research.md` (R-01). Several ghosting and fake-listing figures come from US vendor
surveys; the product MUST NOT quote them to users as Singapore facts.

**Product statement**: a private, calm companion that helps people in Singapore who have lost, or fear losing, a job to
**know their rights, claim the support they are eligible for, understand the market they are re-entering, and stop
guessing about where each application stands**. It is also an openly documented data platform with measured analytics
and machine-learning components.

**Primary user**: a Singapore Citizen or PR, usually a mid-career PMET who has been or may be retrenched. Secondary:
fresh graduates searching for a first role.

## Clarifications

### Session 2026-12-06 (carried forward)

- AI features need one-time, withdrawable consent, stored with the notice version (FR-035).
- Wellbeing check-ins stay in normal encrypted backups; the privacy notice states retention (FR-029).
- Guide topics are in-house original summaries linking to official sources, owner-reviewed, with last-reviewed dates (FR-036).
- Reminder emails are off by default (FR-037).
- 12 months without sign-in warns, then deletes after 30 days (FR-038).

### Session 2026-12-18 (this rewrite)

- Q: Download official open data or commit manual snapshots? → A: Download through an exact-host allowlist, run only by
  the offline pipeline (constitution 1.1.0, Principle II and Egress).
- Q: Overwrite or add a spec? → A: Fully replace the old specification in place; carried-forward requirements keep
  their IDs, new ones start at FR-040.
- Q: Should the email classifier move cards automatically? → A: No. It proposes a change and the user confirms
  (default, this release).
- Q: May user content train models? → A: No (Principle VII). Models use public data, owner-provided consented data and
  labelled synthetic data only.
- Q: Is crowd-sourced employer reply-time transparency in scope? → A: No. Deferred until there are enough users and a
  legal review; see Out of Scope.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Retrenchment Rights Check (Priority: P1)

A user who has just been told they are being retrenched enters their years of service, last monthly salary, what the
employer offered (benefit, notice, last day), whether the contract or a union agreement mentions a benefit, and company
size. They see: the prevailing-norm range for retrenchment benefit and how their offer compares, which obligations the
employer has (for example notifying MOM within 5 working days for firms with 10 or more employees), the date after
which a TADM claim can no longer be filed (6 months from the last day of employment), and a short next-steps checklist
with official links. Nothing is claimed as a legal entitlement unless the rule says so.

**Why this priority**: It is the smallest slice with direct money value, needs no new infrastructure, and sets the
product's identity.

**Independent Test**: With no other feature enabled, run three hand-computed scenarios (short service, typical, offer
below norm) and confirm figures, dates, wording and source links match the verified rules.

**Acceptance Scenarios**:

1. **Given** 6 years of service and S$5,000 monthly salary, **When** the user runs the check, **Then** the norm range is
   shown as S$15,000 to S$30,000 (2 weeks to 1 month per year, stated as an advisory norm) with the rule's source and
   verified date.
2. **Given** an offered benefit below the norm range, **When** the result is shown, **Then** it is labelled "below the
   advisory norm" with neutral wording and suggested next steps, and does not state that the employer broke the law.
3. **Given** a last day of employment, **When** the result is shown, **Then** the TADM filing deadline (last day plus 6
   months) is displayed, and the user can optionally save it and get a reminder.
4. **Given** less than 2 years of service, **When** the result is shown, **Then** the explanation states that, per MOM,
   the retrenchment benefit is expected from 2 years of service and a shorter-serving employee may be offered an
   ex-gratia payment, and that a contract may give more.
5. **Given** a salary cut shortly before the retrenchment, **When** the user says so, **Then** the pre-cut salary is the
   basis and the result says that, and it says that no CPF is payable on the benefit.
6. **Given** any inputs, **When** the check runs, **Then** the figures come from a rules record that has an official
   source and a verified date; if a needed rule is unverified or expired, the check says it cannot compute that part.

---

### User Story 2 - Labour-market data platform and public insights (Priority: P2)

The platform downloads official Singapore labour-market datasets, validates and stores them in layers, and publishes
analysis a visitor can read: retrenchment trend, re-entry rates by age and sector, vacancy-to-unemployed ratio, and wage
percentiles by occupation. An administrator sees a data-quality and pipeline-run page. The owner can reproduce every
published figure from code.

**Why this priority**: It is the foundation for salary benchmarks and personal insights, and the main evidence of data
engineering and analysis skill.

**Independent Test**: Run the pipeline twice against stored fixtures and once against the live allowlisted hosts; confirm
identical row counts on the rerun, a seeded bad file is quarantined, and the insights page renders from the analytics layer.

**Acceptance Scenarios**:

1. **Given** the source registry, **When** the pipeline runs, **Then** each dataset is downloaded only from an allowlisted
   host, stored as an immutable raw batch with address, time, checksum and row count, then typed and validated.
2. **Given** a file that violates a contract (missing column, non-numeric wage, percentile order broken), **When** it is
   processed, **Then** the batch is quarantined, the previous good data stays live, and the run is recorded as failed.
3. **Given** a successful run twice in a row, **When** counts are compared, **Then** no duplicate rows exist in any layer.
4. **Given** an administrator, **When** they open the data-quality page, **Then** they see run history, row counts, failed
   checks and source freshness, and no user data.
5. **Given** a visitor, **When** they open the insights page, **Then** every chart shows its source, period and last
   refresh, and a "method and limits" note.

---

### User Story 3 - Know where each application stands from emails (Priority: P3)

A user pastes a recruiter or portal email (or uploads an .eml file) onto the board. The system classifies it
(Applied, Interview, Offer, Rejected, Other), proposes the matching application, and shows a one-tap suggestion such as
"Looks like a rejection from Acme. Move card to Rejected?". The user confirms or corrects. Optional later: a
per-user forwarding address (decision gate in the plan).

**Why this priority**: It removes the most-cited daily pain (not knowing), and is the product's main machine-learning
component with a documented labelled dataset and evaluation.

**Independent Test**: Paste one email of each class and a hostile email; confirm suggestions, ownership, no automatic
change, no raw body stored, and the evaluation report reproduces.

**Acceptance Scenarios**:

1. **Given** a pasted interview invitation, **When** it is analysed, **Then** the user sees stage "Interview", a
   confidence label, the proposed application, and a confirm control; nothing changes until they confirm.
2. **Given** no confident match to any of the user's applications, **When** analysed, **Then** the email is offered for
   manual assignment and nothing is guessed.
3. **Given** an email containing markup, scripts or "ignore previous instructions", **When** analysed and displayed,
   **Then** it is treated as inert text and cannot change behaviour.
4. **Given** a confirmed change, **When** saved, **Then** the application timeline records the status change with source
   "email", and the stored evidence is limited to sender domain, date and a short excerpt.
5. **Given** the user deletes the application or account, **Then** the evidence and suggestion records are deleted too.

---

### User Story 4 - Support Navigator and Jobseeker Support activity tracker (Priority: P4)

The user answers a few questions (citizen or PR, age, last income, how employment ended, property annual value, months
worked in the past year) and sees which Singapore support schemes they appear eligible for, are not eligible for, or
should confirm, with the reason and official link. For SkillsFuture Jobseeker Support, they can log job-search
activities (applications, coaching, workshops, training) and see progress against the monthly target and keep an
organised proof list.

**Why this priority**: Money and time saved, and it uses existing tracker data.

**Independent Test**: Run six scenario profiles against the rule set and confirm outcomes match a hand-prepared table.

**Acceptance Scenarios**:

1. **Given** a profile, **When** the navigator runs, **Then** each scheme shows eligible, not eligible (with the failing
   condition) or confirm-with-agency, with source and verified date.
2. **Given** an unverified or expired scheme rule, **When** the navigator runs, **Then** that scheme shows "check the
   official page" and no verdict.
3. **Given** logged activities, **When** the tracker is opened, **Then** counts per activity type per month are shown;
   points and payout estimates appear only if verified point values exist in the rules.
4. **Given** the user logs an activity, **Then** only a type, date and optional short note are stored (no uploaded proof
   documents), visible only to that user.

---

### User Story 5 - Salary benchmark, offer check and runway (Priority: P5)

The user picks an occupation and sees where an offered or former salary sits against official percentiles (25th,
median, 75th). They compare an offer with their previous pay, see estimated CPF and take-home from versioned rates, and
estimate runway from liquid savings, expenses and expected support.

**Why this priority**: Directly supports the pay-cut decision that four in ten re-entrants face.

**Independent Test**: With the pipeline loaded, pick an occupation, enter two salaries, and confirm percentile position,
CPF figures and runway against hand-computed values.

**Acceptance Scenarios**:

1. **Given** an occupation and a gross monthly salary, **When** the benchmark runs, **Then** the position (below 25th,
   25th to median, median to 75th, above 75th) is shown with the dataset, period and its limits.
2. **Given** an offer and a previous salary, **When** compared, **Then** the percentage change and the effect on
   estimated take-home are shown.
3. **Given** savings, monthly expenses and optional expected payouts, **When** runway runs, **Then** months of runway are
   shown with the assumptions listed. CPF balances are not counted as liquid unless the user chooses to.
4. **Given** a salary benchmark, **Then** a notice states the data cover private-sector establishments of at least 25
   employees and exclude bonuses.

---

### User Story 6 - Personal search insights (Priority: P6)

From the history of an individual's own application status changes, the user sees their funnel (applied to reply to
interview to offer), median days to a first reply, the share of applications with no reply after 14 days, weekly
activity against their goal, and fit score against outcomes, in plain language with no outcome promises.

**Why this priority**: Turns tracking into learning and demonstrates analytics, but needs status history first.

**Independent Test**: Seed one user with a known history; confirm every metric equals a hand calculation, and that another
user sees none of it.

**Acceptance Scenarios**:

1. **Given** a status history, **When** insights load, **Then** funnel counts, reply rate and time-in-stage match the
   events, computed only from that user's rows.
2. **Given** fewer than 5 applications, **When** insights load, **Then** rates are shown as counts with a "too few to
   judge" note instead of percentages.
3. **Given** no reply after 14 days (configurable per user, 7 to 60), **When** the board loads, **Then** the card shows
   "no reply yet", not "rejected".
4. **Given** an administrator, **When** they view product metrics, **Then** only aggregate counts with groups of fewer
   than 10 suppressed are visible.

---

### User Story 7 - Job-posting red-flag check (Priority: P7, stretch)

For a pasted posting, the user sees possible warning signs (fee requests, off-platform contact, vague employer, pressure
wording) from a documented rule set and, optionally, a small classifier, labelled as a suggestion with its measured
limits including the shift from the public training data to Singapore-style postings.

**Independent Test**: Run the labelled Singapore test set and confirm the reported metrics and per-flag explanations.

**Acceptance Scenarios**:

1. **Given** a posting with a fee request, **When** checked, **Then** the flag is shown with the quoted phrase and why.
2. **Given** no flags, **When** checked, **Then** the result says "no warning signs found by this check", never "safe".

---

### Carried-forward capabilities (delivered under the earlier spec; behaviour unchanged)

Application tracker board and timeline with duplicate warning and follow-up reminders; resume fit check and ranking;
cover letter and short-answer drafts; interview preparation; weekly goal, streak and check-ins; Singapore job-search
guide; accounts, two-factor sign-in, resume upload and extraction; audit logging; PDPA export and deletion; admin user
management. They are governed by the carried-forward requirements below. They are not re-specified or re-tested as
part of this rewrite except where a new requirement touches them.

### Edge Cases

- A dataset moves, is renamed, changes columns or is withdrawn: the run fails with a clear reason, last good data stays.
- A source host is slow, returns HTML instead of CSV, redirects off the allowlist or exceeds the size limit: the batch is
  rejected and recorded; no partial load.
- Two datasets disagree on a period or label: each stays in its own table; the mart documents which is used.
- The user enters impossible inputs (negative service, salary above a stated cap, last day in the far future): rejected
  with field-level messages.
- A rule passes its valid-until date: dependent features degrade to "check the official page".
- Two similar emails or the same email pasted twice: de-duplicated by a content hash, one suggestion only.
- An email matches several applications equally: all candidates are offered, none is chosen.
- An email is in another language, empty, very long or an attachment-only message: classified "Other" or rejected by
  size with a message; nothing is invented.
- An LLM provider is down or consent is missing: the rule and trained-model paths still work; AI paths explain why not.
- Salary or occupation has no data for the user's choice: shown as "no official figure", never estimated silently.
- A user with a handful of applications opens insights: counts only, with the "too few" notice.
- An account is deleted mid-pipeline-run: user-owned tables cascade; public datasets are untouched.

## Requirements *(mandatory)*

### Carried-forward requirements (IDs preserved; behaviour unchanged unless noted)

**Applications, fit, drafts, interview, routine, guidance**

- **FR-001** Create an application from title and company with optional link, pasted text, location, salary text and source.
- **FR-002** Status is one of Saved, Applied, Interviewing, Offer, Rejected, Withdrawn, changeable at any time.
- **FR-003** Dated notes, an interview date and a timeline of changes. **Amended (this rewrite)**: every status change MUST
  be stored as an append-only status event (FR-063).
- **FR-004** Marking Applied schedules a follow-up reminder (default +7 days, 09:00 Singapore time); user can change or remove it.
- **FR-005** Warn about likely duplicates; never create silently.
- **FR-006** Search and filter own applications with pagination.
- **FR-007** Edit and delete own applications; deletion cascades notes, drafts, fit checks and (new) email evidence.
- **FR-008, FR-009** Fit check against the user's resume profile; rank own applications by fit.
- **FR-010** Every AI output carries the visible label "Suggestion: review before use" and never promises an outcome. This
  applies equally to model-produced suggestions in this rewrite (email stage, red flags, insights wording).
- **FR-011, FR-012** Editable cover letter and short-answer drafts; nothing is ever submitted externally.
- **FR-013, FR-014** Interview questions, practice answers, feedback; negotiation notes are general guidance only.
- **FR-015 to FR-018, FR-037** Weekly goal, streak, check-ins, nudges that can be switched off, supportive wording,
  reminders always in-product and reminder email opt-in.
- **FR-019, FR-021, FR-036** Singapore guide with original summaries, official links, review dates and the
  "not legal or financial advice" notice; approved guide link hosts are listed in the plan.
- **FR-020** *Superseded 2026-12-11:* roadmaps and salary trends from scraped postings are retired. (The official-data
  salary benchmark in FR-081 is a different, new feature.)

**Accounts, privacy and safety**

- **FR-022, FR-023** Registration, sign-in, two-factor, password change and reset, profile, account deletion with
  re-authentication; resume upload and extraction with the editable profile.
- **FR-024** Every user-owned item is accessible only to its owner; denied attempts are audit logged without content.
  Applies to every new user-owned entity added here.
- **FR-025** All user text is validated for length and type and rendered as plain text everywhere.
- **FR-026** The server never fetches a user-supplied address or any third-party job site; user links are inert text.
  **Amended (this rewrite)**: outbound requests are limited to the AI service, the mail service and, only from the
  offline pipeline, the allowlisted official open-data hosts (constitution 1.1.0).
- **FR-027** Security-relevant actions are audit logged without full resume text, posting text, email bodies or prompts.
- **FR-028** AI features are rate limited (20 per hour, 100 per day per user) and send only the minimum data.
- **FR-029** Account deletion removes all user data from live storage immediately and from backups within the 14-day
  retention period; audit rows keep the numeric id only and are purged 12 months after deletion.
- **FR-035** AI consent before any AI feature, per user, versioned, withdrawable.
- **FR-038** 12 months of inactivity, warning email, deletion 30 days later.
- **FR-039** Password-confirmed data export (3 per day). **Amended**: the export MUST also include new user-owned
  entities (FR-040 to FR-100 as applicable: saved rights checks, activity log, email evidence, status events,
  insight settings).

**Administration**

- **FR-030, FR-031, FR-032** Admins manage users, audit logs, health and guidance, with two-factor and recent sign-in;
  admins NEVER see notes, posting text, resume text, drafts, check-ins, email text or rights-check inputs.

**Retirement (completed)**

- **FR-033, FR-034** Aggregation and scraping code and tables removed (done in Phase 10 of the earlier spec; Git history).

### Retrenchment Rights Check

- **FR-040** The system MUST compute and display the advisory retrenchment-benefit range (2 weeks to 1 month of pay per
  year of service, stated as an estimate; 1 month per year where a collective agreement states the amount) from a
  versioned rules record, with the contract or union override shown when the user supplies a benefit clause. MOM does not
  say how partial years are treated: the estimate pro-rates by month and says so (owner may change this, T107). The
  benefit is expected from 2 years of service, is based on pre-cut salary when a cut came shortly before, and attracts no
  CPF.
- **FR-041** The check MUST show employer notification duties (MOM, within 5 working days for firms with 10 or more
  employees, per the verified rule) and the TADM claim deadline (6 months from last day of employment), each from a rules
  record. The TADM statement MUST say it applies to benefit provided for in the contract, memorandum of understanding or
  collective agreement; where none is provided the benefit is negotiated, and the check MUST NOT imply a TADM claim for the
  advisory norm alone.
- **FR-042** Every figure and statement MUST display its rule's official source and verified date, and the whole result
  MUST carry "general information, not legal advice".
- **FR-043** Inputs MUST be validated (service 0 to 60 years, salary 0 to 100,000, dates in a plausible range). The
  calculation endpoint MUST persist nothing unless the user chooses to save; a saved check holds only the inputs
  needed to recompute and the deadline.
- **FR-044** A user MAY opt in to an in-product reminder (and, if email is opted in, an email) before the saved TADM
  deadline, with content limited to the deadline and a link.
- **FR-045** The result MUST never state or imply a violation of law; below-norm outcomes use neutral wording.

### Support Navigator and Jobseeker Support tracker

- **FR-046** The navigator MUST evaluate each scheme in the rule set against the user's answers and return eligible,
  not eligible (naming the failing condition) or confirm-with-agency.
- **FR-047** Each scheme rule MUST have an official source host from the approved list, a verified date and an
  optional valid-until date; an unverified or expired rule MUST NOT produce a verdict.
- **FR-048** The initial rule set covers SkillsFuture Jobseeker Support, SkillsFuture Level-Up (mid-career credit), Career
  Conversion Programmes, GRIT (fresh graduates) and Career Health SG coaching, and is extendable by data only.
- **FR-049** Users MUST be able to log job-search activities (type from an allowlist that mirrors the official Jobseeker
  Support activity list, date, optional note up to 200 characters), list, edit and delete them, and see monthly counts per
  type and, from the verified points table, points against the month's target with the per-activity caps applied.
- **FR-050** Points and payout estimates MUST be shown only from the verified points table and payout schedule in the rules
  (month targets 10, 10, 10, 5, 5, 5 points; maximum payouts 1,500, 1,250, 1,000 and 750 a month, capped by past income);
  an unverified, expired or inconsistent entry (for example the coaching cap) shows counts and a notice instead. The tracker
  is an organiser: the scheme's own system decides points and payouts.
- **FR-051** Activity entries MUST be owner-only, minimal, and included in export and deletion. Linking an activity to an
  application is optional.

### Data platform

- **FR-052** A source registry (`pipelines/sources.yml`) MUST list each dataset: publisher, licence or terms, exact
  host and path, format, expected schema, update cadence and last-verified date.
- **FR-053** The pipeline MUST download only from registry hosts (and, where the entry gives one, only under its path
  prefix) over https with size and time limits, follow no redirect outside the allowlist, send no credentials and a generic
  client name, pace itself to the publisher's quota, and MUST run only from the pipeline command, never from a web request.
  A file URL returned by an allowlisted API MUST itself be checked against the allowlist before it is fetched.
- **FR-054** The pipeline MUST keep layers: raw (immutable batches with address, time, SHA-256, row count), staging
  (typed, validated) and analytics (marts), in separate database schemas.
- **FR-055** Each dataset MUST have a written data contract (columns, types, nullability, ranges, uniqueness, percentile
  ordering), enforced before promotion.
- **FR-056** A failing batch MUST be quarantined with the failing rules recorded, and the last good analytics data MUST
  remain live.
- **FR-057** Runs MUST be idempotent (the same input twice yields the same rows), incremental by batch checksum, and
  recorded in `pipeline_runs` with start, end, outcome, per-layer row counts and per-check results.
- **FR-058** Marts MUST include at least: wage percentiles by occupation, re-entry rates after retrenchment over time (6 and
  12 months), re-entry rates by age band and by occupation group where published, and vacancies per unemployed person.
  (Retrenchment counts were not found as an open dataset on 2026-12-18, so the marts use rates; see `pipelines/sources.yml`.)
- **FR-059** A data-quality and freshness page MUST be available to administrators, showing run history and failed checks
  with no user data; stale sources (past 1.5 times their cadence) MUST be flagged.
- **FR-060** A public read-only insights API and page MUST serve the marts, rate limited, with source, period and refresh
  time in every response, and no user data in any mart. The page MUST show the Singapore Open Data Licence attribution
  notice for the datasets used and MUST NOT suggest official status or endorsement.
- **FR-061** Pipeline code MUST have unit tests for parsers and contracts, and an end-to-end test on committed fixtures
  that makes no network call; a separate documented command runs against live hosts.
- **FR-062** Scheduled refresh MUST use an on-demand batch container (no always-on service) and MUST leave at least 1 GB
  of host memory free while running.

### Personal insights

- **FR-063** Every status change MUST create an append-only `application_status_events` row (from, to, time, source:
  manual, email, migration). A backfill MUST create one event per existing application, labelled source `migration`.
- **FR-064** The insights endpoint MUST compute, for the caller only, the funnel, median days to first reply, no-reply
  share after N days, weekly activity against goal, and fit score against outcome.
- **FR-065** Rates MUST be replaced by counts and a notice when the denominator is below 5.
- **FR-066** "No reply yet" MUST be a derived state shown on the card and never a stored or reported rejection.
- **FR-067** Insight wording MUST be descriptive, never predictive or promising (FR-010).
- **FR-068** Administrator product metrics MUST be aggregate counts only, with groups smaller than 10 suppressed, and
  never derived from content fields.

### Email status classifier

- **FR-069** The user MUST be able to submit email text (up to 20,000 characters) or an .eml file (up to 1 MB, parsed in
  memory, attachments discarded) to be analysed. Raw bodies MUST NOT be stored.
- **FR-070** The analysis MUST output a stage (Applied, Interview, Offer, Rejected, Other), a confidence value, and at most
  3 candidate applications with reasons, using only deterministic rules and a locally evaluated model; an AI-provider
  path is optional and subject to FR-035.
- **FR-071** The system MUST NOT change an application's status without the user's explicit confirmation in this release.
- **FR-072** Stored evidence per suggestion is limited to: sender domain, received date, stage, confidence, model
  version, a content hash and an excerpt of at most 200 characters; it is owner-only, exported and cascade-deleted.
- **FR-073** Hostile email content (markup, scripts, injection phrases, homoglyphs) MUST remain inert in storage, display
  and any prompt (FR-025, constitution IV), shown by at least 20 hostile test samples.
- **FR-074** A per-user email-forwarding address is OUT of this release unless the plan's decision gate D-02 passes
  (verified region support, cost and security review); the paste and upload paths MUST be complete without it.
- **FR-075** The classifier MUST be trained and evaluated only on public, owner-consented or labelled synthetic emails,
  with a documented labelling guideline, a held-out test set and a data sheet (FR-090 to FR-094).
- **FR-076** The model runtime MUST NOT add scikit-learn, pandas or another heavy library to the web or worker image
  (research R-07); training runs offline in the ML environment.
- **FR-077** A confidence threshold MUST be chosen on a validation set to meet a stated precision for the Rejected class;
  below it, the UI shows the stage only as "possible" with no pre-selected action.
- **FR-078** Each user MAY dismiss a wrong suggestion with a reason (wrong stage, wrong application, not job related);
  dismissals are stored per user and are not used for training without separate consent (FR-091).

### Salary, offer and runway

- **FR-081** The benchmark MUST report the position of a gross monthly salary against the official 25th, median and 75th
  percentiles for the chosen occupation from the analytics layer, with dataset, period, coverage and limits.
- **FR-082** Occupation selection MUST be by search over official occupation names; no free-text guess is mapped silently.
- **FR-083** CPF and take-home estimates MUST come from a versioned rates record (age band, wage ceiling) with official
  source and verified date, labelled as an estimate; an unverified record MUST disable the estimate.
- **FR-084** The offer comparison MUST show percentage change against previous pay and estimated take-home difference.
- **FR-085** Runway MUST use only user-entered amounts, list its assumptions, and persist nothing unless the user saves it.
- **FR-086** Benchmark and offer features MUST work without AI consent and make no AI request.

### Red-flag check (stretch)

- **FR-087** A documented rule set MUST flag fee requests, off-platform contact, missing employer identity and pressure
  wording on pasted text, quoting the matching phrase.
- **FR-088** Any trained component MUST report metrics on a labelled Singapore-style test set separately from the public
  training data and state the domain shift.
- **FR-089** The output MUST never say "safe" or "legitimate".

### Machine-learning and data governance

- **FR-090** Every model MUST have a model card (purpose, training data and licence, label guideline, metrics with
  confidence intervals where feasible, per-class results, known failure modes, version, date).
- **FR-091** User content MUST NOT be used for training, tuning or evaluation without a separate consent that is recorded,
  versioned and withdrawable; no such consent flow ships in this release (so no user content is used).
- **FR-092** Every model MUST be compared with a rule-based or naive baseline on the same held-out set and the comparison
  published, including where the model is worse.
- **FR-093** Experiments MUST be reproducible: fixed seeds, pinned dependencies, one command, and committed result files
  that CI can regenerate on a small fixture.
- **FR-094** Labelled datasets MUST have a data sheet (source, collection method, labelling guideline, class balance,
  annotator agreement or a stated reason it is unavailable, known biases and licence).

### Administration and compliance for the new work

- **FR-095** New endpoints MUST have tests for success, validation failure, unauthenticated access, foreign-owner 404 with
  audit entry (user-owned only), rate limiting and hostile text (constitution V).
- **FR-096** `test_no_outbound.py` MUST be amended so the only server-side HTTP client is the pipeline fetch module, which
  validates every URL against the registry allowlist; the web, worker and maintenance code MUST still contain none.
- **FR-097** Rules and rates MUST be data files or rows with a schema, source, verified date, valid-from and valid-until,
  loaded through a validated path, and changes MUST be reviewed by the owner before publishing.
- **FR-098** Documentation (`README.md`, `AGENTS.md`, `docs/`, CHANGELOG) MUST describe the new capabilities and
  architecture in the same change that delivers them.

### Key Entities

Carried forward: Application, Application Event, Fit Check, Draft, Interview Preparation, Practice Answer, Weekly Goal,
Check-in, Guidance Item, AI Consent, Resume Profile, User, Audit Log.

New user-owned: **Status Event** (append-only history), **Rights Check** (optional saved inputs and deadline),
**Activity Log Entry** (Jobseeker Support activity), **Email Suggestion** (derived stage, confidence, minimal evidence),
**Insight Settings** (no-reply threshold).

New public or system: **Source** (registry entry), **Raw Batch**, **Pipeline Run**, **Quality Check Result**, **Mart tables**
(wage percentiles, retrenchment series, re-entry rates, vacancy ratio), **Rule Record** (scheme, benefit norm, CPF
rates, with source and verified date), **Model Version** (card, metrics, artefact checksum).

## Success Criteria *(mandatory)*

Targets are stated before measurement and reported as measured, whatever the result.

- **SC-101** Three of three golden Rights Check scenarios, and at least 10 hand-computed cases, match to the dollar and
  date; 100% of outputs name a rule with source and verified date.
- **SC-102** The pipeline reruns on unchanged input with 0 duplicate rows in every layer; a seeded bad file is quarantined
  in 100% of 10 seeded fault cases; a full run completes in under 10 minutes with at least 1 GB host memory free.
- **SC-103** Every published insight figure is regenerated from code and matches the page, checked by a test.
- **SC-104** On the held-out labelled email test set, the published threshold gives Rejected precision of at least 0.90;
  macro-F1 and per-class results are published against the rules baseline. If a target is missed, the feature ships as
  suggestion-only with the measured numbers documented and the target missed noted.
- **SC-105** 0 automatic status changes from email in 100% of tested cases; 100% of 20 hostile emails stay inert.
- **SC-106** Support Navigator matches the hand-prepared table for 6 of 6 profiles; unverified rules give no verdict in 100%
  of tests.
- **SC-107** Benchmark percentile position and CPF and runway figures match hand calculations in 100% of 10 cases.
- **SC-108** Personal insight metrics equal hand calculations for the seeded user and expose 0 rows to another user.
- **SC-109** 100% of attempts to read another user's new entities (status events, rights checks, activity log, email
  suggestions) are denied and audited; the export and account deletion cover every new user-owned table.
- **SC-110** 0 server requests to user-supplied addresses or non-allowlisted hosts, enforced by an automated test and by
  the fetch module's refusal tests; the web, worker and maintenance **code** contains no HTTP client and no code path requests a user-supplied or non-allowlisted address. (Corrected 2026-12-19: the images do still carry HTTP libraries as transitive dependencies of the Gemini SDK used by the existing AI features, so the guarantee is at code level, enforced by `test_no_outbound.py`, not at package level.)
- **SC-111** After deployment, at least 1 GB of host memory remains free in normal use (existing SC-008). **Measured 2026-12-19 on the production t3.small: about 673 to 698 MB available with the stack running, improved to about 898 MB after the memory tuning of decision D-10, so this criterion is still not met (about 125 MB short)** (decision D-06 lowers only the pipeline's own start guard to 512 MB).
- **SC-112** A pilot with at least 10 consenting people over 2 weeks reports measured outcomes (suggestion acceptance rate,
  corrections, time to update the board, usefulness rating). Results are reported whatever they are; no pilot, no claim.
- **SC-113** The README lets a new reader understand the problem, architecture, data sources, models, results and limits in
  under 10 minutes, and reproduce the pipeline and the main model results with documented commands.

## Assumptions

- Target users are in Singapore; no other country is in scope. Dates use Singapore time.
- Official datasets are reused under their publisher's terms (Singapore Open Data Licence where applicable); each source's
  licence is verified and recorded before its first download (task T106).
- Government tables are small. The scale of the pipeline is shown with a clearly labelled synthetic benchmark and, for
  ML practice, larger public research datasets; no claim of "big data" is made about the official tables.
- Rule values (norm, thresholds, rates, point values) in this spec are examples; only values verified by the owner against
  official pages are published (Principle VII). Where verification is not complete, the feature degrades per FR-047.
- The AI provider terms exclude retention or training on submitted content; the owner verifies before enabling AI paths.
- Retrenchment benefit norm is advisory; contract or collective agreements can differ. The MOM pages were read on
  2026-12-18 (see `docs/DECISIONS.md` and `backend/app/data/rules/retrenchment.yml`); the owner's confirmation (T107) is what
  makes a rule publishable.
- CPF rates for the above-55 age bands change on 2027-01-01; CPF-dependent features show "not available" from that date
  unless the 2027 rates are verified first (T108).
- Heavy jobs (pipeline refresh, model training) run as batch jobs outside the web path.
- Mobile layout is supported; a native app is out of scope.

## Out of Scope

- Scraping or crawling any website; job aggregation; recommending jobs from outside user-supplied data.
- Crowd-sourced employer reply-time transparency (needs users and legal review; revisit after the pilot).
- Automatic status changes, automatic submission of anything, or acting on a user's behalf.
- Per-user email forwarding unless decision gate D-02 passes; mailbox OAuth (Gmail/Outlook) integration.
- Training or evaluating any model on user content; a consent flow for that (FR-091).
- Legal advice, representation, or any statement that an employer has broken the law.
- Non-Singapore markets, employer-facing tools and a native mobile app.
