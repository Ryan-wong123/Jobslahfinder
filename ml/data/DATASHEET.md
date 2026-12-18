# Datasheet: email status classifier and red-flag check (draft; spec FR-075, FR-094; task T109)

Status: licence decisions made 2026-12-18 (task T109). No training data has been collected or generated yet (tasks T150 to T153).

## Public datasets considered

| Dataset | Use | Licence finding (2026-12-18) | Decision |
|---------|-----|------------------------------|----------|
| EMSCAD (University of the Aegean) and its Kaggle copy "Real / Fake Job Posting Prediction": 17,880 postings, 866 fraudulent, 2012 to 2014, from one US-centric job board | Red-flag classifier training (US7 stretch) | Kaggle page (read 2026-12-18) states **CC0: Public Domain** for the copy (about 18k postings, about 800 fake, file `fake_job_postings.csv`, last updated about 7 years ago) and acknowledges the University of the Aegean EMSCAD project. The original EMSCAD site (emscad.samos.aegean.gr) returned only a hosting stub, so its own terms could not be read. | Usable for the stretch US7 classifier from the Kaggle copy, with the EMSCAD source cited in the model card (Vidros et al., 2017, *Future Internet* 9(1), 6). Keep the distribution out of the repo (50 MB); fetch by documented command. Postings are mostly US and 2012 to 2014, so evaluate on a Singapore-style set (domain shift). |
| Enron email corpus (CMU) | "Other" negatives for the email classifier | **No formal licence found.** CMU describes it as public and asks users to respect privacy; some messages were redacted on request. Derived sets have their own terms. | Do **not** use. Business email about energy trading is also a poor stand-in for recruiter mail. Use synthetic "Other" emails instead. |

## Data to be created

- **Synthetic emails** (T151): template-based, seeded, clearly labelled synthetic in every row.
- **Consented real emails** (T152): from the owner and classmates who give written consent, redacted before storage. Never taken from the app's users (FR-091).
- **Labelling** (T150, T153): guideline first, then labels; a second annotator labels 100 items; Cohen's kappa is reported, or test-retest agreement with the reason if no second annotator exists.

## Fields to complete later

Source, collection method, class balance, split method (train, validation, test, with the test set evaluated once), annotator
agreement, known biases (synthetic phrasing, Singapore portal wording, language mix), licence and consent record for each source.
