"""Insights routes (contracts/api.md "Insights"). The labour-market routes are public, read-only and rate limited per address; they
serve only the licensed ``analytics`` marts and never touch a user table."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import get_client_ip
from app.models.account import User
from app.models.enums import AuditOutcome
from app.security.auth import require_authenticated_user
from app.security.rate_limit import limit_insights_me, limit_public_insights
from app.services import insights as personal
from app.services import labour_market as service
from app.services import status_events
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/insights", tags=["insights"])
CACHE = "public, max-age=3600"


@router.get("/labour-market")
def labour_market_overview(request: Request, response: Response, db: Session = Depends(get_db)):
    limit_public_insights(get_client_ip(request))
    response.headers["Cache-Control"] = CACHE
    return service.overview(db)


@router.get("/labour-market/{mart}")
def labour_market_series(
    mart: Literal["reentry_series", "reentry_by_age", "reentry_by_occupation", "vacancy_ratio_series"],
    request: Request,
    response: Response,
    from_quarter: Annotated[str | None, Query(alias="from", pattern=r"^\d{4}-Q[1-4]$", max_length=7)] = None,
    limit: Annotated[int, Query(ge=1, le=service.MAX_ROWS)] = service.MAX_ROWS,
    db: Session = Depends(get_db),
):
    limit_public_insights(get_client_ip(request))
    try:
        data = service.read_mart(db, mart, from_quarter=from_quarter, limit=limit)
    except service.NotAvailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="This data is not available yet") from None
    response.headers["Cache-Control"] = CACHE
    return data


class InsightSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    no_reply_days: StrictInt = Field(ge=status_events.MIN_NO_REPLY_DAYS, le=status_events.MAX_NO_REPLY_DAYS)


@router.get("/me")
def my_insights(response: Response, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_insights_me(user.id)
    response.headers["Cache-Control"] = "no-store"
    return personal.personal_insights(db, user)


@router.patch("/me/settings")
def update_my_insight_settings(payload: InsightSettingsUpdate, request: Request, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_insights_me(user.id)
    days = status_events.set_no_reply_days(db, user, payload.no_reply_days)
    create_audit_log(db, event_type=AuditEvent.INSIGHT_SETTINGS_UPDATE, outcome=AuditOutcome.SUCCESS, request=request, user_id=user.id, target_type="insight_settings", target_id=user.id, details={"no_reply_days": days})
    db.commit()
    return {"no_reply_days": days}
