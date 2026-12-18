"""Retrenchment Rights Check routes (contracts/api.md "Retrenchment Rights Check"). ``evaluate`` persists nothing."""
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.enums import AuditOutcome
from app.models.rights import RightsCheck
from app.schemas.rights_check import (
    MAX_SAVED, RightsCheckInput, SaveRightsCheck, SavedRightsCheck, SavedRightsCheckList,
)
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_list, limit_rights_evaluate
from app.services import rights_check as service
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/rights-check", tags=["rights-check"])
TARGET = "rights_checks"
REMINDER_WINDOW_DAYS = 14


def _input(data: RightsCheckInput) -> service.RightsInput:
    return service.RightsInput(
        years_of_service_months=data.years_of_service_months,
        monthly_salary_cents=data.monthly_salary_cents,
        last_day_of_employment=data.last_day_of_employment,
        contract_benefit_clause=data.contract_benefit_clause,
        company_size_band=data.company_size_band,
        offered_benefit_cents=data.offered_benefit_cents,
        contract_benefit_cents=data.contract_benefit_cents,
        pre_cut_monthly_salary_cents=data.pre_cut_monthly_salary_cents,
    )


def _row_input(row: RightsCheck) -> service.RightsInput:
    return service.RightsInput(
        years_of_service_months=row.years_of_service_months,
        monthly_salary_cents=row.monthly_salary_cents,
        last_day_of_employment=row.last_day_of_employment,
        contract_benefit_clause=row.contract_benefit_clause,  # type: ignore[arg-type]
        company_size_band=row.company_size_band,  # type: ignore[arg-type]
        offered_benefit_cents=row.offered_benefit_cents,
        contract_benefit_cents=row.contract_benefit_cents,
        pre_cut_monthly_salary_cents=row.pre_cut_monthly_salary_cents,
    )


def _saved(row: RightsCheck) -> SavedRightsCheck:
    item = SavedRightsCheck.model_validate(row)
    today = date.today()
    item.reminder_due = row.remind_enabled and today <= row.tadm_deadline <= today + timedelta(days=REMINDER_WINDOW_DAYS)
    item.result = service.public_result(service.evaluate(_row_input(row)))
    return item


def _audit(db: Session, request: Request, user: User, event: str, target_id: int | None) -> None:
    create_audit_log(
        db, event_type=event, outcome=AuditOutcome.SUCCESS, request=request, user_id=user.id, target_type=TARGET,
        target_id=target_id, details=None,
    )
    db.commit()


@router.post("/evaluate")
def evaluate(payload: RightsCheckInput, user: User = Depends(require_authenticated_user)):
    """Compute the result from the inputs. Nothing is stored and nothing about the inputs is logged."""
    limit_rights_evaluate(user.id)
    return service.public_result(service.evaluate(_input(payload)))


@router.post("/saved", response_model=SavedRightsCheck, status_code=status.HTTP_201_CREATED)
def save(
    payload: SaveRightsCheck,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    count = db.scalar(select(func.count()).select_from(RightsCheck).where(RightsCheck.user_id == user.id))
    if (count or 0) >= MAX_SAVED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Saved check limit reached")
    result = service.evaluate(_input(payload))
    deadline = result["_deadline"]
    if deadline is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Rules are not available right now")
    row = RightsCheck(
        user_id=user.id,
        years_of_service_months=payload.years_of_service_months,
        monthly_salary_cents=payload.monthly_salary_cents,
        pre_cut_monthly_salary_cents=payload.pre_cut_monthly_salary_cents,
        offered_benefit_cents=payload.offered_benefit_cents,
        contract_benefit_clause=payload.contract_benefit_clause.value,
        contract_benefit_cents=payload.contract_benefit_cents,
        company_size_band=payload.company_size_band.value,
        last_day_of_employment=payload.last_day_of_employment,
        tadm_deadline=deadline,
        rules_version=result["rules_version"] or "unversioned",
        remind_enabled=payload.remind_enabled,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _audit(db, request, user, AuditEvent.RIGHTS_CHECK_SAVE, row.id)
    return _saved(row)


@router.get("/saved", response_model=SavedRightsCheckList)
def list_saved(user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    rows = db.scalars(
        select(RightsCheck).where(RightsCheck.user_id == user.id).order_by(RightsCheck.created_at.desc(), RightsCheck.id.desc())
    ).all()
    return SavedRightsCheckList(items=[_saved(row) for row in rows])


@router.delete("/saved/{check_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved(
    check_id: Annotated[int, Path(ge=1, le=2**62)],
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    row = require_owned(db, request, model=RightsCheck, object_id=check_id, current_user=user, target_type=TARGET)
    db.delete(row)
    db.commit()
    _audit(db, request, user, AuditEvent.RIGHTS_CHECK_DELETE, check_id)
