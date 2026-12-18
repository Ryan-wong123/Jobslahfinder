"""Support Navigator and activity log routes (contracts/api.md). The eligibility route persists nothing; activities are owner-only."""
import re
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application
from app.models.enums import ActivityType, AuditOutcome
from app.models.support import ActivityLogEntry
from app.schemas.support import ActivityCreate, ActivityOut, ActivityPage, ActivityUpdate, EligibilityRequest
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_list
from app.services import activity_log, support_navigator
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/support", tags=["support"])
TARGET = "activity_log_entries"
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _audit(db: Session, request: Request, user: User, event: str, target_id: int | None, **details: object) -> None:
    create_audit_log(
        db, event_type=event, outcome=AuditOutcome.SUCCESS, request=request, user_id=user.id, target_type=TARGET, target_id=target_id, details=details or None,
    )
    db.commit()


@router.post("/eligibility")
def eligibility(payload: EligibilityRequest, user: User = Depends(require_authenticated_user)):
    """Evaluate every scheme from the answers. Nothing is stored and the answers are not logged."""
    limit_list(user.id)
    return support_navigator.evaluate(support_navigator.Profile(**payload.model_dump()))


def _check_application(db: Session, request: Request, user: User, application_id: int | None) -> None:
    if application_id is not None:
        require_owned(db, request, model=Application, object_id=application_id, current_user=user, target_type="applications")


@router.get("/activities", response_model=ActivityPage)
def list_activities(
    type_filter: Annotated[ActivityType | None, Query(alias="type")] = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    query = select(ActivityLogEntry).where(ActivityLogEntry.user_id == user.id)
    if type_filter is not None:
        query = query.where(ActivityLogEntry.activity_type == type_filter.value)
    if date_from is not None:
        query = query.where(ActivityLogEntry.occurred_on >= date_from)
    if date_to is not None:
        query = query.where(ActivityLogEntry.occurred_on <= date_to)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(ActivityLogEntry.occurred_on.desc(), ActivityLogEntry.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    return ActivityPage(items=[ActivityOut.model_validate(r) for r in rows], page=page, page_size=page_size, total=total)


@router.post("/activities", response_model=ActivityOut, status_code=status.HTTP_201_CREATED)
def create_activity(payload: ActivityCreate, request: Request, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    _check_application(db, request, user, payload.application_id)
    row = ActivityLogEntry(
        user_id=user.id, activity_type=payload.activity_type.value, occurred_on=payload.occurred_on, note=payload.note, application_id=payload.application_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _audit(db, request, user, AuditEvent.ACTIVITY_CREATE, row.id, activity_type=row.activity_type)
    return ActivityOut.model_validate(row)


@router.patch("/activities/{activity_id}", response_model=ActivityOut)
def update_activity(
    activity_id: Annotated[int, Path(ge=1, le=2**62)], payload: ActivityUpdate, request: Request,
    user: User = Depends(require_authenticated_user), db: Session = Depends(get_db),
):
    row = require_owned(db, request, model=ActivityLogEntry, object_id=activity_id, current_user=user, target_type=TARGET)
    fields = payload.model_fields_set
    if "application_id" in fields:
        _check_application(db, request, user, payload.application_id)
        row.application_id = payload.application_id
    if "activity_type" in fields and payload.activity_type is not None:
        row.activity_type = payload.activity_type.value
    if "occurred_on" in fields and payload.occurred_on is not None:
        row.occurred_on = payload.occurred_on
    if "note" in fields:
        row.note = payload.note or None
    db.commit()
    db.refresh(row)
    _audit(db, request, user, AuditEvent.ACTIVITY_UPDATE, row.id, fields=sorted(fields))
    return ActivityOut.model_validate(row)


@router.delete("/activities/{activity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_activity(activity_id: Annotated[int, Path(ge=1, le=2**62)], request: Request, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    row = require_owned(db, request, model=ActivityLogEntry, object_id=activity_id, current_user=user, target_type=TARGET)
    db.delete(row)
    db.commit()
    _audit(db, request, user, AuditEvent.ACTIVITY_DELETE, activity_id)


@router.get("/activities/summary")
def summary(
    month: Annotated[str, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$", max_length=7)],
    scheme_month: Annotated[int | None, Query(ge=1, le=6)] = None,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    return activity_log.summarise(db, user.id, month, scheme_month)
