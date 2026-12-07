"""Purge audit rows about deleted accounts after the retention period (FR-029, research R-15)."""
from datetime import datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.services.accounts import AUDIT_RETENTION_DAYS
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
