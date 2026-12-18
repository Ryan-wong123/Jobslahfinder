# Labelling guide for recruiter and job-portal emails (v1, written before any labelling or training)

Task: give each email **one** label saying what it tells the job seeker about an application they made. The label is a suggestion for a
person to confirm; it never changes anything by itself (spec FR-071).

## Classes

| Label | Use it when the email says | Examples of wording |
|-------|----------------------------|---------------------|
| `APPLIED` | Your application was received, submitted or is being reviewed, with no further step offered | "We have received your application", "thank you for applying", "your application is under review", "application submitted successfully" |
| `INTERVIEW` | You are invited, or asked to schedule, any further selection step: interview, call, assessment, test, assessment centre, presentation | "we would like to invite you to an interview", "please pick a slot", "online assessment link", "phone screen", "rescheduling your interview to Friday" |
| `OFFER` | You are being offered the job, or asked to accept or negotiate an offer | "pleased to offer you the position", "offer letter attached", "please sign and return", "we would like to extend an offer" |
| `REJECTED` | The employer will not proceed with you for this role | "unfortunately we will not be moving forward", "we have decided to proceed with other candidates", "the position has been filled", "we will keep your résumé on file" when it follows a decline |
| `OTHER` | Anything else: newsletters, job alerts, marketing, account or password messages, surveys, receipts, reminders to finish an application, mail not about a specific application | "new jobs for you", "reset your password", "complete your profile", "interview tips webinar", "special offer on coaching" |

## Decision rules for edge cases

1. **Label what the email asks of the reader or tells them about the outcome, not words it contains.** "Interview" in a rejection ("thank you for interviewing with us...
   we will not proceed") is `REJECTED`. "Offer" in marketing is `OTHER`. "Unfortunately" in a reschedule request is `INTERVIEW`.
2. **If an email contains two stages, label the latest outcome.** A rejection that also thanks you for applying is `REJECTED`. An offer that mentions earlier interviews is `OFFER`.
3. **Assessment, test, case study, presentation or assessment centre invitations are `INTERVIEW`** (a further selection step).
4. **"We will keep your resume on file" alone is `APPLIED` only if no decline is stated; with a decline it is `REJECTED`.**
5. **Reminders to finish an unfinished application, and alerts about similar jobs, are `OTHER`.**
6. **Reference or background-check requests after an offer are `OFFER`; before any offer they are `INTERVIEW`.**
7. **Automatic "out of office" replies and delivery failures are `OTHER`.**
8. **An email in another language is labelled by its meaning if the annotator reads it; otherwise `OTHER`** and flagged `unreadable`.
9. **Salary or benefits discussion without an offer is `INTERVIEW`**; with a stated offer it is `OFFER`.

## Procedure

1. Read the whole text (subject and body). Decide with the rules above; do not look at the model's prediction.
2. Record `label` and an optional `note` for any case where two labels were tempting.
3. A second annotator labels at least 100 items independently; report Cohen's kappa. If no second annotator exists, say so and report test-retest
   agreement of a single annotator on a re-labelled sample after at least one week instead.
4. Disagreements are resolved by these rules; if the rules are silent, refine the guide (a new version) and re-label, never edit labels silently.

## Data sources and what they can and cannot show

- **Synthetic emails** (generated from templates with seeded randomness) have labels that are correct *by construction*. They test the code and the
  models' ability to generalise to unseen templates, but they overstate real-world accuracy: real mail is messier and more varied.
- **Hand-authored emails** (written by the agent for this project, labelled by this guide) imitate real wording more freely. They are still **not real
  emails** and are used only as a held-out check.
- **Consented real emails** from the owner and classmates would be the best evidence. None had been collected on 2026-12-18; until they are, no claim about
  real-world accuracy is made.
- No email from a user of the product is ever used (constitution VII, spec FR-091).
