# Specification Quality Checklist: Singapore Re-entry Companion and Labour-Market Data Platform

**Purpose**: Validate the rewritten specification before implementation of the new work
**Created**: 2026-12-18 (replaces the 2026-12-06 checklist)
**Feature**: [spec.md](../spec.md)

**Marker semantics**: `[x]` means the requirements-quality criterion was reviewed and satisfied. It does not mean implementation is complete.

## Content Quality

- [x] Focused on user value and a real, evidenced problem (spec "Why this product exists", research R-01)
- [x] Primary and secondary users named; Singapore-only scope stated
- [x] All mandatory sections completed (stories, edge cases, requirements, success criteria, assumptions)
- [x] Out of scope stated explicitly, including the deferred reply-time transparency feature

## Requirement Completeness

- [x] No `[NEEDS CLARIFICATION]` markers remain; unknowns are decision gates D-01 to D-04 with defaults (plan)
- [x] Requirements are testable; each user story has an independent test and acceptance scenarios
- [x] Success criteria are measurable and stated before measurement; fallback behaviour defined for SC-104
- [x] Carried-forward requirement IDs are preserved; new IDs start at FR-040 with no collisions (FR-079, FR-080 unused by design)
- [x] Edge cases cover data-source failure, rule expiry, hostile text, duplicates and missing consent
- [x] Assumptions state which numbers are unverified examples (rule values) and which need owner verification (T106 to T108)

## Honesty and Governance

- [x] No claim of "large data" about the official tables; scale shown by labelled synthetic benchmark (Assumptions, T144)
- [x] No user content used for ML; consent flow for that is out of scope (FR-091)
- [x] Model comparisons require baselines and reporting of negative results (FR-092, SC-104)
- [x] US vendor survey figures are excluded from user-facing claims (spec preamble, R-01)
- [x] Rules need an official source and a verified date or the feature degrades (FR-047, FR-097, Principle VII)

## Consistency With Governing Documents

- [x] Constitution 1.1.0 allows the download allowlist; Principle II, VI, VII and Egress updated in the same change
- [x] Admin visibility limits (FR-030, FR-031) extended to email text and rights-check inputs
- [x] Complexity Tracking in the plan justifies every addition; no always-on service added
- [x] Tasks reference requirement and success-criterion IDs; open tasks are unchecked

## Notes

- Consistency pass on 2026-12-18 (manual): every FR-0xx cited in tasks exists in the spec; every contract route maps to a story; every
  new table in data-model.md is covered by export, deletion and ownership tasks (T115). `speckit-analyze` has not been run
  (T196).
- Owner review still needed for: the P-order of stories, the decision to keep the directory name `001-job-search-companion`, the
  scope of the initial rule set (FR-048), and whether `e2i.com.sg` and `go.gov.sg` join the approved link hosts (T108).
- Several rule values in the spec (for example the 2-week to 1-month norm, the 5-working-day notification, the 6-month TADM
  window) come from a web search on 2026-12-18 and are **unverified** until T107.
