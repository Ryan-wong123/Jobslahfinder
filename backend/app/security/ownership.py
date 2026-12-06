"""Ownership helper for user-owned resources (constitution I, contracts/api.md "Ownership").

Every user-owned row is fetched by ``(id, current user)``. A missing id and an id owned by somebody else produce
the identical ``404 {"detail": "Not found"}`` so existence is never revealed, and each miss writes an
``authz.denied`` audit entry that holds the resource type and id only.
"""
from typing import TypeVar

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.account import User
from app.models.enums import AuditOutcome
from app.services.audit import AuditEvent, create_audit_log

T = TypeVar("T")

NOT_FOUND_DETAIL = "Not found"


def not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)


def require_owned(
    db: Session,
    request: Request | None,
    *,
    model: type[T],
    object_id: int,
    current_user: User,
    target_type: str | None = None,
) -> T:
    """Return the ``model`` row ``object_id`` if it belongs to ``current_user``, else raise the generic 404."""
    row = db.scalar(
        select(model).where(model.id == object_id, model.user_id == current_user.id)  # type: ignore[attr-defined]
    )
    if row is not None:
        return row
    create_audit_log(
        db,
        event_type=AuditEvent.AUTHZ_DENIED,
        outcome=AuditOutcome.DENIED,
        request=request,
        user_id=current_user.id,
        target_type=target_type or getattr(model, "__tablename__", None),
        target_id=object_id,
        details={"reason": "not_found_or_not_owner"},
    )
    db.commit()
    raise not_found()
