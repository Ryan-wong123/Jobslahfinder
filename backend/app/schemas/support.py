"""Schemas for the Support Navigator and the activity log (contracts/api.md "Support Navigator and activity log")."""
from datetime import date, datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models.enums import ActivityType
from app.services.support_navigator import EndReason, Residency


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


class EligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    residency: Residency
    age: int = Field(ge=15, le=100)
    employment_end_reason: EndReason
    months_worked_past_year: int = Field(ge=0, le=12)
    avg_gross_monthly_income_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    property_annual_value_cents: int | None = Field(default=None, ge=0, le=1_000_000_000)
    received_js_payout_past_3_years: bool | None = None
    currently_unemployed: bool | None = None
    graduated_year: int | None = Field(default=None, ge=1990, le=2100)
    completed_ns_year: int | None = Field(default=None, ge=1990, le=2100)
    has_prior_work_experience: bool | None = None


Note = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=200), AfterValidator(lambda v: _no_nul(v) if v is not None else None)]


class ActivityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_type: ActivityType
    occurred_on: date
    note: Note = None
    application_id: int | None = Field(default=None, ge=1, le=2**62)

    @field_validator("occurred_on")
    @classmethod
    def not_far_in_the_future(cls, value: date) -> date:
        if value > date.today() + timedelta(days=1) or value < date.today() - timedelta(days=3650):
            raise ValueError("Invalid date")
        return value

    @field_validator("note")
    @classmethod
    def blank_note_is_none(cls, value: str | None) -> str | None:
        return value or None


class ActivityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_type: ActivityType | None = None
    occurred_on: date | None = None
    note: Note = None
    application_id: int | None = Field(default=None, ge=1, le=2**62)

    @field_validator("occurred_on")
    @classmethod
    def not_far_in_the_future(cls, value: date | None) -> date | None:
        if value is not None and (value > date.today() + timedelta(days=1) or value < date.today() - timedelta(days=3650)):
            raise ValueError("Invalid date")
        return value


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    activity_type: ActivityType
    occurred_on: date
    note: str | None
    application_id: int | None
    created_at: datetime


class ActivityPage(BaseModel):
    items: list[ActivityOut]
    page: int
    page_size: int
    total: int
