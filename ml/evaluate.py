"""Evaluate the rules baseline and the shipped model, and write the reports (tasks T154, T158; spec FR-090, FR-092, SC-104).

Reads the synthetic **test** split (templates never seen in training) and the hand-authored set once, after training has finished. The model is
scored by the same pure-Python scorer the product runs, not by scikit-learn, so the numbers describe what ships. Nothing here changes the model.

Run: python ml/evaluate.py --seed 7        (writes reports/email_classifier_results.json and reports/email_classifier_report.md)
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

import backend_modules

ML = Path(__file__).resolve().parent
CLASSES = ["APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER"]
RESULTS = ML / "reports" / "email_classifier_results.json"
REPORT = ML / "reports" / "email_classifier_report.md"
TARGET_REJECTED_PRECISION = 0.90  # spec SC-104, stated before measurement


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def prf(truth: list[str], pred: list[str], label: str) -> dict[str, float | int]:
    tp = sum(1 for t, p in zip(truth, pred) if t == label and p == label)
    fp = sum(1 for t, p in zip(truth, pred) if t != label and p == label)
    fn = sum(1 for t, p in zip(truth, pred) if t == label and p != label)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 4), "recall": round(recall, 4), "f1": round(f1, 4), "support": sum(1 for t in truth if t == label), "predicted": tp + fp}


def macro_f1(truth: list[str], pred: list[str]) -> float:
    return sum(prf(truth, pred, c)["f1"] for c in CLASSES) / len(CLASSES)


def bootstrap_ci(truth: list[str], pred: list[str], seed: int, rounds: int = 1000) -> list[float]:
    rng = random.Random(seed)
    n = len(truth)
    scores = []
    for _ in range(rounds):
        idx = [rng.randrange(n) for _ in range(n)]
        scores.append(macro_f1([truth[i] for i in idx], [pred[i] for i in idx]))
    scores.sort()
    return [round(scores[int(0.025 * rounds)], 4), round(scores[int(0.975 * rounds) - 1], 4)]


def confusion(truth: list[str], pred: list[str]) -> dict[str, dict[str, int]]:
    table = {t: {p: 0 for p in CLASSES} for t in CLASSES}
    for t, p in zip(truth, pred):
        table[t][p] += 1
    return table


def calibration(truth: list[str], pred: list[str], conf: list[float], bins: int = 5) -> dict:
    rows, ece, n = [], 0.0, len(truth)
    for b in range(bins):
        low, high = 0.2 + 0.8 * b / bins, 0.2 + 0.8 * (b + 1) / bins
        idx = [i for i, c in enumerate(conf) if low <= c < high or (b == bins - 1 and c == high)]
        if not idx:
            continue
        acc = sum(1 for i in idx if truth[i] == pred[i]) / len(idx)
        mean_conf = sum(conf[i] for i in idx) / len(idx)
        ece += len(idx) / n * abs(acc - mean_conf)
        rows.append({"confidence_range": [round(low, 2), round(high, 2)], "emails": len(idx), "mean_confidence": round(mean_conf, 3), "accuracy": round(acc, 3)})
    return {"bins": rows, "expected_calibration_error": round(ece, 4)}


def evaluate_set(name: str, rows: list[dict], rules, model, threshold: float, seed: int) -> dict:
    truth = [r["label"] for r in rows]
    rule_pred = [rules.classify(r["text"]).label for r in rows]
    predictions = [model.predict(r["text"]) for r in rows]
    model_pred = [p.label for p in predictions]
    conf = [p.confidence for p in predictions]
    out = {"name": name, "emails": len(rows), "class_counts": dict(Counter(truth))}
    for key, pred in (("rules_baseline", rule_pred), ("model", model_pred)):
        out[key] = {
            "accuracy": round(sum(1 for t, p in zip(truth, pred) if t == p) / len(truth), 4),
            "macro_f1": round(macro_f1(truth, pred), 4),
            "macro_f1_95_ci_bootstrap": bootstrap_ci(truth, pred, seed),
            "per_class": {c: prf(truth, pred, c) for c in CLASSES},
            "confusion": confusion(truth, pred),
        }
    confident = [i for i, c in enumerate(conf) if c >= threshold]
    rejected_conf = [i for i in confident if model_pred[i] == "REJECTED"]
    rejected_all = [i for i, p in enumerate(model_pred) if p == "REJECTED"]
    out["model"]["calibration"] = calibration(truth, model_pred, conf)
    out["model"]["at_threshold"] = {
        "threshold": threshold,
        "confident_share": round(len(confident) / len(rows), 4),
        "accuracy_when_confident": round(sum(1 for i in confident if truth[i] == model_pred[i]) / len(confident), 4) if confident else None,
        "rejected_predictions_confident": len(rejected_conf),
        "rejected_precision_at_threshold": round(sum(1 for i in rejected_conf if truth[i] == "REJECTED") / len(rejected_conf), 4) if rejected_conf else None,
        "rejected_precision_without_threshold": round(sum(1 for i in rejected_all if truth[i] == "REJECTED") / len(rejected_all), 4) if rejected_all else None,
        "rejected_recall_at_threshold": round(sum(1 for i in rejected_conf if truth[i] == "REJECTED") / max(1, truth.count("REJECTED")), 4),
    }
    hard = [i for i, r in enumerate(rows) if r.get("hard_negative")]
    if hard:
        out["hard_negatives"] = {
            "emails": len(hard),
            "rules_accuracy": round(sum(1 for i in hard if rule_pred[i] == truth[i]) / len(hard), 4),
            "model_accuracy": round(sum(1 for i in hard if model_pred[i] == truth[i]) / len(hard), 4),
        }
    errors = [{"id": rows[i]["id"], "truth": truth[i], "model": model_pred[i], "rules": rule_pred[i]} for i in range(len(rows)) if model_pred[i] != truth[i]]
    out["model_errors"] = errors[:40]
    out["model_error_count"] = len(errors)
    return out


def markdown(results: dict) -> str:
    lines = ["# Email status classifier: evaluation report (generated)", "",
             "Generated by `python ml/evaluate.py`. Do not edit by hand. See `ml/model_cards/email_classifier_v1.md` for what the model is and is not.", "",
             f"Model `{results['model_version']}`, confidence threshold {results['threshold']}, {results['artefact_bytes']} bytes. Target stated in advance (SC-104): "
             f"precision of REJECTED predictions at the threshold of at least {TARGET_REJECTED_PRECISION}.", ""]
    for key in ("synthetic_test", "handwritten"):
        r = results[key]
        label = "Synthetic test split (templates never seen in training)" if key == "synthetic_test" else "Hand-authored set (written by the agent, not real emails, never used for training or tuning)"
        lines += [f"## {label}", "", f"{r['emails']} emails, classes {r['class_counts']}.", "",
                  "| | Accuracy | Macro-F1 | 95% CI (bootstrap) |", "|---|---|---|---|"]
        for name in ("rules_baseline", "model"):
            m = r[name]
            lines.append(f"| {name.replace('_', ' ')} | {m['accuracy']:.3f} | {m['macro_f1']:.3f} | {m['macro_f1_95_ci_bootstrap'][0]:.3f} to {m['macro_f1_95_ci_bootstrap'][1]:.3f} |")
        lines += ["", "Per class (precision / recall / F1):", "", "| Class | Rules baseline | Model |", "|---|---|---|"]
        for c in CLASSES:
            b, m = r["rules_baseline"]["per_class"][c], r["model"]["per_class"][c]
            lines.append(f"| {c} | {b['precision']:.2f} / {b['recall']:.2f} / {b['f1']:.2f} | {m['precision']:.2f} / {m['recall']:.2f} / {m['f1']:.2f} |")
        t = r["model"]["at_threshold"]
        lines += ["", f"At the published threshold ({t['threshold']}): {t['confident_share']:.1%} of emails are 'confident'; accuracy when confident "
                  f"{t['accuracy_when_confident']}; REJECTED precision at the threshold **{t['rejected_precision_at_threshold']}** "
                  f"({t['rejected_predictions_confident']} confident REJECTED predictions, recall {t['rejected_recall_at_threshold']}); without the threshold {t['rejected_precision_without_threshold']}.", ""]
        if "hard_negatives" in r:
            h = r["hard_negatives"]
            lines += [f"Hard negatives (wording that contains another class's word): {h['emails']} emails; rules accuracy {h['rules_accuracy']}, model accuracy {h['model_accuracy']}.", ""]
        cal = r["model"]["calibration"]
        lines += [f"Calibration: expected calibration error {cal['expected_calibration_error']}.", "", "| Confidence | Emails | Mean confidence | Accuracy |", "|---|---|---|---|"]
        lines += [f"| {b['confidence_range'][0]} to {b['confidence_range'][1]} | {b['emails']} | {b['mean_confidence']} | {b['accuracy']} |" for b in cal["bins"]]
        lines += ["", "Model confusion matrix (rows = truth, columns = prediction):", "", "| truth \\ pred | " + " | ".join(CLASSES) + " |", "|---|" + "---|" * len(CLASSES)]
        lines += [f"| {t} | " + " | ".join(str(r['model']['confusion'][t][p]) for p in CLASSES) + " |" for t in CLASSES]
        lines.append("")
    lines += ["## Reading these results honestly", "",
              "- The synthetic labels are correct by construction and the templates are few, so scores on synthetic data say how well the code and the method work, not how the model performs on real mail.",
              "- The hand-authored set is closer to real wording but small (100 emails), written by the same agent that wrote the rules baseline, and labelled by one reader with no second annotator. Confidence intervals are wide.",
              "- No real emails were available. Until consented real emails are collected and labelled (task T152), no claim about real-world accuracy is made.",
              f"- Target met on the synthetic test split: **{results['target_met']['synthetic_test']}**; on the hand-authored set: **{results['target_met']['handwritten']}**.", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    rules, classifier_module = backend_modules.load("email_rules"), backend_modules.load("email_classifier")
    model = classifier_module.get_classifier()
    synthetic = [r for r in load_jsonl(ML / "data" / "synthetic" / "emails.jsonl") if r["split"] == "test"]
    handwritten = load_jsonl(ML / "data" / "handwritten" / "emails.jsonl")
    results = {
        "model_version": model.version, "threshold": model.threshold, "artefact_bytes": classifier_module.ARTEFACT.stat().st_size, "seed": args.seed,
        "synthetic_test": evaluate_set("synthetic_test", synthetic, rules, model, model.threshold, args.seed),
        "handwritten": evaluate_set("handwritten", handwritten, rules, model, model.threshold, args.seed),
    }
    results["target_met"] = {
        k: (results[k]["model"]["at_threshold"]["rejected_precision_at_threshold"] or 0) >= TARGET_REJECTED_PRECISION for k in ("synthetic_test", "handwritten")
    }
    RESULTS.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    REPORT.write_text(markdown(results), encoding="utf-8")
    for k in ("synthetic_test", "handwritten"):
        r = results[k]
        print(f"{k}: rules acc {r['rules_baseline']['accuracy']} macroF1 {r['rules_baseline']['macro_f1']} | model acc {r['model']['accuracy']} macroF1 {r['model']['macro_f1']} "
              f"| REJECTED precision@threshold {r['model']['at_threshold']['rejected_precision_at_threshold']} (target met: {results['target_met'][k]})")


if __name__ == "__main__":
    main()
