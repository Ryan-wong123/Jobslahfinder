"""Fit check schemas (data-model.md ``fit_checks``): short lists, bounded ratio, optional AI suggestions."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.schemas.applications import ApplicationSummary
from app.services.ai_gateway import AI_DISCLAIMER

MAX_SKILLS = 50
MAX_SUGGESTIONS = 5
MAX_SUGGESTION_CHARS = 300


class FitCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_suggestions: StrictBool = False  # no coercion of "yes" or 1 into an AI request


class FitCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    matched_skills: list[str] = Field(max_length=MAX_SKILLS)
    missing_skills: list[str] = Field(max_length=MAX_SKILLS)
    match_ratio: float = Field(ge=0, le=1)
    suggestions: list[str] | None = Field(default=None, max_length=MAX_SUGGESTIONS)
    ai_used: bool
    created_at: datetime


class FitCheckResult(FitCheckOut):
    """Response of a run: the stored check plus the labels every suggestion must carry (FR-010)."""

    is_suggestion: bool = True
    disclaimer: str = AI_DISCLAIMER
    suggestions_unavailable: bool = False


class RankedApplication(BaseModel):
    application: ApplicationSummary
    match_ratio: float = Field(ge=0, le=1)
    matched_count: int
    missing_count: int


class Ranking(BaseModel):
    ranked: list[RankedApplication]
    unranked: list[ApplicationSummary]
    is_suggestion: bool = True
