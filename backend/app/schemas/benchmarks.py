"""Schemas for the salary benchmark, offer comparison and runway routes (contracts/api.md "Benchmarks, offer and runway")."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.services.support_navigator import Residency

MAX_MONTHLY_CENTS = 10_000_000  # S$100,000
MAX_SAVINGS_CENTS = 100_000_000_000  # S$1 billion: a sanity bound, not a statement about anyone's savings


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


class SalaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occupation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200), AfterValidator(_no_nul)]
    gross_monthly_cents: int = Field(ge=0, le=MAX_MONTHLY_CENTS)


class OfferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_gross_monthly_cents: int = Field(ge=0, le=MAX_MONTHLY_CENTS)
    previous_gross_monthly_cents: int | None = Field(default=None, ge=1, le=MAX_MONTHLY_CENTS)
    age: int = Field(ge=15, le=100)
    residency: Residency
    occupation: Annotated[str | None, StringConstraints(strip_whitespace=True, min_length=2, max_length=200), AfterValidator(lambda v: _no_nul(v) if v else v)] = None


class RunwayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    liquid_savings_cents: int = Field(ge=0, le=MAX_SAVINGS_CENTS)
    monthly_expenses_cents: int = Field(ge=0, le=MAX_MONTHLY_CENTS)
    expected_monthly_support_cents: int = Field(default=0, ge=0, le=MAX_MONTHLY_CENTS)
    include_cpf_cents: int | None = Field(default=None, ge=0, le=MAX_SAVINGS_CENTS)
