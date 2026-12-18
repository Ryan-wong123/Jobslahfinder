# Decision records

Short records of decisions that shape the specification in `specs/001-job-search-companion/`. Newest first. "Proposed" means
the agent recorded a default and the owner has not yet confirmed it.

## D-04 Real-data pilot (2026-12-18) - OPEN, owner decision needed

**Question**: will you run a 2-week pilot with at least 10 consenting people to measure the email suggestions (SC-112)?
**Default if not decided**: no pilot is run and no pilot figures are claimed anywhere. **Needs from the owner**: yes or no, a
rough list of who could take part, and agreement to a written consent text (drafted under T190 when the answer is yes).

## D-02 Per-user email forwarding address (2026-12-18) - PROPOSED default

**Decision (proposed)**: ship paste and `.eml` upload only. Do not build a forwarding address unless the gate passes.
**Gate**: AWS SES inbound receiving must be confirmed for a region acceptable under the PDPA (not verified; `ap-southeast-1`
support was not checked), plus cost, a security review and a Complexity Tracking entry. **Rejected**: mailbox OAuth (Gmail or
Outlook), because of restricted scopes and the privacy burden. Revisit after the pilot or if users ask.

## D-01 and D-03 Source and rule verification (2026-12-18) - IN PROGRESS

Official pages were read on 2026-12-18 and written to draft files; nothing is verified until the owner confirms it.

| Item | State | Where |
|------|-------|-------|
| Retrenchment rules (MOM, TADM) | Read from official pages; all nine rules quoted; partial-year handling is NOT in the source | `backend/app/data/rules/retrenchment.yml` |
| Jobseeker Support eligibility and payout | Read from the SWDA page; **points table not found** (behind `go.gov.sg`) | `backend/app/data/rules/schemes.yml` |
| Level-Up, Mid-Career Pathways, Career Conversion | Read from `togetherforbetter.gov.sg` (not an approved host); confirm on official pages | `schemes.yml` |
| GRIT, Career Health SG | Not read yet | `schemes.yml` (`unread`) |
| CPF rates 2026 | Read from the CPF Board page (published 2026-05-21); table expires 2026-12-31 | `backend/app/data/rules/cpf.yml` |
| CPF rates 2027 and the wage ceiling | **Not read from an official page**; secondary sources only | `cpf.yml` |
| MOM occupational wage tables | Landing page read; file links, licence and data.gov.sg id not verified | `pipelines/sources.yml` |
| Public ML datasets | Licences not verified; Enron rejected | `ml/data/DATASHEET.md` |

**Link hosts** (plan, "Approved Guide Link Hosts"): `swda.gov.sg` and `mom.gov.sg` are already approved and carry most of the
above. Proposed additions for the owner to approve: `e2i.com.sg` (e2i activity guidance), and consider
`togetherforbetter.gov.sg` (government mid-career support summary). Proposed **not** to add `go.gov.sg` (a link shortener that
only redirects; link to the SWDA page instead).

## Spec corrections found while reading the official pages (2026-12-18)

- The 2-year service rule is stated by MOM: under 2 years, benefit is not expected but an ex-gratia payment is possible.
- If a salary cut came shortly before the retrenchment, the pre-cut salary is the basis for the benefit.
- No CPF is payable on retrenchment benefit.
- The TADM six-month window applies to benefit provided for in the contract or collective agreement; where nothing is provided,
  the benefit is a matter of negotiation, so the Rights Check must not imply a TADM claim for the advisory norm alone.
- CPF contribution rates for the above-55 bands change on 2027-01-01, which is 14 days after this record: CPF-dependent features
  must degrade to "not available" on that date unless the 2027 rows are verified first.
