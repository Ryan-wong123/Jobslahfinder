"""Companion tracker entities: applications and everything hanging off one.

All tables are user-owned (``user_id`` with ``ON DELETE CASCADE``) so account deletion removes them (FR-029).
Enumerations are stored as VARCHAR with CHECK allowlists, matching the existing models, and every text column has
a length CHECK in addition to the Pydantic limits (data-model.md, "Constrained field index").
``length()`` is used instead of ``char_length()`` because it is equivalent on PostgreSQL and also runs on the SQLite
engine used by the unit tests.
"""
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CHAR,
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ApplicationStatus, DraftKind, EventKind, enum_check

PK_TYPE = BigInteger().with_variant(Integer, "sqlite")
JSON_TYPE = JSONB().with_variant(JSON(), "sqlite")
# Nullable JSON columns: Python ``None`` must become SQL NULL, not the JSON value ``null`` (which fails the array CHECKs).
JSON_NULLABLE_TYPE = JSONB(none_as_null=True).with_variant(JSON(none_as_null=True), "sqlite")


def text_limit(column: str, maximum: int, *, minimum: int = 0, nullable: bool = False) -> str:
    """CHECK expression bounding the character length of a text column."""
    bounded = f"length({column}) <= {maximum}" if minimum == 0 else f"length({column}) between {minimum} and {maximum}"
    return f"{column} is null or {bounded}" if nullable else bounded


def json_array_limit(column: str, maximum: int, *, nullable: bool = False) -> list[CheckConstraint]:
    """Dialect specific CHECKs: the column must be a JSON array of at most ``maximum`` items."""
    suffix = "_array_max"
    null_clause = f"{column} is null or " if nullable else ""
    postgres = (
        f"{null_clause}case when jsonb_typeof({column}) = 'array' "
        f"then jsonb_array_length({column}) <= {maximum} else false end"
    )
    sqlite = (
        f"{null_clause}case when json_type({column}) = 'array' "
        f"then json_array_length({column}) <= {maximum} else 0 end"
    )
    return [
        CheckConstraint(postgres, name=f"{column}{suffix}").ddl_if(dialect="postgresql"),
        CheckConstraint(sqlite, name=f"{column}{suffix}").ddl_if(dialect="sqlite"),
    ]


def _user_fk() -> Mapped[int]:
    return mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        CheckConstraint(enum_check("status", ApplicationStatus), name="status_allowed"),
        CheckConstraint("length(trim(title)) >= 1 and length(title) <= 200", name="title_length"),
        CheckConstraint("length(trim(company)) >= 1 and length(company) <= 200", name="company_length"),
        CheckConstraint(
            "link_url is null or (length(link_url) <= 2048 and link_url like 'https://%')", name="link_url_https"
        ),
        CheckConstraint("link_key is null or length(link_key) = 64", name="link_key_length"),
        CheckConstraint("length(dedupe_key) = 64", name="dedupe_key_length"),
        CheckConstraint(text_limit("posting_text", 20000, nullable=True), name="posting_text_length"),
        CheckConstraint(text_limit("location", 120, nullable=True), name="location_length"),
        CheckConstraint(text_limit("salary_text", 120, nullable=True), name="salary_text_length"),
        CheckConstraint(text_limit("source_label", 80, nullable=True), name="source_label_length"),
        Index("ix_applications_user_status", "user_id", "status"),
        Index("ix_applications_user_created", "user_id", text("created_at DESC")),
        Index("ix_applications_user_link_key", "user_id", "link_key"),
        Index("ix_applications_user_dedupe_key", "user_id", "dedupe_key"),
        Index(
            "ix_applications_follow_up_due",
            "follow_up_at",
            postgresql_where=text("follow_up_sent_at IS NULL"),
            sqlite_where=text("follow_up_sent_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    link_url: Mapped[str | None] = mapped_column(String(2048))
    link_key: Mapped[str | None] = mapped_column(CHAR(64))
    posting_text: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(120))
    salary_text: Mapped[str | None] = mapped_column(String(120))
    source_label: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default=ApplicationStatus.SAVED.value)
    dedupe_key: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    applied_on: Mapped[date | None] = mapped_column(Date)
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    follow_up_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    migrated_from_job_id: Mapped[int | None] = mapped_column(BigInteger)  # audit trail only, deliberately no FK
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    events: Mapped[list["ApplicationEvent"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    fit_checks: Mapped[list["FitCheck"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    drafts: Mapped[list["Draft"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
    interview_prep: Mapped["InterviewPrep | None"] = relationship(
        back_populates="application", cascade="all, delete-orphan", uselist=False
    )


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    __table_args__ = (
        CheckConstraint(enum_check("kind", EventKind), name="kind_allowed"),
        CheckConstraint(enum_check("from_status", ApplicationStatus, nullable=True), name="from_status_allowed"),
        CheckConstraint(enum_check("to_status", ApplicationStatus, nullable=True), name="to_status_allowed"),
        CheckConstraint(text_limit("body", 2000, nullable=True), name="body_length"),
        Index("ix_application_events_application_created", "application_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = _user_fk()
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    body: Mapped[str | None] = mapped_column(String(2000))
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    application: Mapped[Application] = relationship(back_populates="events")


class FitCheck(Base):
    __tablename__ = "fit_checks"
    __table_args__ = (
        CheckConstraint("match_ratio >= 0 and match_ratio <= 1", name="match_ratio_range"),
        *json_array_limit("matched_skills", 50),
        *json_array_limit("missing_skills", 50),
        *json_array_limit("suggestions", 5, nullable=True),
        Index("ix_fit_checks_application_created", "application_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = _user_fk()
    resume_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("resumes.id", ondelete="SET NULL"), index=True)
    matched_skills: Mapped[list[Any]] = mapped_column(JSON_TYPE, nullable=False)
    missing_skills: Mapped[list[Any]] = mapped_column(JSON_TYPE, nullable=False)
    match_ratio: Mapped[float] = mapped_column(Numeric(4, 3), nullable=False)
    suggestions: Mapped[list[Any] | None] = mapped_column(JSON_NULLABLE_TYPE)
    ai_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    application: Mapped[Application] = relationship(back_populates="fit_checks")


class Draft(Base):
    __tablename__ = "drafts"
    __table_args__ = (
        CheckConstraint(enum_check("kind", DraftKind), name="kind_allowed"),
        CheckConstraint(text_limit("prompt_label", 300, nullable=True), name="prompt_label_length"),
        CheckConstraint(text_limit("generated_text", 8000, minimum=1), name="generated_text_length"),
        CheckConstraint(text_limit("edited_text", 8000, minimum=1, nullable=True), name="edited_text_length"),
        CheckConstraint("kind <> 'SHORT_ANSWER' or prompt_label is not null", name="short_answer_needs_prompt"),
        Index("ix_drafts_application_created", "application_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = _user_fk()
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    prompt_label: Mapped[str | None] = mapped_column(String(300))
    generated_text: Mapped[str] = mapped_column(Text, nullable=False)
    edited_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    application: Mapped[Application] = relationship(back_populates="drafts")


class InterviewPrep(Base):
    __tablename__ = "interview_preps"
    __table_args__ = (
        *json_array_limit("questions", 10),
        CheckConstraint(text_limit("negotiation_notes", 4000, nullable=True), name="negotiation_notes_length"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("applications.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    user_id: Mapped[int] = _user_fk()
    questions: Mapped[list[Any]] = mapped_column(JSON_TYPE, nullable=False)
    negotiation_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    application: Mapped[Application] = relationship(back_populates="interview_prep")
    practice_answers: Mapped[list["PracticeAnswer"]] = relationship(
        back_populates="prep", cascade="all, delete-orphan"
    )


class PracticeAnswer(Base):
    __tablename__ = "practice_answers"
    __table_args__ = (
        CheckConstraint(text_limit("answer_text", 4000, minimum=1), name="answer_text_length"),
        CheckConstraint(text_limit("feedback_text", 4000, nullable=True), name="feedback_text_length"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    prep_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("interview_preps.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = _user_fk()
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    feedback_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    prep: Mapped[InterviewPrep] = relationship(back_populates="practice_answers")
