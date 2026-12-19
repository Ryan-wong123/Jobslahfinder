"""ML tests (tasks T153, T157, T158; spec FR-076, FR-093, FR-094): data hygiene, scorer parity with scikit-learn, and reproducibility."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

import backend_modules
import evaluate
import train_email_classifier as trainer

ML = Path(__file__).resolve().parents[1]
CLASSES = trainer.CLASSES
classifier_module = backend_modules.load("email_classifier")


def rows(path: str) -> list[dict]:
    return [json.loads(line) for line in (ML / path).read_text(encoding="utf-8").splitlines()]


SYNTHETIC = rows("data/synthetic/emails.jsonl")
HAND = rows("data/handwritten/emails.jsonl")


# ------------------------------------------------------------------------ data hygiene -----------------------------------------

def test_synthetic_data_is_balanced_labelled_and_templates_never_cross_splits() -> None:
    assert len(SYNTHETIC) == 3000
    for split, expected in (("train", 360), ("val", 90), ("test", 150)):
        for label in CLASSES:
            assert sum(1 for r in SYNTHETIC if r["split"] == split and r["label"] == label) == expected
    templates: dict[str, set[str]] = {}
    for r in SYNTHETIC:
        templates.setdefault(r["template"], set()).add(r["split"])
    assert all(len(s) == 1 for s in templates.values()), "a template appears in two splits"
    assert {r["label"] for r in SYNTHETIC} == set(CLASSES)
    assert len({r["id"] for r in SYNTHETIC}) == len(SYNTHETIC)
    assert 0.1 < sum(r["hard_negative"] for r in SYNTHETIC) / len(SYNTHETIC) < 0.3
    assert all(r["source"] == "synthetic" for r in SYNTHETIC)


def test_hand_authored_set_is_balanced_labelled_and_marked_not_real() -> None:
    assert len(HAND) == 100 and {r["label"] for r in HAND} == set(CLASSES)
    assert all(sum(1 for r in HAND if r["label"] == c) == 20 for c in CLASSES)
    assert all(r["source"] == "handwritten_by_agent_not_real" for r in HAND)
    assert len({r["id"] for r in HAND}) == 100 and len({r["text"] for r in HAND}) == 100


def test_the_held_out_sets_do_not_overlap_the_development_set() -> None:
    dev = {r["text"] for r in SYNTHETIC if r["split"] in ("train", "val")}
    assert not dev & {r["text"] for r in SYNTHETIC if r["split"] == "test"}
    assert not dev & {r["text"] for r in HAND}
    assert not {r["text"] for r in SYNTHETIC} & {r["text"] for r in HAND}


def test_no_real_person_or_company_data_in_the_data() -> None:
    blob = " ".join(r["text"] for r in SYNTHETIC + HAND)
    for needle in ("@gmail", "@yahoo", "@hotmail", "http://", "https://", "+65 "):
        assert needle not in blob


def test_generators_are_deterministic_and_match_the_committed_files(tmp_path) -> None:
    sys.path.insert(0, str(ML / "data"))
    import generate_synthetic

    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in generate_synthetic.generate(7)) + "\n"
    assert hashlib.sha256(text.encode()).hexdigest() == hashlib.sha256((ML / "data/synthetic/emails.jsonl").read_bytes()).hexdigest()
    assert text != "\n".join(json.dumps(r, ensure_ascii=False) for r in generate_synthetic.generate(8)) + "\n"
    out = subprocess.run([sys.executable, str(ML / "data/handwritten/build_handwritten.py")], capture_output=True, text=True, check=True)
    assert "wrote 100 emails" in out.stdout
    assert [json.loads(line) for line in (ML / "data/handwritten/emails.jsonl").read_text(encoding="utf-8").splitlines()] == HAND


# --------------------------------------------------------------------- scorer parity ---------------------------------------------

@pytest.fixture(scope="module")
def fitted():
    texts = [classifier_module.normalise(r["text"]) for r in SYNTHETIC if r["split"] in ("train", "val")]
    labels = [r["label"] for r in SYNTHETIC if r["split"] in ("train", "val")]
    c = json.loads((ML.parent / "backend/app/data/models/email_classifier.v1.json").read_text())["model"]["C"]
    vectorizer, model = trainer.new_pipeline(c)
    model.fit(vectorizer.fit_transform(texts), labels)
    return vectorizer, model


def test_the_pure_python_scorer_equals_scikit_learn_on_200_emails(fitted) -> None:
    vectorizer, model = fitted
    committed = classifier_module.get_classifier()
    sample = [r["text"] for r in SYNTHETIC if r["split"] == "test"][:140] + [r["text"] for r in HAND][:60]
    assert len(sample) == 200
    order = [list(model.classes_).index(c) for c in CLASSES]
    expected = model.predict_proba(vectorizer.transform([classifier_module.normalise(t) for t in sample]))[:, order]
    got = np.array([[committed.predict(t).probabilities[c] for c in CLASSES] for t in sample])
    assert np.abs(expected - got).max() < 1e-8
    assert [CLASSES[i] for i in expected.argmax(axis=1)] == [committed.predict(t).label for t in sample]


def test_edge_inputs_match_scikit_learn_too(fitted) -> None:
    vectorizer, model = fitted
    committed = classifier_module.get_classifier()
    order = [list(model.classes_).index(c) for c in CLASSES]
    for text in ["", "   ", "a", "ÅÄÖ naïve résumé", "谢谢 您好 面试", "INTERVIEW INTERVIEW interview " * 50, "x" * 30000, "unfortunately " * 5]:
        expected = model.predict_proba(vectorizer.transform([classifier_module.normalise(text)]))[0][order]
        got = np.array([committed.predict(text).probabilities[c] for c in CLASSES])
        assert np.abs(expected - got).max() < 1e-8, repr(text[:20])


# ------------------------------------------------------------------- reproducibility -----------------------------------------------

def test_retraining_reproduces_the_committed_artefact() -> None:
    payload, _ = trainer.train(7)
    committed = json.loads((ML.parent / "backend/app/data/models/email_classifier.v1.json").read_text())
    # The vocabulary comes from text only, so it must be identical everywhere. The fitted weights come from a numerical solver whose last digits can differ
    # between CPUs and BLAS builds with the same pinned library versions (found in CI on 2026-12-19: same lock, different machine), so weights and threshold must
    # agree closely, and the byte-exact checksum is required only where the whole payload really is identical.
    assert payload["vectorizer"]["vocabulary"] == committed["vectorizer"]["vocabulary"]
    assert abs(payload["confidence_threshold"] - committed["confidence_threshold"]) <= 0.02
    assert np.allclose(np.array(payload["model"]["coef"]), np.array(committed["model"]["coef"]), atol=1e-4)
    assert np.allclose(np.array(payload["model"]["intercept"]), np.array(committed["model"]["intercept"]), atol=1e-4)
    if payload["sha256_of_payload"] != committed["sha256_of_payload"]:
        import warnings

        warnings.warn("retrained artefact is numerically equal within 1e-4 but not byte-identical on this machine")


def test_the_committed_report_is_what_evaluate_regenerates() -> None:
    model, rules = classifier_module.get_classifier(), backend_modules.load("email_rules")
    synthetic = [r for r in SYNTHETIC if r["split"] == "test"]
    fresh = {
        "synthetic_test": evaluate.evaluate_set("synthetic_test", synthetic, rules, model, model.threshold, 7),
        "handwritten": evaluate.evaluate_set("handwritten", HAND, rules, model, model.threshold, 7),
    }
    committed = json.loads((ML / "reports/email_classifier_results.json").read_text())
    for key in fresh:
        assert fresh[key] == committed[key], f"ml/reports is stale for {key}: rerun python ml/evaluate.py"
    assert evaluate.markdown(committed) == (ML / "reports/email_classifier_report.md").read_text(encoding="utf-8")


def test_the_test_and_hand_sets_were_never_used_for_selection() -> None:
    log = json.loads((ML / "reports/email_classifier_training.json").read_text())
    artefact = json.loads((ML.parent / "backend/app/data/models/email_classifier.v1.json").read_text())
    assert artefact["training"]["rows"] == 2250 and "test split and hand-authored set never used" in artefact["training"]["data"]
    assert log["selected_C"] == artefact["model"]["C"] and log["threshold"] == artefact["confidence_threshold"]


def test_metric_helpers() -> None:
    truth = ["REJECTED", "REJECTED", "OTHER", "OTHER", "APPLIED"]
    pred = ["REJECTED", "OTHER", "OTHER", "REJECTED", "APPLIED"]
    assert evaluate.prf(truth, pred, "REJECTED") == {"precision": 0.5, "recall": 0.5, "f1": 0.5, "support": 2, "predicted": 2}
    assert evaluate.confusion(truth, pred)["REJECTED"]["OTHER"] == 1
    assert evaluate.macro_f1(["OFFER", "INTERVIEW"], ["OFFER", "INTERVIEW"]) == pytest.approx(0.4)  # only 2 of 5 classes present
    low, high = evaluate.bootstrap_ci(["OTHER"] * 30 + ["OFFER"] * 30, ["OTHER"] * 30 + ["OFFER"] * 30, 1, 200)
    assert low <= high <= 1.0


# ------------------------------------------------------------------- red-flag rules (T198) --------------------------------------------

def test_redflag_report_is_what_evaluate_redflags_regenerates() -> None:
    import evaluate_redflags

    fresh = evaluate_redflags.evaluate()
    committed = json.loads((ML / "reports/redflags_results.json").read_text())
    assert fresh == committed, "ml/reports/redflags_* is stale: rerun python ml/evaluate_redflags.py"
    assert evaluate_redflags.markdown(committed) == (ML / "reports/redflags_report.md").read_text(encoding="utf-8")


def test_redflag_test_set_is_well_formed_and_never_says_safe() -> None:
    import evaluate_redflags

    rows = evaluate_redflags.load_rows()
    assert len({r["id"] for r in rows}) == len(rows) == 84
    assert all(set(r["labels"]) <= {"fee_request", "off_platform_contact", "missing_employer_identity", "pressure_wording"} for r in rows)
    module = backend_modules.load("redflags")
    for r in rows:
        out = json.dumps(module.check(r["text"])).lower()
        assert "safe" not in out and "legitimate" not in out and "genuine posting" not in out
