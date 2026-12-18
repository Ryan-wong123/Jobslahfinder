"""T157, T159 (part): the pure-Python scorer and the rules baseline (spec FR-070, FR-076). No scikit-learn, numpy or network is needed;
parity with scikit-learn is proven by ``ml/tests/test_email_classifier.py``, which can import scikit-learn."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

import pytest

from app.services import email_classifier as module
from app.services import email_rules
from app.services.email_classifier import EmailClassifier, ModelUnavailable, Prediction, load_file, normalise

ARTEFACT = Path(module.ARTEFACT)
SERVICES = Path(__file__).resolve().parents[1] / "services"
LABELS = ["APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER"]

SAMPLES = {
    "APPLIED": "Subject: Application received - Data Analyst\n\nThank you for applying. We have received your application and it is under review. We will contact you if you are shortlisted.",
    "INTERVIEW": "Subject: Interview invitation\n\nWe would like to invite you to an interview for the role. Are you available on Thursday at 2:30pm? Please reply to confirm your slot.",
    "OFFER": "Subject: Offer of employment\n\nWe are pleased to offer you the position. Please find the offer letter attached; kindly sign and return it by Friday.",
    "REJECTED": "Subject: Update on your application\n\nUnfortunately we have decided to proceed with other candidates and will not be moving forward with your application. We wish you every success.",
    "OTHER": "Subject: 23 new jobs for you\n\nHere are the latest jobs matching your search. Set up an alert to get updates every morning. Unsubscribe any time.",
}


@pytest.fixture(scope="module")
def artefact() -> dict:
    return json.loads(ARTEFACT.read_text(encoding="utf-8"))


def test_the_shipped_artefact_loads_and_is_small(artefact) -> None:
    classifier = module.get_classifier()
    assert classifier.version == artefact["version"] == "email-tfidf-lr-v1"
    assert classifier.classes == LABELS and 0.3 <= classifier.threshold <= 0.95
    assert ARTEFACT.stat().st_size < 1_000_000
    assert len(classifier.vocabulary) == len(classifier.idf) == len(classifier.coef[0]) > 1000


def test_the_artefact_checksum_matches_its_payload(artefact) -> None:
    payload = {k: v for k, v in artefact.items() if k != "sha256_of_payload"}
    assert hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == artefact["sha256_of_payload"]


@pytest.mark.parametrize("label,text", sorted(SAMPLES.items()))
def test_clear_examples_get_the_right_stage(label, text) -> None:
    prediction = module.get_classifier().predict(text)
    assert prediction.label == label
    assert prediction.model_version == "email-tfidf-lr-v1"
    assert 0.2 <= prediction.confidence <= 1.0 and abs(sum(prediction.probabilities.values()) - 1.0) < 1e-9
    assert set(prediction.probabilities) == set(LABELS)


def test_confident_and_possible_bands_follow_the_threshold() -> None:
    classifier = module.get_classifier()
    strong = classifier.predict(SAMPLES["OFFER"])
    assert strong.band(classifier.threshold) == "confident"
    vague = classifier.predict("hello")
    assert vague.confidence < classifier.threshold and vague.band(classifier.threshold) == "possible"
    assert Prediction("OTHER", 0.5, {}, "v").band(0.5) == "confident" and Prediction("OTHER", 0.49, {}, "v").band(0.5) == "possible"


@pytest.mark.parametrize("text", ["", "   \n\t", "a", "谢谢 您好", "ÅÄÖ", "\u0000\u0001", "x" * 50_000, "interview " * 20_000])
def test_edge_inputs_never_raise_and_still_return_a_distribution(text) -> None:
    prediction = module.get_classifier().predict(text)
    assert prediction.label in LABELS and abs(sum(prediction.probabilities.values()) - 1.0) < 1e-9


def test_scoring_is_deterministic_and_text_is_not_kept() -> None:
    classifier = module.get_classifier()
    first, second = classifier.predict(SAMPLES["REJECTED"]), classifier.predict(SAMPLES["REJECTED"])
    assert first == second
    assert SAMPLES["REJECTED"][:30] not in repr(first) and SAMPLES["REJECTED"][:30] not in repr(vars(classifier))


def test_text_is_normalised_nfkc_and_capped() -> None:
    assert normalise("ＩＮＴＥＲＶＩＥＷ") == "INTERVIEW"
    assert len(normalise("a" * 30_000)) == module.MAX_CHARS
    classifier = module.get_classifier()
    assert classifier.predict("ＩＮＴＥＲＶＩＥＷ invitation").probabilities == classifier.predict("INTERVIEW invitation").probabilities
    assert classifier.predict("offer " + "z" * 25_000).probabilities == classifier.predict("offer " + "z" * 25_000 + "tail words never seen").probabilities


def test_text_beyond_the_cap_cannot_change_the_result() -> None:
    classifier = module.get_classifier()
    head = "x " * (module.MAX_CHARS // 2)
    assert classifier.predict(head + "unfortunately rejected").probabilities == classifier.predict(head).probabilities


def _tampered(artefact: dict, mutate) -> dict:
    copy_ = copy.deepcopy(artefact)
    mutate(copy_)
    return copy_


@pytest.mark.parametrize(
    "mutate",
    [
        lambda a: a.pop("classes"), lambda a: a.pop("vectorizer"), lambda a: a["model"].pop("coef"), lambda a: a["model"]["coef"].pop(),
        lambda a: a["vectorizer"]["idf"].pop(), lambda a: a["model"]["intercept"].append(0.0), lambda a: a.update(confidence_threshold=0.0),
        lambda a: a.update(confidence_threshold=2.0), lambda a: a.update(classes=["A", "A", "B", "C", "D"]), lambda a: a["model"].update(coef="nope"),
        lambda a: a["vectorizer"]["vocabulary"].__setitem__(0, 5) or a["vectorizer"].update(idf=["x"]),
    ],
)
def test_malformed_artefacts_are_refused(artefact, mutate) -> None:
    with pytest.raises(ModelUnavailable):
        EmailClassifier(_tampered(artefact, mutate))


def test_a_tampered_or_missing_file_is_refused(tmp_path, artefact) -> None:
    bad = tmp_path / "m.json"
    changed = copy.deepcopy(artefact)
    changed["model"]["intercept"][0] += 0.5  # payload edited, checksum left alone
    bad.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ModelUnavailable, match="checksum"):
        load_file(bad)
    with pytest.raises(ModelUnavailable):
        load_file(tmp_path / "missing.json")
    bad.write_text("not json", encoding="utf-8")
    with pytest.raises(ModelUnavailable):
        load_file(bad)


def test_scorer_modules_import_only_the_standard_library() -> None:
    allowed_roots = set(__import__("sys").stdlib_module_names) | {"__future__"}
    for name in ("email_classifier", "email_rules"):
        tree = ast.parse((SERVICES / f"{name}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and node.level == 0 else []
            for imported in names:
                assert imported.split(".")[0] in allowed_roots, f"{name} imports {imported}"


# ----------------------------------------------------------------------- rules baseline ---------------------------------------------

@pytest.mark.parametrize("label,text", sorted(SAMPLES.items()))
def test_rules_get_the_clear_examples_right(label, text) -> None:
    result = email_rules.classify(text)
    assert result.label == label
    assert (result.confidence == 0.5) == (label == "OTHER")


def test_rules_priority_offer_over_rejection_over_interview_over_applied() -> None:
    both = "We are pleased to offer you the role. Thank you for applying and for your interview."
    assert email_rules.classify(both).label == "OFFER"
    assert email_rules.classify("Thank you for applying. Unfortunately we will not be moving forward.").label == "REJECTED"
    assert email_rules.classify("Thank you for applying. We would like to invite you to an interview.").label == "INTERVIEW"
    assert email_rules.classify("").label == "OTHER" and email_rules.classify("newsletter").label == "OTHER"


def test_rules_known_weakness_is_documented_by_a_test() -> None:
    """A reschedule request containing 'unfortunately' is an INTERVIEW email; the keyword rules call it REJECTED. The trained model is evaluated on such hard cases."""
    text = "Unfortunately the interviewer is unavailable. Could we move your interview to Friday at 11am?"
    assert email_rules.classify(text).label == "REJECTED"


def test_rules_matches_name_patterns_not_email_text() -> None:
    result = email_rules.classify("We regret to inform you that SECRET-NAME was not successful.")
    assert result.label == "REJECTED" and "SECRET-NAME" not in repr(result)
