# Security, Privacy, Data and ML Checklist: Singapore Re-entry Companion

**Purpose**: Check the quality (completeness, clarity, consistency, measurability) of the security, PDPA privacy, data-pipeline and
machine-learning requirements before implementation of the new work.
**Created**: 2026-12-18 (replaces the 2026-12-06 checklist; its 50 items covered the delivered baseline and are in Git history)
**Feature**: [spec.md](../spec.md)

**Review ownership**: reviewer-owned (owner or peer). Every box below is intentionally **unchecked**: the author of the spec does not
tick them. `[x]` means the requirements-quality criterion was reviewed and satisfied; it does not mean implementation is done.

## Egress and the Download Allowlist

- [ ] CHK101 Is the allowlist defined as exact hosts in one place (`sources.yml`), with who may change it and how? [Clarity, FR-052, FR-053, Constitution Egress]
- [ ] CHK102 Are redirect, size, time, content-type, credential and user-agent controls each stated as testable requirements? [Measurability, FR-053]
- [ ] CHK103 Is it unambiguous that no web request, worker or maintenance process can trigger a download or contain an HTTP client? [Consistency, FR-096, SC-110]
- [ ] CHK104 Is the licence or terms check for every source a precondition recorded before first download? [Gap, FR-052, T106]
- [ ] CHK105 Is the failure behaviour for a moved, withdrawn or changed dataset specified (no partial load, last good data kept)? [Coverage, FR-056, Edge Cases]

## Rules as Data and User-Facing Claims

- [ ] CHK106 Does every rule-based output require an official source, verified date and expiry behaviour? [Completeness, FR-042, FR-047, FR-097]
- [ ] CHK107 Is wording that could imply legal violation or guaranteed entitlement prohibited and testable? [Clarity, FR-045]
- [ ] CHK108 Are the example values in the spec clearly marked unverified until T107 and T108? [Ambiguity, Assumptions]
- [ ] CHK109 Is it defined who may change a rule and that admins cannot change values at runtime? [Gap, FR-097, research R-09]
- [ ] CHK110 Is the disclaimer wording and placement defined for every rule-based screen? [Consistency, FR-042]

## Privacy and Data Minimisation

- [ ] CHK111 Are rights-check, activity-log and email-suggestion fields enumerated with maximum sizes and retention? [Completeness, data-model.md]
- [ ] CHK112 Is "raw email bodies are never stored" consistent with the stored excerpt, hash and sender domain, and justified for each? [Consistency, FR-069, FR-072]
- [ ] CHK113 Are admin visibility limits extended to every new user-owned entity and tested? [Coverage, FR-030, FR-031, FR-068]
- [ ] CHK114 Are export and deletion requirements stated for each new table, with a test per table? [Traceability, FR-039, SC-109]
- [ ] CHK115 Is small-cell suppression defined (threshold, which metrics, behaviour) for admin and public aggregates? [Measurability, FR-065, FR-068]
- [ ] CHK116 Is the PDPA position on email text pasted by a user (purpose, retention, third-party processing) stated in the privacy notice requirements? [Gap, FR-069]

## Untrusted Content

- [ ] CHK117 Are email text, .eml parsing, excerpts and candidate reasons all covered by the inert-text requirement, including in prompts? [Coverage, FR-073]
- [ ] CHK118 Is the .eml size, content-type, header and attachment handling specified well enough to test hostile files? [Clarity, FR-069, contracts]
- [ ] CHK119 Is the hostile sample corpus size and pass rule defined? [Measurability, SC-105]
- [ ] CHK120 Is there a requirement that email-derived text never becomes trusted instructions in an AI call? [Gap, Constitution IV]

## Authorization and Abuse Control

- [ ] CHK121 Does every new user-owned route require the ownership helper, a foreign-id 404 and an audit entry? [Completeness, FR-024, FR-095]
- [ ] CHK122 Is a candidate application id in a suggestion verified as the caller's, on creation and on confirm? [Gap, contracts]
- [ ] CHK123 Are rate limits specified for evaluate, analyze and public insights routes with behaviour on limit? [Measurability, contracts]
- [ ] CHK124 Are public insights routes confirmed to return no user-derived rows and to be cacheable without leaking state? [Coverage, FR-060]

## Data Pipeline Integrity

- [ ] CHK125 Are data contracts required for every dataset with named rules (types, ranges, ordering, uniqueness)? [Completeness, FR-055]
- [ ] CHK126 Is idempotency defined measurably (same input twice, zero duplicate rows, per layer)? [Measurability, FR-057, SC-102]
- [ ] CHK127 Is the pipeline database role limited to the three data schemas and unable to read user tables? [Gap, plan Complexity Tracking, data-model Roles]
- [ ] CHK128 Is the batch container memory cap and free-memory preflight a requirement, not just a plan note? [Consistency, FR-062, SC-111]
- [ ] CHK129 Is retention of raw batches defined? [Gap, data-model]

## Machine Learning Governance

- [ ] CHK130 Is it explicit that no user content trains, tunes or evaluates any model in this release, and what a future consent would require? [Clarity, FR-091, Constitution VII]
- [ ] CHK131 Are labelled-data sources, consent, redaction and licence requirements specified for real and public data? [Completeness, FR-075, FR-094]
- [ ] CHK132 Are baseline comparison, held-out test discipline (evaluate once) and negative-result reporting required? [Measurability, FR-092, SC-104]
- [ ] CHK133 Is the shipped threshold's selection method and the fallback when the target is missed defined? [Clarity, FR-077, SC-104]
- [ ] CHK134 Is synthetic-versus-real reporting required so synthetic data cannot inflate claims? [Gap, research R-08, FR-090]
- [ ] CHK135 Is model-artefact integrity (checksum, version, parity test) required? [Coverage, FR-076, T157]

## Dependencies, Assumptions and Open Items

- [ ] CHK136 Is the AI provider's retention and training terms check recorded (carried from the earlier checklist item CHK016, still open)? [Assumption, Spec Assumptions]
- [ ] CHK137 Is the email-forwarding decision gate D-02 stated with pass conditions and a safe default? [Clarity, plan Decision Gates]
- [ ] CHK138 Is the pilot gate D-04 stated, including that no pilot figure may be claimed without it? [Clarity, SC-112]
- [ ] CHK139 Are the unverified web-search facts (rule values, region support) each linked to a verification task? [Traceability, research R-02, R-13, T107, T108]

## Notes

- The earlier checklist's open item (provider retention and training terms) is carried forward as CHK136.
- Add findings inline under the item; leave unticked until the reviewer is satisfied.
