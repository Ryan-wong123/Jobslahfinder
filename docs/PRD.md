# Product Requirements: Job Search Companion

Status: Draft, derived from `specs/001-job-search-companion/spec.md` (the authoritative spec). If this file and
the spec differ, the spec wins; update this file in the same change.

## 1. Product statement

People searching for work in Singapore juggle many postings across many sites, lose track of what they applied to,
rewrite the same cover letter and carry the stress of it. Job Search Companion does **not** find jobs for them and
does **not** scrape any website. It helps them manage, prepare for and cope with the search, using jobs they bring
themselves.

Retired model: the earlier "Secure AI-Assisted Job Aggregation and Application Support Platform" scraped
MyCareersFuture, JobsLah, FastJobs and JobStreet. FastJobs and JobStreet blocked automated access, JobsLah's
robots.txt disallowed generic bots and MyCareersFuture's terms restrict reproducing its content, so aggregation
could not be shown to be permitted. See constitution principle II.

## 2. Users

- **Job seeker** (primary): signed-in person in Singapore who finds jobs elsewhere.
- **Administrator**: manages user accounts, guidance content, audit logs and platform health. Never sees a user's
  private content.

## 3. Scope

### In scope (priority order)
1. **P1 Application tracker**: board with Saved, Applied, Interviewing, Offer, Rejected, Withdrawn; notes;
   interview dates; follow-up reminders (default 7 days after applying); duplicate warning.
2. **P2 Fit check**: compare the user's extracted resume profile with a pasted posting; matched skills, gaps,
   suggested resume edits; rank the user's own tracked jobs. **P2 Data carry-over**: existing saved jobs, cover
   letters and application history become applications and drafts.
3. **P3 Cover letters and short answers**: editable drafts, never auto-submitted.
4. **P4 Interview preparation**: likely questions, practice answers with feedback, general negotiation notes.
5. **P5 Routine and wellbeing**: weekly goal, streak, optional check-in, nudges the user can switch off.
6. **P6 Career guidance**: Singapore job-search guide (notice periods, CPF, work passes, salary norms) linking to
   official sources, plus existing roadmaps and salary trends.
7. **Carried forward**: registration, login, two-factor, password change and reset, profile, account deletion with
   re-authentication, resume upload and extraction, audit logging, admin user management, platform health.

### Out of scope
- Scraping, crawling, job aggregation, job discovery or recommendations from outside the user's own jobs.
- Auto-submitting anything to an external site; a native mobile app; paid plans.

## 4. Functional requirements

Requirements FR-001 to FR-034 and acceptance scenarios are in the spec; this table groups them.

| Area | Requirements |
|------|--------------|
| Applications and tracking | FR-001 to FR-007 |
| Fit check and ranking | FR-008 to FR-010 |
| Drafts | FR-011, FR-012 |
| Interview preparation | FR-013, FR-014 |
| Routine and wellbeing | FR-015 to FR-018, FR-037 (email reminders are opt-in) |
| Guidance | FR-019 to FR-021, FR-036 (review dates) |
| Accounts, privacy and safety | FR-022 to FR-029, FR-035 (AI consent), FR-038 (inactivity deletion) |
| Administration | FR-030 to FR-032 |
| Retirement and migration | FR-033, FR-034 |

## 5. Non-functional and security requirements

- **Security and privacy** (constitution I): backend-enforced authorization and ownership, strict validation,
  output encoding, audit logging, generic errors, least privilege, data minimisation, deletion on account removal
  (PDPA-aware).
- **No third-party scraping, no server fetch of user links** (II, IV; SC-005).
- **Drafts and suggestions only** (III): AI output labelled, editable, never submitted, never a guarantee.
- **Performance**: add a job in under 30 seconds (SC-001); fit check result within 20 seconds (SC-002).
- **Capacity**: runs on one small AWS VM with at least 1 GB memory free in normal use (SC-008).
- **Reliability**: reminders are idempotent and survive downtime (shown at next sign-in).
- **Accessibility and locale**: responsive layout; Singapore time by default.
- **Operations**: encrypted backups with restore tests; CI security scanning (Semgrep, Bandit, Gitleaks, Trivy,
  dependency scan).

## 6. Success criteria

SC-001 to SC-009 in the spec. Highlights: 100% denial and logging of cross-user access attempts (SC-004), zero
requests to user-supplied addresses (SC-005), 100% of existing users' data preserved (SC-006), hostile text never
executes (SC-007).

## 7. Risks and open questions

| Risk or question | Handling |
|------------------|----------|
| Users expect job discovery | Clear onboarding copy; guide links to official portals the user visits themselves |
| AI suggestions mislead | Labels, editability, deterministic fit layer, disclaimers |
| Data loss in migration | Additive migration first, verification gate, destructive step last, backup before deploy |
| Wellbeing content causes harm | Supportive wording, optional, link to official support resources; not medical advice |
| MyCareersFuture partner or open-data route | Owner decision later; not planned for v1 |
| Guide authorship | Decided: in-house summaries, owner review before publishing, review date shown, re-review every 12 months (FR-036) |
| Check-ins in backups | Decided: kept in encrypted backups; 14-day backup retention stated in the privacy notice (FR-029) |
| AI consent, email opt-in, inactivity | Decided: consent before first AI use (FR-035); reminder email opt-in (FR-037); 12-month inactivity warning then deletion after 30 days (FR-038) |

## 8. Release plan

Phases are in `specs/001-job-search-companion/tasks.md`: foundations, tracker (MVP), data carry-over, fit check,
drafts, interview prep, routine, guidance, retirement of aggregation, documentation and hardening.
