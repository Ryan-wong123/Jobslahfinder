# Research: Singapore Re-entry Companion and Labour-Market Data Platform

Decisions that shape the plan. Facts from web searches on 2026-12-18 are marked **(verify)** where an official page must
be re-read before a rule is published (Principle VII, task T107). Earlier decisions R-01 to R-17 of the previous spec
(application record, links, prompt envelope, reminders, consent, inactivity deletion, maintenance service, audit retention)
remain in force and are in Git history; they are summarised in "Carried-forward decisions" at the end.

## R-01 Problem evidence and sources

| Claim | Source |
|-------|--------|
| Retrenchments 4,620 in 2Q 2026 (highest since late 2020); six-month re-entry 60.7% to 54.9%; age 50 to 59 re-entry 51.8% to 41.9%; degree holders 66.4% of retrenched in 2025 | CNA, 6 and 21 Oct 2026 (Parliament reply by the Acting Manpower Minister) |
| 3Q 2026 advance retrenchments 4,800 | HCAMag, The Star (30 Oct 2026) |
| 1 in 5 retrenched PMETs jobless after 2 years; 4 in 10 re-employed earn less, median cut 25% | The Independent Singapore, 10 Oct 2026 |
| 2025 university graduates in full-time work 74.4% vs 87.5% for 2022 | CNA, 6 Oct 2026 |
| Jobseeker Support: about 10,000 applications, about 4,000 placed (2025); S$6,000 over six months; activity-based points with proof uploads | CNA 6 Apr 2026; WSG pages |
| Government "working on enhancements to better support retrenched PMETs"; Career Health SG, SkillsFuture Level-Up, GRIT | MOM Labour Force in Singapore advance release, 27 Nov 2026 |
| Ghosting at a three-year high; fake listings widely reported | Fortune (Mar 2026); Resume Genius, iHire. US vendor surveys, direction only |

Consequence: the product leads with rights, support, benchmarks and status clarity. US survey numbers are never shown to users.

## R-02 Retrenchment rules (read from MOM pages 2026-12-18; owner confirmation pending, T107)

Advisory norm of about 2 weeks to 1 month of salary per year of service, not a statutory minimum; unionised agreements
often pay 1 month per year; MOM notification within 5 working days for firms with 10 or more employees (all retrenchments
since 1 Nov 2021); TADM claim within 6 months of last day of employment for amounts owed under the contract or agreement;
benefit expected from 2 years of service, with ex-gratia possible below that; pre-cut salary is the basis after a recent
cut; no CPF on the benefit; the TADM window covers benefit provided for in the contract or collective agreement and does not
cover the advisory norm alone. Partial-year treatment is **not** stated by MOM (assumption, labelled). Sources: MOM
responsible-retrenchment page (published 2026-07-14), mandatory retrenchment notification page, MOM FAQ on unpaid retrenchment
benefit. Quotes are in `backend/app/data/rules/retrenchment.yml`. Decision: encode each as a Rule Record (R-09) with source URL and verified
date; the calculator reads only records, never constants in code.

## R-03 Where official data comes from, and how it is fetched

Verified 2026-12-18 (T106, details and ids in `pipelines/sources.yml`): the data.gov.sg copies of MOM's Resident Occupational
Wages June 2025 (523 occupations, gross and basic wage at the 25th, 50th and 75th percentiles), the quarterly re-entry rates after
retrenchment (6 and 12 months; overall, by age, by occupation; 2000-Q1 to 2026-Q2) and the quarterly job-vacancy-to-unemployed
ratio (1998-Q1 to 2026-Q2). All are under the Singapore Open Data Licence v1.0, which allows reuse with an attribution notice.
Retrenchment counts and the unemployment rate were not found as open datasets, so the marts use rates and the ratio. The MOM
XLSX tables on `stats.mom.gov.sg` (hosted on `isomer-user-content.by.gov.sg`) are NOT used: MOM's terms of use bar caching and
commercial reuse without permission and no open licence was found; the same tables exist on data.gov.sg. Real files were
downloaded and their columns, row counts and checksums recorded; the download API allows 5 requests a minute without a key.

Decision: **download allowlist** (owner choice, constitution 1.1.0). Controls: exact hosts, https only, redirect only
within the allowlist, 20 MB size cap, 30 s timeout, generic client name, no credentials, content-type check, retry with
backoff, and a hard refusal (not a warning) for any other host. The fetch module is the only HTTP client in the server
code base.

Rejected: committing manual snapshots only (simpler, but no pipeline evidence and stale data); crawling publisher HTML
pages (constitution II); third-party aggregator APIs (unclear terms).

## R-04 Pipeline layout and tooling

Layers as separate PostgreSQL schemas in the existing database: `lake_raw` (immutable batches plus raw rows as text),
`lake_staging` (typed and validated), `analytics` (marts). Orchestration is a small Python CLI (`python -m pipelines run`)
with explicit steps (fetch, land, validate, stage, build marts, publish). SQL transformations for marts live as versioned
`.sql` files; **dbt-core** is used for the SQL models and tests in the batch image because it gives lineage docs and tests
a reviewer recognises. dbt runs only in a separate `pipeline` image started on demand (compose profile `pipeline`), never
in the web image. **Outcome (2026-12-18): not adopted yet.** The marts are `.sql` files executed by the pipeline runner with the same
"requires" ordering, because dbt could not be verified here; lineage is documented in `docs/DATA_PLATFORM.md` and recorded in
`analytics.mart_refresh.source_batches`. Adding dbt later does not change the contracts or the marts' SQL.

Rejected: Airflow or Dagster service (always-on memory cost, unjustified at this scale); pandas in the web image
(R-07); Spark (no large data); a separate warehouse (cost, a second database to secure).

Scale evidence: the official tables are small, so a synthetic benchmark (clearly labelled) loads 10 million rows through
the same code to show throughput and memory, and the ML work uses larger public research datasets.

## R-05 Data contracts and quality checks

Each dataset has a YAML contract: columns, types, nullability, allowed ranges, uniqueness keys, and cross-column rules
(for example p25 <= median <= p75, period within expected range, totals reconcile within tolerance). Checks run on staging
before promotion. Results are rows in `pipeline_check_results`. A failing batch is quarantined (`lake_raw.batch.status =
'quarantined'`) and marts keep the previous promoted batch. Freshness is checked against each source's cadence.

Library choice: plain SQL assertions plus dbt tests for marts, and a small hand-written contract validator for staging,
to avoid adding Great Expectations (large dependency tree).

## R-06 Where the pipeline runs

Decision: an on-demand container (`docker compose --profile pipeline run --rm pipeline run`) triggered monthly by a
scheduled GitHub Actions workflow that uses the existing OIDC and SSM deploy path. No new always-on service and no new
inbound access. The pipeline database role `jobapp_pipeline` can write only to the three data schemas and read nothing
in user tables (least privilege, principle I). Memory limit 768 MiB on the batch container; the run is refused if host
free memory is under 1 GB.

Rejected: running inside Celery beat (couples to the web database role and memory budget); running in GitHub Actions
against production (database exposure).

## R-07 Model runtime without heavy dependencies

Training (offline, `ml/` environment with scikit-learn, pandas, pinned lockfile) produces a linear model for the email
classifier. The model is exported as a JSON artefact (vocabulary, idf weights, coefficients, intercepts, thresholds,
version, checksum). Runtime scoring is about 60 lines of pure Python in `backend/app/services/email_classifier.py`, with a
parity test that proves the runtime scores equal scikit-learn's on 200 fixtures. This keeps the web and worker images free
of numpy, scipy and scikit-learn (principle VI) and keeps the model auditable.

Rejected: shipping scikit-learn to production (image size, memory, CVE surface); a hosted ML endpoint (cost, data egress);
LLM-only classification (cost, consent dependency, latency, injection exposure). An LLM path remains an optional
comparator inside the evaluation and, with consent, an optional second opinion.

## R-08 Email classifier design and evaluation

Classes: Applied, Interview, Offer, Rejected, Other. Three approaches are compared on one held-out set:
(1) keyword and pattern rules (baseline), (2) TF-IDF with logistic regression (shipped candidate), (3) an LLM zero-shot
comparator (offline only, on synthetic and consented samples, labelled as a comparator). Metrics: per-class precision,
recall, F1, macro-F1, confusion matrix, calibration (reliability table), and precision of Rejected at the chosen threshold.

Data: (a) template-based synthetic emails with controlled variation including Singapore portal phrasing, noise, signatures
and multilingual fragments; (b) public email text such as the Enron corpus used only as "Other" negatives (licence checked,
T110); (c) emails the owner and consenting classmates provide, redacted and consented in writing. Target at least 300
labelled examples with at least 40 per class; if fewer, the card says so. Labelling guideline v1 is written first; a second
annotator labels 100 items to compute Cohen's kappa; if none is available the sheet states test-retest agreement instead.

Honesty rule: synthetic data inflates scores; the card reports synthetic-only and real-only results separately.

## R-09 Rules as data (rights, support, CPF)

Committed YAML files loaded and validated at startup (no database table; decision T203) hold: `rule_key`, `kind`, `value_json`,
`source_url` (approved host only), `verified_on`, `valid_from`, `valid_until`, `verified_by`. The API refuses to publish a
rule without a source and verified date; expired rules degrade features (FR-047). Rules change only through a reviewed PR
(owner approval) and an admin cannot edit values at runtime. Examples: `retrench.norm.weeks_per_year_min=2`,
`retrench.notify.working_days=5`, `tadm.claim.months=6`, `jobseeker_support.max_payout=6000`, CPF rates by age band and wage
ceiling.

## R-10 Support Navigator logic

Schemes are small deterministic rule trees over a typed profile (citizen or PR, age, income band, property annual value,
months worked, involuntary reason, graduation year). No machine learning. Output has three states (eligible, not eligible
with the failing condition, confirm with agency). Point values for Jobseeker Support are not hard-coded; the tracker counts
activity types until a verified points table is entered.

## R-11 Personal insights

A single append-only `application_status_events` table feeds SQL aggregates executed per user with `WHERE user_id = :me`.
Median time to first reply uses the first event after Applied that is a reply-type event (interview, rejection, offer).
"No reply" is a derived state at read time. Small-sample rule: denominators under 5 show counts. No predictive model in
the first release because per-user data is too small; a global model would need consented aggregate data (future).

## R-12 Red-flag check (stretch)

Rules first (fee requests, "WhatsApp only", free email domains for company contact, pressure wording, missing company
identity). A TF-IDF logistic model on the public EMSCAD fake-posting dataset (licence verify, T110) is optional; the
evaluation reports performance on a small hand-labelled Singapore-style test set separately and states the domain shift.
Never shown as "safe".

## R-13 Per-user email forwarding: decision gate D-02

Options: (a) none, paste and upload only (shipped); (b) forwarding address on a mail-receiving provider (for example AWS
SES inbound receiving, then object storage, then a queue); (c) mailbox OAuth. (c) is rejected: Gmail read scopes are
restricted and need a security assessment, and the privacy burden is high. (b) needs (verify) that SES inbound receiving is
supported in `ap-southeast-1` or that another allowed region is acceptable for PDPA reasons, a domain MX record, a
receiving rule, spam and size limits, and a signed webhook or queue consumer. Gate D-02 passes only if region, cost, security
review and a Complexity Tracking entry are all approved; otherwise (a) stays. This does not block any other story.

## R-14 Experiment tracking

Use committed result files (`ml/reports/*.json` and a generated Markdown report) plus a one-command runner with fixed seeds,
rather than an MLflow server. Optional local file-based MLflow in the ML environment is allowed but not required. The CI job
regenerates the report on a small fixture to prove reproducibility.

## R-15 Occupation matching for the benchmark

Occupation names come from the official wage table. Search is trigram or prefix text search over those names; no automatic
mapping from a free-text job title. A later experiment (not in scope for the first release) can compare TF-IDF nearest
neighbour against hand-labelled title-to-occupation pairs.

## R-16 Public insights and admin product metrics

The public insights page reads only `analytics.*`. Admin product metrics are counts from existing tables (users, applications
by status, feature use counters) with small-cell suppression of groups under 10; they never read content columns. The
user-content privacy rules (FR-031) are tested by a test that scans the admin metrics queries for content columns.

## R-17 Memory and operations budget

Measured before this change: containers about 489 MiB, host about 1.06 GB used of 1.9 GB (CHANGELOG, 2026-12-11). New
always-on cost: none. Batch containers are bounded (pipeline 768 MiB) and refused if free memory is under 1 GB. The model
artefact is under 1 MB.

## R-18 What would make this portfolio claim dishonest (guard rails)

Showing synthetic numbers as real; omitting the baseline; hiding negative results; training on user content; quoting US
surveys as Singapore facts; publishing a rule that was not verified; claiming scale the data does not have. Each is
countered by a requirement (FR-090 to FR-094, FR-097, SC-112).

## Carried-forward decisions (summary)

Application is the primary user-owned record; links are validated by syntax and stored as inert text; AI calls go through
one gateway with delimited, capped, schema-validated untrusted blocks; reminders use Celery beat and the mail outbox; AI
consent is per user and versioned; inactive accounts are warned and deleted; scheduled data jobs run in a `maintenance`
service with its own database role; audit rows survive deletion with the numeric id only for 12 months; checking rate limits
use Redis; guide topics link only to approved hosts.
