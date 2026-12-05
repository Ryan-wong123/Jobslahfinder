"""AI consent (FR-035, research R-13): one row per user, recording which notice version was accepted.

Consent is *current* only when it is not withdrawn and its ``notice_version`` equals ``CURRENT_NOTICE_VERSION``.
The gateway calls :func:`require_current_consent` before it does anything else, so no code path can reach the
provider without consent. Withdrawing stops future calls; results already stored stay with their owner.
"""
from datetime import datetime

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.consent import UserAiConsent
from app.models.enums import AuditOutcome
from app.services.audit import AuditEvent, create_audit_log
from app.services.auth import utc_now

# Bump this whenever NOTICE_TEXT changes materially: every user must then consent again (FR-035).
CURRENT_NOTICE_VERSION = "1.0"

AI_CONSENT_REQUIRED_DETAIL = "AI consent required"

NOTICE_TEXT = (
    "Some features (fit-check suggestions, cover letters and short answers, interview preparation and practice "
    "feedback) use an outside generative AI service. If you agree, we send that service only what each task "
    "needs: the job posting text you added, a short summary of your skills, education and years of experience "
    "taken from your profile, and any practice answer you submit for feedback. We never send your name, email "
    "address, phone number, home address or your uploaded resume file or its raw text. The service is a "
    "third-party hosted AI provider that processes the request on its servers, which may be outside Singapore, "
    "and returns suggestions that you can edit. The purpose is only to produce those suggestions for you. "
    "Suggestions are drafts, not guarantees of any outcome, and nothing is ever submitted for you. You can "
    "withdraw consent at any time in your account settings; this stops future requests but keeps results you "
    "already have, which you can delete. Tracker, notes, reminders, the skill match, routine and guide work "
    "without consent."
)


def _row(db: Session, user_id: int) -> UserAiConsent | None:
    return db.scalar(select(UserAiConsent).where(UserAiConsent.user_id == user_id))


def has_current_consent(db: Session, user_id: int) -> bool:
    row = _row(db, user_id)
    return row is not None and row.withdrawn_at is None and row.notice_version == CURRENT_NOTICE_VERSION


def require_current_consent(db: Session, user_id: int) -> None:
    if not has_current_consent(db, user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=AI_CONSENT_REQUIRED_DETAIL)


def consent_status(db: Session, user: User) -> dict:
    row = _row(db, user.id)
    return {
        "consented": has_current_consent(db, user.id),
        "notice_version": row.notice_version if row else None,
        "current_notice_version": CURRENT_NOTICE_VERSION,
        "consented_at": row.consented_at if row else None,
        "withdrawn_at": row.withdrawn_at if row else None,
        "notice_text": NOTICE_TEXT,
    }


def set_consent(
    db: Session,
    request: Request | None,
    user: User,
    *,
    consent: bool,
    notice_version: str,
    now: datetime | None = None,
) -> dict:
    """Grant or withdraw consent for ``user`` (the caller passes the authenticated user, never an id)."""
    now = now or utc_now()
    row = _row(db, user.id)
    if consent:
        if notice_version != CURRENT_NOTICE_VERSION:
            # The user answered an out-of-date notice; make them look at the current one.
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Consent notice has changed")
        if row is None:
            row = UserAiConsent(user_id=user.id, notice_version=CURRENT_NOTICE_VERSION, consented_at=now)
            db.add(row)
        else:
            row.notice_version = CURRENT_NOTICE_VERSION
            row.consented_at = now
            row.withdrawn_at = None
        event = AuditEvent.AI_CONSENT_GRANT
    else:
        # Withdrawal is accepted for any notice version; with no row there is nothing to withdraw.
        if row is not None and row.withdrawn_at is None:
            row.withdrawn_at = now
        event = AuditEvent.AI_CONSENT_WITHDRAW
    db.flush()
    create_audit_log(
        db,
        event_type=event,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type="ai_consent",
        target_id=row.id if row is not None else None,
        details={"notice_version": CURRENT_NOTICE_VERSION if consent else (row.notice_version if row else None)},
    )
    db.commit()
    return consent_status(db, user)
