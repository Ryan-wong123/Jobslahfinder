"""Request and response schemas for the application tracker (data-model.md "Constrained field index").

Every text field is trimmed, length limited and rejects NUL characters (PostgreSQL cannot store them). Text is
otherwise kept exactly as typed: hostile markup is data, escaped by the client at render time, never altered here.
"""
from datetime import UTC, date, datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models.enums import ApplicationStatus, EventKind
from app.services.links import InvalidLinkError, validate_link


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


def _blank_to_none(value: str | None) -> str | None:
    return value or None


Required200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200), AfterValidator(_no_nul)]


def optional_text(maximum: int):
    return Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, max_length=maximum),
        AfterValidator(lambda v: _blank_to_none(_no_nul(v)) if v is not None else None),
    ]


PostingText = optional_text(20000)
Location = optional_text(120)
SalaryText = optional_text(120)
SourceLabel = optional_text(80)
LinkUrl = Annotated[str | None, Field(max_length=2048)]


def _to_utc(value: datetime | None) -> datetime | None:
    """Store instants in UTC; a value without an offset is taken as UTC."""
    if value is None:
        return None
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def _normalise_link(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    try:
        return validate_link(value).url
    except InvalidLinkError as exc:
        raise ValueError("Invalid link") from exc


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ApplicationCreate(_Strict):
    title: Required200
    company: Required200
    link_url: LinkUrl = None
    posting_text: PostingText = None
    location: Location = None
    salary_text: SalaryText = None
    source_label: SourceLabel = None
    status: ApplicationStatus = ApplicationStatus.SAVED
    applied_on: date | None = None
    follow_up_at: datetime | None = None
    interview_at: datetime | None = None
    confirm_duplicate: StrictBool = False
    email_reminders_opt_in: StrictBool | None = None

    _link = field_validator("link_url")(_normalise_link)
    _instants = field_validator("follow_up_at", "interview_at")(_to_utc)


class ApplicationUpdate(_Strict):
    title: Required200 | None = None
    company: Required200 | None = None
    link_url: LinkUrl = None
    posting_text: PostingText = None
    location: Location = None
    salary_text: SalaryText = None
    source_label: SourceLabel = None
    status: ApplicationStatus | None = None
    applied_on: date | None = None
    follow_up_at: datetime | None = None
    interview_at: datetime | None = None
    email_reminders_opt_in: StrictBool | None = None

    _link = field_validator("link_url")(_normalise_link)
    _instants = field_validator("follow_up_at", "interview_at")(_to_utc)

    @model_validator(mode="after")
    def _required_fields_not_null(self) -> "ApplicationUpdate":
        for name in ("title", "company", "status"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class NoteCreate(_Strict):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000), AfterValidator(_no_nul)]


class DuplicateCheck(_Strict):
    title: Required200
    company: Required200
    link_url: LinkUrl = None

    _link = field_validator("link_url")(_normalise_link)


class DuplicateCheckResult(BaseModel):
    duplicate: bool
    existing_id: int | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: EventKind
    body: str | None
    from_status: ApplicationStatus | None
    to_status: ApplicationStatus | None
    created_at: datetime


class ApplicationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    company: str
    status: ApplicationStatus
    link_url: str | None
    location: str | None
    salary_text: str | None
    source_label: str | None
    applied_on: date | None
    interview_at: datetime | None
    follow_up_at: datetime | None
    follow_up_sent_at: datetime | None
    reminder_due: bool = False
    no_reply: bool = False  # derived at read time (FR-066): APPLIED and no move for the user's threshold; never stored
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(ApplicationSummary):
    posting_text: str | None
    events: list[EventOut] = []
    latest_fit_check_id: int | None = None
    email_opt_in_prompt: bool = False


class ApplicationPage(BaseModel):
    items: list[ApplicationSummary]
    page: int
    page_size: int
    total: int


class Board(BaseModel):
    counts: dict[str, int]
    columns: dict[str, list[ApplicationSummary]]

