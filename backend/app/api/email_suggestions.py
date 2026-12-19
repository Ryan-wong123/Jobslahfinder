"""Email status suggestions (contracts/api.md "Email suggestions"). The email is analysed in memory and its text is never stored; only the
derived suggestion is. Nothing here changes an application except ``confirm``, which the user triggers explicitly."""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, Query, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application
from app.models.email_suggestion import EmailSuggestion
from app.models.enums import ApplicationStatus, AuditOutcome, EmailStage, StatusEventSource, SuggestionState
from app.schemas.applications import ApplicationUpdate
from app.schemas.email_suggestions import (
    AnalyzeRequest, CandidateOut, ConfirmRequest, DismissRequest, SuggestionOut, SuggestionPage, candidates_json,
)
from app.security.auth import require_authenticated_user
from app.security.ownership import require_owned
from app.security.rate_limit import limit_email_analyze, limit_list
from app.services import applications as application_service
from app.services import email_analysis as analysis
from app.services.audit import AuditEvent, create_audit_log
from app.services.email_classifier import ModelUnavailable, get_classifier

router = APIRouter(prefix="/email-suggestions", tags=["email-suggestions"])
TARGET = "email_suggestions"
MAX_CANDIDATE_POOL = 500


def _band(row: EmailSuggestion) -> str:
    if row.model_version == analysis.RULES_VERSION:
        return "possible"
    try:
        return "confident" if float(row.confidence) >= get_classifier().threshold else "possible"
    except ModelUnavailable:
        return "possible"


def _out(row: EmailSuggestion) -> SuggestionOut:
    item = SuggestionOut.model_validate(row)
    item.band = _band(row)
    suggested = analysis.STAGE_TO_STATUS.get(row.predicted_stage)
    item.suggested_status = ApplicationStatus(suggested) if suggested else None
    item.confidence = float(row.confidence)
    item.candidates = [CandidateOut(**c) for c in (row.candidates or [])]
    return item


def _audit(db: Session, request: Request, user: User, event: str, target_id: int | None, **details: object) -> None:
    create_audit_log(
        db, event_type=event, outcome=AuditOutcome.SUCCESS, request=request, user_id=user.id, target_type=TARGET, target_id=target_id,
        details=details or None,
    )
    db.commit()


def _store(db: Session, request: Request, user: User, parsed: analysis.ParsedEmail) -> tuple[SuggestionOut, bool]:
    pool = list(db.scalars(select(Application).where(Application.user_id == user.id).order_by(Application.updated_at.desc()).limit(MAX_CANDIDATE_POOL)))
    result = analysis.analyse(parsed, pool)
    existing = db.scalar(select(EmailSuggestion).where(EmailSuggestion.user_id == user.id, EmailSuggestion.content_hash == result.content_hash))
    if existing is not None:
        return _out(existing), False
    row = EmailSuggestion(
        user_id=user.id, content_hash=result.content_hash, sender_domain=result.sender_domain, received_on=result.received_on,
        predicted_stage=result.stage, confidence=result.confidence, model_version=result.model_version, excerpt=result.excerpt,
        candidates=candidates_json(result.candidates), state=SuggestionState.PENDING.value,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _audit(db, request, user, AuditEvent.EMAIL_SUGGESTION_ANALYZE, row.id, stage=result.stage, model_version=result.model_version, band=result.band)
    return _out(row), True


def _response(item: tuple[SuggestionOut, bool]):
    from fastapi.responses import JSONResponse
    from fastapi.encoders import jsonable_encoder

    return JSONResponse(jsonable_encoder(item[0]), status_code=status.HTTP_201_CREATED if item[1] else status.HTTP_200_OK)


@router.post("/analyze", response_model=SuggestionOut, status_code=status.HTTP_201_CREATED)
def analyze(payload: AnalyzeRequest, request: Request, user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_email_analyze(user.id)
    try:
        parsed = analysis.parse_pasted(payload.text)
    except analysis.EmailRejected as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from None
    return _response(_store(db, request, user, parsed))


@router.post("/analyze-file", response_model=SuggestionOut, status_code=status.HTTP_201_CREATED)
async def analyze_file(
    request: Request,
    file: Annotated[UploadFile, File(description="An .eml file, at most 1 MB")],
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_email_analyze(user.id)
    name = (file.filename or "").lower()
    if not name.endswith(".eml") or len(name) > 255:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Upload an .eml file.")
    data = await file.read(analysis.MAX_EML_BYTES + 1)  # reads at most one byte past the cap, then refuses
    try:
        parsed = analysis.parse_eml(data)
    except analysis.EmailRejected as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from None
    return _response(_store(db, request, user, parsed))


@router.get("", response_model=SuggestionPage)
def list_suggestions(
    state: Annotated[SuggestionState | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=10000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    query = select(EmailSuggestion).where(EmailSuggestion.user_id == user.id)
    if state is not None:
        query = query.where(EmailSuggestion.state == state.value)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(EmailSuggestion.created_at.desc(), EmailSuggestion.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    return SuggestionPage(items=[_out(r) for r in rows], page=page, page_size=page_size, total=total)


@router.post("/{suggestion_id}/confirm", response_model=SuggestionOut)
def confirm(
    suggestion_id: Annotated[int, Path(ge=1, le=2**62)],
    payload: ConfirmRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    suggestion = require_owned(db, request, model=EmailSuggestion, object_id=suggestion_id, current_user=user, target_type=TARGET)
    application = require_owned(db, request, model=Application, object_id=payload.application_id, current_user=user, target_type="applications")
    if suggestion.state != SuggestionState.PENDING.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion was already handled")
    target = payload.to_status.value if payload.to_status else analysis.STAGE_TO_STATUS.get(suggestion.predicted_stage)
    if target is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Choose the status to move the application to")
    previous = application.status
    # One transaction: the status change, its history event (source EMAIL) and the suggestion's new state commit together or not at all.
    application_service.update_application(
        db, user, application, ApplicationUpdate(status=ApplicationStatus(target)),
        status_source=StatusEventSource.EMAIL, email_suggestion_id=suggestion.id, commit=False,
    )
    suggestion.state = SuggestionState.CONFIRMED.value
    suggestion.confirmed_application_id = application.id
    suggestion.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(suggestion)
    _audit(db, request, user, AuditEvent.EMAIL_SUGGESTION_CONFIRM, suggestion.id, application_id=application.id, to_status=target)
    if previous != target:
        create_audit_log(
            db, event_type=AuditEvent.APPLICATION_STATUS_CHANGE, outcome=AuditOutcome.SUCCESS, request=request, user_id=user.id,
            target_type="applications", target_id=application.id, details={"from": previous, "to": target, "source": "email"},
        )
        db.commit()
    return _out(suggestion)


@router.post("/{suggestion_id}/dismiss", response_model=SuggestionOut)
def dismiss(
    suggestion_id: Annotated[int, Path(ge=1, le=2**62)],
    payload: DismissRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    suggestion = require_owned(db, request, model=EmailSuggestion, object_id=suggestion_id, current_user=user, target_type=TARGET)
    if suggestion.state != SuggestionState.PENDING.value:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This suggestion was already handled")
    suggestion.state = SuggestionState.DISMISSED.value
    suggestion.dismiss_reason = payload.reason.value
    suggestion.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(suggestion)
    _audit(db, request, user, AuditEvent.EMAIL_SUGGESTION_DISMISS, suggestion.id, reason=payload.reason.value)
    return _out(suggestion)
