"""Schemas for email status suggestions (contracts/api.md "Email suggestions")."""
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ApplicationStatus, DismissReason, EmailStage, SuggestionState

MAX_TEXT = 20_000
DISCLAIMER = "Suggestion: review before use. This guess comes from the wording of the email and can be wrong."


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if "\x00" in value or not value.strip():
            raise ValueError("Invalid text")
        return value


class CandidateOut(BaseModel):
    application_id: int
    score: float
    reasons: list[str]


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    predicted_stage: EmailStage
    confidence: float
    band: str = "possible"
    model_version: str
    suggested_status: ApplicationStatus | None = None
    sender_domain: str | None
    received_on: date | None
    excerpt: str | None
    candidates: list[CandidateOut]
    state: SuggestionState
    confirmed_application_id: int | None
    dismiss_reason: DismissReason | None
    created_at: datetime
    decided_at: datetime | None
    is_suggestion: bool = True
    disclaimer: str = DISCLAIMER


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_id: int = Field(ge=1, le=2**62)
    to_status: ApplicationStatus | None = None


class DismissRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: DismissReason


class SuggestionPage(BaseModel):
    items: list[SuggestionOut]
    page: int
    page_size: int
    total: int


def candidates_json(candidates) -> list[dict[str, Any]]:  # noqa: ANN001
    return [{"application_id": c.application_id, "score": c.score, "reasons": list(c.reasons)} for c in candidates]
