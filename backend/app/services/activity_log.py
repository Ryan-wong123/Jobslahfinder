"""Jobseeker Support activity log (spec FR-049 to FR-051): an organiser, not the scheme's system.

Users record what they did (type, date, a short note). The monthly summary applies the official points table from the verified rule record
(points per activity, how many times each can count, caps, the monthly targets and maximum payouts). The scheme's own system decides points and
payouts; the summary says so. Where the source is inconsistent (career coaching shows 4 points but "max 1 point") the summary uses the listed points
and flags the entry as uncertain rather than choosing silently. If the points table is missing, unverified or expired, only counts are shown.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import ActivityType
from app.models.support import ActivityLogEntry
from app.services.rules import RuleSet, get_rules

POINTS_RULE = "jobseeker_support.points_table"
PAYOUT_RULE = "jobseeker_support.payout"
NOTICE = ("This log helps you keep track. The scheme's own system decides your points and payouts. Keep your proof (receipts, emails, screenshots) "
          "wherever the scheme asks you to upload it; this product stores only a type, a date and a short note.")

# Enum value -> activity key in the official list of activities (rules/schemes.yml).
RULE_ACTIVITY = {
    ActivityType.CAREERS_FINDER_QUIZ: "careers_finder_quiz",
    ActivityType.CAREER_COACHING_OR_ADVISORY: "career_coaching_or_advisory",
    ActivityType.BROWSE_CAREER_CONTENT: "browse_career_content",
    ActivityType.UPDATE_RESUME_ONLINE: "update_resume_online",
    ActivityType.SUBMIT_JOB_APPLICATION: "submit_job_application",
    ActivityType.REGISTER_EMPLOYMENT_AGENCY: "register_employment_agency",
    ActivityType.CAREER_EVENT_WORKSHOP_SEMINAR: "career_event_workshop_seminar",
    ActivityType.CAREERS_SKILLS_COMMUNITY_WORKSHOP: "careers_skills_community_workshop",
    ActivityType.NETWORK_WITH_INDUSTRY_PROFESSIONAL: "network_with_industry_professional",
    ActivityType.APPLY_JOB_ATTACHMENT_PROGRAMME: "apply_job_attachment_programme",
    ActivityType.ATTEND_TRAINING_COURSE: "attend_training_course",
    ActivityType.EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME: "employment_related_volunteer_programme",
    ActivityType.ATTEND_JOB_INTERVIEW: "attend_job_interview",
}


def month_bounds(month: str) -> tuple[date, date]:
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + (mon == 12), 1 if mon == 12 else mon + 1, 1)
    return start, end


def counts_for_month(db: Session, user_id: int, month: str) -> Counter[str]:
    start, end = month_bounds(month)
    rows = db.execute(
        select(ActivityLogEntry.activity_type, func.count())
        .where(ActivityLogEntry.user_id == user_id, ActivityLogEntry.occurred_on >= start, ActivityLogEntry.occurred_on < end)
        .group_by(ActivityLogEntry.activity_type)
    ).all()
    return Counter({activity_type: count for activity_type, count in rows})


def summarise(db: Session, user_id: int, month: str, scheme_month: int | None = None, *, ruleset: RuleSet | None = None, today: date | None = None) -> dict[str, Any]:
    ruleset = ruleset or get_rules()
    today = today or date.today()
    counts = counts_for_month(db, user_id, month)
    table = ruleset.lookup(POINTS_RULE, today)
    payout = ruleset.lookup(PAYOUT_RULE, today)
    by_activity = {row["activity"]: row for row in (table.rule.value if table.available else [])}
    items: list[dict[str, Any]] = []
    total = 0
    for activity_type in ActivityType:
        count = counts.get(activity_type.value, 0)
        if count == 0:
            continue
        item: dict[str, Any] = {"activity_type": activity_type.value, "logged": count, "counted": None, "points": None, "uncertain": False, "note": None}
        key = RULE_ACTIVITY.get(activity_type)
        row = by_activity.get(key) if key else None
        if table.available and key is None:
            item.update(counted=0, points=0, note="This type does not earn points under the scheme.")
        elif table.available and row is not None:
            per, max_times, max_points = row["points"], row.get("max_times"), row.get("max_points")
            counted = count if max_times is None else min(count, max_times)
            points = counted * per
            if max_points is not None:
                if max_points >= per:
                    points = min(points, max_points)
                else:
                    item["uncertain"] = True  # the source lists more points per activity than its own maximum
            if row.get("note") or item["uncertain"]:
                item["note"] = row.get("note") or "The official list is inconsistent for this activity; check the official list."
            item.update(counted=counted, points=points)
            total += points
        items.append(item)
    result: dict[str, Any] = {
        "month": month, "points_available": table.available, "items": items, "total_points": total if table.available else None,
        "target_points": None, "target_met": None, "max_payout_sgd": None, "notice": NOTICE,
        "rules": [r.citation() for r in (table.rule, payout.rule) if r is not None and (table.available or r is not table.rule)],
    }
    if not table.available:
        result["reason"] = f"rule_{table.status.value}"
    if scheme_month is not None and payout.available:
        schedule = {row["month"]: row for row in payout.rule.value["monthly_schedule"]}
        row = schedule.get(scheme_month)
        if row is not None:
            result["target_points"] = row["target_points"]
            result["max_payout_sgd"] = row["max_payout_sgd"]
            result["target_met"] = bool(table.available and total >= row["target_points"])
    return result
