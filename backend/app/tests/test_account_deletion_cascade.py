"""T076: account deletion empties every user-owned table, leaves other users alone, and removes resume files (FR-029)."""
from pathlib import Path

from sqlalchemy import select

from app.models import User
from app.tests.companion_support import USER_PASSWORD, companion_client, companion_db, login, make_user  # noqa: F401
from app.tests.lifecycle_support import SECRET, count_rows, populate


def test_deleting_an_account_removes_every_user_owned_row_and_file(companion_db, companion_client, tmp_path) -> None:
    owner = make_user(companion_db, "owner@example.com")
    other = make_user(companion_db, "other@example.com")
    populate(companion_db, owner, tmp_path, "a")
    populate(companion_db, other, tmp_path, "b")
    before_owner, before_other = count_rows(companion_db, owner.id), count_rows(companion_db, other.id)
    assert all(value >= 1 for value in before_owner.values()), before_owner  # the fixture covers every table
    login(companion_client, owner)

    response = companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD})
    assert response.status_code == 200

    companion_db.expire_all()
    assert count_rows(companion_db, owner.id) == {name: 0 for name in before_owner}
    assert count_rows(companion_db, other.id) == before_other  # another user's data is untouched
    assert not list(Path(tmp_path).glob(f"resume-{owner.id}-*"))
    assert list(Path(tmp_path).glob(f"resume-{other.id}-*"))


def test_deleted_account_is_anonymised_and_cannot_sign_in(companion_db, companion_client, tmp_path) -> None:
    user = make_user(companion_db, "gone@example.com")
    populate(companion_db, user, tmp_path)
    login(companion_client, user)
    assert companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD}).status_code == 200
    companion_db.expire_all()
    row = companion_db.get(User, user.id)
    assert row.email == f"deleted-user-{user.id}@deleted.invalid" and row.is_active is False
    assert companion_client.post("/auth/login", json={"email": "gone@example.com", "password": USER_PASSWORD}).status_code == 401


def test_wrong_password_deletes_nothing(companion_db, companion_client, tmp_path) -> None:
    user = make_user(companion_db, "keep@example.com")
    populate(companion_db, user, tmp_path)
    before = count_rows(companion_db, user.id)
    login(companion_client, user)
    assert companion_client.request("DELETE", "/me", json={"password": "wrong-password-123"}).status_code == 400
    companion_db.expire_all()
    assert count_rows(companion_db, user.id) == before
    assert list(Path(tmp_path).glob(f"resume-{user.id}-*"))


def test_no_user_content_remains_in_the_database_text_columns(companion_db, companion_client, tmp_path) -> None:
    user = make_user(companion_db, "text@example.com")
    populate(companion_db, user, tmp_path)
    login(companion_client, user)
    companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD})
    companion_db.expire_all()
    from sqlalchemy import text

    for table in ("applications", "application_events", "drafts", "interview_preps", "practice_answers", "check_ins",
                  "job_role_roadmaps", "fit_checks", "audit_logs"):
        rows = companion_db.execute(text(f"select * from {table}")).fetchall()
        assert SECRET not in str(rows), table


def test_re_erase_clears_data_that_a_restore_brought_back_and_skips_admins(companion_db, tmp_path) -> None:
    from app.models import AuditLog
    from app.models.enums import UserRole
    from app.services.accounts import re_erase_users

    returned = make_user(companion_db, "back@example.com")
    bystander = make_user(companion_db, "stay@example.com")
    admin = make_user(companion_db, "admin@example.com", UserRole.ADMIN)
    for person, tag in ((returned, "a"), (bystander, "b"), (admin, "c")):
        populate(companion_db, person, tmp_path, tag)
    before_bystander = count_rows(companion_db, bystander.id)

    done, skipped = re_erase_users(companion_db, [returned.id, returned.id, admin.id, 999999])

    assert done == [returned.id] and set(skipped) == {admin.id, 999999}
    assert all(v == 0 for v in count_rows(companion_db, returned.id).values())
    assert count_rows(companion_db, bystander.id) == before_bystander
    assert any(v > 0 for v in count_rows(companion_db, admin.id).values())
    rows = companion_db.scalars(select(AuditLog).where(AuditLog.user_id == returned.id)).all()
    assert rows and all(r.details_json is None and r.subject_deleted_at is not None for r in rows)
