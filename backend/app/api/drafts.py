"""Draft endpoints (contracts/api.md "Drafts"). There is deliberately no route that sends, submits or exports a
draft to a third party (FR-012); a test enforces that."""
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application, Draft
from app.models.enums import AuditOutcome
from app.schemas.drafts import DraftCreate, DraftOut, DraftUpdate
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_list
from app.services import drafts as service
from app.services.ai_gateway import AiGatewayError
from app.services.audit import AuditEvent, create_audit_log
from app.services.fit import NoProfileError

router = APIRouter(tags=["drafts"])

UNAVAILABLE = "Drafts are unavailable right now. Please try again later."


def _application(db: Session, request: Request, user: User, application_id: int) -> Application:
    return require_owned(
        db, request, model=Application, object_id=application_id, current_user=user, target_type="applications"
    )


def _draft(db: Session, request: Request, user: User, draft_id: int) -> Draft:
    return require_owned(db, request, model=Draft, object_id=draft_id, current_user=user, target_type="drafts")


def _audit(db: Session, request: Request, user: User, event: str, draft_id: int, **details: object) -> None:
    create_audit_log(
        db,
        event_type=event,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type="drafts",
        target_id=draft_id,
        details=details or None,
    )
    db.commit()


@router.post("/applications/{application_id}/drafts", response_model=DraftOut, status_code=status.HTTP_201_CREATED)
def generate_draft(
    application_id: int,
    payload: DraftCreate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    application = _application(db, request, user, application_id)
    try:
        draft = service.generate_draft(
            db, user.id, application, kind=payload.kind, prompt_label=payload.prompt_label, tone=payload.tone
        )
    except NoProfileError:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": "Upload a resume first"})
    except AiGatewayError:
        # Nothing was stored; consent (403) and rate limit (429) are raised by the gateway before this point.
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": UNAVAILABLE})
    _audit(
        db, request, user, AuditEvent.DRAFT_GENERATE, draft.id,
        application_id=application.id, kind=draft.kind, tone=payload.tone.value if payload.tone else None,
    )
    return draft


@router.get("/applications/{application_id}/drafts", response_model=list[DraftOut])
def list_drafts(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    return service.list_drafts(db, _application(db, request, user, application_id))


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def get_draft(
    draft_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    return _draft(db, request, user, draft_id)


@router.patch("/drafts/{draft_id}", response_model=DraftOut)
def edit_draft(
    draft_id: int,
    payload: DraftUpdate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    draft = service.save_edit(db, _draft(db, request, user, draft_id), payload.edited_text)
    _audit(db, request, user, AuditEvent.DRAFT_EDIT, draft.id, application_id=draft.application_id)
    return draft


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(
    draft_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> Response:
    draft = _draft(db, request, user, draft_id)
    application_id = draft.application_id
    service.delete_draft(db, draft)
    _audit(db, request, user, AuditEvent.DRAFT_DELETE, draft_id, application_id=application_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
