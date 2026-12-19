"""Application tracker endpoints (contracts/api.md "Applications"). Every id is fetched through ``require_owned``."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application
from app.models.enums import ApplicationStatus, AuditOutcome
from app.schemas.applications import (
    ApplicationCreate,
    ApplicationDetail,
    ApplicationPage,
    ApplicationSummary,
    ApplicationUpdate,
    Board,
    DuplicateCheck,
    DuplicateCheckResult,
    EventOut,
    NoteCreate,
)
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_application_create, limit_list
from app.services import applications as service
from app.services import status_events
from app.services.audit import AuditEvent, create_audit_log

router = APIRouter(prefix="/applications", tags=["applications"])

TARGET = "applications"


def _summary(application: Application, no_reply: set[int] | None = None) -> ApplicationSummary:
    summary = ApplicationSummary.model_validate(application)
    summary.reminder_due = service.is_reminder_due(application)
    summary.no_reply = application.id in (no_reply or set())
    return summary


def _detail(db: Session, application: Application, *, prompt: bool = False) -> ApplicationDetail:
    detail = ApplicationDetail.model_validate(application)
    detail.reminder_due = service.is_reminder_due(application)
    owner = db.get(User, application.user_id)
    detail.no_reply = application.id in status_events.no_reply_ids(db, owner, [application])
    detail.events = [EventOut.model_validate(event) for event in service.timeline(db, application)]
    detail.latest_fit_check_id = service.latest_fit_check_id(db, application)
    detail.email_opt_in_prompt = prompt
    return detail


def _audit(db: Session, request: Request, user: User, event: str, application_id: int, **details: object) -> None:
    create_audit_log(
        db,
        event_type=event,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type=TARGET,
        target_id=application_id,
        details=details or None,
    )
    db.commit()


def _owned(db: Session, request: Request, user: User, application_id: int) -> Application:
    return require_owned(db, request, model=Application, object_id=application_id, current_user=user, target_type=TARGET)


@router.post("", response_model=ApplicationDetail, status_code=status.HTTP_201_CREATED, responses={409: {}})
def create_application(
    payload: ApplicationCreate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_application_create(user.id)
    try:
        application, prompt = service.create_application(db, user, payload)
    except service.DuplicateApplication as duplicate:
        create_audit_log(
            db,
            event_type=AuditEvent.APPLICATION_DUPLICATE_BLOCKED,
            outcome=AuditOutcome.DENIED,
            request=request,
            user_id=user.id,
            target_type=TARGET,
            target_id=duplicate.existing_id,
        )
        db.commit()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "Possible duplicate", "existing_id": duplicate.existing_id},
        )
    _audit(db, request, user, AuditEvent.APPLICATION_CREATE, application.id, status=application.status)
    return _detail(db, application, prompt=prompt)


@router.post("/duplicate-check", response_model=DuplicateCheckResult)
def duplicate_check(
    payload: DuplicateCheck,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    existing = service.find_duplicate(
        db, user, title=payload.title, company=payload.company, link_url=payload.link_url
    )
    return DuplicateCheckResult(duplicate=existing is not None, existing_id=existing)


@router.get("", response_model=ApplicationPage)
def list_applications(
    status_filter: Annotated[ApplicationStatus | None, Query(alias="status")] = None,
    company: Annotated[str | None, Query(max_length=200)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    rows, total = service.list_applications(
        db, user, status=status_filter, company=company, q=q, page=page, page_size=page_size
    )
    stale = status_events.no_reply_ids(db, user, list(rows))
    return ApplicationPage(items=[_summary(row, stale) for row in rows], page=page, page_size=page_size, total=total)


@router.get("/board", response_model=Board)
def get_board(user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    counts, columns = service.board(db, user)
    stale = status_events.no_reply_ids(db, user, [row for rows in columns.values() for row in rows])
    return Board(counts=counts, columns={key: [_summary(row, stale) for row in rows] for key, rows in columns.items()})


@router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    return _detail(db, _owned(db, request, user, application_id))


@router.patch("/{application_id}", response_model=ApplicationDetail)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    application = _owned(db, request, user, application_id)
    summary, prompt = service.update_application(db, user, application, payload)
    status_change = summary.pop("status_change", None)
    if status_change:
        _audit(
            db, request, user, AuditEvent.APPLICATION_STATUS_CHANGE, application.id,
            from_status=status_change["from"], to_status=status_change["to"],
        )
    if summary["fields"]:
        _audit(db, request, user, AuditEvent.APPLICATION_UPDATE, application.id, fields=summary["fields"])
    return _detail(db, application, prompt=prompt)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> Response:
    application = _owned(db, request, user, application_id)
    service.delete_application(db, application)
    _audit(db, request, user, AuditEvent.APPLICATION_DELETE, application_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{application_id}/notes", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def add_note(
    application_id: int,
    payload: NoteCreate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    application = _owned(db, request, user, application_id)
    event = service.add_note(db, application, payload.body)
    _audit(db, request, user, AuditEvent.APPLICATION_NOTE_ADD, application.id)
    return event
