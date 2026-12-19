"""Request and response schemas for the Retrenchment Rights Check (data-model.md ``rights_checks``, contracts/api.md)."""
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.models.enums import CompanySizeBand, ContractBenefitClause

MAX_SALARY_CENTS = 10_000_000  # S$100,000 a month
MAX_BENEFIT_CENTS = 1_000_000_000  # S$10,000,000
MAX_SERVICE_MONTHS = 720  # 60 years
MAX_SAVED = 5


class RightsCheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    years_of_service_months: int = Field(ge=0, le=MAX_SERVICE_MONTHS)
    monthly_salary_cents: int = Field(ge=0, le=MAX_SALARY_CENTS)
    pre_cut_monthly_salary_cents: int | None = Field(default=None, ge=0, le=MAX_SALARY_CENTS)
    offered_benefit_cents: int | None = Field(default=None, ge=0, le=MAX_BENEFIT_CENTS)
    contract_benefit_clause: ContractBenefitClause
    contract_benefit_cents: int | None = Field(default=None, ge=0, le=MAX_BENEFIT_CENTS)
    company_size_band: CompanySizeBand
    last_day_of_employment: date

    @field_validator("last_day_of_employment")
    @classmethod
    def plausible_date(cls, value: date) -> date:
        today = date.today()
        if not (today - timedelta(days=3650) <= value <= today + timedelta(days=366)):
            raise ValueError("Invalid date")
        return value

    @model_validator(mode="after")
    def amount_matches_clause(self) -> "RightsCheckInput":
        amount_given = self.contract_benefit_cents is not None
        if (self.contract_benefit_clause is ContractBenefitClause.AMOUNT) != amount_given:
            raise ValueError("Invalid contract benefit")
        return self


class SaveRightsCheck(RightsCheckInput):
    remind_enabled: StrictBool = False


class SavedRightsCheck(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    years_of_service_months: int
    monthly_salary_cents: int
    pre_cut_monthly_salary_cents: int | None
    offered_benefit_cents: int | None
    contract_benefit_clause: ContractBenefitClause
    contract_benefit_cents: int | None
    company_size_band: CompanySizeBand
    last_day_of_employment: date
    tadm_deadline: date
    rules_version: str
    remind_enabled: bool
    reminder_due: bool = False  # deadline within the reminder window, shown in the product whenever reminders are on
    created_at: datetime
    result: dict[str, Any] | None = None  # recomputed with the current rules, never stored


class SavedRightsCheckList(BaseModel):
    items: list[SavedRightsCheck]
    max_saved: int = MAX_SAVED
