"""Interview preparation endpoints (contracts/api.md "Interview preparation")."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.models.application import Application, InterviewPrep
from app.models.enums import AuditOutcome
from app.schemas.interview_prep import InterviewPrepOut, PracticeAnswerCreate, PracticeAnswerOut, QuestionOut
from app.security.auth import require_authenticated_user
from app.security.ownership import not_found, require_owned
from app.security.rate_limit import limit_list
from app.services import interview_prep as service
from app.services.ai_gateway import AiGatewayError
from app.services.audit import AuditEvent, create_audit_log
from app.services.fit import NoPostingTextError

router = APIRouter(prefix="/applications/{application_id}/interview-prep", tags=["interview_prep"])

UNAVAILABLE = "Interview preparation is unavailable right now. Please try again later."


def _application(db: Session, request: Request, user: User, application_id: int) -> Application:
    return require_owned(
        db, request, model=Application, object_id=application_id, current_user=user, target_type="applications"
    )


def _out(db: Session, prep: InterviewPrep) -> InterviewPrepOut:
    return InterviewPrepOut(
        id=prep.id,
        application_id=prep.application_id,
        questions=[QuestionOut(id=item["id"], text=item["text"]) for item in prep.questions],
        negotiation_notes=prep.negotiation_notes,
        practice_answers=[PracticeAnswerOut.model_validate(row) for row in service.list_answers(db, prep)],
        created_at=prep.created_at,
        updated_at=prep.updated_at,
    )


def _audit(db: Session, request: Request, user: User, event: str, target_id: int, **details: object) -> None:
    create_audit_log(
        db,
        event_type=event,
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user.id,
        target_type="applications",
        target_id=target_id,
        details=details or None,
    )
    db.commit()


def _conflict(detail: str) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": detail})


@router.post("", response_model=InterviewPrepOut, status_code=status.HTTP_201_CREATED)
def generate(
    application_id: int,
    request: Request,
    response: Response,
    refresh: Annotated[bool, Query()] = False,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    application = _application(db, request, user, application_id)
    existed = service.get_prep(db, application) is not None
    try:
        prep, generated = service.generate_prep(db, user.id, application, refresh=refresh)
    except NoPostingTextError:
        return _conflict("Add the job's text first")
    except AiGatewayError:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": UNAVAILABLE})
    if generated:
        _audit(
            db, request, user, AuditEvent.INTERVIEW_PREP_GENERATE, application.id,
            refresh=refresh, questions=len(prep.questions),
        )
    if existed:
        response.status_code = status.HTTP_200_OK  # 201 only when a preparation is first created
    return _out(db, prep)


@router.get("", response_model=InterviewPrepOut)
def read(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    prep = service.get_prep(db, _application(db, request, user, application_id))
    if prep is None:
        raise not_found()
    return _out(db, prep)


@router.post("/answers", response_model=PracticeAnswerOut, status_code=status.HTTP_201_CREATED)
def submit_answer(
    application_id: int,
    payload: PracticeAnswerCreate,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    application = _application(db, request, user, application_id)
    try:
        row = service.submit_answer(
            db, user.id, application, question_id=payload.question_id, answer_text=payload.answer_text
        )
    except service.PrepMissingError:
        return _conflict("Generate interview preparation first")
    except service.UnknownQuestionError:
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content={"detail": "Invalid request."})
    except AiGatewayError:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": UNAVAILABLE})
    _audit(db, request, user, AuditEvent.INTERVIEW_PREP_FEEDBACK, application.id, question_id=row.question_id)
    return row


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    application_id: int,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> Response:
    application = _application(db, request, user, application_id)
    prep = service.get_prep(db, application)
    if prep is None:
        raise not_found()
    service.delete_prep(db, prep)
    _audit(db, request, user, AuditEvent.INTERVIEW_PREP_DELETE, application.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
