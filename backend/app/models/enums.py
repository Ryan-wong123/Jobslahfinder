from enum import StrEnum


class UserRole(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


class UploadStatus(StrEnum):
    PENDING = "PENDING"
    STORED = "STORED"
    REJECTED = "REJECTED"
    DELETED = "DELETED"


class ProcessingStatus(StrEnum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class AuditOutcome(StrEnum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"


class ApplicationStatus(StrEnum):
    SAVED = "SAVED"
    APPLIED = "APPLIED"
    INTERVIEWING = "INTERVIEWING"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class EventKind(StrEnum):
    STATUS_CHANGE = "STATUS_CHANGE"
    NOTE = "NOTE"
    REMINDER_SENT = "REMINDER_SENT"
    INTERVIEW_SET = "INTERVIEW_SET"


class DraftKind(StrEnum):
    COVER_LETTER = "COVER_LETTER"
    SHORT_ANSWER = "SHORT_ANSWER"


class GuidanceKind(StrEnum):
    GUIDE = "GUIDE"
    ROADMAP = "ROADMAP"  # reserved, not used in v1
    SALARY_TREND = "SALARY_TREND"  # reserved, not used in v1


class StatusEventSource(StrEnum):
    MANUAL = "MANUAL"
    EMAIL = "EMAIL"
    MIGRATION = "MIGRATION"


class ContractBenefitClause(StrEnum):
    NONE = "NONE"
    AMOUNT = "AMOUNT"
    UNION_AGREEMENT = "UNION_AGREEMENT"


class CompanySizeBand(StrEnum):
    LT10 = "LT10"
    GTE10 = "GTE10"


class ActivityType(StrEnum):
    """Mirrors the official SkillsFuture Jobseeker Support list of activities (rules/schemes.yml, read 2026-12-18)."""

    CAREERS_FINDER_QUIZ = "CAREERS_FINDER_QUIZ"
    CAREER_COACHING_OR_ADVISORY = "CAREER_COACHING_OR_ADVISORY"
    BROWSE_CAREER_CONTENT = "BROWSE_CAREER_CONTENT"
    UPDATE_RESUME_ONLINE = "UPDATE_RESUME_ONLINE"
    SUBMIT_JOB_APPLICATION = "SUBMIT_JOB_APPLICATION"
    REGISTER_EMPLOYMENT_AGENCY = "REGISTER_EMPLOYMENT_AGENCY"
    CAREER_EVENT_WORKSHOP_SEMINAR = "CAREER_EVENT_WORKSHOP_SEMINAR"
    SKILLS_TRAINING_ADVISORY_SSG = "SKILLS_TRAINING_ADVISORY_SSG"
    NETWORK_WITH_INDUSTRY_PROFESSIONAL = "NETWORK_WITH_INDUSTRY_PROFESSIONAL"
    APPLY_JOB_ATTACHMENT_PROGRAMME = "APPLY_JOB_ATTACHMENT_PROGRAMME"
    ATTEND_TRAINING_COURSE = "ATTEND_TRAINING_COURSE"
    EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME = "EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME"
    ATTEND_JOB_INTERVIEW = "ATTEND_JOB_INTERVIEW"
    OTHER = "OTHER"


class EmailStage(StrEnum):
    APPLIED = "APPLIED"
    INTERVIEW = "INTERVIEW"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    OTHER = "OTHER"


class SuggestionState(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class DismissReason(StrEnum):
    WRONG_STAGE = "WRONG_STAGE"
    WRONG_APPLICATION = "WRONG_APPLICATION"
    NOT_JOB_RELATED = "NOT_JOB_RELATED"


class RuleKind(StrEnum):
    RETRENCHMENT = "RETRENCHMENT"
    SCHEME = "SCHEME"
    CPF = "CPF"
    THRESHOLD = "THRESHOLD"


def enum_check(column: str, enum_cls: type[StrEnum], *, nullable: bool = False) -> str:
    """SQL CHECK expression allowing only the members of ``enum_cls``."""
    values = ", ".join(f"'{member.value}'" for member in enum_cls)
    expression = f"{column} in ({values})"
    return f"{column} is null or {expression}" if nullable else expression
