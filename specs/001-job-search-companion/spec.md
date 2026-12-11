# Feature Specification: Job Search Companion

**Feature Branch**: `001-job-search-companion` (spec directory name; the work is carried on the `pivot-spec-kit` git branch)

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "Revamp the website into a Job Search Companion that does not scrape any third-party site. Users bring their own jobs and the site makes the job search easier, less stressful and more effective."

## Clarifications

### Session 2026-12-06

- Q: Should users consent before their pasted job text or resume details are sent to the outside AI service? → A: Yes. One-time consent at first AI use, stored per user and withdrawable in settings; AI features stay off until the user agrees.
- Q: Should wellbeing check-ins be kept out of backups? → A: No. They stay in the normal encrypted backups, and the privacy notice states the backup retention period after which a deleted account's data is gone from backups.
- Q: Who writes the Singapore job-search guide before publishing? → A: In-house original summaries linking to official sources; each topic shows a last-reviewed date and a "general information, not legal or financial advice" notice; the owner reviews every topic before it is published and at least yearly after.
- Q: Should follow-up reminder emails be on by default? → A: No. In-app reminders are always on; email is opt-in, offered with a tick box the first time the user marks a job Applied, and changeable in settings.
- Q: How long are applications and notes kept if the user stops signing in? → A: 12 months without a sign-in triggers a warning email; the account and all its data are deleted 30 days later if there is still no sign-in.

## User Scenarios & Testing *(mandatory)*

People searching for work in Singapore juggle many postings across many sites, lose track of what they
applied to, write the same cover letter repeatedly, and feel the stress of it. This product does not find
jobs for them. It helps them **manage, prepare for and cope with** the search, using jobs they bring
themselves.

### User Story 1 - Track every application in one place (Priority: P1)

A signed-in job seeker adds a job they found elsewhere (by pasting the posting text, keeping the link as a
reference, or typing the details) and moves it through a board: Saved, Applied, Interviewing, Offer,
Rejected, Withdrawn. They add notes, an interview date, and get a follow-up reminder.

**Why this priority**: It is the smallest slice that delivers value alone and every other story builds on a
tracked job. It also reuses the most existing capability.

**Independent Test**: Sign in, add two jobs, move one to Applied, attach a note, set an interview date, and
confirm the board, reminder and duplicate warning behave correctly with no other feature enabled.

**Acceptance Scenarios**:

1. **Given** a signed-in user, **When** they add a job with a title, company and optional pasted text and link,
   **Then** it appears in the Saved column and only that user can see it.
2. **Given** a job in Saved, **When** the user marks it Applied on a date, **Then** a follow-up reminder is
   scheduled for 7 days later unless the user chose another date.
3. **Given** the user already tracks a job with the same link or the same title and company, **When** they add
   it again, **Then** they are warned and can open the existing entry instead of creating a duplicate.
4. **Given** a job whose pasted text contains markup or script, **When** it is displayed anywhere, **Then**
   it is shown as plain text and nothing in it executes.
5. **Given** a user, **When** they try to open another user's application, **Then** access is denied and the
   attempt is recorded.

---

### User Story 2 - See how well my resume fits a job (Priority: P2)

For any tracked job with posting text, the user runs a fit check against their own extracted resume profile.
They see matched skills, missing skills, and concrete suggestions to improve their resume for that job. They
can also rank all their tracked jobs by fit to decide where to spend effort.

**Why this priority**: It turns the tracker from a list into a decision aid and reuses resume extraction.

**Independent Test**: With a resume profile and a job containing text, run a fit check and confirm matched
skills, gaps and suggestions appear, labelled as suggestions, and that ranking orders the user's jobs.

**Acceptance Scenarios**:

1. **Given** a user with an extracted profile and a job with text, **When** they run a fit check, **Then** they
   see matched skills, gaps and suggested edits, clearly marked as suggestions.
2. **Given** a user with no resume profile, **When** they open a fit check, **Then** they are guided to upload a
   resume first and no result is invented.
3. **Given** several tracked jobs with text, **When** the user ranks them, **Then** only their own jobs are
   ordered by fit and jobs without text are listed separately.

---

### User Story 3 - Get tailored cover letters and short answers (Priority: P3)

For a tracked job, the user generates a cover letter draft and drafts for short application questions
("Why do you want this role?"). They edit freely and copy the result. Nothing is ever sent for them.

**Why this priority**: High everyday value; extends the existing cover letter feature to tracked jobs.

**Independent Test**: Generate a letter and a short answer for a tracked job, edit both, and confirm nothing
is sent anywhere and the edits persist.

**Acceptance Scenarios**:

1. **Given** a tracked job and a resume profile, **When** the user requests a draft, **Then** an editable draft
   labelled as a suggestion is created and linked to that job.
2. **Given** a saved draft, **When** the user edits and saves it, **Then** the edited text is kept and the
   original generation is not silently overwritten without the user saving.
3. **Given** any draft, **When** the user finishes, **Then** there is no control that submits it to an
   external site.

---

### User Story 4 - Prepare for interviews (Priority: P4)

For a job in Interviewing (or any tracked job with text), the user gets likely interview questions, writes
practice answers and receives constructive feedback, and gets salary-negotiation notes for the role.

**Why this priority**: Directly improves outcomes at the highest-stakes stage; builds on existing interview
question content.

**Independent Test**: Request questions for a job, submit a practice answer, and receive feedback labelled as
a suggestion.

**Acceptance Scenarios**:

1. **Given** a tracked job with text, **When** the user requests preparation, **Then** they receive a bounded
   list of likely questions for that role.
2. **Given** a practice answer, **When** the user submits it, **Then** they receive feedback and can revise
   and resubmit.
3. **Given** the same job, **When** the user opens negotiation notes, **Then** the notes are general guidance
   and do not state a specific salary as fact.

---

### User Story 5 - Keep a healthy search routine (Priority: P5)

The user sets a weekly application goal, sees progress and a streak, and can record a short optional check-in
about how the search feels. Gentle nudges encourage steady progress and can be switched off at any time.

**Why this priority**: Serves the stress and motivation side of job hunting; valuable but not required for the
core workflow.

**Independent Test**: Set a goal, log applications, see progress and streak change, record a check-in, and turn
nudges off.

**Acceptance Scenarios**:

1. **Given** a weekly goal of 5, **When** the user marks applications as Applied, **Then** progress for the
   current week updates.
2. **Given** a missed week, **When** the user views their streak, **Then** the streak resets without shaming
   language.
3. **Given** nudges turned off, **When** a reminder would otherwise be sent, **Then** no wellbeing nudge is
   sent (application follow-up reminders the user asked for still apply).
4. **Given** a check-in, **When** it is stored, **Then** it is visible only to that user and is deleted with
   their account.

---

### User Story 6 - Learn from career guidance (Priority: P6)

The user browses their own career roadmaps and a Singapore job-search guide
covering topics such as notice periods, CPF, work passes and salary norms. The guide links to official
sources and does not copy their text.

**Why this priority**: Adds lasting value with low effort because much of it already exists.

**Independent Test**: Open the guide and confirm each topic has an original summary and a working link to the
official source.

**Acceptance Scenarios**:

1. **Given** the guide, **When** the user opens a topic, **Then** they see a short original summary and a link
   to the official source.
2. **Given** any guidance page, **When** it is shown, **Then** it states that it is general information and
   not legal or financial advice.

---

### User Story 7 - Keep my existing data through the change (Priority: P2)

Existing users keep what they already have. Jobs they saved become Saved applications, their cover letter
drafts and application history stay attached to the right jobs, and their account, resume and profile are
untouched.

**Why this priority**: Retiring job browsing would otherwise strand real users' data.

**Independent Test**: Take a user with saved jobs and cover letters before the change and confirm after it that
each appears as an application with its drafts and history, owned by the same user.

**Acceptance Scenarios**:

1. **Given** a user with saved jobs, **When** the change is applied, **Then** each saved job exists as a Saved
   application with its title, company and link.
2. **Given** a user's cover letters, **When** the change is applied, **Then** each is linked to the matching
   application and is still editable.
3. **Given** any user, **When** the change is applied, **Then** no other user's data is merged into theirs.

---

### Edge Cases

- A pasted posting is extremely long or empty: it is limited to a stated maximum and the user is told.
- A link is not a valid secure web address or points somewhere unsafe: it is rejected, or kept only as inert
  text and never opened or fetched by the server.
- Two jobs look the same but differ slightly (same link, different title): the duplicate warning is shown and
  the user decides.
- The AI service is unavailable or slow: the user sees a clear retry message and no partial draft is saved as
  final.
- A resume profile has no skills: the fit check explains why it cannot compare and suggests next steps.
- A pasted posting tries to instruct the assistant ("ignore previous instructions"): it is treated as content
  only and does not change behaviour.
- A user has not given, or has withdrawn, AI consent: AI actions explain why they are unavailable and offer the
  consent step; the deterministic fit match and ranking still work.
- The AI service returns nothing, malformed or off-topic output: the user sees a retry message and nothing is saved
  as a result.
- The email service is unavailable: reminders still appear in the product and email is retried later.
- An uploaded resume is malformed or hostile: it is rejected or handled safely and affects no other user.
- A saved job or cover letter cannot be matched cleanly during the conversion (missing job, orphaned cover letter,
  the same job saved twice): nothing is dropped; a missing job becomes a Saved application from the data that
  remains, and duplicates become one application.
- A user deletes their account: all their applications, notes, drafts, fit checks, check-ins and goals are
  deleted with it.
- A reminder falls due while the user is offline: it is shown the next time they sign in and is not lost.
- A user changes time zone or travels: dates are shown in Singapore time unless the user sets another.
- An admin disables a user: that user cannot sign in and their data is not exposed to anyone.

## Requirements *(mandatory)*

### Functional Requirements

**Applications and tracking**

- **FR-001**: Users MUST be able to create an application from a title and company, with an optional link,
  pasted posting text, location, salary text and source label.
- **FR-002**: Applications MUST have a status of Saved, Applied, Interviewing, Offer, Rejected or Withdrawn, and
  users MUST be able to change it at any time.
- **FR-003**: Users MUST be able to add dated notes and an interview date to an application and see a timeline of
  changes.
- **FR-004**: Setting an application to Applied MUST schedule a follow-up reminder, defaulting to 7 days later at
  09:00 Singapore time, which the user can change or remove. A reminder stays visible in the product until the
  user dismisses it.
- **FR-005**: The system MUST warn about a likely duplicate (same link, or same title and company) and MUST NOT
  create duplicates silently.
- **FR-006**: Users MUST be able to search and filter their own applications by status, company and text, with
  paginated results.
- **FR-007**: Users MUST be able to edit and delete their own applications; deletion MUST remove the related
  notes, drafts and fit checks.

**Fit check and ranking**

- **FR-008**: Users MUST be able to run a fit check for one application using their own resume profile and that
  application's text, producing matched skills, gaps and suggested resume edits.
- **FR-009**: Users MUST be able to rank their own applications that have text by fit.
- **FR-010**: Every AI output (fit results, cover letters, short answers, interview questions, feedback) MUST carry
  the same visible label "Suggestion: review before use" and MUST NOT use language that promises or predicts an
  outcome (for example "guaranteed" or "you will get the job").

**Drafts**

- **FR-011**: Users MUST be able to generate, edit and save cover letter drafts and short-answer drafts for an
  application.
- **FR-012**: The system MUST NOT submit any draft to an external platform or send it to a third party on the
  user's behalf.

**Interview preparation**

- **FR-013**: Users MUST be able to request a bounded set of likely questions for an application, submit practice
  answers, and receive feedback.
- **FR-014**: Negotiation notes MUST be general guidance and MUST NOT present a specific salary as fact.

**Routine and wellbeing**

- **FR-015**: Users MUST be able to set a weekly application goal and view progress and a streak.
- **FR-016**: Users MUST be able to record an optional check-in (a simple rating and an optional note) and view
  or delete their own check-ins.
- **FR-037**: Reminders MUST always appear in the product. Reminder emails MUST be off by default and sent only to
  users who opted in (offered the first time the user marks a job Applied, and changeable in settings at any time).
  Turning email off MUST take effect before the next email is sent. Emails MUST contain only the job title,
  company, due date and a link back to the product, and never posting text, notes or check-in content.
- **FR-017**: Users MUST be able to turn wellbeing nudges off; reminders the user explicitly set MUST still be
  delivered. A follow-up reminder concerns one application; a nudge is a general, optional wellbeing message.
- **FR-018**: Nudge and reminder wording MUST be supportive and MUST NOT shame or pressure the user.

**Guidance**

- **FR-019**: The system MUST provide a Singapore job-search guide with original summaries and links to official
  sources, without reproducing official text.
- **FR-020**: ~~Existing career roadmaps (`/roadmaps*`) MUST remain available.~~ **Superseded (owner decision,
  2026-12-11):** public salary trends, the job-role catalogue and the `/roadmaps*` API were retired with the scraped
  postings. The `job_role_roadmaps` table and its rows are kept only so that account deletion (FR-029) and data
  export still cover any existing rows; no route reads or writes them.
- **FR-021**: Guidance MUST state it is general information and not legal or financial advice.
- **FR-036**: Every guide topic MUST show its last-reviewed date, MUST NOT be published until the owner has reviewed
  it (a topic with no review date cannot be published), and MUST be re-reviewed at least once every 12 months
  (topics past due MUST be flagged to administrators). Guide topics MAY link only to an explicit list of approved
  official hosts, which is maintained in the plan.

**Accounts, privacy and safety (carried forward)**

- **FR-022**: Registration, sign-in, two-factor authentication, password change and reset, profile management and
  account deletion with re-authentication MUST continue to work as they do today.
- **FR-023**: Resume upload and extraction MUST continue to work as they do today, including the editable
  extracted profile.
- **FR-024**: Every user-owned item (applications, notes, fit checks, drafts, interview preparation, practice
  answers, goals, check-ins, AI consent records, resumes) MUST be accessible only to its owner. Failed access
  attempts MUST be recorded with time, user, event, target type and identifier, and outcome, and never with the
  content of the item.
- **FR-025**: All user-supplied text MUST be validated for length and content type and MUST be displayed as
  plain text, never as executable content, on screen, in copied text and in emails. Maximum lengths include 200
  characters for title and company, 20,000 for posting text and 2,000 for a note, and the user MUST be told when a
  limit is reached.
- **FR-026**: The system MUST NOT fetch, crawl or scrape any web address a user supplies or any third-party job
  site; a user-supplied link is stored only as a reference. Only `https` links of at most 2,048 characters, without
  embedded credentials and not pointing at private or local network addresses, MUST be accepted. A link MUST open
  only when the user chooses to follow it, after a notice that it leaves the product. The only outbound requests
  the system makes are to the AI service and the email service.
- **FR-027**: Security-relevant actions (sign-in, account changes, resume upload and extraction, creating,
  changing or deleting applications, generating drafts, admin actions) MUST be audit logged without recording
  full resume text, posting text or prompts.
- **FR-028**: AI features MUST be rate limited to at most 20 AI actions per hour and 100 per day per user, with a
  clear message and retry time when a limit is reached. AI features MUST send only the data needed for the task:
  the user's skills, education summary and years of experience plus the relevant posting text or practice answer,
  and never the user's name, email address, phone number, address or raw resume text.
- **FR-029**: Deleting an account MUST delete all of the user's data across every feature, including uploaded
  resume files, extracted resume text and file hashes, from live storage immediately; copies in encrypted backups MUST expire within the backup retention period (14 days, set by
  `BACKUP_RETENTION_DAYS`; off-box copies MUST use the same period), a restore MUST be followed by re-deleting any
  account deleted since the backup was taken, and the privacy notice MUST state the period. Audit log entries about
  a deleted account MUST be kept with the numeric user identifier only: the IP address, browser details and any
  other personal detail MUST be removed at deletion, and the entries MUST be permanently deleted 12 months after the
  account was deleted.
- **FR-039**: A signed-in user MUST be able to download a copy of their own data (PDPA access right) in a common
  machine-readable format: account and profile details, resume files and extracted profiles, applications with
  notes and timelines, fit checks, drafts, interview preparation, goals, check-ins and AI consent records. The
  download MUST require the user to confirm their password again, MUST be limited to 3 requests per day, MUST
  exclude password hashes, tokens and other users' data, and MUST be recorded in the audit log without its content.
- **FR-035**: Before the first AI feature runs for a user, the system MUST show a plain-language notice of what data
  is sent to the outside AI service (the data categories, the purpose, the kind of provider and where it processes
  data) and obtain the user's consent. Consent MUST be stored per user with the notice version and date, MUST be
  withdrawable in settings at any time, and no AI request MUST be made for a user without current consent.
  Withdrawing stops future AI requests but keeps the user's existing results, which the user can delete. When the
  notice changes materially its version changes and users MUST consent again before further AI use. Non-AI
  features (tracker, notes, reminders, deterministic fit matching, routine, guide) MUST work without consent.

**Administration**

- **FR-038**: An account with no sign-in for 12 months MUST be sent a warning email stating the deletion date; if
  there is still no sign-in 30 days after the warning, the system MUST delete the account and all its data exactly
  as in FR-029. Any sign-in after the warning MUST cancel the deletion. Only a completed sign-in counts as
  activity (a password reset request does not). If the warning cannot be delivered, deletion still follows after the
  30 days. Administrator accounts MUST NOT be deleted automatically; deactivated accounts follow the same rule as
  active ones. Each warning and deletion MUST be audit logged without personal content.
- **FR-030**: Administrators MUST be able to view and activate or deactivate users, view audit logs and see
  platform health, with every admin action logged. Admin access MUST require two-factor sign-in and a recent
  sign-in.
- **FR-031**: Administrators MUST NOT be able to read a user's notes, posting text, resume text, drafts or
  check-ins. The only user data an administrator can see is the account identifier, email address, role, active
  status, creation date, last sign-in date and aggregate counts of the user's items.
- **FR-032**: Administrators MUST be able to manage guidance content (create, edit, publish, unpublish).

**Retirement and migration**

- **FR-033**: The product MUST remove job aggregation, scraping, job sources, scraping runs and public job
  browsing, and the services that supported them. Retired data MUST be permanently removed only after the owner has
  confirmed the per-user counts from the conversion and a fresh backup exists.
- **FR-034**: Existing users' saved jobs, cover letters and application history MUST be converted into
  applications without loss and without crossing between users. A backup MUST be taken before the conversion, and
  the conversion MUST be additive so that a failure leaves the original data intact. Users MUST be told in the
  product where their saved jobs and cover letters went and that old recommendations are retired.

### Key Entities *(include if feature involves data)*

- **Application**: One job a user is pursuing. Title, company, optional link, optional posting text, location,
  salary text, source label, status, applied date, interview date, follow-up date. Belongs to one user.
- **Application Event**: A dated entry in an application's timeline: status change, note, reminder sent.
- **Fit Check**: A saved result of comparing a user's resume profile with one application: matched skills, gaps,
  suggestions, when it was run. Holds derived results only.
- **Draft**: A cover letter or short-answer draft linked to one application and one user.
- **Interview Preparation**: Questions for an application plus the user's practice answers and the feedback.
- **Weekly Goal**: A user's target number of applications for a week and its progress.
- **Check-in**: A user's dated rating and optional note about how the search feels. Private.
- **Guidance Item**: A guide topic (roadmap and salary-trend kinds are reserved, unused) with an original summary and official links.
- **Resume Profile**: The user's extracted skills, education and experience (existing).
- **User and Audit Log**: Accounts and the record of security-relevant events (existing).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A user can add a job and see it on their board in under 30 seconds.
- **SC-002**: A user can run a fit check on a pasted posting and read the result within 20 seconds of submitting.
- **SC-003**: At least 90% of first-time users complete "add a job, change its status, add a note" without help.
- **SC-004**: 100% of attempts to read or change another user's application, note, draft, fit check, goal or
  check-in are denied and recorded.
- **SC-005**: 0 server requests are made to any address a user supplied or to any third-party job site, shown by an
  automated check that fails on any such request and by review of outbound traffic.
- **SC-006**: 100% of existing users' saved jobs, drafts and history are present after the change, owned by the
  same user, with title, company, link, text, dates and draft text identical, checked by per-user counts and a
  field comparison.
- **SC-007**: Hostile text pasted into any field (markup, script, prompt-injection phrases) never executes and never
  changes assistant behaviour in 100% of tested cases, using a written set of at least 20 hostile samples.
- **SC-008**: After the change, the system runs comfortably on the current single small server, with at least 1 GB
  of memory free in normal use.
- **SC-010**: 0 requests are sent to the AI service for users without current consent, in 100% of tested cases.
- **SC-011**: 100% of data exports contain only the requesting user's data and none of their password hashes or
  tokens, and a user's export is available within 2 minutes for an account with up to 1,000 applications.
- **SC-009**: Users who enable follow-up reminders report that they "rarely forget to follow up" in at least 70% of
  survey responses.

## Assumptions

- Target users are job seekers in Singapore who already use other sites to find jobs.
- The product does not discover or recommend jobs from outside what the user supplies; "fit" and "ranking" only
  apply to the user's own tracked jobs.
- Old job recommendations are retired together with job browsing; only saved jobs, cover letters and application
  history are carried over (FR-034).
- Reminders are always delivered in the product and, for users who opted in (FR-037), by email using the existing
  email capability.
- Data retention: user data is kept while the account is active; it is deleted when the user deletes it, or after
  12 months of inactivity plus a 30-day warning period (FR-038).
- Existing resume extraction, two-factor sign-in, audit logging and roadmaps are reused, extended
  only where FR-035 and FR-038 require (consent, last sign-in tracking and account deletion).
- The AI provider's terms must exclude retaining or training on submitted content; the owner verifies this before AI
  features are enabled. Any future API or feed used as a job source needs written permission in its terms, recorded
  in the plan, before any code uses it.
- Dates use Singapore time by default.
- Mobile layout is supported, but a native mobile app is out of scope.
- Notes for admins: admins manage users, health, audit logs and guidance, but never see private user content.
- Open questions for the owner (defaults chosen, change if wrong): whether MyCareersFuture's official
  partner or open-data route is pursued later, and whether the Singapore guide is written in-house or reviewed by
  a career professional.