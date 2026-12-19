# Machine learning in this project (hand-written)

One small model ships: the **email status classifier** (`email-tfidf-lr-v1`). It suggests which stage a pasted recruiter email describes; the user confirms
or dismisses every suggestion, and no suggestion ever moves a card by itself (spec FR-071, constitution VII).

| Question | Answer |
|----------|--------|
| What is it? | TF-IDF word 1 to 2 grams into multinomial logistic regression, trained offline with scikit-learn (`ml/`), exported as one checksummed JSON file |
| How is it served? | Pure standard-library Python scorer in `backend/app/services/email_classifier.py`; no ML library runs in production (a test proves equal probabilities to scikit-learn within 1e-8) |
| Baseline? | Keyword rules (`email_rules.py`), also the fallback if the model file is missing or its checksum fails |
| Training data | 3,000 synthetic emails from a seeded template generator plus 100 hand-authored emails used for evaluation only. No real emails. No user content, ever |
| Result | Not uniformly better than the rules. Unseen-template synthetic test: rules 0.931 vs model 0.724 macro-F1. Hand-authored set: rules 0.772 vs model 0.911. REJECTED precision at the confident threshold met the 0.90 target on both (1.000 and 0.933) |
| Unknown | Accuracy on real mail. Needs consented real emails (T152), a second annotator (T153) and the pilot (D-04) |

Full details, intervals, calibration, failure modes and reproduction commands: [`ml/model_cards/email_classifier_v1.md`](../ml/model_cards/email_classifier_v1.md), data sheet
[`ml/data/DATASHEET.md`](../ml/data/DATASHEET.md), labelling rules [`ml/data/LABELLING_GUIDE.md`](../ml/data/LABELLING_GUIDE.md), and the generated report
[`ml/reports/email_classifier_report.md`](../ml/reports/email_classifier_report.md) (a test fails if it goes stale).

## Rules, not models, for money and law

Retrenchment benefit ranges, CPF rates and Support Navigator eligibility come from verified official pages stored as data (`backend/app/data/rules/*.yml`, each with a
source URL, a verified date and a validity window), never from a model. An unverified or expired rule shows "could not be checked". No AI is used for salary
benchmarks, CPF estimates or runway (FR-086).

## Posting red-flag check: rules only, no model

`backend/app/services/redflags.py` is a fixed, documented rule set (four warning kinds, each flag quotes its phrase and gives a reason). There is **no trained component**: an optional
classifier was not built because no real labelled postings exist and any model would only learn the author's own templates. It is evaluated on 84 postings written by the agent to
imitate Singapore wording ([`ml/reports/redflags_report.md`](../ml/reports/redflags_report.md), data sheet notes in `ml/data/DATASHEET.md`). Results are optimistic (same author for rules and test set, one
labeller): any-warning recall 0.767, 4 of 24 clean postings and 4 of 12 hard negatives received a false flag. The output never says a posting is safe or legitimate.
