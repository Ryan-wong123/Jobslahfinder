"""Guide topics for signed-in users (contracts/api.md "Guidance"). Only published topics are visible; an
unpublished or missing slug returns the same 404."""
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.account import User
from app.schemas.guidance import SLUG_PATTERN, GuidanceOut
from app.security.auth import require_authenticated_user
from app.security.ownership import not_found
from app.security.rate_limit import limit_list
from app.services import guidance as service

router = APIRouter(prefix="/guidance", tags=["guidance"])


@router.get("", response_model=list[GuidanceOut])
def list_guidance(user: User = Depends(require_authenticated_user), db: Session = Depends(get_db)):
    limit_list(user.id)
    return service.list_published(db)


@router.get("/{slug}", response_model=GuidanceOut)
def read_guidance(
    slug: Annotated[str, Path(min_length=1, max_length=80, pattern=SLUG_PATTERN)],
    user: User = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
):
    limit_list(user.id)
    item = service.get_published(db, slug)
    if item is None:
        raise not_found()
    return item
