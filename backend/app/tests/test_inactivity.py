"""T075: inactive-account warning and deletion (FR-038, research R-14)."""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.models import AuditLog, EmailDelivery, User
from app.models.enums import UserRole
from app.security.encryption import decrypt_mail_payload
from app.services import inactivity
from app.tests.companion_support import USER_PASSWORD, companion_client, companion_db, login, make_user  # noqa: F401
from app.tests.lifecycle_support import SECRET, count_rows, populate

NOW = datetime(2026, 12, 7, 3, 0, tzinfo=UTC)


def run(db, now=NOW):
    return inactivity.warn_and_delete_inactive_accounts(db, get_settings(), now=now)


def seen(db, user, days_ago):
    user.last_login_at = NOW - timedelta(days=days_ago)
    db.commit()


def mails(db):
    return [json.loads(decrypt_mail_payload(get_settings(), row.encrypted_payload)) for row in db.scalars(select(EmailDelivery))]


def test_warning_is_sent_after_twelve_months_and_not_before(companion_db) -> None:
    early = make_user(companion_db, "early@example.com")
    late = make_user(companion_db, "late@example.com")
    seen(companion_db, early, 364)
    seen(companion_db, late, 366)
    assert run(companion_db) == {"warned": 1, "deleted": 0, "cleared": 0}
    companion_db.expire_all()
    assert companion_db.get(User, early.id).inactivity_warned_at is None
    assert companion_db.get(User, late.id).inactivity_warned_at is not None
    sent = mails(companion_db)
    assert len(sent) == 1 and sent[0]["to_email"] == "late@example.com" and sent[0]["kind"] == "inactivity_warning"
    assert "06 Jan 2027" in sent[0]["body"] and "sign in" in sent[0]["body"]


def test_warning_is_sent_once_and_has_no_personal_content_in_audit(companion_db) -> None:
    user = make_user(companion_db, "once@example.com")
    seen(companion_db, user, 400)
    run(companion_db)
    assert run(companion_db, NOW + timedelta(days=5)) == {"warned": 0, "deleted": 0, "cleared": 0}
    assert len(mails(companion_db)) == 1
    entries = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.inactivity_warned")).all()
    assert len(entries) == 1 and entries[0].user_id == user.id
    assert entries[0].details_json == {"email_queued": True} and "once@example.com" not in str(entries[0].details_json)


def test_deletion_only_after_thirty_days_and_removes_all_data(companion_db, tmp_path) -> None:
    user = make_user(companion_db, "stale@example.com")
    populate(companion_db, user, tmp_path)
    seen(companion_db, user, 400)
    run(companion_db)
    assert run(companion_db, NOW + timedelta(days=29, hours=23))["deleted"] == 0
    assert all(value >= 1 for value in count_rows(companion_db, user.id).values())
    assert run(companion_db, NOW + timedelta(days=30)) == {"warned": 0, "deleted": 1, "cleared": 0}
    companion_db.expire_all()
    assert count_rows(companion_db, user.id) == {name: 0 for name in count_rows(companion_db, user.id)}
    row = companion_db.get(User, user.id)
    assert row.email == f"deleted-user-{user.id}@deleted.invalid" and row.is_active is False
    assert not list(tmp_path.glob(f"resume-{user.id}-*"))
    deleted = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.inactivity_deleted")).all()
    assert len(deleted) == 1 and deleted[0].details_json is None and deleted[0].subject_deleted_at is not None
    # a deleted account is never warned or deleted again
    assert run(companion_db, NOW + timedelta(days=900)) == {"warned": 0, "deleted": 0, "cleared": 0}


def test_signing_in_after_the_warning_cancels_it(companion_db, companion_client) -> None:
    user = make_user(companion_db, "back@example.com")
    seen(companion_db, user, 400)
    run(companion_db)
    companion_db.expire_all()
    assert companion_db.get(User, user.id).inactivity_warned_at is not None
    login(companion_client, user)  # a real, completed sign-in
    companion_db.expire_all()
    assert companion_db.get(User, user.id).inactivity_warned_at is None
    assert run(companion_db, datetime.now(UTC) + timedelta(days=60)) == {"warned": 0, "deleted": 0, "cleared": 0}
    assert companion_db.get(User, user.id).is_active is True


def test_sign_in_recorded_after_warning_but_flag_left_set_is_cleared_not_deleted(companion_db) -> None:
    user = make_user(companion_db, "flag@example.com")
    seen(companion_db, user, 400)
    run(companion_db)
    user.last_login_at = NOW + timedelta(days=2)
    companion_db.commit()
    assert run(companion_db, NOW + timedelta(days=40)) == {"warned": 0, "deleted": 0, "cleared": 1}
    assert companion_db.get(User, user.id).is_active is True


def test_undeliverable_address_is_warned_without_email_and_deleted_after_grace(companion_db) -> None:
    user = make_user(companion_db, "nobody@example.invalid")
    seen(companion_db, user, 400)
    assert run(companion_db)["warned"] == 1
    assert mails(companion_db) == []
    entry = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.inactivity_warned")).one()
    assert entry.details_json == {"email_queued": False}
    assert run(companion_db, NOW + timedelta(days=31))["deleted"] == 1


def test_deactivated_accounts_follow_the_same_rule(companion_db) -> None:
    user = make_user(companion_db, "off@example.com")
    user.is_active = False
    seen(companion_db, user, 400)
    assert run(companion_db)["warned"] == 1
    assert run(companion_db, NOW + timedelta(days=30))["deleted"] == 1


def test_admin_accounts_are_never_warned_or_deleted(companion_db) -> None:
    admin = make_user(companion_db, "admin@example.com", UserRole.ADMIN)
    seen(companion_db, admin, 2000)
    assert run(companion_db) == {"warned": 0, "deleted": 0, "cleared": 0}
    assert run(companion_db, NOW + timedelta(days=900)) == {"warned": 0, "deleted": 0, "cleared": 0}
    assert companion_db.get(User, admin.id).is_active is True and mails(companion_db) == []


def test_account_that_never_signed_in_counts_from_creation(companion_db) -> None:
    user = make_user(companion_db, "never@example.com")
    user.last_login_at = None
    user.created_at = NOW - timedelta(days=500)
    companion_db.commit()
    assert run(companion_db)["warned"] == 1


def test_active_users_and_other_users_data_are_untouched(companion_db, tmp_path) -> None:
    stale = make_user(companion_db, "stale@example.com")
    active = make_user(companion_db, "active@example.com")
    populate(companion_db, stale, tmp_path, "a")
    populate(companion_db, active, tmp_path, "b")
    seen(companion_db, stale, 400)
    seen(companion_db, active, 10)
    before = count_rows(companion_db, active.id)
    run(companion_db)
    run(companion_db, NOW + timedelta(days=31))
    assert count_rows(companion_db, active.id) == before
    assert companion_db.get(User, active.id).email == "active@example.com"


def test_mail_never_carries_user_content(companion_db, tmp_path) -> None:
    user = make_user(companion_db, "content@example.com")
    populate(companion_db, user, tmp_path)
    seen(companion_db, user, 400)
    run(companion_db)
    assert SECRET not in json.dumps(mails(companion_db))


def test_task_and_schedule_exist() -> None:
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["warn-and-delete-inactive-accounts"]
    assert entry["task"] == "app.workers.tasks.warn_and_delete_inactive_accounts"
    assert entry["schedule"].hour == {19} and entry["schedule"].minute == {20}
