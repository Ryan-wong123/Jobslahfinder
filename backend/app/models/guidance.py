"""Singapore job-search guide topics. Not user-owned: readable when published, writable by ADMIN only."""
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.application import PK_TYPE, text_limit
from app.models.enums import GuidanceKind, enum_check


class GuidanceItem(Base):
    __tablename__ = "guidance_items"
    __table_args__ = (
        CheckConstraint(enum_check("kind", GuidanceKind), name="kind_allowed"),
        CheckConstraint("length(slug) between 1 and 80", name="slug_length"),
        CheckConstraint("length(title) between 1 and 160", name="title_length"),
        CheckConstraint(text_limit("summary", 4000, minimum=1), name="summary_length"),
        CheckConstraint(
            "length(official_url) <= 2048 and official_url like 'https://%'", name="official_url_https"
        ),
        # FR-036: a topic cannot be published until the owner has recorded a review date.
        CheckConstraint("not published or last_reviewed_on is not null", name="publish_needs_review_date"),
    )

    id: Mapped[int] = mapped_column(PK_TYPE, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False, default=GuidanceKind.GUIDE.value)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    official_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    last_reviewed_on: Mapped[date | None] = mapped_column(Date)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
