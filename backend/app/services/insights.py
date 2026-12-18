"""Personal search insights (spec US6, FR-064 to FR-067, research R-11).

Everything is computed for one user from that user's own status events, applications, fit checks and weekly goal. No text field is read (only ids,
statuses, timestamps, a match ratio and a numeric goal). A rate is replaced by counts when its denominator is below ``MIN_N`` (FR-065), and the
wording is descriptive: the numbers describe what happened in this search, they do not predict anything.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.application import Application, FitCheck
from app.models.enums import ApplicationStatus as S
from app.models.routine import WeeklyGoal
from app.models.status_event import ApplicationStatusEvent
from app.services.status_events import no_reply_days

MIN_N = 5
WEEKS = 8
REPLY_STATUSES = {S.INTERVIEWING.value, S.OFFER.value, S.REJECTED.value}
NOTICE = "These figures describe your own search so far. They do not predict what will happen next."
SMALL_NOTICE = "Fewer than 5 applications, so only counts are shown."


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    too_few = denominator < MIN_N
    return {"count": numerator, "n": denominator, "too_few": too_few, "share": None if too_few else round(numerator / denominator, 3), **({"notice": SMALL_NOTICE} if too_few else {})}


def _week_start(day: datetime, starts_on: int) -> datetime:
    """Start of the week containing ``day``; ``starts_on`` is 1 (Monday) to 7 (Sunday), as stored on the weekly goal."""
    midnight = day.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight - timedelta(days=(midnight.isoweekday() - starts_on) % 7)


def personal_insights(db: Session, user: User, *, now: datetime | None = None) -> dict[str, Any]:
    now = _aware(now or datetime.now(timezone.utc))
    days = no_reply_days(db, user)
    cutoff = now - timedelta(days=days)
    apps = {a.id: a for a in db.scalars(select(Application).where(Application.user_id == user.id))}
    events = db.scalars(select(ApplicationStatusEvent).where(ApplicationStatusEvent.user_id == user.id).order_by(ApplicationStatusEvent.occurred_at, ApplicationStatusEvent.id)).all()
    by_app: dict[int, list[ApplicationStatusEvent]] = defaultdict(list)
    for event in events:
        if event.application_id in apps:
            by_app[event.application_id].append(event)

    def reached(app_id: int, status: str) -> bool:
        return apps[app_id].status == status or any(e.to_status == status for e in by_app[app_id])

    # Funnel: how many applications ever reached each stage.
    funnel = {
        "saved": len(apps),
        "applied": sum(1 for i in apps if reached(i, S.APPLIED.value) or reached(i, S.INTERVIEWING.value) or reached(i, S.OFFER.value)),
        "interviewing": sum(1 for i in apps if reached(i, S.INTERVIEWING.value)),
        "offer": sum(1 for i in apps if reached(i, S.OFFER.value)),
        "rejected": sum(1 for i in apps if reached(i, S.REJECTED.value)),
        "withdrawn": sum(1 for i in apps if reached(i, S.WITHDRAWN.value)),
    }

    # Days from the first move to APPLIED to the first reply (interview, offer or rejection). A withdrawal is not a reply.
    gaps: list[float] = []
    applied_at: dict[int, datetime] = {}
    for app_id, evs in by_app.items():
        first_applied = next((e for e in evs if e.to_status == S.APPLIED.value), None)
        if first_applied is None:
            continue
        applied_at[app_id] = _aware(first_applied.occurred_at)
        reply = next((e for e in evs if e.occurred_at >= first_applied.occurred_at and e.id != first_applied.id and e.to_status in REPLY_STATUSES), None)
        if reply is not None:
            gaps.append(max((_aware(reply.occurred_at) - applied_at[app_id]).total_seconds() / 86400, 0))
    median = {"n": len(gaps), "too_few": len(gaps) < MIN_N, "days": None if len(gaps) < MIN_N else round(statistics.median(gaps), 1)}
    if median["too_few"]:
        median["notice"] = SMALL_NOTICE

    # Share of applications applied to more than N days ago that are still APPLIED (no reply yet; never counted as a rejection).
    old = [i for i, at in applied_at.items() if at <= cutoff]
    silent = [i for i in old if apps[i].status == S.APPLIED.value]
    no_reply = {**_ratio(len(silent), len(old)), "after_days": days}

    # Applications moved to APPLIED per week for the last WEEKS weeks, against the weekly goal if one is set.
    goal = db.scalar(select(WeeklyGoal).where(WeeklyGoal.user_id == user.id))
    starts_on = goal.week_starts_on if goal else 1
    this_week = _week_start(now, starts_on)
    buckets = {this_week - timedelta(weeks=k): 0 for k in range(WEEKS - 1, -1, -1)}
    for e in events:
        if e.to_status == S.APPLIED.value and e.application_id in apps:
            start = _week_start(_aware(e.occurred_at), starts_on)
            if start in buckets:
                buckets[start] += 1
    weekly = {"goal_per_week": goal.target_per_week if goal else None, "weeks": [{"week_start": k.date().isoformat(), "applied": v} for k, v in buckets.items()]}

    # Fit score against outcome: among applications with a fit check that were applied to, how many reached an interview, by fit band.
    latest_fit: dict[int, float] = {}
    for fit in db.scalars(select(FitCheck).where(FitCheck.user_id == user.id).order_by(FitCheck.created_at, FitCheck.id)):
        latest_fit[fit.application_id] = float(fit.match_ratio)
    bands = {"low": (0.0, 0.4), "medium": (0.4, 0.7), "high": (0.7, 1.0001)}
    fit_rows = []
    for name, (low, high) in bands.items():
        members = [i for i, r in latest_fit.items() if low <= r < high and i in apps and i in applied_at]
        interviewed = sum(1 for i in members if reached(i, S.INTERVIEWING.value) or reached(i, S.OFFER.value))
        fit_rows.append({"band": name, **_ratio(interviewed, len(members))})
    fit = {"bands": fit_rows, "note": "Fit scores come from your own fit checks. A small number of applications cannot show a pattern."}

    return {"funnel": funnel, "median_days_to_first_reply": median, "no_reply_share": no_reply, "weekly_activity": weekly, "fit_vs_outcome": fit, "notice": NOTICE, "generated_at": now.isoformat()}
