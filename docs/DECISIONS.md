# Decision records

Short records of decisions that shape the specification in `specs/001-job-search-companion/`. Newest first. "Proposed" means
the agent recorded a default and the owner has not yet confirmed it.

## D-10 Memory headroom on the t3.small (2026-12-19) - DECIDED by the owner: options A and B

**Measured** (read-only host report): 1,905 MB total, 1,207 MB used, 698 MB available (target for SC-111: 1 GB); a 2 GB swap file exists with 188 MB used; no out-of-memory kills in 14 days. The biggest users were five Celery processes (worker with two children, beat, maintenance, about 590 MB RSS), dockerd 139, uvicorn 137, next-server 88, and idle host services (multipathd 26 and others).
**Option A (software tuning)**: worker concurrency 2 to 1 with `--max-memory-per-child=262144` (a child is replaced after a task that grows past 256 MB), and `MALLOC_ARENA_MAX=2` for the Python containers. Effect: background jobs such as resume extraction run one at a time.
**Option B (structural)**: (1) the scheduler (celery beat) now runs inside the maintenance worker (`-B`, solo pool) instead of as its own container, saving about 100 MB. This gives up the separate `beat` container's isolation, so the scheduler process now holds the maintenance worker's credentials (it only enqueues tasks); liveness is kept by extending the maintenance health check to require both a worker ping and a recent scheduler dispatch (the heartbeat file is now written for the maintenance role too). (2) A one-time workflow stops, disables and masks idle host services (multipathd, ModemManager, udisks2, fwupd), reversible with `systemctl unmask` and `enable --now`.
**Honest expectation**: these save roughly 250 to 300 MB, which gets the host to about 1 GB available but may fall just short; the report is re-run afterwards and the result recorded in SC-111. A bigger instance remains the way to meet the target with margin.
**Result (measured on the host after the deploy and the trim, 2026-12-19)**: MemAvailable **698 MB to about 898 MB** (+200 MB; `free -m` available 877 MB). Containers now use about 500 MB (worker 142 MiB with one child, maintenance 146 MiB with the scheduler, backend 116, frontend 56, postgres 30); dockerd 145 MB and uvicorn 137 MB are the next largest. The beat container is gone and the embedded scheduler dispatches every 30 seconds with no errors; the maintenance container reports Healthy. The trim stopped and masked multipathd, ModemManager, udisks2 and fwupd; docker, ssh, chrony and the Systems Manager agent stayed active (it freed only about 10 MB, since those services were mostly idle). Swap: 2 GB present, 181 MB used, no out-of-memory kills.
**SC-111 is still not met**: about 125 MB short of 1 GB available. What is left would need a larger instance (a t3.medium has 4 GB) or giving up more, for example running the worker and maintenance consumers in one process (which removes a deliberate privilege separation) or serving the frontend differently. Not done.
**Follow-ups**: `docs/deploymentarchitecture.md` still lists the `beat` container and is hand-maintained; update it yourself. The one-time trim workflow and its script were deleted after use (pull request #148 and this one keep them in history); to reverse the trim on the host run `sudo systemctl unmask <unit> && sudo systemctl enable --now <unit>`.

## D-07 One-time pipeline role provisioning through Systems Manager (2026-12-19) - DONE and removed

**Situation**: the first data refresh stopped with `PIPELINE_DATABASE_URL is not set`: the production `.env` had no pipeline password, so the `jobapp_pipeline` role did not exist.
**What was done (owner approved)**: a manual-only workflow ran a script on the host through Systems Manager (the same OIDC role and mechanism as deploy and data refresh). It backed up `.env`, generated the password **on the server** (never printed; output masked), wrote `PIPELINE_DATABASE_URL`, recreated only the postgres container (data volume kept), ran `provision-db-roles.sh` and checked that the role signs in, can create in `lake_raw` and cannot read `public.users`. It succeeded on 2026-12-19 (run 50515046612); an earlier attempt failed harmlessly because the temporary script was not readable by the remote user (fixed in #141).
**Removed**: the workflow, `infra/scripts/ssm-provision-pipeline.sh` and its test were deleted afterwards so no privileged one-off automation stays in the repository. They remain in Git history (pull requests #140 and #141). `.env.bak-pipeline-<timestamp>` remains on the host; delete it when you are satisfied, because it holds the older production settings.

## D-08 Pipeline network in production (2026-12-19)

The first live refresh, after the role existed, failed with `failed to resolve host 'postgres'`: `docker-compose.prod.yml` assigns networks per service and had no entry for the pipeline, so it stayed on the legacy `internal` network where postgres is not attached. Fixed by giving the pipeline the `data` (database) and `outbound` (open-data hosts) networks, like the worker; its hardening is unchanged (read-only, no capabilities, 768 MB). A test now checks the entry.

## D-09 Pipeline does not create existing schemas (2026-12-19)

After the network fix, the live refresh reached the database and failed with `permission denied for database jobapp`: `ensure_schema` ran `CREATE SCHEMA IF NOT EXISTS lake_raw`, and PostgreSQL checks the CREATE privilege on the database (and table ownership for indexes) before looking at `IF NOT EXISTS`. The pipeline role correctly has neither, because migration `0014a` owns those objects. `ensure_schema` now first checks that the schemas, metadata tables and index exist and executes nothing when they do. A test reproduces the exact production error with a limited role and then runs the whole pipeline as that role.

## D-06 Pipeline memory guard lowered to 512 MB (2026-12-19) - DECIDED by the owner

**Evidence**: the first data refresh on the production t3.small was refused by the batch's own check: `673 MB available, at least 1024 MB must stay free`. With the whole stack running the host has about 673 MB free, so the original 1 GB guard could never pass, and SC-111 (at least 1 GB free in normal use) is **not met on the real host**.
**Decision (owner)**: lower the guard for the pipeline to 512 MB (a workflow input, `min_free_mb`, default 512, allowed 256 to 4096; the script default is also 512). The measured pipeline container peak was about 53 MiB in a sandbox run and compose caps it at 768 MB, so a run should not exhaust the host, but that has not been measured on the host itself.
**Not resolved**: SC-111 still fails. Options noted for later: tighten container limits, a larger instance, or swap. Record `free -m` and `docker stats` during a real run.

## D-05 dbt (2026-12-19) - DECIDED: skip

**Decision (owner)**: do not adopt dbt. Transformations stay as plain SQL marts run by `pipelines/runner.py`, tested by the pipeline suite and data contracts.

## D-04 Real-data pilot (2026-12-18) - DECIDED: yes

**Decision (owner, 2026-12-18)**: run a 2-week pilot with at least 10 consenting people to measure the email suggestions
(SC-112). **Still needed from the owner**: who will take part, and agreement to the written consent text drafted under T190. If
fewer than 10 consent, report the real number and claim nothing beyond it.

## D-02 Per-user email forwarding address (2026-12-18) - DECIDED by the owner

**Decision (owner confirmed 2026-12-18)**: ship paste and `.eml` upload only. Do not build a forwarding address unless the gate passes.
**Gate**: AWS SES inbound receiving must be confirmed for a region acceptable under the PDPA (not verified; `ap-southeast-1`
support was not checked), plus cost, a security review and a Complexity Tracking entry. **Rejected**: mailbox OAuth (Gmail or
Outlook), because of restricted scopes and the privacy burden. Revisit after the pilot or if users ask.

## D-01 and D-03 Source and rule verification (2026-12-18) - IN PROGRESS

Official pages were read on 2026-12-18. Owner decisions the same day: retrenchment rules confirmed as written (partial years
pro-rated by month, labelled an estimate); the agent verifies schemes, CPF and dataset sources on the owner's instruction;
`e2i.com.sg` and `togetherforbetter.gov.sg` approved as link hosts; ingest both the MOM XLSX and the data.gov.sg CSV copy.

| Item | State | Where |
|------|-------|-------|
| Retrenchment rules (MOM, TADM) | **Verified** (owner confirmed) | `backend/app/data/rules/retrenchment.yml` |
| Jobseeker Support eligibility, payout schedule, documents | **Verified** (SWDA, MyCareersFuture scheme site, MOM Annex A) | `schemes.yml` |
| Jobseeker Support points table | **Verified** from the official List of Activities PDF version 8 (re-read in full 2026-12-19): the earlier coaching inconsistency is resolved (4 points, max 4), and the volunteer and interview activities state no maximum | `schemes.yml` |
| GRIT eligibility | **Verified** (SWDA page published 2026-11-17) | `schemes.yml` |
| Level-Up, Mid-Career Pathways, Career Conversion | **Verified from `togetherforbetter.gov.sg`**, page last updated 2025-06-30 (may be stale) | `schemes.yml` |
| Career Health SG | No dedicated eligibility page found; pointer only (`confirm_with_agency`) | `schemes.yml` |
| CPF rates 2026 and 2027, Ordinary Wage ceiling | **Verified** from CPF Board pages (2027 table starts 2027-01-01) | `backend/app/data/rules/cpf.yml` |
| Open Data Licence and data.gov.sg API | **Verified** (licence page, developer guide) | `pipelines/sources.yml` |
| Dataset ids, file links, storage host | **Pending**: the environment blocks data.gov.sg and stats.mom.gov.sg | `pipelines/sources.yml` |
| Retrenchment, re-entry and vacancy datasets | Not located yet | `pipelines/sources.yml` |
| Public ML datasets | Licences not verified; Enron rejected | `ml/data/DATASHEET.md` |

**Link hosts** (plan, "Approved Guide Link Hosts"): `swda.gov.sg` and `mom.gov.sg` are already approved and carry most of the
above. Added by the owner on 2026-12-18: `e2i.com.sg` and `togetherforbetter.gov.sg`. Also added because the official scheme pages are
there: `jobseekersupport.mycareersfuture.gov.sg` and `static.mycareersfuture.gov.sg` (flagged for the owner to confirm, since
only the first two were explicitly approved). **Not added**: `go.gov.sg` (a link shortener that only redirects; link to the
SWDA page instead).

## Spec corrections found while reading the official pages (2026-12-18)

- The 2-year service rule is stated by MOM: under 2 years, benefit is not expected but an ex-gratia payment is possible.
- If a salary cut came shortly before the retrenchment, the pre-cut salary is the basis for the benefit.
- No CPF is payable on retrenchment benefit.
- The TADM six-month window applies to benefit provided for in the contract or collective agreement; where nothing is provided,
  the benefit is a matter of negotiation, so the Rights Check must not imply a TADM claim for the advisory norm alone.
- CPF contribution rates for the above-55 bands change on 2027-01-01; both tables are now verified and selected by date, so the
  estimator keeps working across the change.
