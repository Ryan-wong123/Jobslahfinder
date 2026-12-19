"""Append-only application status history and per-user insight settings (FR-063 to FR-066, data-model.md)."""
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import PK_TYPE
from app.models.enums import ApplicationStatus, StatusEventSource, enum_check


class ApplicationStatusEvent(Base):
    """One row per status change. Never updated or deleted by the application (cascade from ``users`` only)."""

    __tablename__ = "application_status_events"
    __table_args__ = (
        CheckConstraint(enum_check("from_status", ApplicationStatus, nullable=True), name="from_status_allowed"),
        CheckConstraint(enum_check("to_status", ApplicationStatus), name="to_status_allowed"),
        CheckConstraint(enum_check("source", StatusEventSource), name="source_allowed"),
        Index("ix_status_events_user_occurred", "user_id", "occurred_at"),
        Index("ix_status_events_application_occurred", "application_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    application_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    source: Mapped[str] = mapped_column(String(20), nullable=False, default=StatusEventSource.MANUAL.value)
    email_suggestion_id: Mapped[int | None] = mapped_column(BigInteger)  # plain id: the suggestion may be deleted later


class InsightSettings(Base):
    __tablename__ = "insight_settings"
    __table_args__ = (CheckConstraint("no_reply_days between 7 and 60", name="no_reply_days_range"),)

    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    no_reply_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=14, server_default="14")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
