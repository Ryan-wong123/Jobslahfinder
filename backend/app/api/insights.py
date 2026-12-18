"""Insights routes (contracts/api.md "Insights"). The labour-market routes are public, read-only and rate limited per address; they
serve only the licensed ``analytics`` marts and never touch a user table."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import get_client_ip
from app.security.rate_limit import limit_public_insights
from app.services import labour_market as service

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
