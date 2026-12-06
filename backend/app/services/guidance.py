"""Guide topics: publish rules and review dates (FR-019, FR-036). Not user-owned; writes are admin-only."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.guidance import GuidanceItem
from app.schemas.guidance import GuidanceCreate, GuidanceUpdate
from app.services.routine import today_sgt

REVIEW_MONTHS = 12


class DuplicateSlugError(Exception):
    pass


class PublishNeedsReviewError(Exception):
    pass


class ReviewDateInFutureError(Exception):
    pass


def next_review_due(reviewed_on: date | None) -> date | None:
    """Twelve months after the review; 29 February moves to 28 February in a non-leap year."""
    if reviewed_on is None:
        return None
    try:
        return reviewed_on.replace(year=reviewed_on.year + 1)
    except ValueError:
        return reviewed_on.replace(year=reviewed_on.year + 1, day=28)


def is_overdue(reviewed_on: date | None, today: date) -> bool:
    """A reviewed topic is overdue the day after its due date. A never-reviewed topic is a draft, not overdue."""
    due = next_review_due(reviewed_on)
    return due is not None and today > due


def admin_view(item: GuidanceItem, today: date | None = None) -> GuidanceItem:
    today = today or today_sgt()
    item.next_review_due = next_review_due(item.last_reviewed_on)  # type: ignore[attr-defined]
    item.overdue = is_overdue(item.last_reviewed_on, today)  # type: ignore[attr-defined]
    return item


def list_published(db: Session) -> list[GuidanceItem]:
    return list(db.scalars(select(GuidanceItem).where(GuidanceItem.published.is_(True)).order_by(GuidanceItem.title)))


def get_published(db: Session, slug: str) -> GuidanceItem | None:
    return db.scalar(select(GuidanceItem).where(GuidanceItem.slug == slug, GuidanceItem.published.is_(True)))


def list_all(db: Session, *, overdue: bool | None, today: date | None = None) -> list[GuidanceItem]:
    today = today or today_sgt()
    rows = list(db.scalars(select(GuidanceItem).order_by(GuidanceItem.title, GuidanceItem.id)))
    if overdue is not None:
        rows = [row for row in rows if is_overdue(row.last_reviewed_on, today) is overdue]
    return [admin_view(row, today) for row in rows]


def _check_review_date(reviewed_on: date | None) -> None:
    if reviewed_on is not None and reviewed_on > today_sgt():
        raise ReviewDateInFutureError


def create(db: Session, data: GuidanceCreate) -> GuidanceItem:
    _check_review_date(data.last_reviewed_on)
    if db.scalar(select(GuidanceItem.id).where(GuidanceItem.slug == data.slug)) is not None:
        raise DuplicateSlugError
    item = GuidanceItem(**data.model_dump())
    db.add(item)
    try:
        db.flush()
    except IntegrityError as exc:  # concurrent create with the same slug
        db.rollback()
        raise DuplicateSlugError from exc
    return admin_view(item)


def update(db: Session, item: GuidanceItem, data: GuidanceUpdate) -> list[str]:
    """Apply the changes and return the names of the changed fields. Publishing needs a review date (FR-036)."""
    changes = data.model_dump(exclude_unset=True)
    _check_review_date(changes.get("last_reviewed_on"))
    published = changes.get("published", item.published)
    reviewed = changes["last_reviewed_on"] if "last_reviewed_on" in changes else item.last_reviewed_on
    if published and reviewed is None:
        raise PublishNeedsReviewError
    changed = []
    for name, value in changes.items():
        if getattr(item, name) != value:
            setattr(item, name, value)
            changed.append(name)
    db.flush()
    admin_view(item)
    return changed
