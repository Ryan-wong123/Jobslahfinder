"""``GET/PUT /me/ai-consent`` (contracts/api.md "AI consent")."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.schemas.ai_consent import AiConsentStatus, AiConsentUpdate
from app.security.auth import require_authenticated_user
from app.security.rate_limit import limit_consent_change
from app.services import ai_consent

router = APIRouter(tags=["ai_consent"])


@router.get("/me/ai-consent", response_model=AiConsentStatus)
def get_ai_consent(
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    return ai_consent.consent_status(db, user)


@router.put("/me/ai-consent", response_model=AiConsentStatus)
def put_ai_consent(
    payload: AiConsentUpdate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> dict:
    limit_consent_change(user.id)
    return ai_consent.set_consent(
        db, request, user, consent=payload.consent, notice_version=payload.notice_version
    )
