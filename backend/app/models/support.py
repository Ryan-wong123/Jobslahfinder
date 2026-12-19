"""Jobseeker Support activity log entries (FR-049 to FR-051). Type, date and a short note only; no proof files."""
from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import PK_TYPE, text_limit
from app.models.enums import ActivityType, enum_check


class ActivityLogEntry(Base):
    __tablename__ = "activity_log_entries"
    __table_args__ = (
        CheckConstraint(enum_check("activity_type", ActivityType), name="activity_type_allowed"),
        CheckConstraint(text_limit("note", 200, nullable=True), name="note_length"),
        Index("ix_activity_log_user_date", "user_id", "occurred_on"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(200))
    application_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("applications.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
