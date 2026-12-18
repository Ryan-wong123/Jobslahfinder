# Datasheet: email status classifier and red-flag check (draft; spec FR-075, FR-094; task T109)

Status: DRAFT. No data has been collected or generated yet (tasks T150 to T153). This file records licence findings now so the
data decisions are made before any training.

## Public datasets considered

| Dataset | Use | Licence finding (2026-12-18) | Decision |
|---------|-----|------------------------------|----------|
| EMSCAD (University of the Aegean) and its Kaggle copy "Real / Fake Job Posting Prediction": 17,880 postings, 866 fraudulent, 2012 to 2014, from one US-centric job board | Red-flag classifier training (US7 stretch) | **Not verified.** A search found no licence text; the Kaggle licence field and the EMSCAD site terms must be read by the owner. | Do not download until the owner records the licence here. US7 stays gated. |
| Enron email corpus (CMU) | "Other" negatives for the email classifier | **No formal licence found.** CMU describes it as public and asks users to respect privacy; some messages were redacted on request. Derived sets have their own terms. | Do **not** use. Business email about energy trading is also a poor stand-in for recruiter mail. Use synthetic "Other" emails instead. |

## Data to be created

- **Synthetic emails** (T151): template-based, seeded, clearly labelled synthetic in every row.
- **Consented real emails** (T152): from the owner and classmates who give written consent, redacted before storage. Never taken from the app's users (FR-091).
- **Labelling** (T150, T153): guideline first, then labels; a second annotator labels 100 items; Cohen's kappa is reported, or test-retest agreement with the reason if no second annotator exists.

## Fields to complete later

Source, collection method, class balance, split method (train, validation, test, with the test set evaluated once), annotator
agreement, known biases (synthetic phrasing, Singapore portal wording, language mix), licence and consent record for each source.
