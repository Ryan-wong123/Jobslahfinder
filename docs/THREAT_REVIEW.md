# Threat review of the new surfaces (T195, agent self-review, 2026-12-18)

Self-review by the agent that wrote the code; it is **not** independent review. `checklists/security-privacy.md` stays unticked for the owner.
Tools run: Bandit (medium and above) over `backend/app` and `pipelines/pipelines`; automated egress scan (`test_no_outbound.py`); the tests named below. Semgrep, Gitleaks and Trivy run only in CI and were not run here.

| Surface | Threat | Control found in code | Evidence |
|---------|--------|----------------------|----------|
| Pipeline fetch (`pipelines/fetch.py`) | SSRF, redirect to an internal or unlisted host, huge download, credential leak | Exact-host allowlist checked before every request and every redirect hop (redirects followed by hand, capped), https only, no credentials or odd ports, size cap and content-type check, timeout, query string stripped when recorded; dataset API file URL re-checked | 59 fetch tests; `test_no_outbound.py` (no HTTP client in web, worker or maintenance code) |
| Pipeline data | Malformed or malicious CSV, poisoned values, duplicate loads | Data contracts, quarantine of failing batches, sha256 idempotency, parameterised loads; pipeline role is separate and least privilege (`provision-db-roles.sh`) | 43 contract tests, 21 end-to-end tests |
| Email paste and `.eml` upload | Oversize input, MIME bombs, HTML or script injection, prompt injection, data retention | 20,000-character and 1 MB caps, at most 40 MIME parts, attachments discarded unread, HTML reduced to text by a stdlib parser, no remote content loaded, raw text never stored (200-character excerpt only), model is pure arithmetic so there is no instruction to inject into, suggestions never change an application | `test_email_suggestions.py` (75), 20 hostile emails stay inert |
| Rules loading (`services/rules.py`) | Tampered or stale rule file changing legal or money output | Rules ship in the image (not user input); loader requires verified-by, verified-on, an approved source host and validity dates; otherwise "unavailable" | `test_rules.py`; unverified and expired cases in Support and Rights tests |
| Benchmarks and runway | Over-trust of an estimate, input abuse | No AI; bounded integers; estimates labelled with assumptions and sources; PR and work-pass cases refuse rather than approximate | `test_benchmarks.py` |
| Personal insights and admin metrics | Leaking one user's data to another or to an admin | Every query filtered by user id; admin metrics use only counts grouped by enumerated columns, small groups and complements hidden | `test_insights.py` (other user sees nothing), `test_product_metrics.py` (column scan) |
| Posting check (`services/redflags.py`) | Regex denial of service, hostile text echoed, over-trust | Patterns use bounded gaps, input capped at 20,000 characters, a timing test on pathological text; only the matched phrase (max 120 characters) is returned and rendered as text; nothing stored or logged; no model or network; output never says safe or legitimate | `test_redflags.py` |

## Findings

1. **Fixed 2026-12-19**: `backend/app/services/resumes.py` parsed DOCX `document.xml` with the standard-library XML parser (Bandit B314). It now uses `defusedxml` (pinned in `pyproject.toml` and both lock files), which refuses entity expansion, external entities and DTDs. Tests feed a billion-laughs payload and an external-entity payload and expect refusal; an ordinary document still extracts. Bandit no longer reports B314.
2. `services/labour_market.py:118,143` build SQL with an f-string (Bandit B608, low confidence). The interpolated names come from a fixed internal table of mart names and the route accepts only a `Literal` of four values, so no user text reaches the query; left as is and covered by a validation test.
3. `config.py` bind-all-interfaces findings are container defaults behind Nginx (pre-existing).
4. Not verified: the pipeline Docker image was not built (no Docker daemon in this environment), and `test-database-security.py` could not run for the same reason.
