"""Keyword-and-pattern baseline for recruiter and job-portal email stages (spec FR-070, FR-092).

This is the baseline every model is compared against (research R-08) and also the runtime fallback if the model artefact is unavailable. It is
deliberately what an engineer would write first: ordered regular expressions over the lower-cased subject and body. It has no state, makes no
network request, and its weaknesses (a rejection word inside a reschedule request, "offer" inside marketing) are exactly what the evaluation measures.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

LABELS = ("APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER")

# Highest priority first: an email that both thanks you for applying and declines is a rejection.
_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("OFFER", (
        r"pleased to offer", r"delighted to offer", r"offer of employment", r"offer letter", r"letter of (offer|appointment)", r"appointment letter",
        r"extend (an|the|a conditional) offer", r"formal(ly)? offer", r"offer you the", r"like to offer you", r"sign and return",
        r"employment (contract|agreement)", r"welcome aboard", r"you('re| are) hired", r"joining formalities", r"conditional offer",
    )),
    ("REJECTED", (
        r"unfortunately", r"regret to inform", r"regret that", r"we regret", r"not (been )?(successful|selected|shortlisted)",
        r"(will|would) not be (taking|proceeding|progressing|moving)", r"not (be )?(moving|proceeding|progress\w*) (forward|further|with|ahead)",
        r"decided (not to|to proceed with other|to go with|to hire|to continue with|to offer the (role|position|job) to)",
        r"(position|role|vacancy) (has been|is|has now been) (filled|closed|taken)", r"other candidates?", r"another (candidate|applicant)",
        r"won't be (taking|moving)", r"unable to (proceed|offer|invite)", r"not (successful|selected)", r"been closed", r"will not be progressed",
    )),
    ("INTERVIEW", (
        r"invite you (to|for) (an? |the )?(first|second|final)?[- ]?(interview|assessment|call|video|chat)", r"invitation to (attend )?(an? )?interview",
        r"interview (is )?(scheduled|invitation|confirmation|slot|details|with)", r"(schedule|arrange|set up) (an? |your )?(interview|call|phone|video)",
        r"phone (screen|chat|interview)", r"video (interview|call)", r"assessment (centre|center|test|link)", r"online (test|assessment)",
        r"technical (test|assessment|discussion)", r"panel interview", r"(first|second|final)[- ]round", r"final interview", r"pick a (slot|time)",
        r"(select|choose) (a )?(slot|time)", r"time slots?", r"walk-in interview", r"face-to-face interview", r"(quick|short) (call|chat)",
        r"interview", r"case study", r"presentation",
    )),
    ("APPLIED", (
        r"received your (application|resume|résumé|cv)", r"application (has been |was )?(received|submitted|acknowledged|registered|logged)",
        r"thank(s| you) for (applying|your application|your interest|submitting|sending)", r"under (review|consideration)", r"being (reviewed|processed)",
        r"we have received", r"confirm(s|ing)? (receipt|that we have received)", r"acknowledge receipt", r"(applied|application) (to|for|with)",
    )),
)
_COMPILED = tuple((label, tuple(re.compile(p) for p in patterns)) for label, patterns in _PATTERNS)


@dataclass(frozen=True)
class RuleResult:
    label: str
    matched: tuple[str, ...]  # pattern text that fired for the chosen label (for explanations in tests; never shown with email text)

    @property
    def confidence(self) -> float:
        return 0.5 if self.label == "OTHER" else 0.8


def classify(text: str) -> RuleResult:
    lowered = text.lower()
    for label, patterns in _COMPILED:
        hits = tuple(p.pattern for p in patterns if p.search(lowered))
        if hits:
            return RuleResult(label, hits)
    return RuleResult("OTHER", ())
