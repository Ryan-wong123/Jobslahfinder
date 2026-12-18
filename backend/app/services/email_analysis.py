"""Email analysis for status suggestions (spec US3, FR-069 to FR-078, constitution IV).

Everything here treats the email as hostile, untrusted text: it is parsed in memory with the standard library, tags are stripped as text (never
rendered), the text is capped, nothing is fetched, nothing is executed, and the text is **never** placed in a prompt (classification is the local
scorer or keyword rules). The raw text is not kept: callers store only the stage, confidence, sender domain, date, a short masked excerpt and the
candidate applications (ids and reason codes).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser

from app.models.application import Application
from app.services import email_rules
from app.services.email_classifier import MAX_CHARS, ModelUnavailable, get_classifier, normalise

MAX_EML_BYTES = 1_000_000
MAX_MIME_PARTS = 40
MAX_EXCERPT = 200
MAX_CANDIDATES = 3
MIN_CANDIDATE_SCORE = 0.35
RULES_VERSION = "rules-v1"
STAGE_TO_STATUS = {"APPLIED": "APPLIED", "INTERVIEW": "INTERVIEWING", "OFFER": "OFFER", "REJECTED": "REJECTED", "OTHER": None}

_DOMAIN = re.compile(r"^(?=.{1,255}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_LONG_DIGITS = re.compile(r"\d[\d \-]{6,}\d")
_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]")
_SUFFIXES = {"pte", "ltd", "limited", "inc", "llc", "llp", "group", "holdings", "holding", "singapore", "sg", "co", "company", "corp", "corporation", "the", "and", "services", "service"}
_TITLE_STOP = {"and", "the", "for", "with", "senior", "junior", "executive", "associate", "assistant", "manager", "officer", "specialist", "lead", "part", "time", "full"}


class EmailRejected(ValueError):
    """The submitted email cannot be processed (too large, not an email, unreadable). The message is generic and safe to show."""


@dataclass(frozen=True)
class ParsedEmail:
    text: str
    subject: str | None = None
    sender_domain: str | None = None
    received_on: date | None = None


@dataclass(frozen=True)
class Candidate:
    application_id: int
    score: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Analysis:
    stage: str
    confidence: float
    band: str
    model_version: str
    suggested_status: str | None
    sender_domain: str | None
    received_on: date | None
    excerpt: str | None
    content_hash: str
    candidates: tuple[Candidate, ...] = field(default_factory=tuple)


# --------------------------------------------------------------------------------------------------------- parsing -------------

class _TextOnly(HTMLParser):
    """Collects visible text from HTML. Script and style contents are dropped; nothing is rendered or fetched."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag in {"script", "style", "head", "title"}:
            self._skip += 1
        elif tag in {"br", "p", "div", "tr", "li", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "head", "title"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    parser = _TextOnly()
    try:
        parser.feed(markup[: MAX_CHARS * 4])
        parser.close()
    except Exception:  # noqa: BLE001 - html.parser can raise on pathological input; the text so far is still usable
        pass
    return "".join(parser.parts)


def clean(text: str) -> str:
    """Remove control and bidirectional-override characters and normalise newlines. The result is still untrusted text."""
    text = _CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))
    return text[:MAX_CHARS]


def sender_domain_of(header_value: str | None) -> str | None:
    if not header_value or len(header_value) > 1000:
        return None
    for _name, address in getaddresses([header_value])[:1]:
        domain = address.rpartition("@")[2].strip().lower()
        if _DOMAIN.match(domain):
            return domain
    return None


def _plausible_date(value: datetime | None, now: datetime | None = None) -> date | None:
    if value is None:
        return None
    now = now or datetime.now(timezone.utc)
    day = value.date()
    return day if now.date() - timedelta(days=3650) <= day <= now.date() + timedelta(days=2) else None


def parse_eml(data: bytes, now: datetime | None = None) -> ParsedEmail:
    if not data or len(data) > MAX_EML_BYTES:
        raise EmailRejected("The file is empty or too large.")
    if b"\x00" in data[:4096] or not re.match(rb"^\s*[\x21-\x39\x3b-\x7e]+:", data[:2048]):
        raise EmailRejected("This does not look like an email file.")
    try:
        message = BytesParser(policy=policy.default).parsebytes(data)
    except Exception as error:  # noqa: BLE001 - malformed MIME must never crash the request
        raise EmailRejected("The email could not be read.") from error
    plain: list[str] = []
    html: list[str] = []
    for count, part in enumerate(message.walk()):
        if count >= MAX_MIME_PARTS:
            break
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue  # attachments are discarded unread
        kind = part.get_content_type()
        if kind not in {"text/plain", "text/html"}:
            continue
        try:
            body = part.get_content()
        except Exception:  # noqa: BLE001 - bad charset or encoding in one part
            continue
        if isinstance(body, str):
            (plain if kind == "text/plain" else html).append(body)
    text = "\n".join(plain) if plain else html_to_text("\n".join(html))
    if not text.strip():
        raise EmailRejected("No readable text was found in the email.")
    try:
        received = _plausible_date(parsedate_to_datetime(str(message["date"]))) if message["date"] else None
    except (TypeError, ValueError, IndexError):
        received = None
    subject = str(message["subject"])[:300] if message["subject"] else None
    return ParsedEmail(text=clean(f"Subject: {subject}\n\n{text}" if subject else text), subject=subject, sender_domain=sender_domain_of(str(message["from"]) if message["from"] else None), received_on=received)


_HEADER_LINE = re.compile(r"^(from|subject|date|to|sent):\s*(.{0,300})$", re.IGNORECASE)


def parse_pasted(text: str, now: datetime | None = None) -> ParsedEmail:
    """A pasted email may start with copied headers. Read ``From``, ``Subject`` and ``Date`` from the first lines if present; keep the rest as text."""
    cleaned = clean(text)
    if not cleaned.strip():
        raise EmailRejected("Paste the text of an email.")
    domain = subject = received = None
    for line in cleaned.split("\n")[:15]:
        match = _HEADER_LINE.match(line.strip())
        if not match:
            continue
        key, value = match.group(1).lower(), match.group(2)
        if key == "from" and domain is None:
            domain = sender_domain_of(value)
        elif key == "subject" and subject is None:
            subject = value.strip() or None
        elif key in {"date", "sent"} and received is None:
            try:
                received = _plausible_date(parsedate_to_datetime(value.strip()))
            except (TypeError, ValueError, IndexError):
                received = None
    return ParsedEmail(text=cleaned, subject=subject, sender_domain=domain, received_on=received)


# ------------------------------------------------------------------------------------------------------- derived values -------

def content_hash(text: str) -> str:
    canonical = " ".join(normalise(text).lower().split())
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def mask(text: str) -> str:
    """Remove contact details and links from a snippet before it is stored (data minimisation)."""
    text = _URL.sub("[link]", text)
    text = _EMAIL.sub("[email]", text)
    return _LONG_DIGITS.sub("[number]", text)


def excerpt_for(text: str, stage: str) -> str | None:
    """The sentence that best supports the stage (the first matching a pattern for it), masked and cut to 200 characters; else the first body sentence."""
    body = text.split("\n\n", 1)[1] if text.lstrip().lower().startswith("subject:") and "\n\n" in text else text
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", body) if len(s.strip()) > 20]
    patterns = dict(email_rules._COMPILED).get(stage, ())  # noqa: SLF001 - shared pattern set, same module family
    chosen = next((s for s in sentences if any(p.search(s.lower()) for p in patterns)), sentences[0] if sentences else None)
    if chosen is None:
        return None
    masked = " ".join(mask(chosen).split())
    return masked[:MAX_EXCERPT].rstrip() or None


def _tokens(value: str, extra_stop: set[str]) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]{3,}", value.lower()) if t not in _SUFFIXES and t not in extra_stop]


def match_candidates(text: str, sender_domain: str | None, applications: list[Application]) -> tuple[Candidate, ...]:
    """Rank the user's own applications by how well the email mentions their company and title. Reason codes only; nothing is guessed below the floor."""
    lowered = " ".join(text.lower().split())
    results: list[Candidate] = []
    for application in applications:
        reasons: list[str] = []
        score = 0.0
        company_tokens = _tokens(application.company, set())
        phrase = " ".join(company_tokens)
        if phrase and phrase in lowered:
            score, _ = score + 0.6, reasons.append("company_in_text")
        elif company_tokens and sum(1 for t in company_tokens if t in lowered) / len(company_tokens) >= 0.5:
            score, _ = score + 0.4, reasons.append("company_partly_in_text")
        if sender_domain and any(len(t) >= 4 and t in sender_domain.split(".")[0] for t in company_tokens):
            score, _ = score + 0.25, reasons.append("sender_domain_matches_company")
        title_tokens = _tokens(application.title, _TITLE_STOP)
        title_phrase = " ".join(application.title.lower().split())
        if title_phrase and title_phrase in lowered:
            score, _ = score + 0.3, reasons.append("title_in_text")
        elif title_tokens and sum(1 for t in title_tokens if t in lowered) / len(title_tokens) >= 0.5:
            score, _ = score + 0.15, reasons.append("title_partly_in_text")
        if score >= MIN_CANDIDATE_SCORE:
            results.append(Candidate(application.id, round(min(score, 1.0), 3), tuple(reasons)))
    results.sort(key=lambda c: (-c.score, c.application_id))
    return tuple(results[:MAX_CANDIDATES])


def classify(text: str) -> tuple[str, float, str, str]:
    """``(stage, confidence, band, model version)``. The trained model is used when available; the keyword rules are the fallback (always 'possible')."""
    try:
        model = get_classifier()
    except ModelUnavailable:
        result = email_rules.classify(text)
        return result.label, result.confidence, "possible", RULES_VERSION
    prediction = model.predict(text)
    return prediction.label, round(prediction.confidence, 3), prediction.band(model.threshold), prediction.model_version


def analyse(parsed: ParsedEmail, applications: list[Application]) -> Analysis:
    stage, confidence, band, version = classify(parsed.text)
    return Analysis(
        stage=stage, confidence=confidence, band=band, model_version=version, suggested_status=STAGE_TO_STATUS[stage],
        sender_domain=parsed.sender_domain, received_on=parsed.received_on, excerpt=excerpt_for(parsed.text, stage),
        content_hash=content_hash(parsed.text), candidates=match_candidates(parsed.text, parsed.sender_domain, applications),
    )


PENDING_RETENTION_DAYS = 30


def purge_stale_suggestions(db, *, now: datetime | None = None, days: int = PENDING_RETENTION_DAYS) -> int:
    """Delete suggestions still PENDING after ``days`` days (data-model.md retention). Confirmed and dismissed ones stay: they explain a status change.
    Returns the number removed; counts only, never content."""
    from sqlalchemy import delete

    from app.models.email_suggestion import EmailSuggestion
    from app.models.enums import SuggestionState

    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=days)
    result = db.execute(delete(EmailSuggestion).where(EmailSuggestion.state == SuggestionState.PENDING.value, EmailSuggestion.created_at < cutoff))
    db.commit()
    return result.rowcount or 0
