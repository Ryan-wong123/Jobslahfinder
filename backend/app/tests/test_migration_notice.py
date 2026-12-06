"""T029 (backend): the one-time migration notice is shown only to migrated users and dismissal is stored."""
from sqlalchemy import select

from app.models import Application, AuditLog
from app.services.links import application_dedupe_key
from app.tests.application_helpers import signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)


def add_migrated(db, user, job_id=1):
    db.add(Application(user_id=user.id, title="Saved job", company="Co", status="SAVED",
                       dedupe_key=application_dedupe_key("Saved job", "Co"), migrated_from_job_id=job_id))
    db.commit()


def test_new_user_without_migrated_data_sees_no_notice(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    assert companion_client.get("/me").json()["show_migration_notice"] is False
    assert companion_client.get("/me").json()["migration_notice_dismissed"] is False


def test_migrated_user_sees_notice_until_dismissed(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    add_migrated(companion_db, user)
    assert companion_client.get("/me").json()["show_migration_notice"] is True
    response = companion_client.patch("/me", json={"dismiss_migration_notice": True})
    assert response.status_code == 200 and response.json()["show_migration_notice"] is False
    assert response.json()["migration_notice_dismissed"] is True
    assert companion_client.get("/me").json()["show_migration_notice"] is False
    companion_db.refresh(user)
    assert user.migration_notice_dismissed_at is not None
    audit = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.update")).all()
    assert "migration_notice_dismissed" in str(audit[-1].details_json)


def test_dismissing_twice_keeps_the_first_timestamp(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    add_migrated(companion_db, user)
    companion_client.patch("/me", json={"dismiss_migration_notice": True})
    companion_db.refresh(user)
    first = user.migration_notice_dismissed_at
    companion_client.patch("/me", json={"dismiss_migration_notice": True})
    companion_db.refresh(user)
    assert user.migration_notice_dismissed_at == first


def test_dismissal_is_per_user(companion_db, companion_client) -> None:
    a = signed_in(companion_db, companion_client, "a@example.com")
    add_migrated(companion_db, a, 1)
    companion_client.patch("/me", json={"dismiss_migration_notice": True})
    companion_client.post("/auth/logout")
    b = signed_in(companion_db, companion_client, "b@example.com")
    add_migrated(companion_db, b, 2)
    assert companion_client.get("/me").json()["show_migration_notice"] is True


def test_dismiss_must_be_a_real_boolean_and_false_does_not_dismiss(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    add_migrated(companion_db, user)
    assert companion_client.patch("/me", json={"dismiss_migration_notice": "yes"}).status_code == 422
    assert companion_client.patch("/me", json={"dismiss_migration_notice": 1}).status_code == 422
    assert companion_client.patch("/me", json={"dismiss_migration_notice": False}).status_code == 200
    assert companion_client.get("/me").json()["show_migration_notice"] is True


def test_dismiss_requires_sign_in(companion_client) -> None:
    assert companion_client.patch("/me", json={"dismiss_migration_notice": True}).status_code == 401
