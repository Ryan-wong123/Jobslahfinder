"""Routine and wellbeing endpoints (contracts/api.md "Routine and wellbeing"). Check-in content is private to
its owner (FR-016): it is never logged, never listed in admin views and never put in an email."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.enums import AuditOutcome
from app.models.routine import CheckIn
from app.schemas.routine import CheckInCreate, CheckInOut, GoalUpdate, RoutineOut
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_check_in, limit_list
from app.services import routine as service
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/routine", tags=["routine"])


def _audit(db: Session, request: Request, user: User, event: str, target_type: str, target_id: int, **details) -> None:
    create_audit_log(
        db,
        event_type=event,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type=target_type,
        target_id=target_id,
        details=details or None,
    )
    db.commit()


@router.get("", response_model=RoutineOut)
def read_routine(user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    return service.routine_view(db, user)


@router.put("/goal", response_model=RoutineOut)
def set_goal(
    payload: GoalUpdate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    goal = service.set_goal(
        db,
        user,
        target_per_week=payload.target_per_week,
        nudges_enabled=payload.nudges_enabled,
        email_reminders_enabled=payload.email_reminders_enabled,
        email_opt_in_prompted=payload.email_opt_in_prompted,
    )
    _audit(
        db, request, user, AuditEvent.ROUTINE_GOAL_SET, "weekly_goals", goal.id,
        target_per_week=goal.target_per_week,
        nudges_enabled=goal.nudges_enabled,
        email_reminders_enabled=goal.email_reminders_enabled,
    )
    return service.routine_view(db, user)


@router.post("/check-ins", response_model=CheckInOut, status_code=status.HTTP_201_CREATED)
def create_check_in(
    payload: CheckInCreate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_check_in(user.id)
    check_in = service.add_check_in(db, user, payload.rating, payload.note)
    _audit(db, request, user, AuditEvent.CHECKIN_CREATE, "check_ins", check_in.id, rating=check_in.rating)
    db.refresh(check_in)
    return check_in


@router.get("/check-ins", response_model=list[CheckInOut])
def list_check_ins(
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    return service.list_check_ins(db, user, page=page, page_size=page_size)


@router.delete("/check-ins/{check_in_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_check_in(
    check_in_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    row = require_owned(
        db, request, model=CheckIn, object_id=check_in_id, current_user=user, target_type="check_ins"
    )
    db.delete(row)
    db.flush()
    _audit(db, request, user, AuditEvent.CHECKIN_DELETE, "check_ins", check_in_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
