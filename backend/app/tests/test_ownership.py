"""require_owned (T009, constitution I): same 404 for missing and foreign ids, audited, no leakage."""
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Application, AuditLog
from app.models.enums import UserRole
from app.security.ownership import NOT_FOUND_DETAIL, require_owned
from app.services.links import application_dedupe_key
from app.tests.companion_support import companion_db, make_user  # noqa: F401  (fixtures)


def make_application(db, user, title="Role") -> Application:
    application = Application(
        user_id=user.id, title=title, company="Co", status="SAVED", dedupe_key=application_dedupe_key(title, "Co")
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


def audits(db):
    return list(db.scalars(select(AuditLog).where(AuditLog.event_type == "authz.denied").order_by(AuditLog.id)))


def test_owner_gets_the_row_and_nothing_is_audited(companion_db) -> None:
    owner = make_user(companion_db, "owner@example.com")
    application = make_application(companion_db, owner)
    found = require_owned(companion_db, None, model=Application, object_id=application.id, current_user=owner)
    assert found.id == application.id
    assert audits(companion_db) == []


def test_foreign_and_missing_ids_return_the_identical_404_and_are_audited(companion_db) -> None:
    owner = make_user(companion_db, "owner@example.com")
    intruder = make_user(companion_db, "intruder@example.com")
    application = make_application(companion_db, owner)

    with pytest.raises(HTTPException) as foreign:
        require_owned(companion_db, None, model=Application, object_id=application.id, current_user=intruder)
    with pytest.raises(HTTPException) as missing:
        require_owned(companion_db, None, model=Application, object_id=987654, current_user=intruder)

    assert foreign.value.status_code == missing.value.status_code == 404
    assert foreign.value.detail == missing.value.detail == NOT_FOUND_DETAIL == "Not found"
    entries = audits(companion_db)
    assert len(entries) == 2
    for entry, target in zip(entries, (application.id, 987654)):
        assert entry.user_id == intruder.id
        assert entry.outcome == "DENIED"
        assert entry.target_type == "applications"
        assert entry.target_id == target
        assert entry.details_json == {"reason": "not_found_or_not_owner"}


def test_audit_entry_does_not_identify_the_real_owner_or_content(companion_db) -> None:
    owner = make_user(companion_db, "owner@example.com")
    intruder = make_user(companion_db, "intruder@example.com")
    application = make_application(companion_db, owner, title="Secret Merger Role")
    with pytest.raises(HTTPException):
        require_owned(companion_db, None, model=Application, object_id=application.id, current_user=intruder)
    (entry,) = audits(companion_db)
    serialised = f"{entry.details_json} {entry.target_type} {entry.event_type}"
    assert "Secret Merger Role" not in serialised and owner.email not in serialised


def test_admin_role_does_not_bypass_ownership_of_private_content(companion_db) -> None:
    owner = make_user(companion_db, "owner@example.com")
    admin = make_user(companion_db, "admin@example.com", UserRole.ADMIN)
    application = make_application(companion_db, owner)
    with pytest.raises(HTTPException) as caught:
        require_owned(companion_db, None, model=Application, object_id=application.id, current_user=admin)
    assert caught.value.status_code == 404  # admins never see application text (FR-031)


def test_custom_target_type_is_recorded(companion_db) -> None:
    user = make_user(companion_db, "u@example.com")
    with pytest.raises(HTTPException):
        require_owned(companion_db, None, model=Application, object_id=1, current_user=user, target_type="application")
    assert audits(companion_db)[0].target_type == "application"
