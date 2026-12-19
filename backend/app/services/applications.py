"""Application tracker rules (FR-001..FR-007, FR-037).

Routers stay thin: this module owns status transitions, follow-up scheduling, event writing, duplicate detection
and reminder delivery. Nothing here fetches a link or contacts a third party; links are inert text.
"""
import re
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.account import User
from app.models.application import Application, ApplicationEvent, FitCheck
from app.models.enums import ApplicationStatus, EventKind, StatusEventSource
from app.models.routine import WeeklyGoal
from app.schemas.applications import ApplicationCreate, ApplicationUpdate
from app.services.links import application_dedupe_key, validate_link
from app.services.mail_outbox import queue_mail
from app.services.status_events import record_status_event

SINGAPORE = timezone(timedelta(hours=8), "SGT")  # fixed offset, no daylight saving, no tz database needed
FOLLOW_UP_DAYS = 7
FOLLOW_UP_HOUR = 9
MAX_EVENTS = 200
BOARD_COLUMN_LIMIT = 50
DEFAULT_WEEKLY_TARGET = 5  # only used to create the goal row that stores reminder preferences (see data-model.md)
TERMINAL = {ApplicationStatus.OFFER.value, ApplicationStatus.REJECTED.value, ApplicationStatus.WITHDRAWN.value}
_LIKE_ESCAPE = re.compile(r"([\\%_])")


def now_utc() -> datetime:
    return datetime.now(UTC)


def default_follow_up(applied_on: date) -> datetime:
    """09:00 Singapore time, seven days after ``applied_on``, as an aware UTC datetime."""
    local = datetime.combine(applied_on + timedelta(days=FOLLOW_UP_DAYS), time(FOLLOW_UP_HOUR), tzinfo=SINGAPORE)
    return local.astimezone(UTC)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def is_reminder_due(application: Application, now: datetime | None = None) -> bool:
    follow_up = _aware(application.follow_up_at)
    return follow_up is not None and follow_up <= (now or now_utc())


class DuplicateApplication(Exception):
    def __init__(self, existing_id: int) -> None:
        super().__init__("Possible duplicate")
        self.existing_id = existing_id


def find_duplicate(
    db: Session, user: User, *, title: str, company: str, link_url: str | None, exclude_id: int | None = None
) -> int | None:
    clauses = [Application.dedupe_key == application_dedupe_key(title, company)]
    if link_url:
        clauses.append(Application.link_key == validate_link(link_url).link_key)
    query = select(Application.id).where(Application.user_id == user.id, or_(*clauses))
    if exclude_id is not None:
        query = query.where(Application.id != exclude_id)
    return db.scalar(query.order_by(Application.id).limit(1))


def _link_columns(link_url: str | None) -> dict[str, str | None]:
    if not link_url:
        return {"link_url": None, "link_key": None}
    validated = validate_link(link_url)
    return {"link_url": validated.url, "link_key": validated.link_key}


def _add_event(db: Session, application: Application, kind: EventKind, **values: Any) -> ApplicationEvent:
    event = ApplicationEvent(application_id=application.id, user_id=application.user_id, kind=kind.value, **values)
    db.add(event)
    return event


def _goal(db: Session, user: User) -> WeeklyGoal | None:
    return db.scalar(select(WeeklyGoal).where(WeeklyGoal.user_id == user.id))


def _ensure_goal(db: Session, user: User) -> WeeklyGoal:
    goal = _goal(db, user)
    if goal is None:
        goal = WeeklyGoal(
            user_id=user.id,
            target_per_week=DEFAULT_WEEKLY_TARGET,
            nudges_enabled=True,
            email_reminders_enabled=False,
            email_opt_in_prompted=False,
            week_starts_on=1,
        )
        db.add(goal)
        db.flush()
    return goal


ensure_goal = _ensure_goal  # public name for the routine service


def _apply_email_preference(db: Session, user: User, opt_in: bool | None, entered_applied: bool) -> bool:
    """Store the reminder email choice (FR-037) and report whether the opt-in prompt should be shown now.

    The prompt is offered once: the first time the user marks a job Applied without having answered. Showing it
    and answering it both record ``email_opt_in_prompted`` so it never appears twice. Email stays off unless the
    user explicitly opted in.
    """
    if opt_in is not None:
        goal = _ensure_goal(db, user)
        goal.email_reminders_enabled = opt_in
        goal.email_opt_in_prompted = True
        return False
    if not entered_applied:
        return False
    goal = _ensure_goal(db, user)
    if goal.email_opt_in_prompted:
        return False
    goal.email_opt_in_prompted = True
    return True


def _enter_status(application: Application, new_status: str, *, applied_on: date | None, follow_up_supplied: bool) -> None:
    """Apply the scheduling consequences of entering ``new_status`` (FR-004)."""
    if new_status == ApplicationStatus.APPLIED.value:
        application.applied_on = applied_on or application.applied_on or datetime.now(SINGAPORE).date()
        if not follow_up_supplied:
            application.follow_up_at = default_follow_up(application.applied_on)
            application.follow_up_sent_at = None
    elif new_status in TERMINAL:
        application.follow_up_at = None


def create_application(db: Session, user: User, data: ApplicationCreate) -> tuple[Application, bool]:
    """Create an application; returns ``(application, show_email_opt_in_prompt)``."""
    if not data.confirm_duplicate:
        existing = find_duplicate(db, user, title=data.title, company=data.company, link_url=data.link_url)
        if existing is not None:
            raise DuplicateApplication(existing)
    application = Application(
        user_id=user.id,
        title=data.title,
        company=data.company,
        posting_text=data.posting_text,
        location=data.location,
        salary_text=data.salary_text,
        source_label=data.source_label,
        status=data.status.value,
        dedupe_key=application_dedupe_key(data.title, data.company),
        interview_at=data.interview_at,
        **_link_columns(data.link_url),
    )
    if "follow_up_at" in data.model_fields_set:
        application.follow_up_at = data.follow_up_at
    db.add(application)
    db.flush()
    _enter_status(
        application, application.status, applied_on=data.applied_on, follow_up_supplied="follow_up_at" in data.model_fields_set
    )
    if data.interview_at is not None:
        _add_event(db, application, EventKind.INTERVIEW_SET)
    record_status_event(db, application, from_status=None, to_status=application.status, source=StatusEventSource.MANUAL)
    prompt = _apply_email_preference(
        db, user, data.email_reminders_opt_in, application.status == ApplicationStatus.APPLIED.value
    )
    db.commit()
    db.refresh(application)
    return application, prompt


def update_application(
    db: Session,
    user: User,
    application: Application,
    data: ApplicationUpdate,
    *,
    status_source: StatusEventSource = StatusEventSource.MANUAL,
    email_suggestion_id: int | None = None,
    commit: bool = True,
) -> tuple[dict[str, Any], bool]:
    """Apply a partial update. Returns ``(change summary for the audit entry, show_email_opt_in_prompt)``."""
    fields = data.model_fields_set
    changed: list[str] = []
    for name in ("title", "company", "posting_text", "location", "salary_text", "source_label"):
        if name in fields and getattr(application, name) != getattr(data, name):
            setattr(application, name, getattr(data, name))
            changed.append(name)
    if {"title", "company"} & set(changed):
        application.dedupe_key = application_dedupe_key(application.title, application.company)
    if "link_url" in fields:
        columns = _link_columns(data.link_url)
        if columns["link_url"] != application.link_url:
            application.link_url, application.link_key = columns["link_url"], columns["link_key"]
            changed.append("link_url")
    if "applied_on" in fields and data.applied_on != application.applied_on:
        application.applied_on = data.applied_on
        changed.append("applied_on")
    follow_up_supplied = "follow_up_at" in fields
    if follow_up_supplied and _aware(data.follow_up_at) != _aware(application.follow_up_at):
        application.follow_up_at = data.follow_up_at
        application.follow_up_sent_at = None  # a new date re-arms the reminder
        changed.append("follow_up_at")
    if "interview_at" in fields and _aware(data.interview_at) != _aware(application.interview_at):
        application.interview_at = data.interview_at
        changed.append("interview_at")
        if data.interview_at is not None:
            _add_event(db, application, EventKind.INTERVIEW_SET)

    summary: dict[str, Any] = {"fields": sorted(changed)}
    entered_applied = False
    if data.status is not None and data.status.value != application.status:
        previous, new = application.status, data.status.value
        application.status = new
        _enter_status(application, new, applied_on=data.applied_on, follow_up_supplied=follow_up_supplied)
        _add_event(db, application, EventKind.STATUS_CHANGE, from_status=previous, to_status=new)
        record_status_event(
            db, application, from_status=previous, to_status=new, source=status_source,
            email_suggestion_id=email_suggestion_id,
        )
        summary.update(status_change={"from": previous, "to": new})
        entered_applied = new == ApplicationStatus.APPLIED.value
    prompt = _apply_email_preference(db, user, data.email_reminders_opt_in, entered_applied)
    if commit:
        db.commit()
        db.refresh(application)
    else:
        db.flush()
    return summary, prompt


def add_note(db: Session, application: Application, body: str) -> ApplicationEvent:
    event = _add_event(db, application, EventKind.NOTE, body=body)
    db.commit()
    db.refresh(event)
    return event


def delete_application(db: Session, application: Application) -> None:
    db.delete(application)  # ORM cascade removes events, fit checks, drafts and interview prep
    db.commit()


def _escape_like(term: str) -> str:
    return _LIKE_ESCAPE.sub(r"\\\1", term)


def list_applications(
    db: Session,
    user: User,
    *,
    status: ApplicationStatus | None,
    company: str | None,
    q: str | None,
    page: int,
    page_size: int,
) -> tuple[list[Application], int]:
    conditions = [Application.user_id == user.id]
    if status is not None:
        conditions.append(Application.status == status.value)
    if company:
        conditions.append(Application.company.ilike(f"%{_escape_like(company)}%", escape="\\"))
    if q:
        pattern = f"%{_escape_like(q)}%"
        note_match = exists().where(
            and_(
                ApplicationEvent.application_id == Application.id,
                ApplicationEvent.kind == EventKind.NOTE.value,
                ApplicationEvent.body.ilike(pattern, escape="\\"),
            )
        )
        conditions.append(
            or_(Application.title.ilike(pattern, escape="\\"), Application.company.ilike(pattern, escape="\\"), note_match)
        )
    total = db.scalar(select(func.count()).select_from(Application).where(*conditions)) or 0
    rows = db.scalars(
        select(Application)
        .where(*conditions)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(rows), total


def board(db: Session, user: User) -> tuple[dict[str, int], dict[str, list[Application]]]:
    counts = {status.value: 0 for status in ApplicationStatus}
    for status, count in db.execute(
        select(Application.status, func.count()).where(Application.user_id == user.id).group_by(Application.status)
    ):
        counts[status] = count
    columns: dict[str, list[Application]] = {}
    for status in counts:
        columns[status] = list(
            db.scalars(
                select(Application)
                .where(Application.user_id == user.id, Application.status == status)
                .order_by(Application.updated_at.desc(), Application.id.desc())
                .limit(BOARD_COLUMN_LIMIT)
            )
        )
    return counts, columns


def timeline(db: Session, application: Application) -> list[ApplicationEvent]:
    latest = db.scalars(
        select(ApplicationEvent)
        .where(ApplicationEvent.application_id == application.id)
        .order_by(ApplicationEvent.created_at.desc(), ApplicationEvent.id.desc())
        .limit(MAX_EVENTS)
    ).all()
    return list(reversed(latest))


def latest_fit_check_id(db: Session, application: Application) -> int | None:
    return db.scalar(
        select(FitCheck.id)
        .where(FitCheck.application_id == application.id)
        .order_by(FitCheck.created_at.desc(), FitCheck.id.desc())
        .limit(1)
    )


def _clean_line(value: str) -> str:
    return " ".join(value.split())


def send_due_reminders(db: Session, settings: Settings, *, now: datetime | None = None, limit: int = 200) -> int:
    """Create the in-app reminder for every due follow-up and email it only for users who opted in (FR-037).

    Idempotent: ``follow_up_sent_at`` is set in the same transaction as the event and the queued email, so a
    repeated run (or a second worker) finds nothing to do. The opt-in is read now, not when the follow-up was
    scheduled, so turning email off takes effect before the next send. Email holds title, company, due date and a
    link back only.
    """
    now = now or now_utc()
    due = db.scalars(
        select(Application)
        .where(
            Application.follow_up_at.is_not(None),
            Application.follow_up_at <= now,
            Application.follow_up_sent_at.is_(None),
            Application.status.not_in(sorted(TERMINAL)),
        )
        .order_by(Application.follow_up_at, Application.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    sent = 0
    for application in due:
        application.follow_up_sent_at = now
        _add_event(db, application, EventKind.REMINDER_SENT)
        goal = db.scalar(select(WeeklyGoal).where(WeeklyGoal.user_id == application.user_id))
        user = db.get(User, application.user_id)
        if goal is not None and goal.email_reminders_enabled and user is not None and user.is_active:
            due_date = _aware(application.follow_up_at).astimezone(SINGAPORE).strftime("%d %b %Y")
            link = f"{settings.frontend_base_url.rstrip('/')}/applications/{application.id}"
            queue_mail(
                db,
                settings,
                user_id=user.id,
                kind="reminder",
                to_email=user.email,
                subject="Follow-up reminder for one of your applications",
                body=(
                    "Time to follow up on an application you are tracking.\n\n"
                    f"Job: {_clean_line(application.title)}\n"
                    f"Company: {_clean_line(application.company)}\n"
                    f"Due: {due_date}\n\n"
                    f"Open it here: {link}\n\n"
                    "You can turn these emails off any time in your settings."
                ),
            )
        db.commit()
        sent += 1
    return sent
