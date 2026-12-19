"""Evaluate the red-flag rule set on the Singapore-style test set (task T198; spec FR-087 to FR-089, FR-093).

There is **no trained component** in the red-flag check: it is a documented rule set (``backend/app/services/redflags.py``), so there is no public
training set and no domain shift to measure between training and test data. What this report measures instead is how the rules behave on 84 postings
written to imitate Singapore wording, and it states plainly why that is optimistic. Deterministic; run: python ml/evaluate_redflags.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import backend_modules

ML = Path(__file__).resolve().parent
DATA = ML / "data" / "redflags" / "singapore_style_test.jsonl"
RESULTS = ML / "reports" / "redflags_results.json"
REPORT = ML / "reports" / "redflags_report.md"


def load_rows() -> list[dict]:
    return [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines()]


def wilson(successes: int, n: int, z: float = 1.96) -> list[float | None]:
    if n == 0:
        return [None, None]
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def rate(num: int, den: int) -> dict:
    return {"value": None if den == 0 else round(num / den, 3), "num": num, "den": den, "ci95": wilson(num, den)}


def evaluate() -> dict:
    module = backend_modules.load("redflags")
    rows = load_rows()
    predictions = {r["id"]: set(module.check(r["text"])["categories"]) for r in rows}
    per_category = {}
    for category in module.CATEGORIES:
        tp = sum(1 for r in rows if category in predictions[r["id"]] and category in r["labels"])
        fp = sum(1 for r in rows if category in predictions[r["id"]] and category not in r["labels"])
        fn = sum(1 for r in rows if category not in predictions[r["id"]] and category in r["labels"])
        paraphrase = [r for r in rows if category in r["labels"] and r["kind"] == "paraphrase"]
        plain = [r for r in rows if category in r["labels"] and r["kind"] != "paraphrase"]
        per_category[category] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": rate(tp, tp + fp), "recall": rate(tp, tp + fn),
            "recall_plain_wording": rate(sum(1 for r in plain if category in predictions[r["id"]]), len(plain)),
            "recall_paraphrased_wording": rate(sum(1 for r in paraphrase if category in predictions[r["id"]]), len(paraphrase)),
        }
    clean = [r for r in rows if not r["labels"]]
    hard = [r for r in clean if r["kind"] == "hard_negative"]
    flagged_posting = [r for r in rows if r["labels"] and predictions[r["id"]]]
    return {
        "rules_version": module.RULES_VERSION,
        "n_postings": len(rows),
        "n_with_flags": sum(1 for r in rows if r["labels"]),
        "n_clean": len(clean),
        "n_hard_negatives": len(hard),
        "per_category": per_category,
        "any_warning_recall": rate(len(flagged_posting), sum(1 for r in rows if r["labels"])),
        "clean_postings_with_a_false_flag": rate(sum(1 for r in clean if predictions[r["id"]]), len(clean)),
        "hard_negatives_with_a_false_flag": rate(sum(1 for r in hard if predictions[r["id"]]), len(hard)),
        "errors": [
            {"id": r["id"], "truth": sorted(r["labels"]), "predicted": sorted(predictions[r["id"]])}
            for r in rows if set(r["labels"]) != predictions[r["id"]]
        ],
    }


def fmt(r: dict) -> str:
    if r["value"] is None:
        return "n/a"
    return f"{r['value']:.3f} ({r['num']}/{r['den']}; 95% {r['ci95'][0]:.2f} to {r['ci95'][1]:.2f})"


def markdown(res: dict) -> str:
    lines = [
        "# Red-flag rule set: evaluation report (generated)", "",
        f"Rules `{res['rules_version']}`; test set `ml/data/redflags/singapore_style_test.jsonl` ({res['n_postings']} postings: {res['n_with_flags']} with at least one warning sign, "
        f"{res['n_clean']} without, of which {res['n_hard_negatives']} are hard negatives such as a real recruiter using WhatsApp). Regenerate with `python ml/evaluate_redflags.py`; a test fails if this file is stale.", "",
        "## What this does and does not show", "",
        "- **No trained component exists**, so there is no public training data and no train-to-test domain shift to report (FR-088). An optional classifier was deliberately not built: with no real labelled postings, any model would only learn the author's own templates.",
        "- **The test postings are written by the agent**, imitating Singapore job-portal and chat-group wording. They are not real postings and not scraped. The same author wrote the rules, so these numbers are **optimistic** and are not an estimate of real-world accuracy. One labeller; no second annotator.",
        "- The rules were frozen before this evaluation and were **not tuned** after seeing the errors below. About a quarter of the positives deliberately use wording the rules do not know, to show recall honestly.",
        "- The product never calls a posting good: with no flags it says \"No warning signs found by this check.\" (FR-089).", "",
        "## Per warning type", "",
        "| Warning type | Precision | Recall | Recall, plain wording | Recall, paraphrased wording |", "|---|---|---|---|---|",
    ]
    for category in backend_modules.load("redflags").CATEGORIES:
        m = res["per_category"][category]
        lines.append(f"| {category.replace('_', ' ')} | {fmt(m['precision'])} | {fmt(m['recall'])} | {fmt(m['recall_plain_wording'])} | {fmt(m['recall_paraphrased_wording'])} |")
    lines += [
        "", "## Whole posting", "",
        f"- Postings with at least one real warning sign that got at least one flag: {fmt(res['any_warning_recall'])}.",
        f"- Postings without warning signs that received a false flag: {fmt(res['clean_postings_with_a_false_flag'])}.",
        f"- Hard negatives (legitimate wording that looks like a warning) that received a false flag: {fmt(res['hard_negatives_with_a_false_flag'])}.", "",
        "## Every disagreement (nothing hidden)", "", "| Posting | Written to show | Rules said |", "|---|---|---|",
    ]
    for e in res["errors"]:
        lines.append(f"| {e['id']} | {', '.join(e['truth']) or 'none'} | {', '.join(e['predicted']) or 'none'} |")
    lines += ["", "Typical misses: paraphrases ('top up into our welfare pot', 'ping the number in the picture'), a bare 'Deposit of $300 to be sent', 'Urgent:' without the word hiring, 'Hiring immediately' and 'Final call'. "
              "Typical false flags: a named client introduced as 'our client' by a licensed agency, 'urgent hiring' or 'apply now' in an ordinary posting, and a recruiter who confirms a time on WhatsApp after the application. "
              "These are why every flag is worded as a possible warning sign with its quoted phrase and a reason, never as a verdict.", ""]
    return "\n".join(lines)


def main() -> None:
    res = evaluate()
    RESULTS.write_text(json.dumps(res, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    REPORT.write_text(markdown(res), encoding="utf-8")
    print(markdown(res))


if __name__ == "__main__":
    main()
