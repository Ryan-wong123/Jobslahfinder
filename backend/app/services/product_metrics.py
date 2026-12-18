"""Administrator product metrics (spec FR-068, FR-031): aggregate counts only.

Only ``count(*)`` over ``GROUP BY`` an enumerated column (role, status, state) is issued; no text column (title, company, posting text, notes,
excerpts, email text, rights-check inputs) is ever selected, so there is nothing personal to leak. Any group smaller than ``MIN_GROUP`` is returned as
``null`` with ``suppressed: true``. If exactly one group of a breakdown would be suppressed, the smallest remaining group is suppressed too so the hidden count
cannot be recovered by subtracting from the total.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.application import Application
from app.models.email_suggestion import EmailSuggestion
from app.models.enums import ApplicationStatus, SuggestionState, UserRole
from app.models.rights import RightsCheck
from app.models.support import ActivityLogEntry

MIN_GROUP = 10
NOTE = "Groups with fewer than 10 are hidden, and a second group is hidden when needed so a hidden count cannot be worked out by subtraction."


def suppress(counts: dict[str, int]) -> dict[str, dict[str, Any]]:
    hidden = {k for k, v in counts.items() if v < MIN_GROUP}
    if len(hidden) == 1 and len(counts) > 1:
        hidden.add(min((k for k in counts if k not in hidden), key=lambda k: counts[k]))
    return {k: ({"count": None, "suppressed": True} if k in hidden else {"count": v, "suppressed": False}) for k, v in counts.items()}


def _grouped(db: Session, column, allowed: list[str]) -> dict[str, int]:
    found = dict(db.execute(select(column, func.count()).group_by(column)).all())
    return {name: int(found.get(name, 0)) for name in allowed}


def product_metrics(db: Session) -> dict[str, Any]:
    scalar = lambda model: int(db.scalar(select(func.count()).select_from(model)) or 0)
    return {
        "users_by_role": suppress(_grouped(db, User.role, [r.value for r in UserRole])),
        "applications_by_status": suppress(_grouped(db, Application.status, [s.value for s in ApplicationStatus])),
        "email_suggestions_by_state": suppress(_grouped(db, EmailSuggestion.state, [s.value for s in SuggestionState])),
        "totals": suppress({"saved_rights_checks": scalar(RightsCheck), "activity_log_entries": scalar(ActivityLogEntry)}),
        "min_group_size": MIN_GROUP,
        "note": NOTE,
    }
