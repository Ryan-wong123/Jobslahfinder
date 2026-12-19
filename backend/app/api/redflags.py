"""Posting warning-sign check (spec US7). Stateless: the pasted text is checked in memory by a fixed rule set, never stored, never logged, never
sent to a model or fetched from a link. Output is a suggestion with quoted phrases and reasons, never a verdict (FR-087, FR-089)."""
from fastapi import APIRouter, Depends, Response

from app.models.account import User
from app.schemas.redflags import RedFlagRequest
from app.security.auth import require_authenticated_user
from app.security.rate_limit import limit_redflags
from app.services import redflags as service

router = APIRouter(prefix="/redflags", tags=["redflags"])


@router.post("/check")
def check(payload: RedFlagRequest, response: Response, user: User = Depends(require_authenticated_user)):
    limit_redflags(user.id)
    response.headers["Cache-Control"] = "no-store"
    return service.check(payload.text)
