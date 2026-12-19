# Red-flag rule set: evaluation report (generated)

Rules `redflags-rules-v1`; test set `ml/data/redflags/singapore_style_test.jsonl` (84 postings: 60 with at least one warning sign, 24 without, of which 12 are hard negatives such as a real recruiter using WhatsApp). Regenerate with `python ml/evaluate_redflags.py`; a test fails if this file is stale.

## What this does and does not show

- **No trained component exists**, so there is no public training data and no train-to-test domain shift to report (FR-088). An optional classifier was deliberately not built: with no real labelled postings, any model would only learn the author's own templates.
- **The test postings are written by the agent**, imitating Singapore job-portal and chat-group wording. They are not real postings and not scraped. The same author wrote the rules, so these numbers are **optimistic** and are not an estimate of real-world accuracy. One labeller; no second annotator.
- The rules were frozen before this evaluation and were **not tuned** after seeing the errors below. About a quarter of the positives deliberately use wording the rules do not know, to show recall honestly.
- The product never calls a posting good: with no flags it says "No warning signs found by this check." (FR-089).

## Per warning type

| Warning type | Precision | Recall | Recall, plain wording | Recall, paraphrased wording |
|---|---|---|---|---|
| fee request | 1.000 (15/15; 95% 0.80 to 1.00) | 0.789 (15/19; 95% 0.57 to 0.92) | 0.938 (15/16; 95% 0.72 to 0.99) | 0.000 (0/3; 95% 0.00 to 0.56) |
| off platform contact | 0.947 (18/19; 95% 0.75 to 0.99) | 0.857 (18/21; 95% 0.65 to 0.95) | 1.000 (18/18; 95% 0.82 to 1.00) | 0.000 (0/3; 95% 0.00 to 0.56) |
| missing employer identity | 0.933 (14/15; 95% 0.70 to 0.99) | 0.737 (14/19; 95% 0.51 to 0.88) | 0.933 (14/15; 95% 0.70 to 0.99) | 0.000 (0/4; 95% 0.00 to 0.49) |
| pressure wording | 0.833 (15/18; 95% 0.61 to 0.94) | 0.714 (15/21; 95% 0.50 to 0.86) | 0.882 (15/17; 95% 0.66 to 0.97) | 0.000 (0/4; 95% 0.00 to 0.49) |

## Whole posting

- Postings with at least one real warning sign that got at least one flag: 0.767 (46/60; 95% 0.65 to 0.86).
- Postings without warning signs that received a false flag: 0.167 (4/24; 95% 0.07 to 0.36).
- Hard negatives (legitimate wording that looks like a warning) that received a false flag: 0.333 (4/12; 95% 0.14 to 0.61).

## Every disagreement (nothing hidden)

| Posting | Written to show | Rules said |
|---|---|---|
| sg-010 | fee_request | none |
| sg-011 | fee_request | none |
| sg-012 | fee_request | none |
| sg-016 | off_platform_contact | off_platform_contact, pressure_wording |
| sg-022 | off_platform_contact | none |
| sg-023 | off_platform_contact | none |
| sg-024 | off_platform_contact | none |
| sg-033 | missing_employer_identity | none |
| sg-034 | missing_employer_identity | none |
| sg-035 | missing_employer_identity | none |
| sg-036 | missing_employer_identity | none |
| sg-045 | pressure_wording | none |
| sg-046 | pressure_wording | none |
| sg-047 | pressure_wording | none |
| sg-048 | pressure_wording | none |
| sg-053 | fee_request, pressure_wording | pressure_wording |
| sg-055 | fee_request, missing_employer_identity, pressure_wording | fee_request, missing_employer_identity |
| sg-058 | off_platform_contact, pressure_wording | off_platform_contact |
| sg-059 | missing_employer_identity, pressure_wording | pressure_wording |
| sg-073 | none | missing_employer_identity |
| sg-074 | none | pressure_wording |
| sg-075 | none | off_platform_contact |
| sg-078 | none | pressure_wording |

Typical misses: paraphrases ('top up into our welfare pot', 'ping the number in the picture'), a bare 'Deposit of $300 to be sent', 'Urgent:' without the word hiring, 'Hiring immediately' and 'Final call'. Typical false flags: a named client introduced as 'our client' by a licensed agency, 'urgent hiring' or 'apply now' in an ordinary posting, and a recruiter who confirms a time on WhatsApp after the application. These are why every flag is worded as a possible warning sign with its quoted phrase and a reason, never as a verdict.
