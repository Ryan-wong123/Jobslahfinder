"""Purge audit rows about deleted accounts after the retention period (FR-029, research R-15)."""
from datetime import datetime, timedelta

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.audit import AuditLog
from app.models.enums import UserRole
from app.services.accounts import AUDIT_RETENTION_DAYS, DELETED_EMAIL_DOMAIN
from app.services.applications import now_utc


def purge_expired_audit_rows(db: Session, *, now: datetime | None = None) -> int:
    """Delete rows whose account was deleted more than 12 months ago. Rows of live accounts are never touched."""
    cutoff = (now or now_utc()) - timedelta(days=AUDIT_RETENTION_DAYS)
    result = db.execute(
        delete(AuditLog).where(AuditLog.subject_deleted_at.is_not(None), AuditLog.subject_deleted_at < cutoff),
        execution_options={"synchronize_session": False},
    )
    db.commit()
    return result.rowcount or 0


def purge_expired_tombstones(db: Session, *, now: datetime | None = None) -> int:
    """Remove the placeholder row of an erased account once its retention period is over (FR-029).

    Erasure keeps an anonymised user row so the audit trail and the re-erase-after-restore command have an id to point at.
    After the same 12 months that audit rows are kept, nothing refers to it any more: backups expire after 14 days (30 in
    S3), so a restore can no longer bring the person back. A row goes only if it is anonymised, is not an admin, was last
    changed more than 12 months ago (erasure is that change) and no audit row still names it. Run after the audit purge.
    """
    cutoff = (now or now_utc()) - timedelta(days=AUDIT_RETENTION_DAYS)
    result = db.execute(
        delete(User).where(
            User.email.endswith("@" + DELETED_EMAIL_DOMAIN),
            User.role != UserRole.ADMIN.value,
            User.is_active.is_(False),
            User.updated_at < cutoff,
            ~exists(select(AuditLog.id).where(AuditLog.user_id == User.id)),
        ),
        execution_options={"synchronize_session": False},
    )
    db.commit()
    return result.rowcount or 0
