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


class ScrapingRunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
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


def enum_check(column: str, enum_cls: type[StrEnum], *, nullable: bool = False) -> str:
    """SQL CHECK expression allowing only the members of ``enum_cls``."""
    values = ", ".join(f"'{member.value}'" for member in enum_cls)
    expression = f"{column} in ({values})"
    return f"{column} is null or {expression}" if nullable else expression
