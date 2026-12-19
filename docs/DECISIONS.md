# Decision records

Short records of decisions that shape the specification in `specs/001-job-search-companion/`. Newest first. "Proposed" means
the agent recorded a default and the owner has not yet confirmed it.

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
