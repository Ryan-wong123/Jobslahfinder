"""Benchmark, offer and runway routes (contracts/api.md). Occupation search is public (official statistics, rate limited per address); the
calculations need a signed-in user and persist nothing. No AI is called by any route here (FR-086)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import get_client_ip
from app.models.account import User
from app.schemas.benchmarks import OfferRequest, RunwayRequest, SalaryRequest
from app.security.auth import require_authenticated_user
from app.security.rate_limit import limit_benchmarks, limit_public_insights
from app.services import benchmarks as service

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


def _wages(db: Session, occupation: str):
    try:
        wages = service.occupation_wages(db, occupation)
    except service.NotAvailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="This data is not available yet") from None
    if wages is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No official figure for that occupation")
    return wages


@router.get("/occupations")
def occupations(
    request: Request,
    response: Response,
    q: Annotated[str, Query(min_length=2, max_length=60)],
    db: Session = Depends(get_db),
):
    limit_public_insights(get_client_ip(request))
    try:
        names = service.search_occupations(db, q)
    except service.NotAvailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="This data is not available yet") from None
    response.headers["Cache-Control"] = "public, max-age=3600"
    return {"items": names, "limit": 20}


@router.post("/salary")
def salary(payload: SalaryRequest, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_benchmarks(user.id)
    return service.position(payload.gross_monthly_cents, _wages(db, payload.occupation))


@router.post("/offer")
def offer(payload: OfferRequest, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_benchmarks(user.id)
    result = service.compare_offer(payload.offer_gross_monthly_cents, payload.previous_gross_monthly_cents, payload.age, payload.residency.value)
    if payload.occupation:
        result["benchmark"] = service.position(payload.offer_gross_monthly_cents, _wages(db, payload.occupation))
    return result


@router.post("/runway")
def runway(payload: RunwayRequest, user: User = Depends(require_authenticated_user)):
    limit_benchmarks(user.id)
    return service.runway(payload.liquid_savings_cents, payload.monthly_expenses_cents, payload.expected_monthly_support_cents, payload.include_cpf_cents)
