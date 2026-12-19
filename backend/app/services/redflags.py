"""Job-posting warning-sign check (spec US7, FR-087 to FR-089, research R-08 style: rules first, documented, measurable).

A fixed, documented rule set looks for four kinds of wording in a pasted posting: requests for money, moving the conversation to a private
messaging app or personal mailbox, an employer that is not named, and pressure to act quickly. Each flag quotes the matching phrase and says why
it was raised. This module is stdlib-only (like ``email_rules``), makes no network request, uses no model and reads nothing but the text it is given.

What it cannot do, and says so: wording is only a hint. Real recruiters sometimes use WhatsApp or say "our client"; scams often use none of these words. The
result therefore never says a posting is good, only what this check did or did not find (FR-089).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

RULES_VERSION = "redflags-rules-v1"
MAX_FLAGS = 12
MAX_PHRASE = 120
CATEGORIES = ("fee_request", "off_platform_contact", "missing_employer_identity", "pressure_wording")

WHY = {
    "fee_request": "Genuine employers do not normally ask applicants to pay anything to be hired, trained or onboarded. Check with the employer through an official channel before paying.",
    "off_platform_contact": "Moving to a private messaging app or personal mailbox takes the conversation away from the job portal and the company. Some real recruiters do this, so confirm who you are talking to.",
    "missing_employer_identity": "The posting does not name the employer. Recruitment agencies sometimes hide a client's name for a time, but you should know who you would work for before sharing personal documents.",
    "pressure_wording": "Wording that pushes you to act immediately leaves little time to check. Many real postings say 'urgent', so treat this as a prompt to slow down, not a verdict.",
}

# (rule id, category, pattern). Patterns run on the original text, case-insensitively.
_RULES: tuple[tuple[str, str, str], ...] = (
    ("fee-01", "fee_request", r"\b(registration|admin(istration)?|processing|training|onboarding|placement|application|screening|security|uniform|medical|visa|agency) (fee|fees|charge|charges|deposit)\b"),
    ("fee-02", "fee_request", r"\b(pay|paying|transfer|send|remit)\b[^.\n]{0,40}\b(fee|fees|deposit|a small amount|some money|upfront|in advance)\b"),
    ("fee-03", "fee_request", r"\b(refundable|security) deposit\b"),
    ("fee-04", "fee_request", r"\b(buy|purchase)\b[^.\n]{0,30}\b(your own |own |a |the )?(starter kit|equipment|laptop|phone|software|training (materials|package))\b"),
    ("fee-05", "fee_request", r"\b(gift ?cards?|itunes card|google play card|bitcoin|usdt|crypto(currency)?)\b"),
    ("fee-06", "fee_request", r"\b(paynow|grabpay|bank transfer)\b[^.\n]{0,40}\b(before|first|to secure|to confirm|to reserve)\b"),
    ("off-01", "off_platform_contact", r"\b(whats ?app|telegram|wechat|we chat|signal app|line app|viber)\b"),
    ("off-02", "off_platform_contact", r"\b[\w.+-]+@(gmail|yahoo|hotmail|outlook|qq|163|proton(mail)?)\.(com|me|sg)\b"),
    ("off-03", "off_platform_contact", r"\b(dm|pm|inbox) (us|me)\b|\b(text|sms|message) (us|me)( on| at| via)?\b"),
    ("off-04", "off_platform_contact", r"\bcontact (us|me|our (hr|recruiter|consultant)) (on|via|through) (whats|tele|wechat|sms|text)"),
    ("emp-01", "missing_employer_identity", r"\b(company|employer|client) (name )?(is |will be |to be )?(withheld|undisclosed|not disclosed|confidential|kept confidential)\b"),
    ("emp-02", "missing_employer_identity", r"\bconfidential (company|employer|client|mnc|organi[sz]ation)\b"),
    ("emp-03", "missing_employer_identity", r"\b(name|identity) (will|to) be (disclosed|revealed|shared) (during|at|after|upon)\b"),
    ("emp-04", "missing_employer_identity", r"\bour (client|principal)\b|\b(a |an )?(reputable|leading|well-known|renowned|established) (mnc|company|firm|organi[sz]ation|multinational)\b(?! (called|named))"),
    ("prs-01", "pressure_wording", r"\burgent(ly)? (hiring|need|required|recruitment|vacanc)\w*"),
    ("prs-02", "pressure_wording", r"\b(limited|only (a )?few|last \w+) (slots|vacancies|positions|openings|places)( left| available)?\b|\bonly \d+ (slots|vacancies|positions|openings|places) (left|remaining|available)\b"),
    ("prs-03", "pressure_wording", r"\b(apply|reply|respond|register|confirm|decide)\b[^.\n]{0,25}\b(now|today|immediately|asap|within \d+ ?(hours?|hrs?|minutes?|mins?))\b"),
    ("prs-04", "pressure_wording", r"\b(offer|slot|position|opportunity|vacancy) (will )?(expires?|ends?|closes?|is only valid|valid only)\b[^.\n]{0,20}\b(today|tonight|tomorrow|soon|\d+ ?(hours?|hrs?))\b"),
    ("prs-05", "pressure_wording", r"\b(don'?t|do not) (miss|delay|wait)\b|\bact (fast|now|quickly)\b|\bhurry\b"),
    ("prs-06", "pressure_wording", r"\b(immediate|start (today|tomorrow|immediately))\b[^.\n]{0,15}\b(start|joining|commence)\b|\bstart (today|tomorrow|immediately)\b"),
)
_COMPILED = tuple((rid, cat, re.compile(pat, re.IGNORECASE)) for rid, cat, pat in _RULES)
# "no registration fee", "we never ask for a deposit", "free of charge": a negation shortly before a fee phrase cancels it.
_NEGATION = re.compile(r"\b(no|not|never|without|zero|nor|don'?t|do not|doesn'?t|does not|free of|free from)\b[^.\n]{0,30}$", re.IGNORECASE)

NO_FLAGS = "No warning signs found by this check."
NO_FLAGS_NOTE = "This is not a judgement about the employer. The check only looks at a few kinds of wording, so look up the employer yourself before sharing documents or paying anything."
FOUND_NOTE = "These are possible warning signs from wording alone, not proof. Check the employer through an official channel."


@dataclass(frozen=True)
class Flag:
    rule_id: str
    category: str
    phrase: str
    why: str

    def as_dict(self) -> dict[str, str]:
        return {"rule_id": self.rule_id, "category": self.category, "phrase": self.phrase, "why": self.why}


def _squash(value: str) -> str:
    return " ".join(value.split())


def check(text: str) -> dict:
    """Return flags (quoted phrase, rule id, category, reason) for ``text``. Deterministic; the same text always gives the same result."""
    found: list[tuple[int, int, Flag]] = []
    for rule_id, category, pattern in _COMPILED:
        for match in pattern.finditer(text):
            if category == "fee_request" and _NEGATION.search(text[max(0, match.start() - 40): match.start()]):
                continue
            found.append((match.start(), match.end(), Flag(rule_id, category, _squash(match.group(0))[:MAX_PHRASE], WHY[category])))
            if len(found) >= 4 * MAX_FLAGS:
                break
    # A phrase inside a longer phrase of the same kind is the same warning sign: keep the longer one, and one flag per distinct phrase.
    kept: list[tuple[int, int, Flag]] = []
    for start, end, flag in sorted(found, key=lambda item: (item[0], -(item[1] - item[0]))):
        if any(k.category == flag.category and ks <= start and end <= ke for ks, ke, k in kept):
            continue
        if any(k.category == flag.category and k.phrase.lower() == flag.phrase.lower() for _, _, k in kept):
            continue
        kept.append((start, end, flag))
    flags = [flag for _, _, flag in kept[:MAX_FLAGS]]
    categories = [c for c in CATEGORIES if any(f.category == c for f in flags)]
    return {
        "rules_version": RULES_VERSION,
        "flags": [f.as_dict() for f in flags],
        "categories": categories,
        "summary": f"{len(flags)} possible warning sign{'s' if len(flags) != 1 else ''} found by this check." if flags else NO_FLAGS,
        "note": FOUND_NOTE if flags else NO_FLAGS_NOTE,
        "is_suggestion": True,
    }
