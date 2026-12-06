"""Weekly goal, progress, streak and nudges (FR-015 to FR-018).

Progress and streak are computed from ``applications.applied_on`` in Singapore time (fixed UTC+8, weeks start on
Monday); nothing is stored, so they cannot drift. All wording is supportive and never shames or pressures.
"""
from datetime import date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.rate_limit import check_rate_limit
from app.models.account import User
from app.models.application import Application
from app.models.routine import CheckIn, WeeklyGoal
from app.services.applications import DEFAULT_WEEKLY_TARGET, SINGAPORE, ensure_goal, now_utc, queue_mail

MAX_STREAK_WEEKS = 52
NUDGE_CLAIM_SECONDS = 8 * 86400

STREAK_NONE = "No streak right now, and that is completely fine. Search at a pace that works for you."
NUDGE_TEXT = "Small, steady steps add up. Do what feels manageable this week, and rest when you need to."


def today_sgt() -> date:
    return datetime.now(SINGAPORE).date()


def week_start(day: date, starts_on: int = 1) -> date:
    """First day of the week containing ``day`` (``starts_on`` 1 = Monday ... 7 = Sunday)."""
    return day - timedelta(days=(day.isoweekday() - starts_on) % 7)


def streak_message(streak: int) -> str:
    if streak <= 0:
        return STREAK_NONE
    unit = "week" if streak == 1 else "weeks"
    return f"You have reached your goal {streak} {unit} in a row. Keep going at your own pace."


def _counts_by_week(db: Session, user_id: int, first_week: date, starts_on: int) -> dict[date, int]:
    rows = db.execute(
        select(Application.applied_on, func.count())
        .where(Application.user_id == user_id, Application.applied_on.is_not(None), Application.applied_on >= first_week)
        .group_by(Application.applied_on)
    ).all()
    counts: dict[date, int] = {}
    for day, number in rows:
        key = week_start(day, starts_on)
        counts[key] = counts.get(key, 0) + number
    return counts


def compute_progress(db: Session, user_id: int, target: int, starts_on: int, today: date) -> tuple[date, int, int]:
    """Return (this week's start, applications this week, streak in weeks).

    The streak counts consecutive weeks that reached the target, ending with this week when it is already met and
    otherwise with last week, so a week still in progress never breaks it. A missed week resets it to 0.
    """
    this_week = week_start(today, starts_on)
    counts = _counts_by_week(db, user_id, this_week - timedelta(weeks=MAX_STREAK_WEEKS), starts_on)
    streak = 0
    cursor = this_week if counts.get(this_week, 0) >= target else this_week - timedelta(weeks=1)
    while streak < MAX_STREAK_WEEKS and counts.get(cursor, 0) >= target:
        streak += 1
        cursor -= timedelta(weeks=1)
    return this_week, counts.get(this_week, 0), streak


def get_goal(db: Session, user: User) -> WeeklyGoal | None:
    return db.scalar(select(WeeklyGoal).where(WeeklyGoal.user_id == user.id))


def routine_view(db: Session, user: User, today: date | None = None) -> dict:
    goal = get_goal(db, user)
    target = goal.target_per_week if goal else DEFAULT_WEEKLY_TARGET
    starts_on = goal.week_starts_on if goal else 1
    nudges = goal.nudges_enabled if goal else True
    this_week, applied, streak = compute_progress(db, user.id, target, starts_on, today or today_sgt())
    return {
        "goal_set": goal is not None,
        "target_per_week": target,
        "nudges_enabled": nudges,
        "email_reminders_enabled": goal.email_reminders_enabled if goal else False,
        "email_opt_in_prompted": goal.email_opt_in_prompted if goal else False,
        "week_start": this_week,
        "week_end": this_week + timedelta(days=6),
        "applied_this_week": applied,
        "goal_met": applied >= target,
        "streak_weeks": streak,
        "streak_message": streak_message(streak),
        "nudge": NUDGE_TEXT if nudges else None,
    }


def set_goal(
    db: Session,
    user: User,
    *,
    target_per_week: int,
    nudges_enabled: bool | None,
    email_reminders_enabled: bool | None,
    email_opt_in_prompted: bool | None,
) -> WeeklyGoal:
    goal = ensure_goal(db, user)
    goal.target_per_week = target_per_week
    if nudges_enabled is not None:
        goal.nudges_enabled = nudges_enabled
    if email_reminders_enabled is not None:
        goal.email_reminders_enabled = email_reminders_enabled
        goal.email_opt_in_prompted = True  # answering the question counts as having been asked
    if email_opt_in_prompted is not None:
        goal.email_opt_in_prompted = goal.email_opt_in_prompted or email_opt_in_prompted
    return goal


def add_check_in(db: Session, user: User, rating: int, note: str | None) -> CheckIn:
    check_in = CheckIn(user_id=user.id, rating=rating, note=note)
    db.add(check_in)
    db.flush()
    return check_in


def list_check_ins(db: Session, user: User, *, page: int, page_size: int) -> list[CheckIn]:
    return list(
        db.scalars(
            select(CheckIn)
            .where(CheckIn.user_id == user.id)
            .order_by(CheckIn.created_at.desc(), CheckIn.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )


def send_weekly_nudges(db: Session, settings: Settings, *, now: datetime | None = None, limit: int = 500) -> int:
    """Queue one supportive email per user per week (research R-06).

    Only users with nudges on and reminder email on receive it: a nudge email is still email, so it follows the
    explicit opt-in of FR-037. Nudges never depend on, and never block, follow-up reminders (FR-017). Idempotent per
    week through a Redis claim, so a repeated run or a second worker sends nothing (a Redis outage skips the send).
    The email carries counts only, never notes or check-in content.
    """
    now = now or now_utc()
    today = now.astimezone(SINGAPORE).date()
    goals = db.scalars(
        select(WeeklyGoal)
        .where(WeeklyGoal.nudges_enabled.is_(True), WeeklyGoal.email_reminders_enabled.is_(True))
        .order_by(WeeklyGoal.id)
        .limit(limit)
    ).all()
    sent = 0
    for goal in goals:
        user = db.get(User, goal.user_id)
        if user is None or not user.is_active:
            continue
        this_week = week_start(today, goal.week_starts_on)
        try:  # one claim per goal per week; a repeat run, a second worker or a Redis outage skips the user
            check_rate_limit(f"companion:nudge:{goal.id}:{this_week.isoformat()}", 1, NUDGE_CLAIM_SECONDS, settings)
        except HTTPException:
            continue
        last_week_day = this_week - timedelta(days=1)
        _, last_count, _ = compute_progress(db, user.id, goal.target_per_week, goal.week_starts_on, last_week_day)
        link = f"{settings.frontend_base_url.rstrip('/')}/routine"
        unit = "application" if last_count == 1 else "applications"
        queue_mail(
            db,
            settings,
            user_id=user.id,
            kind="nudge",
            to_email=user.email,
            subject="A gentle note for your week",
            body=(
                f"Last week you applied to {last_count} {unit}. Whatever the number, you are doing something real.\n\n"
                f"{NUDGE_TEXT}\n\n"
                f"Your weekly goal is {goal.target_per_week}; you can change it any time: {link}\n\n"
                "You can turn these notes off in your routine settings."
            ),
        )
        db.commit()
        sent += 1
    return sent
