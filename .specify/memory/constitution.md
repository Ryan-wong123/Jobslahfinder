# Job Search Companion Constitution

## Core Principles

### I. Security and Privacy First (NON-NEGOTIABLE)
Every feature MUST be built with authentication, authorization, validation, encoding and audit
logging in mind. Concretely:
- Authorization MUST be enforced in the backend, never by hiding frontend routes. Every
  user-owned resource MUST pass an ownership check; admin routes MUST require the `ADMIN` role.
- All request bodies, query and path parameters, uploaded files and AI inputs MUST be validated
  with schemas, enum allowlists, length limits and pagination limits.
- Security-relevant events MUST be audit logged (timestamp, user, event, target, outcome, safe
  details). Passwords, tokens, API keys, session or reset secrets, full resume contents and full
  AI prompts MUST NEVER be logged.
- User-facing errors MUST be generic. Stack traces, SQL errors, file paths and configuration
  values MUST NOT be exposed.
- Database access MUST use the ORM or parameterized queries and least-privilege credentials.
- Personal data MUST be minimised (collect and send only what a task needs) and MUST be deleted
  when the user deletes their account, consistent with Singapore's PDPA.

Rationale: the product holds resumes, job-search activity and wellbeing notes. A breach harms
real people, and this principle outranks every convenience.

### II. No Third-Party Scraping
The product MUST NOT scrape or crawl other websites. Job content MUST enter the system only
when (a) the user supplies it (pasted text, a link kept as a plain reference, or manual entry),
or (b) it comes from an API or data feed whose terms explicitly permit that use. The product
MUST respect robots.txt and terms of use and MUST NOT evade bot protection or CAPTCHAs.

Rationale: FastJobs and JobStreet blocked automated access, JobsLah's robots.txt disallowed
generic bots, and MyCareersFuture's terms restrict reproducing its content without written
permission. The aggregation model could not be shown to be permitted, so it is retired.

### III. Drafts and Suggestions Only
AI output (fit checks, cover letters, answers, interview preparation) MUST be labelled as a
suggestion, MUST be editable by the user, MUST NOT be submitted to any external platform
automatically, and MUST NOT be presented as a guarantee of any outcome.

Rationale: users act on this output in high-stakes moments. The product advises; the user
decides.

### IV. Untrusted Content Everywhere
Pasted job text, resume text, profile fields and AI output MUST be treated as untrusted.
They MUST be sanitised or encoded before display, delimited clearly from trusted instructions
in any prompt, size-capped, and limited to the minimum data needed for the task. The server
MUST NOT fetch a user-supplied URL (no server-side requests to user-controlled addresses).

Rationale: stored XSS, prompt injection and SSRF all start with trusting text a user pasted.

### V. Test-Backed Changes
Every new endpoint MUST have validation, authorization and ownership tests covering success
and failure. A task MAY be marked complete only after code, tests and required documentation
are done and the tests have been run and pass.

Rationale: the app guards sensitive data, and unverified "done" is how access-control bugs ship.

### VI. Simplicity and Reuse within a Small Budget
New work MUST reuse the existing stack and features (accounts, resume extraction, cover letters,
roadmaps, salary trends, audit logging) before adding anything new. The system MUST remain
deployable on one small AWS VM with Docker Compose and Nginx. Removing code or services MUST
be preferred over adding them, and each new service or dependency MUST be justified in the plan.

Rationale: a student-scale budget and a 2 GB host leave no room for avoidable complexity.

## Technology and Operational Constraints

- **Stack**: Next.js 16, React 19, TypeScript, Tailwind CSS 4 (frontend); FastAPI on Python
  3.11 or newer (backend); PostgreSQL 16; Redis 7; Celery for background work; Nginx reverse
  proxy; Docker Compose on a single AWS EC2 instance.
- **Secrets**: MUST live only in environment variables or protected deployment secrets and MUST
  NOT be committed. Debug mode MUST be off in production. Production traffic MUST use HTTPS.
- **Backups**: database and resume storage MUST be backed up encrypted and a restore MUST be
  tested periodically.
- **Pipeline**: CI MUST run backend tests, frontend lint and build, Semgrep and Bandit,
  Gitleaks, Trivy and dependency scanning, and MUST fail on failing tests, committed secrets
  or severe vulnerabilities.
- **Egress**: any outbound request from the server MUST go to an allowlisted, documented
  service (for example the AI provider or the mail provider), never to user-supplied URLs.

## Development Workflow and Quality Gates

- Work follows the Spec Kit flow: constitution, specify, plan, tasks, implement.
- Changes MUST be small, focused and made on a branch; `main` is deployed.
- CI MUST pass before merge, and every pull request MUST state how it complies with this
  constitution (or justify a documented exception in the plan's Complexity Tracking).
- `docs/deploymentarchitecture.md` is maintained by hand and MUST NOT be regenerated by
  Spec Kit tooling.
- Documentation (`README.md`, `AGENTS.md`, `docs/`) MUST be updated in the same change that
  alters behaviour or architecture.

## Governance

This constitution outranks all other project documents. An amendment MUST include a written
reason, a version bump under semantic versioning (MAJOR for removing or redefining a
principle, MINOR for adding a principle or materially expanding guidance, PATCH for
clarifications), and an update to any plan or task that it invalidates. Every pull request and
review MUST verify compliance. Complexity that violates a principle MUST be justified in the
plan's Complexity Tracking table or removed. Runtime guidance for contributors and coding
agents lives in `AGENTS.md`.

**Version**: 1.0.0 | **Ratified**: 2026-12-06 | **Last Amended**: 2026-12-06
