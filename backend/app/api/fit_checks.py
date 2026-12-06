"""Fit check endpoints (contracts/api.md "Fit checks"). Registered before the applications router so that
``/applications/ranking`` is not read as an application id."""
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application
from app.models.enums import AuditOutcome
from app.schemas.applications import ApplicationSummary
from app.schemas.fit import FitCheckOut, FitCheckRequest, FitCheckResult, RankedApplication, Ranking
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_list
from app.services import fit as service
from app.services.audit import AuditEvent, create_audit_log
from app.services.applications import is_reminder_due

router = APIRouter(prefix="/applications", tags=["fit_checks"])

NEEDS_RESUME = "Upload a resume first"
NEEDS_TEXT = "Add the job's text first"


def _summary(application: Application) -> ApplicationSummary:
    summary = ApplicationSummary.model_validate(application)
    summary.reminder_due = is_reminder_due(application)
    return summary


def _conflict(detail: str) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": detail})


@router.get("/ranking", response_model=Ranking)
def rank(request: Request, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    try:
        ranked, unranked = service.rank_applications(db, user.id)
    except service.NoProfileError:
        return _conflict(NEEDS_RESUME)
    create_audit_log(
        db,
        event_type=AuditEvent.FIT_CHECK_RANK,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        details={"ranked": len(ranked), "unranked": len(unranked)},
    )
    db.commit()
    return Ranking(
        ranked=[
            RankedApplication(
                application=_summary(application), match_ratio=ratio, matched_count=matched, missing_count=missing
            )
            for application, ratio, matched, missing in ranked
        ],
        unranked=[_summary(application) for application in unranked],
    )


@router.post("/{application_id}/fit-check", response_model=FitCheckResult, status_code=status.HTTP_201_CREATED)
def run_fit_check(
    application_id: int,
    payload: FitCheckRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    application = require_owned(
        db, request, model=Application, object_id=application_id, current_user=user, target_type="applications"
    )
    try:
        check, unavailable = service.run_fit_check(
            db, user.id, application, include_suggestions=payload.include_suggestions
        )
    except service.NoProfileError:
        return _conflict(NEEDS_RESUME)
    except service.NoPostingTextError:
        return _conflict(NEEDS_TEXT)
    create_audit_log(
        db,
        event_type=AuditEvent.FIT_CHECK_RUN,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type="applications",
        target_id=application.id,
        details={
            "fit_check_id": check.id,
            "ai_requested": payload.include_suggestions,
            "ai_used": check.ai_used,
            "matched": len(check.matched_skills),
            "missing": len(check.missing_skills),
        },
    )
    db.commit()
    result = FitCheckResult.model_validate(check, from_attributes=True)
    result.suggestions_unavailable = unavailable
    return result


@router.get("/{application_id}/fit-checks", response_model=list[FitCheckOut])
def fit_check_history(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    application = require_owned(
        db, request, model=Application, object_id=application_id, current_user=user, target_type="applications"
    )
    return service.history(db, application)
