"""Inactive-account handling (FR-038, research R-14).

A user whose last completed sign-in is more than 12 months old gets one warning email. If they have still not signed
in 30 days later the account is erased with the same service as user-initiated deletion. Admin accounts are never
auto-deleted. Audit entries carry no personal content.
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.account import User
from app.models.enums import AuditOutcome, UserRole
from app.services.accounts import erase_account, is_deleted_account, strip_audit_trail
from app.services.applications import now_utc
from app.services.audit import AuditEvent, create_audit_log
from app.services.mail_outbox import queue_mail

INACTIVITY_DAYS = 365
GRACE_DAYS = 30


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=now_utc().tzinfo)


def last_seen(user: User) -> datetime:
    """Last completed sign-in; an account that never signed in counts from its creation."""
    return _aware(user.last_login_at or user.created_at)


def has_deliverable_address(user: User) -> bool:
    email = user.email or ""
    return "@" in email and not email.endswith(".invalid")


def _eligible(user: User) -> bool:
    return user.role != UserRole.ADMIN.value and not is_deleted_account(user)


def warn_and_delete_inactive_accounts(
    db: Session, settings: Settings, *, now: datetime | None = None, limit: int = 200
) -> dict[str, int]:
    """Daily job. Idempotent: a warned account is never warned again, and each deletion is one transaction."""
    now = now or now_utc()
    warn_before = now - timedelta(days=INACTIVITY_DAYS)
    grace = timedelta(days=GRACE_DAYS)
    warned = deleted = cleared = 0

    users = db.scalars(
        select(User).where(User.role != UserRole.ADMIN.value).order_by(User.id)
    ).all()
    for user in users:
        if not _eligible(user):
            continue
        seen = last_seen(user)
        warned_at = _aware(user.inactivity_warned_at) if user.inactivity_warned_at else None
        if warned_at is not None:
            if seen >= warned_at:  # signed in after the warning: it no longer applies
                user.inactivity_warned_at = None
                db.commit()
                cleared += 1
            elif now - warned_at >= grace:
                erase_account(db, user)
                create_audit_log(
                    db,
                    event_type=AuditEvent.ACCOUNT_INACTIVITY_DELETED,
                    outcome=AuditOutcome.SUCCESS,
                    user_id=user.id,
                    target_type="user",
                    target_id=user.id,
                )
                db.flush()
                strip_audit_trail(db, user.id, now)
                db.commit()
                deleted += 1
            continue
        if seen < warn_before and warned < limit:
            user.inactivity_warned_at = now
            if has_deliverable_address(user):
                delete_on = (now + grace).strftime("%d %b %Y")
                link = f"{settings.frontend_base_url.rstrip('/')}/login"
                queue_mail(
                    db,
                    settings,
                    user_id=user.id,
                    kind="inactivity_warning",
                    to_email=user.email,
                    subject="Your Job Search Companion account will be deleted soon",
                    body=(
                        "You have not signed in for over a year, so we will delete your account and everything in it "
                        f"(tracked jobs, drafts, check-ins and resumes) on or after {delete_on}.\n\n"
                        f"To keep your account, just sign in before then: {link}\n\n"
                        "If you no longer want it, you do not need to do anything."
                    ),
                )
            create_audit_log(
                db,
                event_type=AuditEvent.ACCOUNT_INACTIVITY_WARNED,
                outcome=AuditOutcome.SUCCESS,
                user_id=user.id,
                target_type="user",
                target_id=user.id,
                details={"email_queued": has_deliverable_address(user)},
            )
            db.commit()
            warned += 1
    return {"warned": warned, "deleted": deleted, "cleared": cleared}
