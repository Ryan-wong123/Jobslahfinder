from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from redis import Redis
from sqlalchemy import desc, func, not_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE
from app.models.account import User
from app.models.audit import AuditLog
from app.models.enums import AuditOutcome, UserRole
from app.models.resume import Resume
from app.schemas.admin import (
    AdminDependencyHealth,
    AdminAuditLogListResponse,
    AdminAuditLogResponse,
    AdminHealthResponse,
    AdminUserDetailResponse,
    AdminUserListResponse,
    AdminUserResponse,
    AdminUserUpdateRequest,
)
from app.schemas.guidance import AdminGuidanceOut, GuidanceCreate, GuidanceUpdate
from app.security.auth import require_admin
from app.models.guidance import GuidanceItem
from app.security.ownership import not_found
from app.services import guidance as guidance_service
from app.services.accounts import erase_account, is_deleted_account, strip_audit_trail
from app.services.audit import SENSITIVE_DETAIL_KEYS, AuditEvent, create_audit_log
from app.workers.celery_app import celery_app


def escape_like_term(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


router = APIRouter(prefix="/admin", tags=["admin"])

Page = Annotated[int, Query(ge=1, le=1000)]
PageSize = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]
PositiveId = Annotated[int, Path(gt=0)]
SearchText = Annotated[str | None, Query(min_length=1, max_length=100, pattern=r"^[\w\s.@,+#/'\-]+$")]
AuditEventType = Annotated[str | None, Query(min_length=1, max_length=100, pattern=r"^[a-zA-Z0-9_.:-]+$")]
AuditOutcomeFilter = Literal["SUCCESS", "FAILURE", "DENIED"]
AuditDateTime = Annotated[datetime | None, Query()]
ADMIN_AUDIT_DETAIL_BLOCKLIST = SENSITIVE_DETAIL_KEYS | {
    "prompt",
    "full_prompt",
    "resume_content",
    "resume_text",
    "extracted_text",
    "cover_letter_text",
    "generated_text",
    "edited_text",
    "api_key",
    "secret",
}


def safe_admin_audit_details(details: dict | None) -> dict | None:
    if details is None:
        return None
    return {
        key: value
        for key, value in details.items()
        if key.lower() not in ADMIN_AUDIT_DETAIL_BLOCKLIST
    }


def audit_log_to_admin_response(audit_log: AuditLog) -> AdminAuditLogResponse:
    return AdminAuditLogResponse(
        id=audit_log.id,
        user_id=audit_log.user_id,
        event_type=audit_log.event_type,
        target_type=audit_log.target_type,
        target_id=audit_log.target_id,
        outcome=audit_log.outcome,
        details_json=safe_admin_audit_details(audit_log.details_json),
        created_at=audit_log.created_at,
    )


def dependency_status(status_value: str) -> AdminDependencyHealth:
    return AdminDependencyHealth(status=status_value)


def check_redis_status(settings: Settings) -> str:
    try:
        client = Redis.from_url(
            settings.redis_url,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )
        try:
            return "ok" if client.ping() else "unavailable"
        finally:
            client.close()
    except Exception:
        return "unavailable"


def check_worker_status() -> str:
    try:
        responses = celery_app.control.inspect(timeout=0.5).ping()
    except Exception:
        return "unavailable"
    return "ok" if responses else "unavailable"


def admin_user_detail_response(db: Session, user: User) -> AdminUserDetailResponse:
    return AdminUserDetailResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        last_login_at=user.last_login_at,
        resume_count=db.scalar(select(func.count()).select_from(Resume).where(Resume.user_id == user.id)) or 0,
    )


@router.get("/health", response_model=AdminHealthResponse)
def admin_health(
    _current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdminHealthResponse:
    try:
        db.execute(select(1))
        database_status = "ok"
    except Exception:
        database_status = "unavailable"
    return AdminHealthResponse(
        status="ok",
        service="backend",
        access="admin",
        timestamp=datetime.now(timezone.utc),
        database=dependency_status(database_status),
        redis=dependency_status(check_redis_status(settings)),
        worker=dependency_status(check_worker_status()),
    )


@router.get("/users", response_model=AdminUserListResponse)
def list_admin_users(
    email: SearchText = None,
    role: Annotated[Literal["USER", "ADMIN"] | None, Query()] = None,
    is_active: bool | None = None,
    page: Page = 1,
    page_size: PageSize = DEFAULT_PAGE_SIZE,
    _current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminUserListResponse:
    filters = []
    if email:
        filters.append(User.email.ilike(f"%{escape_like_term(email.strip())}%", escape="\\"))
    if role:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    base_stmt = select(User).where(*filters)
    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    users = list(
        db.scalars(
            base_stmt.order_by(desc(User.created_at), desc(User.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return AdminUserListResponse(
        items=[AdminUserResponse.model_validate(user) for user in users],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
def get_admin_user_detail(
    user_id: PositiveId,
    _current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminUserDetailResponse:
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")
    return admin_user_detail_response(db, target)


@router.patch("/users/{user_id}", response_model=AdminUserResponse)
def update_admin_user(
    user_id: PositiveId,
    payload: AdminUserUpdateRequest,
    request: Request,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> User:
    target = db.scalar(select(User).where(User.id == user_id))
    # An erased account is an anonymised placeholder awaiting retention removal; re-activating it would also keep it
    # from ever being removed, so it looks like a missing account here.
    if target is None or is_deleted_account(target):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")
    if target.id == current_admin.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid admin update.")
    if target.role == UserRole.ADMIN.value and payload.is_active is False:
        active_admin_count = db.scalar(
            select(func.count()).select_from(User).where(
                User.role == UserRole.ADMIN.value,
                User.is_active.is_(True),
            )
        ) or 0
        if active_admin_count <= 1:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid admin update.")

    target.is_active = payload.is_active
    create_audit_log(
        db,
        event_type="admin.user.update",
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=current_admin.id,
        target_type="user",
        target_id=target.id,
        details={"is_active": payload.is_active},
    )
    db.commit()
    db.refresh(target)
    return target


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_user(
    user_id: PositiveId,
    request: Request,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    """Erase a job seeker's account and everything they own (FR-029), the same erasure as self-service deletion."""
    target = db.scalar(select(User).where(User.id == user_id))
    if target is None or is_deleted_account(target):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")
    if target.id == current_admin.id or target.role == UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid admin update.")

    erase_account(db, target)
    create_audit_log(
        db,
        event_type="account.deletion",
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=target.id,
        target_type="user",
        target_id=target.id,
        details={"strategy": "admin_delete"},
    )
    create_audit_log(
        db,
        event_type="admin.user.delete",
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=current_admin.id,
        target_type="user",
        target_id=target.id,
        details={"strategy": "soft_delete"},
    )
    db.flush()
    # Same transaction: remove personal detail from the deleted user's own audit rows.
    strip_audit_trail(db, target.id, datetime.now(timezone.utc))
    db.commit()


@router.get("/audit-logs", response_model=AdminAuditLogListResponse)
def list_admin_audit_logs(
    event_type: AuditEventType = None,
    outcome: Annotated[AuditOutcomeFilter | None, Query()] = None,
    user_id: Annotated[int | None, Query(gt=0)] = None,
    created_from: AuditDateTime = None,
    created_to: AuditDateTime = None,
    page: Page = 1,
    page_size: PageSize = DEFAULT_PAGE_SIZE,
    _current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminAuditLogListResponse:
    filters = [
        not_(AuditLog.event_type.like("risk_engine.%")),
        AuditLog.event_type != "auth.risk_engine_assessment",
    ]
    if event_type:
        filters.append(AuditLog.event_type == event_type)
    if outcome:
        filters.append(AuditLog.outcome == outcome)
    if user_id is not None:
        filters.append(AuditLog.user_id == user_id)
    if created_from is not None:
        filters.append(AuditLog.created_at >= created_from)
    if created_to is not None:
        filters.append(AuditLog.created_at <= created_to)
    if created_from is not None and created_to is not None and created_from > created_to:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid date range.")

    base_stmt = select(AuditLog).where(*filters)
    total = db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    logs = list(
        db.scalars(
            base_stmt.order_by(desc(AuditLog.created_at), desc(AuditLog.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return AdminAuditLogListResponse(
        items=[audit_log_to_admin_response(log) for log in logs],
        page=page,
        page_size=page_size,
        total=total,
    )


def _guidance_audit(db: Session, request: Request, admin: User, item: GuidanceItem, action: str, **details) -> None:
    create_audit_log(
        db,
        event_type=AuditEvent.ADMIN_GUIDANCE_UPDATE,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=admin.id,
        target_type="guidance_items",
        target_id=item.id,
        details={"action": action, "slug": item.slug, "published": item.published, **details},
    )
    db.commit()


@router.get("/guidance", response_model=list[AdminGuidanceOut])
def list_admin_guidance(
    overdue: bool | None = None,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return guidance_service.list_all(db, overdue=overdue)


@router.post("/guidance", response_model=AdminGuidanceOut, status_code=status.HTTP_201_CREATED)
def create_admin_guidance(
    payload: GuidanceCreate,
    request: Request,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        item = guidance_service.create(db, payload)
    except guidance_service.DuplicateSlugError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A topic with this slug already exists") from None
    except guidance_service.ReviewDateInFutureError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid request.") from None
    _guidance_audit(db, request, current_admin, item, "create")
    db.refresh(item)
    return guidance_service.admin_view(item)


@router.patch("/guidance/{guidance_id}", response_model=AdminGuidanceOut)
def update_admin_guidance(
    guidance_id: PositiveId,
    payload: GuidanceUpdate,
    request: Request,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    item = db.get(GuidanceItem, guidance_id)
    if item is None:
        raise not_found()
    try:
        changed = guidance_service.update(db, item, payload)
    except (guidance_service.PublishNeedsReviewError, guidance_service.ReviewDateInFutureError):
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid request.") from None
    _guidance_audit(db, request, current_admin, item, "update", changed=changed)
    db.refresh(item)
    return guidance_service.admin_view(item)
