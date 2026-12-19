"""Optionally saved Retrenchment Rights Check inputs (FR-043, FR-044). The evaluate route persists nothing."""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import PK_TYPE
from app.models.enums import CompanySizeBand, ContractBenefitClause, enum_check


class RightsCheck(Base):
    __tablename__ = "rights_checks"
    __table_args__ = (
        CheckConstraint("years_of_service_months between 0 and 720", name="service_months_range"),
        CheckConstraint("monthly_salary_cents between 0 and 10000000", name="salary_range"),
        CheckConstraint(
            "pre_cut_monthly_salary_cents is null or pre_cut_monthly_salary_cents between 0 and 10000000",
            name="pre_cut_salary_range",
        ),
        CheckConstraint("offered_benefit_cents is null or offered_benefit_cents between 0 and 1000000000", name="offer_range"),
        CheckConstraint(
            "contract_benefit_cents is null or contract_benefit_cents between 0 and 1000000000", name="contract_range"
        ),
        CheckConstraint(
            "(contract_benefit_clause = 'AMOUNT') = (contract_benefit_cents is not null)", name="amount_matches_clause"
        ),
        CheckConstraint(enum_check("contract_benefit_clause", ContractBenefitClause), name="clause_allowed"),
        CheckConstraint(enum_check("company_size_band", CompanySizeBand), name="size_allowed"),
        Index("ix_rights_checks_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    years_of_service_months: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    monthly_salary_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    # MOM: if the retrenchment follows shortly after a salary cut, the pre-cut salary is the basis for the benefit.
    pre_cut_monthly_salary_cents: Mapped[int | None] = mapped_column(Integer)
    offered_benefit_cents: Mapped[int | None] = mapped_column(Integer)
    contract_benefit_clause: Mapped[str] = mapped_column(String(20), nullable=False)
    contract_benefit_cents: Mapped[int | None] = mapped_column(Integer)
    company_size_band: Mapped[str] = mapped_column(String(10), nullable=False)
    last_day_of_employment: Mapped[date] = mapped_column(Date, nullable=False)
    tadm_deadline: Mapped[date] = mapped_column(Date, nullable=False)
    rules_version: Mapped[str] = mapped_column(String(40), nullable=False)
    remind_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
