# Data platform and rules (hand-written)

Status 2026-12-18: the **rules** part and the **pipeline** part below are delivered and tested. Anything not verified in the
development environment is listed under "Known limits" at the end rather than claimed.

## Rules and how they are verified (delivered with the Rights Check, T107, T108, T113, T120 to T125)

Anything the product says about entitlements, schemes or rates comes from a rule record, not from code:

- Files: `backend/app/data/rules/retrenchment.yml`, `schemes.yml`, `cpf.yml`. Each rule has `rule_key`, `value`, an official
  `source_url` on an approved host, `verified_by`, `verified_on`, optional `valid_from` and `valid_until`, and often a `quote`
  copied from the page.
- Loader: `backend/app/services/rules.py`. A rule is usable only if it has an approved https source, a verifier, a verification
  date that is not in the future, a value, and the requested date is inside its validity window. Otherwise the feature shows
  "check the official page" for that part (`rule_missing`, `rule_unverified`, `rule_expired`, `rule_not_yet_valid`). Nothing
  makes a network request.
- Change process: edit the YAML in a pull request, re-read the official page, copy the `quote`, set `verified_by` and
  `verified_on`, and let `test_rules.py` check the file. Administrators cannot change values at runtime.
- Dated rules switch by date, not by deployment: the 2026 and 2027 CPF tables have `valid_from` and `valid_until`, and a test
  proves the 2027 table takes over on 2027-01-01.

Verification state on 2026-12-18 is in `docs/DECISIONS.md`. Resolved 2026-12-19 from the current official List of Activities (version 8): career coaching is 4 points, one time, maximum 4; the volunteer
and interview activities state no maximum; a new 1-point Careers & Skills for Community workshop activity replaced the separate SkillsFuture Singapore advisory
item. Still open: the Level-Up and Mid-Career Pathways pages being last updated in 2025.

### Retrenchment Rights Check

`POST /rights-check/evaluate` computes from the confirmed MOM rules: the advisory norm of 2 weeks to 1 month of pay per year of
service (an estimate; partial years pro-rated by month, an owner decision), the 2-year threshold, the 1-month norm where a
collective agreement states the amount, the pre-cut salary basis, the 5-working-day MOM notification for employers with at least
10 employees, and the 6-month TADM window, which applies to benefit provided for in the contract or agreement. Money is integer
cents with half-up rounding. Wording never alleges a violation (tested). Nothing is stored unless the user saves a check
(maximum 5); a saved check can trigger an in-product reminder and, only for users who opted in to reminder emails, an email
holding the deadline and a link.

## Pipeline (delivered, tasks T130 to T146)

An offline batch job turns official Singapore open data into checked, documented tables, and the web app only ever reads the result.

```text
 data.gov.sg API (allowlisted)                          PostgreSQL (one database, three schemas)
 initiate-download, poll-download                       ┌──────────────┐   ┌────────────────┐   ┌───────────────────────┐
        │ signed file URL (allowlisted bucket)          │  lake_raw    │   │  lake_staging  │   │      analytics        │
        ▼                                               │ batches      │   │ typed tables   │   │ marts (public data)   │
  fetch.py ──► land ──► validate (data contract) ──►    │ raw_rows     │──►│ replaced on    │──►│ wage_percentiles_…    │
  (only HTTP    (sha256,   │  fails: batch quarantined, │ pipeline_runs│   │ promotion      │   │ reentry_series / _by_… │
   client)      immutable) │  last good data stays live │ check_results│   └────────────────┘   │ vacancy_ratio_series  │
                           ▼                            └──────────────┘                        │ mart_refresh          │
                  81 checks per full run, counts only                                           └──────────┬────────────┘
                                                                                                           ▼
                                                              FastAPI /insights/labour-market  ·  /admin/data/quality  ·  /insights page
```

### What each part does

| Part | File | Guarantees (tested) |
|------|------|---------------------|
| Source registry | `pipelines/sources.yml` | Verified datasets only, licence and API host recorded, exact-host allowlist with a path prefix for the shared storage host |
| Fetch | `pipelines/pipelines/fetch.py` | The only HTTP client. Refuses any URL off the allowlist (including redirect hops and the file URL the API returns), https only, no credentials, size cap, content-type check, timeout, 5 requests a minute pacing with back-off on 429 (59 tests with a scripted fake publisher, no network) |
| Landing | `db.land` | Immutable raw batch per `(source, sha256)`; the signed query string is never stored; the same file twice lands once |
| Contracts | `contracts/*.yml`, `contracts.py` | Columns, types, ranges, allowed values, uniqueness, percentile order, one reference year, no missing quarter; the MOM suppression marker `s` becomes NULL and is counted, not hidden (43 tests incl. 20 seeded faults) |
| Staging | `db.ensure_staging`, `runner._promote` | Tables generated from the contract; replaced atomically on promotion |
| Marts | `marts/*.sql` | Five marts; disjoint and cumulative age bands labelled so they are not added together; `mart_refresh` records time, rows and source batches |
| Runs | `runner.py` | Each source in its own transaction; a bad file is quarantined and the previous data keeps serving; outcome `success`, `partial` or `failed`; every check recorded (counts only) |
| Reporting | `python -m pipelines report`, `/admin/data/quality` | Stale sources flagged past 1.5 times their cadence; failed checks; quarantined batches |
| Public API | `/insights/labour-market`, `/insights/labour-market/{mart}` | Source, period, refresh time, licence attribution and a method note in every response; rate limited; no user data |
| Analysis | `pipelines/pipelines/analysis.py`, `docs/ANALYSIS.md` | Findings regenerate exactly from the marts and agree with an independent calculation from the raw files and with the Ministry's own reported figures |
| Scale | `python -m pipelines bench` | Synthetic only (see below) |

### Runbook

```bash
# one-off: create the role (set PIPELINE_DB_PASSWORD in .env, then run the existing provisioning script)
bash infra/scripts/provision-db-roles.sh
# refresh on the host (checks that at least 1 GB of memory is free, then runs the batch container and exits)
bash infra/scripts/run-pipeline.sh                      # all sources
bash infra/scripts/run-pipeline.sh --source mom_reentry_6m_quarterly_overall --force
# monthly, automatically: .github/workflows/data-refresh.yml (OIDC and Systems Manager, no SSH, no inbound port)
# local development, no network: python -m pipelines run --from-dir pipelines/tests/fixtures-named-by-source-key/
python -m pipelines report            # latest run, per-source freshness, failed checks
python -m pipelines analyse --write docs/ANALYSIS.md
python -m pipelines batches --limit 10   # recent batch ids, sources and statuses
python -m pipelines validate 42          # check one batch against its contract; changes nothing
python -m pipelines promote 42           # make batch 42 live only if every error-level check passes (a quarantined batch can be re-checked after a contract fix)
```

### Failure handling

| Situation | What happens |
|-----------|--------------|
| A file violates its contract | Batch marked `quarantined`, run outcome `partial` or `failed`, exit status 1; staging and marts untouched; the failing check names are visible to administrators |
| The same bad file again | Not landed twice; stays quarantined |
| A dataset is renamed, removed or returns HTML | Fetch error with a short reason code; that source is skipped, the others continue |
| The API rate limit is hit | Back-off 12 s, 24 s, 48 s, then a `rate_limited` error |
| The host is low on memory | `run-pipeline.sh` exits 3 before starting |
| Nothing changed upstream | `unchanged`: no new batch, no rows touched |

### Evidence (2026-12-18, real data, local PostgreSQL 16)

| Measure | Result |
|---------|--------|
| Live run against the real hosts (6 verified datasets) | `success`, 133.7 s (most of it deliberate pacing to the published API quota), peak memory 63.8 MiB |
| Rows | raw 1,909 rows in 6 batches; staging 1,909; analytics marts 523 + 106 + 742 + 318 + 114 |
| Checks | 81 recorded, 81 passed, 0 quarantined; the age and occupation files contain 13 suppressed values (`s`), correctly stored as NULL |
| Second live run straight after | all 6 sources `unchanged`, batch count and raw row count identical, 62.4 MiB |
| Checksums | the live downloads have the same SHA-256 as the earlier manual downloads used for the committed fixtures |
| Cross-check with the Ministry | the pipeline's figures equal the ones the Acting Minister gave Parliament: six-month re-entry 60.7% to 54.9%, and 51.8% to 41.9% for people in their 50s |
| Tests | 137 in `pipelines/tests`: 59 fetch, 43 contract, 21 end-to-end (including the CLI and report), 7 analysis, 7 benchmark; none uses the network (the 35 that use a database need PostgreSQL) |

**Scale benchmark (synthetic, not real data).** `python -m pipelines bench --rows 10000000` generated 10,000,000 synthetic wage rows inside
PostgreSQL, validated them with set-based SQL (0 faults in clean data), staged them with typed casts and built a 6,500-row mart in 91.7 s
(about 109,000 rows per second; generate 27.0 s, validate 46.2 s, stage 9.9 s, mart 8.6 s). The raw table took 986 MiB and staging 731 MiB;
the Python client peaked at 54.7 MiB because no rows pass through it. Limits: it was run on a 16 GB development machine, **not** on the
production t3.small, and it shows the design scales, not that the official tables (a few thousand rows) need it. The real run uses the
Python row validator, which holds a file in memory and is meant for files up to the 20 MiB fetch cap.

### First production run (2026-12-19)

The workflow `data-refresh.yml` ran on the production host through Systems Manager and promoted 6 sources (523, 106, 742, 318, 106 and 114 rows) and built the 5 marts. It took four fixes to get there, all in `docs/DECISIONS.md`: the pipeline role and password (D-07), the memory guard on the 2 GB host (D-06), the pipeline's Docker network (D-08) and not creating schemas that the migration owns (D-09). The host has about 675 MB free with the stack running, below the 1 GB target (SC-111).

### Known limits and next steps

- The Docker image (`pipelines/Dockerfile`) was built on 2026-12-19 (280 MB) and run with the compose hardening (read-only filesystem, no capabilities, no-new-privileges, 768 MB limit)
  against the live hosts: success, 6 batches promoted, 5 marts built, sampled memory about 53 MiB. The build needed the sandbox proxy's CA certificate, which is a property of that sandbox, not of the Dockerfile.
  It has not been built or run in CI or on the target VM.
- dbt is deliberately not used (owner decision D-05): the marts are plain SQL files run by the pipeline. Lineage is the
  table in this document plus `mart_refresh.source_batches`.
- Retrenchment counts and the unemployment rate were not found as open datasets (see `pipelines/sources.yml`); the marts use re-entry rates and
  the vacancy ratio. Eight further datasets (five wage breakdowns by industry, major group, establishment size, sex and age, plus 12-month re-entry by age, annual 6-month re-entry by age and job vacancy rate by occupation) were downloaded once on 2026-12-19 through the allowlisted fetcher; their ids, columns, row counts and checksums are recorded in `pipelines/sources.yml` with status `columns_verified_deferred`. They have no data contract or mart because no product feature reads them yet, and `run` never fetches them. To use one, write its contract in `pipelines/contracts/`, add a mart, change its status to `verified`, and add a fixture and tests.

Attribution notice required by the licence (shown on the insights page):
"Contains information from {dataset name} accessed on {date} from Ministry of Manpower via data.gov.sg, which is made available
under the terms of the Singapore Open Data Licence version 1.0 https://data.gov.sg/open-data-licence".
