"""Append-only application status history and the derived "no reply yet" state (FR-063, FR-066, research R-11).

``record_status_event`` only ever inserts. "No reply" is computed at read time from the history: an application is *no reply yet*
when its current status is APPLIED and the latest move into APPLIED is more than the user's threshold ago. It is never stored,
never counted as a rejection and never changes the status.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.application import Application
from app.models.enums import ApplicationStatus, StatusEventSource
from app.models.status_event import ApplicationStatusEvent, InsightSettings

DEFAULT_NO_REPLY_DAYS = 14
MIN_NO_REPLY_DAYS = 7
MAX_NO_REPLY_DAYS = 60


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def record_status_event(
    db: Session,
    application: Application,
    *,
    from_status: str | None,
    to_status: str,
    source: StatusEventSource = StatusEventSource.MANUAL,
    occurred_at: datetime | None = None,
    email_suggestion_id: int | None = None,
) -> ApplicationStatusEvent:
    """Insert one status event in the caller's transaction (the caller commits), for the application's own user only."""
    event = ApplicationStatusEvent(
        user_id=application.user_id,
        application_id=application.id,
        from_status=from_status,
        to_status=to_status,
        source=source.value,
        email_suggestion_id=email_suggestion_id,
    )
    if occurred_at is not None:
        event.occurred_at = occurred_at
    db.add(event)
    return event


def no_reply_days(db: Session, user: User) -> int:
    value = db.scalar(select(InsightSettings.no_reply_days).where(InsightSettings.user_id == user.id))
    return value if value is not None else DEFAULT_NO_REPLY_DAYS


def set_no_reply_days(db: Session, user: User, days: int) -> int:
    if not MIN_NO_REPLY_DAYS <= days <= MAX_NO_REPLY_DAYS:
        raise ValueError("no_reply_days out of range")
    row = db.get(InsightSettings, user.id)
    if row is None:
        row = InsightSettings(user_id=user.id, no_reply_days=days)
        db.add(row)
    else:
        row.no_reply_days = days
    db.commit()
    return days


def no_reply_ids(
    db: Session, user: User, applications: list[Application], *, now: datetime | None = None
) -> set[int]:
    """Ids (from ``applications``, all of them ``user``'s) that are APPLIED with no move since more than N days ago."""
    applied = [a for a in applications if a.status == ApplicationStatus.APPLIED.value and a.user_id == user.id]
    if not applied:
        return set()
    now = _aware(now or datetime.now(timezone.utc))
    cutoff = now - timedelta(days=no_reply_days(db, user))
    latest = dict(
        db.execute(
            select(ApplicationStatusEvent.application_id, func.max(ApplicationStatusEvent.occurred_at))
            .where(
                ApplicationStatusEvent.user_id == user.id,
                ApplicationStatusEvent.application_id.in_([a.id for a in applied]),
                ApplicationStatusEvent.to_status == ApplicationStatus.APPLIED.value,
            )
            .group_by(ApplicationStatusEvent.application_id)
        ).all()
    )
    result: set[int] = set()
    for application in applied:
        since = latest.get(application.id)
        if since is None and application.applied_on is not None:
            since = datetime.combine(application.applied_on, datetime.min.time(), tzinfo=timezone.utc)
        if since is not None and _aware(since) <= cutoff:
            result.add(application.id)
    return result
