"""Routine and wellbeing schemas (data-model.md ``weekly_goals`` and ``check_ins``)."""
from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictInt, StringConstraints, field_validator

MAX_NOTE_CHARS = 1000


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


class GoalUpdate(BaseModel):
    """Omitted preferences are left unchanged. Email stays off unless the user explicitly turns it on (FR-037)."""

    model_config = ConfigDict(extra="forbid")

    target_per_week: Annotated[StrictInt, Field(ge=1, le=50)]
    nudges_enabled: StrictBool | None = None
    email_reminders_enabled: StrictBool | None = None
    email_opt_in_prompted: StrictBool | None = None


class CheckInCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: Annotated[StrictInt, Field(ge=1, le=5)]
    note: Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=MAX_NOTE_CHARS), AfterValidator(_no_nul)
    ] = None

    @field_validator("note")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return value or None


class CheckInOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rating: int
    note: str | None
    created_at: datetime


class RoutineOut(BaseModel):
    goal_set: bool
    target_per_week: int
    nudges_enabled: bool
    email_reminders_enabled: bool
    email_opt_in_prompted: bool
    week_start: date
    week_end: date
    applied_this_week: int
    goal_met: bool
    streak_weeks: int
    streak_message: str
    nudge: str | None
