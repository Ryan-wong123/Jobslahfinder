"""Administrator data-platform routes (contracts/api.md "Admin data platform"). Pipeline metadata only: no user content, no raw rows.
Each view is audited by name, never by content."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.enums import AuditOutcome
from app.security.auth import require_admin
from app.services import admin_data as service
from app.services import product_metrics as product_metrics_service
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/admin/data", tags=["admin-data"])


def _audit(db: Session, request: Request, admin: User, view: str) -> None:
    create_audit_log(
        db, event_type=AuditEvent.ADMIN_DATA_VIEW, outcome=AuditOutcome.SUCCESS, request=request, user_id=admin.id,
        target_type="data_platform", target_id=None, details={"view": view},
    )
    db.commit()


@router.get("/runs")
def runs(
    request: Request,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        data = {"available": True, **service.list_runs(db, page=page, page_size=page_size)}
    except service.NotAvailable:
        data = {"available": False, "items": [], "page": page, "page_size": page_size, "total": 0}
    _audit(db, request, admin, "runs")
    return data


@router.get("/quality")
def quality(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        data = {"available": True, **service.quality(db)}
    except service.NotAvailable:
        data = {"available": False, "latest_run": None, "checks": {"total": 0, "failed": 0}, "failed_checks": [],
                "quarantined_batches": 0, "sources": [], "stale_sources": []}
    _audit(db, request, admin, "quality")
    return data


@router.get("/product-metrics")
def product_metrics(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    data = product_metrics_service.product_metrics(db)
    create_audit_log(
        db, event_type=AuditEvent.ADMIN_PRODUCT_METRICS_VIEW, outcome=AuditOutcome.SUCCESS, request=request, user_id=admin.id,
        target_type="product_metrics", target_id=None, details=None,
    )
    db.commit()
    return data
