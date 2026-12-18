"""Derived email status suggestions (FR-069 to FR-078). The raw email is never stored: only the label, confidence,
sender domain, date, a short excerpt and the candidate applications (all of them the caller's own)."""
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import JSON_TYPE, PK_TYPE, json_array_limit, text_limit
from app.models.enums import DismissReason, EmailStage, SuggestionState, enum_check


class EmailSuggestion(Base):
    __tablename__ = "email_suggestions"
    __table_args__ = (
        UniqueConstraint("user_id", "content_hash", name="uq_email_suggestions_user_hash"),
        CheckConstraint("length(content_hash) = 64", name="content_hash_length"),
        CheckConstraint("confidence >= 0 and confidence <= 1", name="confidence_range"),
        CheckConstraint(enum_check("predicted_stage", EmailStage), name="stage_allowed"),
        CheckConstraint(enum_check("state", SuggestionState), name="state_allowed"),
        CheckConstraint(enum_check("dismiss_reason", DismissReason, nullable=True), name="dismiss_reason_allowed"),
        CheckConstraint(text_limit("excerpt", 200, nullable=True), name="excerpt_length"),
        CheckConstraint(text_limit("sender_domain", 255, nullable=True), name="sender_domain_length"),
        *json_array_limit("candidates", 3),
        Index("ix_email_suggestions_user_created", "user_id", "created_at"),
        Index("ix_email_suggestions_state_created", "state", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    content_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    sender_domain: Mapped[str | None] = mapped_column(String(255))
    received_on: Mapped[date | None] = mapped_column(Date)
    predicted_stage: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    excerpt: Mapped[str | None] = mapped_column(String(200))
    candidates: Mapped[list[Any]] = mapped_column(JSON_TYPE, nullable=False)
    state: Mapped[str] = mapped_column(String(20), nullable=False, default=SuggestionState.PENDING.value)
    confirmed_application_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="SET NULL")
    )
    dismiss_reason: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
