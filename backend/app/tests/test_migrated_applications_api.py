"""T028: applications created by migration 0012 appear through the Story 1 API for the owning user only.

Runs the real migration on a throw-away PostgreSQL schema (skipped, never faked, when PostgreSQL is unreachable),
then drives the real HTTP stack against that schema.
"""
import pytest
import sqlalchemy as sa
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import AUTH_RATE_LIMITER
from app.main import app
from app.models import AuditLog, User
from app.security.passwords import hash_password
from app.tests.companion_support import USER_PASSWORD, login
from app.tests.test_migration_0012 import _insert, _seed_legacy, _upgrade, pg  # noqa: F401  (fixture + helpers)


@pytest.fixture()
def migrated(pg):  # noqa: F811
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    # Legacy seed users have a placeholder hash; give them real ones so they can sign in through the real endpoints.
    for user_id in seeded["users"].values():
        conn.execute(
            sa.text("update users set password_hash = :h where id = :i"),
            {"h": hash_password(USER_PASSWORD), "i": user_id},
        )
    conn.commit()
    _upgrade(conn, cfg)
    command.upgrade(cfg, "0012b_companion_audit_retention")  # the ORM models describe the current schema
    # The re-entry tables (revision 0014) come after the legacy tables are retired (0013), so this legacy-data test creates just
    # the two that the application API reads. Their creation SQL is the models' own (the migration test covers revision 0014).
    from app.models.status_event import ApplicationStatusEvent, InsightSettings

    for table in (ApplicationStatusEvent.__table__, InsightSettings.__table__):
        table.create(bind=conn, checkfirst=True)
    conn.commit()
    session = Session(bind=conn)

    def override_get_db():
        yield session

    AUTH_RATE_LIMITER.clear()
    app.dependency_overrides[get_db] = override_get_db
    try:
        yield session, seeded
    finally:
        app.dependency_overrides.clear()
        session.close()
        AUTH_RATE_LIMITER.clear()


def sign_in(session: Session, user_id: int) -> TestClient:
    client = TestClient(app)
    login(client, session.get(User, user_id))
    return client


def test_each_user_sees_exactly_their_own_migrated_applications(migrated) -> None:
    session, seeded = migrated
    users = seeded["users"]
    expected = {"a": 5, "b": 1, "c": 0}
    for key, count in expected.items():
        client = sign_in(session, users[key])
        listing = client.get("/applications").json()
        assert listing["total"] == count, key
        assert len(listing["items"]) == count
        assert all(item["status"] == "SAVED" for item in listing["items"])
        board = client.get("/applications/board").json()
        assert board["counts"]["SAVED"] == count and sum(board["counts"].values()) == count


def test_migrated_application_detail_carries_text_and_a_trail(migrated) -> None:
    session, seeded = migrated
    client = sign_in(session, seeded["users"]["a"])
    items = client.get("/applications?page_size=100").json()["items"]
    shared = next(item for item in items if item["title"] == "Data Analyst")
    detail = client.get(f"/applications/{shared['id']}").json()
    assert detail["posting_text"] == "Description for shared"
    assert detail["company"] == "Acme Pte Ltd"
    assert len(detail["events"]) == 1  # the migration trail
    assert detail["link_url"] == "https://jobs.example.test/shared"  # fragment removed, plain https kept
    http = next(item for item in items if item["title"] == "Support Lead")
    assert http["link_url"] is None  # a non-https link is not carried over as a reference
    long = next(item for item in items if item["title"].startswith("TTT"))
    assert len(long["title"]) <= 200 and len(long["company"]) <= 200


def test_other_users_cannot_open_migrated_applications(migrated) -> None:
    session, seeded = migrated
    users = seeded["users"]
    owner = sign_in(session, users["a"])
    a_ids = [item["id"] for item in owner.get("/applications").json()["items"]]
    intruder = sign_in(session, users["b"])
    for application_id in a_ids:
        for response in (
            intruder.get(f"/applications/{application_id}"),
            intruder.patch(f"/applications/{application_id}", json={"title": "Hijack"}),
            intruder.delete(f"/applications/{application_id}"),
            intruder.post(f"/applications/{application_id}/notes", json={"body": "x"}),
        ):
            assert response.status_code == 404 and response.json() == {"detail": "Not found"}
    denied = session.scalars(select(AuditLog).where(AuditLog.event_type == "authz.denied")).all()
    assert len(denied) == len(a_ids) * 4 and {entry.user_id for entry in denied} == {users["b"]}
    assert owner.get("/applications").json()["total"] == len(a_ids)  # nothing was altered or deleted


def test_migrated_applications_behave_like_any_other(migrated) -> None:
    session, seeded = migrated
    client = sign_in(session, seeded["users"]["a"])
    items = client.get("/applications?page_size=100").json()["items"]
    shared = next(item for item in items if item["title"] == "Data Analyst")
    # same title and company is caught as a duplicate, so the migrated dedupe keys match the application's rule
    duplicate = client.post("/applications", json={"title": " data analyst ", "company": "ACME PTE LTD"})
    assert duplicate.status_code == 409 and duplicate.json()["existing_id"] == shared["id"]
    # and the application can be worked: move to Applied, which schedules the follow-up
    moved = client.patch(f"/applications/{shared['id']}", json={"status": "APPLIED"}).json()
    assert moved["status"] == "APPLIED" and moved["follow_up_at"] is not None


def test_the_notice_flag_reflects_migration_per_user(migrated) -> None:
    session, seeded = migrated
    users = seeded["users"]
    assert sign_in(session, users["a"]).get("/me").json()["show_migration_notice"] is True
    assert sign_in(session, users["b"]).get("/me").json()["show_migration_notice"] is True
    assert sign_in(session, users["c"]).get("/me").json()["show_migration_notice"] is False  # nothing migrated
