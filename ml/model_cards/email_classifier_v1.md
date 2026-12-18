# Model card: email status classifier `email-tfidf-lr-v1`

Version `email-tfidf-lr-v1`, trained and evaluated 2026-12-18 (seed 7). Spec: FR-069 to FR-078, FR-090 to FR-094. Numbers below are copied from the
generated `ml/reports/email_classifier_report.md`; a test fails if that report and `ml/reports/email_classifier_results.json` go stale.

## Purpose and intended use

Suggest which stage an email describes (`APPLIED`, `INTERVIEW`, `OFFER`, `REJECTED`, `OTHER`) so a job seeker can confirm a card move in one tap.
It is a **suggestion** shown with a confidence band; it never changes an application by itself (FR-071). If the model file is unavailable the
product uses the rules baseline (`backend/app/services/email_rules.py`).

**Not for**: deciding anything about a person, ranking candidates, employer-side use, languages other than English (some Mandarin and Malay fragments
appear in the data but are not a supported feature), or emails that are not about a job application.

## Model

TF-IDF over word 1 to 2 grams (min document frequency 2, sublinear term frequency, L2 norm) feeding a multinomial logistic regression
(C = 30, selected by cross-validation, see below). Vocabulary 3,432 terms; the exported JSON artefact is 367,855 bytes with a payload checksum.
Runtime scoring is about 100 lines of standard-library Python (`backend/app/services/email_classifier.py`); a test proves its probabilities equal
scikit-learn's to within 1e-8 on 200 emails and on edge inputs (empty, very long, non-Latin). No numpy, scipy or scikit-learn runs in production.

## Data (see `ml/data/DATASHEET.md` and `ml/data/LABELLING_GUIDE.md`)

| Set | Size | Source | Used for |
|-----|------|--------|----------|
| Synthetic, train and validation splits | 2,250 | Template generator, seed 7, fictional companies and people | Training and selection (leave-templates-out 5-fold cross-validation) |
| Synthetic, test split | 750 | Same generator, **templates never seen in training** | Evaluated once |
| Hand-authored | 100 (20 per class) | Written by the agent to imitate real wording; **not real emails**; one reader, no second annotator | Evaluated once; never used for training or tuning |

No real emails were available. No email from a user of the product was used or is stored (constitution VII, FR-091).

## How the threshold was chosen

The "confident" threshold (0.69) is the smallest confidence at which REJECTED predictions on held-out cross-validation folds reached precision 0.95 with at
least 30 such predictions. The target stated in advance for the test sets (SC-104) was REJECTED precision of at least 0.90 at that threshold.

## Results (one evaluation, after training; 95% bootstrap intervals)

| Set | Rules baseline accuracy / macro-F1 | Model accuracy / macro-F1 | Model REJECTED precision at threshold | Target 0.90 |
|-----|------------------------------------|---------------------------|----------------------------------------|-------------|
| Synthetic test (unseen templates), 750 | 0.933 / 0.931 (0.913 to 0.948) | 0.753 / 0.724 (0.692 to 0.754) | 1.000 (22 confident REJECTED predictions) | met |
| Hand-authored, 100 | 0.770 / 0.772 (0.686 to 0.849) | 0.910 / 0.911 (0.847 to 0.964) | 0.933 (15 confident REJECTED predictions) | met |

What this shows, and does not:

- **The model is not better everywhere.** On synthetic emails built from phrasing it never saw, it is clearly *worse* than the keyword rules (0.724 against 0.931
  macro-F1): it missed whole templates (74 of 150 REJECTED emails were called APPLIED, because those wordings were mostly polite thanks for applying). The rules look
  strong there partly because their author also wrote the templates.
- **On the more natural hand-authored set it is better** (0.911 against 0.772), including on "hard" cases where a word from another class appears; with wide intervals
  because there are only 100 emails and one labeller.
- **Confidence is informative but uncalibrated** (expected calibration error 0.21 on the synthetic test, 0.14 on the hand-authored set): the model is
  under-confident on the unseen templates. Only 20% of synthetic-test emails and 67% of hand-authored emails reach the "confident" band; accuracy inside the band
  was 1.00 and 0.97. That is why the product shows lower-confidence results as "possible", with no pre-selected action.
- **Real-world accuracy is unknown.** Until consented real emails are collected and labelled (task T152) and the pilot (D-04) is run, no claim about real mail is made.

## Known failure modes

- Polite declines that mostly read like acknowledgements ("thank you for your interest... we will keep your CV") can be called APPLIED.
- Newsletters or alerts that mention interviews or applications are sometimes called INTERVIEW or APPLIED when wording is unfamiliar.
- Very short or forwarded emails, other languages, and emails whose key sentence is in an attachment or image carry little signal.
- The model reads only the text it is given: it does not know which application the email concerns (matching is a separate, rule-based step).

## Privacy and safety

Raw email text is processed in memory and not stored; only the label, confidence, sender domain, date and a 200-character excerpt are kept (data-model.md `email_suggestions`).
Email content is untrusted: it is normalised, capped at 20,000 characters, and never placed in an instruction to another model. Retraining uses only data listed above.

## Reproduce

```bash
python ml/data/generate_synthetic.py --seed 7 && python ml/data/handwritten/build_handwritten.py
python ml/train_email_classifier.py --seed 7      # writes the artefact and ml/reports/email_classifier_training.json
python ml/evaluate.py --seed 7                    # writes ml/reports/email_classifier_{results.json,report.md}
python -m pytest ml/tests                          # parity with scikit-learn, reproducibility, data hygiene
```

## Not done

An LLM zero-shot comparator (task T156) was not run: no provider access or user consent exists in the development environment, and sending even synthetic text to a provider was
not approved. A second annotator and test-retest agreement (T153) were not available.
