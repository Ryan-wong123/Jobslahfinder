"""Train the email-stage classifier offline and export the JSON artefact (tasks T155, T157; spec FR-075 to FR-077, FR-093).

Model selection and the confidence threshold use only the *development* set (synthetic train + validation), with leave-templates-out cross
validation: every fold holds out whole templates, so each prediction used for selection is for phrasing the model did not see. The synthetic test
split (more unseen templates) and the hand-authored set are never used to choose anything: `evaluate.py` reads them once, afterwards. The
confidence threshold is the smallest value at which REJECTED predictions on the held-out folds reach the target precision.

Run: python ml/train_email_classifier.py --seed 7
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

import backend_modules

ML = Path(__file__).resolve().parent
ARTEFACT = ML.parent / "backend" / "app" / "data" / "models" / "email_classifier.v1.json"
TRAINING_LOG = ML / "reports" / "email_classifier_training.json"
CLASSES = ["APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER"]
C_GRID = [0.1, 0.3, 1.0, 3.0, 10.0, 30.0]
TARGET_REJECTED_PRECISION = 0.95
THRESHOLD_GRID = [round(0.30 + 0.01 * i, 2) for i in range(66)]  # 0.30 .. 0.95
VERSION = "email-tfidf-lr-v1"


def load(splits: tuple[str, ...]) -> tuple[list[str], list[str], list[str]]:
    rows = [json.loads(line) for line in (ML / "data" / "synthetic" / "emails.jsonl").read_text(encoding="utf-8").splitlines()]
    chosen = [r for r in rows if r["split"] in splits]
    return [r["text"] for r in chosen], [r["label"] for r in chosen], [r["template"] for r in chosen]


def new_pipeline(c: float):
    vectorizer = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=2, sublinear_tf=True, token_pattern=r"(?u)\b\w\w+\b")
    # scikit-learn 1.10 renames C to alpha (alpha = 1 / C); C is what the reports and artefact use.
    model = LogisticRegression(alpha=1.0 / c, max_iter=2000, random_state=SEED, solver="lbfgs")
    return vectorizer, model


SEED = 7
FOLDS = 5


def rejected_precision_at(probs: np.ndarray, truth: list[str], threshold: float) -> tuple[float | None, int]:
    """Precision of REJECTED predictions whose confidence is at least ``threshold`` (None when there are none)."""
    predicted = [CLASSES[i] for i in probs.argmax(axis=1)]
    confidence = probs.max(axis=1)
    picked = [(p, t) for p, t, c in zip(predicted, truth, confidence) if p == "REJECTED" and c >= threshold]
    if not picked:
        return None, 0
    return sum(1 for p, t in picked if t == "REJECTED") / len(picked), len(picked)


def train(seed: int) -> tuple[dict, dict]:
    """Fit on the development set and return ``(artefact payload, training log)``. Pure computation: nothing is written."""
    global SEED
    SEED = seed
    normalise = backend_modules.load("email_classifier").normalise

    texts, labels, groups = load(("train", "val"))
    texts = [normalise(t) for t in texts]
    labels_array, groups_array = np.array(labels), np.array(groups)
    folds = list(GroupKFold(n_splits=FOLDS).split(texts, labels, groups))

    def out_of_fold(c: float) -> np.ndarray:
        probs = np.zeros((len(texts), len(CLASSES)))
        for train_index, test_index in folds:
            vectorizer, model = new_pipeline(c)
            model.fit(vectorizer.fit_transform([texts[i] for i in train_index]), labels_array[train_index])
            order = [list(model.classes_).index(k) for k in CLASSES]
            probs[test_index] = model.predict_proba(vectorizer.transform([texts[i] for i in test_index]))[:, order]
        return probs

    results, oof = [], {}
    for c in C_GRID:
        oof[c] = out_of_fold(c)
        accuracy = float(np.mean(np.array(CLASSES)[oof[c].argmax(axis=1)] == labels_array))
        results.append({"C": c, "template_held_out_accuracy": round(accuracy, 4)})
    best = max(results, key=lambda r: (r["template_held_out_accuracy"], -r["C"]))  # ties go to the stronger regularisation
    probs = oof[best["C"]]

    threshold, curve = None, []
    for t in THRESHOLD_GRID:
        precision, n = rejected_precision_at(probs, labels, t)
        curve.append({"threshold": t, "rejected_precision": None if precision is None else round(precision, 4), "rejected_predictions": n})
        if threshold is None and precision is not None and precision >= TARGET_REJECTED_PRECISION and n >= 30:
            threshold = t
    reached = threshold is not None
    if threshold is None:
        threshold = THRESHOLD_GRID[-1]  # target unreachable on held-out folds: use the strictest threshold and say so in the report

    vectorizer, model = new_pipeline(best["C"])
    model.fit(vectorizer.fit_transform(texts), labels)
    vocabulary = [term for term, _ in sorted(vectorizer.vocabulary_.items(), key=lambda kv: kv[1])]
    payload = {
        "version": VERSION,
        "classes": CLASSES,
        "vectorizer": {
            "ngram_range": [1, 2], "sublinear_tf": True, "token_pattern": r"(?u)\b\w\w+\b", "lowercase": True,
            "normalisation": "NFKC, first 20000 characters",
            "vocabulary": vocabulary, "idf": [round(float(v), 12) for v in vectorizer.idf_],
        },
        "model": {
            "type": "multinomial logistic regression", "C": best["C"],
            "coef": [[round(float(v), 12) for v in model.coef_[list(model.classes_).index(c)]] for c in CLASSES],
            "intercept": [round(float(model.intercept_[list(model.classes_).index(c)]), 12) for c in CLASSES],
        },
        "confidence_threshold": threshold,
        "threshold_rule": f"smallest value at which REJECTED predictions on leave-templates-out folds reach precision {TARGET_REJECTED_PRECISION} (at least 30 predictions)",
        "training": {
            "seed": seed, "rows": len(texts), "templates": len(set(groups)), "folds": FOLDS, "scikit_learn": sklearn.__version__, "numpy": np.__version__,
            "data": "ml/data/synthetic/emails.jsonl train+validation splits (synthetic; test split and hand-authored set never used)",
            "data_sha256": hashlib.sha256((ML / "data" / "synthetic" / "emails.jsonl").read_bytes()).hexdigest(),
        },
    }
    payload["sha256_of_payload"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    log = {
        "seed": seed, "folds": FOLDS, "c_grid_results": results, "selected_C": best["C"], "threshold": threshold,
        "target_rejected_precision": TARGET_REJECTED_PRECISION, "threshold_target_reached_on_held_out_folds": reached,
        "held_out_threshold_curve": curve, "vocabulary_size": len(vocabulary),
    }
    return payload, log


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    payload, log = train(args.seed)
    ARTEFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTEFACT.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    TRAINING_LOG.parent.mkdir(parents=True, exist_ok=True)
    TRAINING_LOG.write_text(json.dumps({**log, "artefact_bytes": ARTEFACT.stat().st_size}, indent=2) + "\n", encoding="utf-8")
    best = next(r for r in log["c_grid_results"] if r["C"] == log["selected_C"])
    print(f"selected C={log['selected_C']} (template-held-out accuracy {best['template_held_out_accuracy']}), vocabulary {log['vocabulary_size']}, "
          f"threshold {log['threshold']} (target reached: {log['threshold_target_reached_on_held_out_folds']}), artefact {ARTEFACT.stat().st_size} bytes")


if __name__ == "__main__":
    main()
