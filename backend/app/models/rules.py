"""Rule records: entitlements, scheme criteria and rates as dated, sourced data (constitution VII, FR-097).

System table, no user data. Rows are loaded from the reviewed YAML under ``app/data/rules`` and only when verified.
"""
from datetime import date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, Date, DateTime, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import JSON_TYPE, PK_TYPE
from app.models.enums import RuleKind, enum_check


class RuleRecord(Base):
    __tablename__ = "rule_records"
    __table_args__ = (
        UniqueConstraint("rule_key", "version", name="uq_rule_records_key_version"),
        CheckConstraint(enum_check("kind", RuleKind), name="kind_allowed"),
        CheckConstraint("source_url like 'https://%'", name="source_https"),
        CheckConstraint("valid_until is null or valid_until > valid_from", name="valid_range"),
        Index("ix_rule_records_key_from", "rule_key", "valid_from"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    rule_key: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    value_json: Mapped[Any] = mapped_column(JSON_TYPE, nullable=False)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    verified_on: Mapped[date] = mapped_column(Date, nullable=False)
    verified_by: Mapped[str] = mapped_column(String(120), nullable=False)
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
