"""``POST /me/export`` (contracts/api.md "Data export")."""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit
from app.models.account import User
from app.models.enums import AuditOutcome
from app.security.auth import require_authenticated_user
from app.security.passwords import verify_password
from app.security.rate_limit import DAY
from app.services import data_export
from app.services.audit import create_audit_log

router = APIRouter(tags=["data_export"])

EXPORTS_PER_DAY = 3
GENERIC_EXPORT_ERROR = "Could not export your data."


class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)


@router.post("/me/export")
def export_my_data(
    payload: ExportRequest,
    request: Request,
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    # Counted before the password check so repeated guesses are limited too.
    check_rate_limit(f"companion:export:day:user:{user.id}", EXPORTS_PER_DAY, DAY, settings)
    if not verify_password(payload.password, user.password_hash):
        create_audit_log(db, event_type="account.export", outcome=AuditOutcome.FAILURE, request=request,
                         user_id=user.id, target_type="user", target_id=user.id, details={"reason": "invalid_password"})
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=GENERIC_EXPORT_ERROR)
    buffer = data_export.build_export(db, user, settings.upload_dir)
    create_audit_log(db, event_type="account.export", outcome=AuditOutcome.SUCCESS, request=request,
                     user_id=user.id, target_type="user", target_id=user.id)
    db.commit()
    return StreamingResponse(
        data_export.stream_and_close(buffer),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="my-job-search-data.zip"', "Cache-Control": "no-store"},
    )
