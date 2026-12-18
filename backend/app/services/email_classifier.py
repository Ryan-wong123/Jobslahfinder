"""Pure-Python scorer for the trained email-stage model (spec FR-070, FR-076, research R-07).

Training happens offline with scikit-learn (``ml/train_email_classifier.py``) and exports a JSON artefact: vocabulary with inverse document
frequencies, a multinomial logistic-regression weight matrix, the class order, and the confidence threshold chosen on validation data. This module
re-implements exactly the transformation scikit-learn's ``TfidfVectorizer`` and ``LogisticRegression`` apply (tokenise, 1 to 2 grams, sublinear term
frequency, idf, L2 norm, softmax), so the web and worker images need no numpy, scipy or scikit-learn. A parity test proves the scores equal
scikit-learn's. It uses only the standard library, loads once, and never makes a network request or stores the text it scores.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

ARTEFACT = Path(__file__).resolve().parents[1] / "data" / "models" / "email_classifier.v1.json"
MAX_CHARS = 20_000
TOKEN = re.compile(r"(?u)\b\w\w+\b")  # scikit-learn's default token pattern


class ModelUnavailable(Exception):
    """The artefact is missing, unreadable or fails its own consistency checks (callers fall back to the rules baseline)."""


def normalise(text: str) -> str:
    """NFKC, capped length. Lower-casing and tokenising are done by ``features`` exactly as the vectoriser does."""
    return unicodedata.normalize("NFKC", text[:MAX_CHARS])


def ngrams(tokens: list[str], low: int, high: int) -> list[str]:
    grams: list[str] = []
    for n in range(low, high + 1):
        for i in range(len(tokens) - n + 1):
            grams.append(" ".join(tokens[i : i + n]))
    return grams


@dataclass(frozen=True)
class Prediction:
    label: str
    confidence: float
    probabilities: dict[str, float]
    model_version: str

    def band(self, threshold: float) -> str:
        return "confident" if self.confidence >= threshold else "possible"


class EmailClassifier:
    def __init__(self, artefact: dict) -> None:
        try:
            self.version: str = artefact["version"]
            self.classes: list[str] = list(artefact["classes"])
            vec = artefact["vectorizer"]
            self.ngram_range = (int(vec["ngram_range"][0]), int(vec["ngram_range"][1]))
            self.sublinear_tf: bool = bool(vec["sublinear_tf"])
            self.vocabulary: dict[str, int] = {term: i for i, term in enumerate(vec["vocabulary"])}
            self.idf: list[float] = [float(v) for v in vec["idf"]]
            self.coef: list[list[float]] = [[float(v) for v in row] for row in artefact["model"]["coef"]]
            self.intercept: list[float] = [float(v) for v in artefact["model"]["intercept"]]
            self.threshold: float = float(artefact["confidence_threshold"])
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise ModelUnavailable("artefact has a missing or malformed field") from error
        size = len(self.vocabulary)
        if not (len(self.idf) == size and len(self.coef) == len(self.classes) == len(self.intercept) and all(len(r) == size for r in self.coef)):
            raise ModelUnavailable("artefact dimensions disagree")
        if not (0.0 < self.threshold <= 1.0) or len(set(self.classes)) != len(self.classes):
            raise ModelUnavailable("artefact values out of range")

    def features(self, text: str) -> dict[int, float]:
        tokens = TOKEN.findall(normalise(text).lower())
        counts: dict[int, int] = {}
        for gram in ngrams(tokens, *self.ngram_range):
            index = self.vocabulary.get(gram)
            if index is not None:
                counts[index] = counts.get(index, 0) + 1
        weights = {
            i: ((1.0 + math.log(c)) if self.sublinear_tf else float(c)) * self.idf[i] for i, c in counts.items()
        }
        norm = math.sqrt(sum(w * w for w in weights.values()))
        return {i: w / norm for i, w in weights.items()} if norm > 0 else {}

    def predict(self, text: str) -> Prediction:
        x = self.features(text)
        scores = [b + sum(row[i] * v for i, v in x.items()) for row, b in zip(self.coef, self.intercept)]
        top = max(scores)
        exps = [math.exp(s - top) for s in scores]
        total = sum(exps)
        probs = [e / total for e in exps]
        best = max(range(len(probs)), key=probs.__getitem__)
        return Prediction(self.classes[best], probs[best], dict(zip(self.classes, probs)), self.version)


def load_file(path: Path) -> EmailClassifier:
    try:
        data = path.read_bytes()
        artefact = json.loads(data)
    except (OSError, ValueError) as error:
        raise ModelUnavailable("artefact unreadable") from error
    declared = artefact.get("sha256_of_payload") if isinstance(artefact, dict) else None
    if declared is not None:
        payload = {k: v for k, v in artefact.items() if k != "sha256_of_payload"}
        actual = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if actual != declared:
            raise ModelUnavailable("artefact checksum mismatch")
    return EmailClassifier(artefact)


@lru_cache(maxsize=1)
def get_classifier() -> EmailClassifier:
    """The shipped model, loaded once per process. Raises ModelUnavailable (callers use the rules baseline instead)."""
    return load_file(ARTEFACT)


def clear_cache() -> None:
    get_classifier.cache_clear()
