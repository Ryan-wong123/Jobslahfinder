"""T115: every new user-owned table is exported, erased with the account, and invisible to other users (FR-029, FR-039, SC-109)."""
import io
import json
import zipfile

from sqlalchemy import select

from app.models import ApplicationStatusEvent, EmailSuggestion
from app.tests.companion_support import USER_PASSWORD, companion_client, companion_db, login, make_user  # noqa: F401
from app.tests.lifecycle_support import SECRET, count_rows, populate

NEW = ("application_status_events", "rights_checks", "activity_log_entries", "email_suggestions", "insight_settings")


def test_populate_covers_every_new_table(companion_db, tmp_path) -> None:
    user = make_user(companion_db, "u@example.com")
    populate(companion_db, user, tmp_path)
    counts = count_rows(companion_db, user.id)
    for name in NEW:
        assert counts[name] >= 1, name


def test_export_contains_only_my_new_rows_and_no_raw_email(companion_db, companion_client, tmp_path) -> None:
    mine = make_user(companion_db, "mine@example.com")
    other = make_user(companion_db, "other@example.com")
    populate(companion_db, mine, tmp_path, "a")
    populate(companion_db, other, tmp_path, "b")
    login(companion_client, mine)
    response = companion_client.post("/me/export", json={"password": USER_PASSWORD})
    assert response.status_code == 200
    data = json.loads(zipfile.ZipFile(io.BytesIO(response.content)).read("data.json"))
    for key in ("application_status_events", "rights_checks", "activity_log_entries", "email_suggestions"):
        assert len(data[key]) == 1, key
    assert data["insight_settings"] == {"no_reply_days": 21}
    suggestion = data["email_suggestions"][0]
    assert set(suggestion) == {"id", "sender_domain", "received_on", "predicted_stage", "confidence", "model_version", "excerpt",
                               "candidates", "state", "confirmed_application_id", "dismiss_reason", "created_at", "decided_at"}
    assert "content_hash" not in suggestion and "user_id" not in suggestion
    other_ids = {row.id for row in companion_db.scalars(select(EmailSuggestion).where(EmailSuggestion.user_id == other.id))}
    assert suggestion["id"] not in other_ids
    other_event_ids = {r.id for r in companion_db.scalars(select(ApplicationStatusEvent).where(ApplicationStatusEvent.user_id == other.id))}
    assert not ({e["id"] for e in data["application_status_events"]} & other_event_ids)


def test_account_deletion_erases_every_new_table_and_leaves_other_users(companion_db, companion_client, tmp_path) -> None:
    owner = make_user(companion_db, "owner@example.com")
    other = make_user(companion_db, "other2@example.com")
    populate(companion_db, owner, tmp_path, "a")
    populate(companion_db, other, tmp_path, "b")
    before_other = count_rows(companion_db, other.id)
    login(companion_client, owner)
    assert companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD}).status_code == 200
    companion_db.expire_all()
    after = count_rows(companion_db, owner.id)
    for name in NEW:
        assert after[name] == 0, name
    assert count_rows(companion_db, other.id) == before_other


def test_no_sentinel_text_remains_in_new_content_columns_after_deletion(companion_db, companion_client, tmp_path) -> None:
    from sqlalchemy import text

    user = make_user(companion_db, "text2@example.com")
    populate(companion_db, user, tmp_path)
    login(companion_client, user)
    companion_client.request("DELETE", "/me", json={"password": USER_PASSWORD})
    companion_db.expire_all()
    for table in ("activity_log_entries", "email_suggestions", "rights_checks", "application_status_events"):
        assert SECRET not in str(companion_db.execute(text(f"select * from {table}")).fetchall()), table
