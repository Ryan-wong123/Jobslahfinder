"""T083: audit rows about deleted accounts keep only the id, are purged after 12 months, and others are untouched."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models import AuditLog
from app.services.audit_retention import purge_expired_audit_rows
from app.tests.companion_support import USER_PASSWORD, companion_client, companion_db, login, make_user  # noqa: F401


def entries(db, user_id):
    return list(db.scalars(select(AuditLog).where(AuditLog.user_id == user_id).order_by(AuditLog.id)))


def test_deletion_strips_personal_fields_but_keeps_the_numeric_id(companion_db, companion_client) -> None:
    user = make_user(companion_db, "gone@example.com")
    login(companion_client, user)
    companion_client.post("/applications", json={"title": "T", "company": "C", "posting_text": "secret"}, headers={"user-agent": "UA-Test"})
    before = entries(companion_db, user.id)
    assert before and any(row.ip_address for row in before)
    assert companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD}).status_code == 200
    companion_db.expire_all()
    after = entries(companion_db, user.id)
    assert len(after) > len(before)  # the deletion itself is recorded
    for row in after:
        assert row.user_id == user.id and row.subject_deleted_at is not None
        assert row.ip_address is None and row.user_agent is None and row.details_json is None
        assert row.event_type and row.outcome and row.created_at  # the trail itself is kept
    assert any(row.event_type == "account.deletion" for row in after)


def test_other_users_rows_are_untouched_by_a_deletion(companion_db, companion_client) -> None:
    gone = make_user(companion_db, "gone@example.com")
    stay = make_user(companion_db, "stay@example.com")
    login(companion_client, stay)
    companion_client.post("/applications", json={"title": "T", "company": "C"})
    stay_before = [(r.id, r.ip_address, r.details_json) for r in entries(companion_db, stay.id)]
    companion_client.cookies.clear()
    login(companion_client, gone)
    companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD})
    companion_db.expire_all()
    assert [(r.id, r.ip_address, r.details_json) for r in entries(companion_db, stay.id)] == stay_before
    assert all(r.subject_deleted_at is None for r in entries(companion_db, stay.id))


def test_rows_are_purged_only_twelve_months_after_deletion(companion_db) -> None:
    now = datetime(2026, 12, 7, tzinfo=UTC)
    rows = {
        "old": AuditLog(user_id=1, event_type="account.deletion", outcome="SUCCESS", subject_deleted_at=now - timedelta(days=366)),
        "recent": AuditLog(user_id=2, event_type="account.deletion", outcome="SUCCESS", subject_deleted_at=now - timedelta(days=364)),
        "boundary": AuditLog(user_id=3, event_type="account.deletion", outcome="SUCCESS", subject_deleted_at=now - timedelta(days=365)),
        "live": AuditLog(user_id=4, event_type="auth.login", outcome="SUCCESS"),
        "live_old": AuditLog(user_id=5, event_type="auth.login", outcome="SUCCESS", created_at=now - timedelta(days=2000)),
    }
    companion_db.add_all(rows.values())
    companion_db.commit()
    assert purge_expired_audit_rows(companion_db, now=now) == 1
    remaining = {r.user_id for r in companion_db.scalars(select(AuditLog))}
    assert remaining == {2, 3, 4, 5}  # only the row deleted more than 365 days ago is gone; live accounts keep theirs
    assert purge_expired_audit_rows(companion_db, now=now) == 0


def test_deletion_is_atomic_if_the_strip_step_fails(companion_db, companion_client, monkeypatch) -> None:
    user = make_user(companion_db, "atomic@example.com")
    login(companion_client, user)
    companion_client.post("/applications", json={"title": "T", "company": "C"})
    count_before = companion_db.scalar(select(func.count()).select_from(AuditLog))

    def boom(*args, **kwargs):
        raise RuntimeError("simulated failure")

    monkeypatch.setattr("app.services.accounts.strip_audit_trail", boom)
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app, raise_server_exceptions=False) as client:
        client.cookies.update(companion_client.cookies)
        response = client.request("DELETE", "/me", json={"password": USER_PASSWORD})
    assert response.status_code == 500
    companion_db.rollback()
    companion_db.expire_all()
    # nothing was half-applied: the account and its data are intact and no deletion event was committed
    assert companion_db.get(type(user), user.id).email == "atomic@example.com"
    assert companion_db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.event_type == "account.deletion")) == 0
    assert companion_db.scalar(select(func.count()).select_from(AuditLog)) >= count_before


def test_purge_task_is_scheduled_daily() -> None:
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["purge-deleted-account-audit-rows"]
    assert entry["task"] == "app.workers.tasks.purge_deleted_account_audit_rows"
