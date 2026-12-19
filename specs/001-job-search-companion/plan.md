# Implementation Plan: Singapore Re-entry Companion and Labour-Market Data Platform

**Spec**: [spec.md](spec.md) | **Constitution**: v1.1.0 | **Date**: 2026-12-18

**Input**: Feature specification fully rewritten on 2026-12-18. The earlier plan's delivered work (tracker, fit check,
drafts, interview prep, routine, guidance, consent, export, lifecycle, retirement of aggregation) is the baseline and is
not re-planned.

## Summary

Add five capabilities on top of the delivered Companion: (1) rule-driven Retrenchment Rights Check and Support
Navigator, (2) an offline, allowlisted, validated labour-market data pipeline in three schemas with public insights and
an admin quality page, (3) append-only status history with personal insights, (4) an email-to-status classifier trained
offline and scored in pure Python at runtime, with a labelled dataset and evaluation report, (5) salary, offer and runway
tools backed by official wage percentiles and versioned CPF rates. A stretch red-flag check follows. Nothing new runs
always-on; heavy work is a batch container.

## Technical Context

**Language/Version**: Python 3.11+ (backend, pipeline, ML), TypeScript 5 on Node 20+ (frontend)

**Primary Dependencies (runtime, unchanged)**: FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, Celery, Redis client; Next.js 16,
React 19, Tailwind 4. **New runtime dependency**: one HTTP client, only in `pipelines/` (batch image), not in the web or
worker images. **New offline tooling (not in runtime images)**: dbt-core with the Postgres adapter (batch image), PyYAML
(contracts and rules; check existing lock), pandas and scikit-learn (ML environment only), pytest for all.

**Storage**: PostgreSQL 16 (new schemas `lake_raw`, `lake_staging`, `analytics`; new user-owned tables in `public`),
Redis 7 (unchanged), committed model artefact JSON.

**Testing**: pytest (ownership, validation, hostile text, golden rules, pipeline fixtures with no network, model parity,
migration count tests); frontend lint, type-check, build; CI adds `pipelines` tests and an ML-report regeneration job on
a fixture; Semgrep, Bandit, Gitleaks, Trivy, dependency scan unchanged.

**Target Platform**: Docker Compose on one AWS EC2 t3.small, Nginx; on-demand `pipeline` profile container.

**Performance Goals**: Rights Check and navigator under 300 ms p95; insights endpoints under 500 ms p95 on 10k events per
user; pipeline full run under 10 minutes; email analysis under 2 s for 20,000 characters.

**Constraints**: At least 1 GB host memory free (SC-111); no HTTP client in web, worker or maintenance code; no user content
used for ML; all rules verified before publish.

**Scale/Scope**: Student scale; about 6 new endpoint groups, about 10 new user-owned or system tables, 3 data schemas, 1
model, about 8 new frontend pages.

## Constitution Check (v1.1.0)

| Principle | Gate | Result |
|-----------|------|--------|
| I Security and Privacy | Ownership on new user-owned tables; pipeline role has no access to user tables; admin metrics never touch content; email bodies not stored | PASS (planned): `require_owned`, `jobapp_pipeline` role, R-16 test |
| II No Third-Party Scraping | Downloads only from the allowlisted official open-data hosts, by the offline pipeline, per registry, never from requests or user URLs | PASS: allowlist in `sources.yml`, refusal tests, constitution 1.1.0 |
| III Suggestions only | Email stage, red flags, insights are labelled suggestions; no auto status change | PASS: FR-071, FR-010 |
| IV Untrusted content | Emails and postings delimited, capped, inert | PASS: reuse `ai_gateway` envelope; 20 hostile samples |
| V Test-backed | Tests per endpoint, per rule, per pipeline step | PASS (planned) |
| VI Simplicity and reuse | No new always-on service; heavy libs only in batch/ML environments; justify additions | PASS with Complexity Tracking below |
| VII Data integrity and ML | Source registry, contracts, quarantine, reproducibility, model cards, baselines, no user-content training, verified rules | PASS (planned): FR-052 to FR-061, FR-090 to FR-097 |

## Complexity Tracking

| Addition | Why it is needed | Simpler alternative rejected |
|----------|------------------|------------------------------|
| `pipeline` batch container (compose profile, bounded 768 MiB, not always-on) with an HTTP client; marts are plain SQL files run by the pipeline (dbt-core was planned and **not adopted**: it could not be verified against a database in the development environment, so it is deferred) | Demonstrates and delivers reproducible ingestion, validation and transformation of official data | Running ETL in the web or worker image would add an HTTP client and numerics to the attack surface and memory budget |
| Database role `jobapp_pipeline` | Least privilege: writes only `lake_raw`, `lake_staging`, `analytics`; no read of user tables | Reusing the maintenance role would let a download-handling process read user data |
| New schemas in the existing database | Layering and lineage without a second database | A separate warehouse doubles backup, security and cost |
| Scheduled GitHub Actions workflow calling SSM to run the batch container | Monthly refresh with no inbound port and no new always-on service; reuses OIDC and SSM | Celery beat would put the fetch client in an always-on process |
| Offline ML environment (`ml/`, own lockfile) | Training with scikit-learn and pandas without touching production images | Shipping scikit-learn to production (R-07) |
| Pure-Python model scorer plus JSON artefact | Auditable, tiny, no heavy runtime libraries | Hosted ML endpoint (cost, data egress) |
| Validated YAML rule files (`backend/app/data/rules/`) | Entitlements and rates as verified, dated data (Principle VII) | Constants in code cannot show source or verified date |

Not added: Airflow, Dagster, Kafka, a feature store, MLflow server, a search engine, an LLM-only classifier.

## Decision Gates

| Gate | Question | Pass condition | Default if not passed |
|------|----------|----------------|-----------------------|
| D-01 | Which official datasets, hosts and licences? | T106 verifies each dataset id, licence, cadence and host and records it in `sources.yml` | Feature uses fewer datasets; hosts stay off the allowlist |
| D-02 | Per-user email forwarding address? | Region support verified, security review, cost approved, Complexity entry | Paste and upload only (shipped) |
| D-03 | Which rules are verified and published? | Owner verifies each rule against the official page (T107, T108) | Feature shows "check the official page" |
| D-04 | Is a real-data pilot possible? | At least 10 consenting people and a signed consent text | No pilot figures claimed (SC-112 unmet, documented) |

## Project Structure

### Documentation

```text
specs/001-job-search-companion/
├── spec.md  plan.md  research.md  data-model.md  quickstart.md  tasks.md
├── contracts/api.md
├── checklists/requirements.md  checklists/security-privacy.md
└── content/guide-drafts.md     # carried-forward guide content (unchanged)
```

### Source code (new and changed)

```text
pipelines/                          # batch image only
├── sources.yml                     # source registry and host allowlist (FR-052)
├── contracts/*.yml                 # one data contract per dataset (FR-055)
├── pipelines/                      # python package
│   ├── cli.py  fetch.py  land.py  validate.py  stage.py  publish.py
│   └── tests/  fixtures/           # no-network tests on committed fixtures
├── dbt/                            # models (staging, marts), tests, docs
└── Dockerfile  requirements.lock
ml/                                 # offline environment, never imported by the app
├── data/{synthetic,labelled}/ + DATASHEET.md + LABELLING_GUIDE.md
├── train_email_classifier.py  evaluate.py  export_model.py
├── reports/  model_cards/  requirements.lock
backend/
├── alembic/versions/0014_reentry_additive.py   # status events, rights, activity, email suggestions,
│                                               # pipeline metadata tables, schemas, roles/grants
├── app/api/       rights_check.py  support.py  insights.py  email_suggestions.py  benchmarks.py  admin_data.py
├── app/models/    status_event.py  rights.py  support.py  email_suggestion.py  rules.py  pipeline.py
├── app/schemas/   (one per router)
├── app/services/  rights_check.py  support_navigator.py  rules.py  insights.py  email_classifier.py
│                  email_analysis.py  benchmarks.py  cpf.py  runway.py  redflags.py
├── app/data/      rules/*.yml (reviewed, versioned)  models/email_classifier.v1.json
└── app/tests/     test_rights_check.py test_support_navigator.py test_rules.py test_insights.py
                   test_email_suggestions.py test_email_classifier_parity.py test_benchmarks.py
                   test_status_events_migration.py test_admin_data.py test_no_outbound.py (amended)
frontend/src/app/  rights/  support/  insights/  benchmarks/  board/ (email paste, no-reply badge)  admin/data/
infra/             compose profile `pipeline`, role grants, scheduled workflow .github/workflows/data-refresh.yml
docs/              DATA_PLATFORM.md  ML.md (hand-written; not generated)
```

**Structure Decision**: keep `backend/`, `frontend/`, `infra/`; add top-level `pipelines/` and `ml/` because they have
different dependencies, images and lifecycles from the web app. Neither is imported by the backend.

## Approved Guide Link Hosts (carried forward)

`mom.gov.sg`, `www.mom.gov.sg`, `stats.mom.gov.sg`, `cpf.gov.sg`, `www.cpf.gov.sg`, `iras.gov.sg`, `www.iras.gov.sg`,
`swda.gov.sg`, `www.swda.gov.sg`, `workforcesingapore.gov.sg`, `www.wsg.gov.sg`, `skillsfuture.gov.sg`,
`www.skillsfuture.gov.sg`, `singstat.gov.sg`, `www.singstat.gov.sg`, `tal.sg`, `www.tal.sg`, and, added by owner decision on
2026-12-18, `e2i.com.sg`, `www.e2i.com.sg`, `togetherforbetter.gov.sg`, `www.togetherforbetter.gov.sg`, plus (pending owner
confirmation, because the official Jobseeker Support pages live there) `jobseekersupport.mycareersfuture.gov.sg` and
`static.mycareersfuture.gov.sg`. `go.gov.sg` is not approved (redirect shortener). Rule records and guide topics may link only
to these. Adding the hosts to the guide-link allowlist in code is task T108a.

## Pipeline download allowlist (separate from guide links)

Defined only in `pipelines/sources.yml`. Verified 2026-12-18: `api-open.data.gov.sg` (dataset download API, paths under
`/v1/public/api/datasets/`) and `s3.ap-southeast-1.amazonaws.com` (the signed file URL returned by poll-download, allowed only
under the path prefix `/table-downloads-ingest.data.gov.sg/`). The MOM XLSX hosts are deliberately not listed (MOM terms of use;
no open licence found), so entries carry an optional path prefix and the fetch module checks it. Not part of the web, worker or
maintenance configuration.

## Delivery Phases

1. **Governance and baseline (blocks all)**: amend `test_no_outbound.py` for the pipeline module; verify datasets, hosts,
   licences and rules (D-01, D-03); keep the baseline test suite green.
2. **Foundations**: migration 0014 (additive): status events with backfill, rule records, user-owned tables, schemas and
   the `jobapp_pipeline` role; `rules` loader and validator.
3. **US1 Rights Check (MVP)**: rules, calculator, UI, golden tests.
4. **US2 Data platform**: fetch, land, validate, stage, marts, dbt, CLI, fixtures, insights API and page, admin quality page,
   scheduled workflow, synthetic scale benchmark.
5. **US3 Email classifier**: labelling guide and dataset, baseline rules, training and evaluation, model card, pure-Python
   scorer with parity test, endpoints, UI, hostile tests. Decision gate D-02 considered after.
6. **US4 Support Navigator and activity tracker**; **US5 Salary, offer, runway**.
7. **US6 Personal insights** and admin product metrics.
8. **Pilot and documentation**: pilot if D-04 passes; README, docs, results, polish; **US7 red-flag stretch** if time allows.

Each phase ships independently through the existing deploy pipeline. Phase 5 and 6 need phase 2; phases 4 and 6 (US5)
need phase 4.

## Risks

| Risk | Mitigation |
|------|------------|
| Dataset moves or schema changes | Contracts fail loudly; raw batches immutable; last good data stays live |
| A published rule is wrong | Verified-date gate, expiry, golden tests, neutral wording, owner review in PR |
| Model underperforms the target | Report honestly; ship suggestion-only; keep baseline; SC-104 fallback |
| Synthetic data flatters results | Separate synthetic and real metrics; datasheet states limits |
| Memory pressure on t3.small | Batch profile, 768 MiB cap, free-memory preflight, no new always-on service |
| Scope too large | Priority order; P6 and P7 can slip without breaking the story told in the README |
