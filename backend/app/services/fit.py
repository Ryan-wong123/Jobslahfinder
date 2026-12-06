"""Fit check: deterministic skill matching plus optional, consented AI suggestions (FR-008, FR-009, FR-010).

The match never calls the AI gateway and never sends anything anywhere: it compares the skills the user's own
completed resume extraction found with the skills from the local taxonomy that occur in the posting text. Only the
optional suggestions go through ``ai_gateway`` (consent, rate limit, delimited untrusted blocks, schema output).
"""
import re
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.application import Application, FitCheck
from app.models.enums import ProcessingStatus, UploadStatus
from app.models.resume import Resume, ResumeExtraction
from app.schemas.fit import MAX_SKILLS, MAX_SUGGESTION_CHARS, MAX_SUGGESTIONS
from app.services.ai_gateway import (
    AiGatewayError,
    UntrustedBlock,
    clean_output_text,
    generate_json,
)
from app.services.resumes import SKILL_ALIASES, COMMON_SKILLS, looks_like_prompt_instruction

MIN_TERM_LENGTH = 3  # one and two letter names ("go", "r", "hr", "pr") match ordinary words, so they are not matched
RANKING_LIMIT = 200
HISTORY_LIMIT = 20
# Output must not promise or predict an outcome (FR-010).
_PROMISES = ("guarantee", "you will get", "you'll get", "will definitely", "certain to", "100%", "sure to get")

SUGGESTION_INSTRUCTIONS = (
    "You help a job seeker improve their resume for one job. Using the job text and the skill summary in the "
    "data blocks, suggest at most five short, concrete edits to the resume (for example which existing experience to "
    "emphasise or which missing skill to learn or mention if it is true). Do not promise or predict any outcome, "
    "do not invent experience, and do not include personal details."
)
SUGGESTION_SCHEMA = {
    "type": "object",
    "properties": {
        "suggestions": {
            "type": "array",
            "maxItems": MAX_SUGGESTIONS,
            "items": {"type": "string", "minLength": 1, "maxLength": MAX_SUGGESTION_CHARS},
        }
    },
    "required": ["suggestions"],
    "additionalProperties": False,
}


class NoProfileError(Exception):
    """The user has no completed resume extraction."""


class NoPostingTextError(Exception):
    """The application has no posting text to compare."""


@dataclass(frozen=True)
class Profile:
    resume_id: int
    skills: frozenset[str]
    years_experience: float | None


@dataclass(frozen=True)
class Match:
    matched: list[str]
    missing: list[str]
    ratio: float


def _fold(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


@lru_cache(maxsize=1)
def _taxonomy_index() -> tuple[re.Pattern[str], dict[str, str]]:
    """One alternation over every canonical skill and alias, plus a term to canonical-name map."""
    term_to_skill: dict[str, str] = {}
    for skill in COMMON_SKILLS:
        term_to_skill[skill] = skill
    for skill, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            term_to_skill.setdefault(alias, skill)
    usable = [term for term in term_to_skill if len(term) >= MIN_TERM_LENGTH or term == "c#"]
    usable.sort(key=len, reverse=True)
    pattern = re.compile(
        r"(?<![a-z0-9+#.])(?:" + "|".join(re.escape(term) for term in usable) + r")(?![a-z0-9+#])"
    )
    return pattern, term_to_skill


def _canonical_profile_skills(skills: set[str]) -> set[str]:
    _, term_to_skill = _taxonomy_index()
    result: set[str] = set()
    for raw in skills:
        if not isinstance(raw, str) or looks_like_prompt_instruction(raw):
            continue
        folded = _fold(raw)
        if folded:
            result.add(term_to_skill.get(folded, folded))
    return result


def match_skills(posting_text: str, profile_skills: set[str]) -> tuple[list[str], list[str], float]:
    """Return ``(matched, missing, ratio)`` for the taxonomy skills found in ``posting_text``."""
    pattern, term_to_skill = _taxonomy_index()
    in_posting = {term_to_skill[hit] for hit in pattern.findall(posting_text.casefold())}
    if not in_posting:
        return [], [], 0.0
    owned = _canonical_profile_skills(profile_skills)
    matched = sorted(in_posting & owned)
    missing = sorted(in_posting - owned)
    ratio = round(len(matched) / len(in_posting), 3)
    return matched[:MAX_SKILLS], missing[:MAX_SKILLS], ratio


def latest_profile(db: Session, user_id: int) -> Profile | None:
    extraction = db.scalar(
        select(ResumeExtraction)
        .join(Resume)
        .where(
            Resume.user_id == user_id,
            Resume.upload_status == UploadStatus.STORED.value,
            ResumeExtraction.processing_status == ProcessingStatus.COMPLETED.value,
        )
        .order_by(desc(ResumeExtraction.processed_at), desc(ResumeExtraction.id))
        .limit(1)
    )
    if extraction is None:
        return None
    items = (extraction.skills_json or {}).get("items") if isinstance(extraction.skills_json, dict) else None
    skills = frozenset(item for item in (items or []) if isinstance(item, str))
    years = float(extraction.years_experience) if extraction.years_experience is not None else None
    return Profile(resume_id=extraction.resume_id, skills=skills, years_experience=years)


def _require_profile(db: Session, user_id: int) -> Profile:
    profile = latest_profile(db, user_id)
    if profile is None:
        raise NoProfileError
    return profile


def _clean_suggestions(raw: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in raw:
        text = " ".join(clean_output_text(item, MAX_SUGGESTION_CHARS).split())
        if not text or any(phrase in text.casefold() for phrase in _PROMISES):
            continue
        cleaned.append(text)
    return cleaned[:MAX_SUGGESTIONS]


def _ai_suggestions(db: Session, user_id: int, application: Application, profile: Profile, match: Match) -> list[str]:
    """Only skills, years and the matched and missing lists are sent about the user (FR-028); never raw resume text."""
    settings = get_settings()
    years = f"{profile.years_experience:g}" if profile.years_experience is not None else "unknown"
    summary = (
        f"Skills on resume: {', '.join(sorted(profile.skills)[:MAX_SKILLS])}\n"
        f"Years of experience: {years}\n"
        f"Skills the job asks for that the resume shows: {', '.join(match.matched) or 'none'}\n"
        f"Skills the job asks for that the resume does not show: {', '.join(match.missing) or 'none'}"
    )
    reply = generate_json(
        db,
        user_id=user_id,
        feature="fit_check_suggestions",
        instructions=SUGGESTION_INSTRUCTIONS,
        blocks=[
            UntrustedBlock("JOB_TEXT", application.posting_text or "", settings.ai_max_posting_chars),
            UntrustedBlock("PROFILE_SUMMARY", summary, settings.ai_max_profile_chars),
        ],
        schema=SUGGESTION_SCHEMA,
    )
    return _clean_suggestions(reply["suggestions"])


def run_fit_check(
    db: Session, user_id: int, application: Application, *, include_suggestions: bool
) -> tuple[FitCheck, bool]:
    """Run and store one fit check; returns ``(check, suggestions_unavailable)``.

    Consent and rate-limit failures (403, 429) propagate before anything is stored. Any other AI failure keeps the
    deterministic result and reports ``suggestions_unavailable``.
    """
    if not application.posting_text:
        raise NoPostingTextError
    profile = _require_profile(db, user_id)
    matched, missing, ratio = match_skills(application.posting_text, set(profile.skills))
    match = Match(matched, missing, ratio)
    suggestions: list[str] | None = None
    unavailable = False
    if include_suggestions:
        try:
            suggestions = _ai_suggestions(db, user_id, application, profile, match)
        except AiGatewayError:
            unavailable = True
    check = FitCheck(
        application_id=application.id,
        user_id=user_id,
        resume_id=profile.resume_id,
        matched_skills=matched,
        missing_skills=missing,
        match_ratio=ratio,
        suggestions=suggestions,
        ai_used=suggestions is not None,
    )
    db.add(check)
    db.commit()
    db.refresh(check)
    return check, unavailable


def history(db: Session, application: Application) -> list[FitCheck]:
    return list(
        db.scalars(
            select(FitCheck)
            .where(FitCheck.application_id == application.id, FitCheck.user_id == application.user_id)
            .order_by(FitCheck.created_at.desc(), FitCheck.id.desc())
            .limit(HISTORY_LIMIT)
        )
    )


def rank_applications(
    db: Session, user_id: int
) -> tuple[list[tuple[Application, float, int, int]], list[Application]]:
    """Rank the user's own applications that have text; the rest are returned separately. Deterministic only."""
    profile = _require_profile(db, user_id)
    ranked: list[tuple[Application, float, int, int]] = []
    for application in db.scalars(
        select(Application)
        .where(Application.user_id == user_id, Application.posting_text.is_not(None))
        .order_by(Application.created_at.desc(), Application.id.desc())
        .limit(RANKING_LIMIT)
    ):
        matched, missing, ratio = match_skills(application.posting_text or "", set(profile.skills))
        ranked.append((application, ratio, len(matched), len(missing)))
    ranked.sort(key=lambda row: (-row[1], -row[2], row[0].id))
    unranked = list(
        db.scalars(
            select(Application)
            .where(Application.user_id == user_id, Application.posting_text.is_(None))
            .order_by(Application.created_at.desc(), Application.id.desc())
            .limit(RANKING_LIMIT)
        )
    )
    return ranked, unranked
