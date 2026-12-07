"""T085: the data export contains only the requester's data, no secrets or paths, and is limited and audited (SC-011)."""
import io
import json
import zipfile

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.main import app
from app.models import Application, AuditLog
from app.tests.companion_support import USER_PASSWORD, companion_client, companion_db, login, make_user  # noqa: F401
from app.tests.lifecycle_support import SECRET, populate


@pytest.fixture()
def uploads(tmp_path):
    settings = get_settings().model_copy(update={"upload_dir": tmp_path})
    app.dependency_overrides[get_settings] = lambda: settings
    yield tmp_path
    app.dependency_overrides.pop(get_settings, None)


def _export(client, password=USER_PASSWORD):
    return client.post("/me/export", json={"password": password})


def _open(response) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(response.content))


def test_export_contains_only_the_requesters_data(companion_db, companion_client, uploads) -> None:
    me = make_user(companion_db, "me@example.com")
    other = make_user(companion_db, "other@example.com")
    populate(companion_db, me, uploads, "a")
    populate(companion_db, other, uploads, "b")
    companion_db.execute(update(Application).where(Application.user_id == other.id).values(title="OTHER-USERS-ROLE"))
    companion_db.commit()
    login(companion_client, me)

    response = _export(companion_client)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"] and response.headers["cache-control"] == "no-store"
    archive = _open(response)
    names = archive.namelist()
    assert "data.json" in names and len([n for n in names if n.startswith("resumes/")]) == 1
    data = json.loads(archive.read("data.json"))
    assert data["account"]["email"] == "me@example.com"
    for section in ("applications", "application_events", "fit_checks", "drafts", "interview_preps",
                    "practice_answers", "check_ins", "roadmaps", "resumes", "resume_extractions"):
        assert len(data[section]) == 1, section
    assert data["weekly_goal"]["target_per_week"] == 3 and data["ai_consent"]["notice_version"] == "1.0"
    assert data["applications"][0]["title"] == "Role a"
    assert data["applications"][0]["posting_text"] == f"{SECRET} posting"  # matches the stored record
    assert data["check_ins"][0]["note"] == f"{SECRET} checkin"
    assert "OTHER-USERS-ROLE" not in archive.read("data.json").decode() and "other@example.com" not in str(data)
    assert archive.read(names[[n.startswith("resumes/") for n in names].index(True)]).startswith(b"%PDF")


def test_export_never_contains_secrets_or_internal_paths(companion_db, companion_client, uploads) -> None:
    me = make_user(companion_db, "me2@example.com")
    populate(companion_db, me, uploads)
    password_hash = me.password_hash
    login(companion_client, me)
    response = _export(companion_client)
    text = _open(response).read("data.json").decode()
    assert password_hash not in text and "password" not in text.lower() and "token" not in text.lower()
    assert "totp" not in text.lower() and str(uploads) not in text and "stored_filename" not in text
    assert "file_path" not in text and "file_hash" not in text


def test_wrong_password_gives_a_generic_403_and_an_audit_entry(companion_db, companion_client, uploads) -> None:
    me = make_user(companion_db, "me3@example.com")
    login(companion_client, me)
    response = _export(companion_client, "not-the-password-1")
    assert response.status_code == 403 and response.json() == {"detail": "Could not export your data."}
    rows = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.export")).all()
    assert [r.outcome for r in rows] == ["FAILURE"]


def test_requires_sign_in_and_a_password(companion_db, companion_client, uploads) -> None:
    assert _export(companion_client).status_code == 401
    me = make_user(companion_db, "me4@example.com")
    login(companion_client, me)
    assert companion_client.post("/me/export", json={}).status_code == 422
    assert companion_client.post("/me/export", json={"password": "x", "extra": 1}).status_code == 422


def test_three_exports_per_day_then_429(companion_db, companion_client, uploads) -> None:
    me = make_user(companion_db, "me5@example.com")
    login(companion_client, me)
    assert [_export(companion_client).status_code for _ in range(3)] == [200, 200, 200]
    assert _export(companion_client).status_code == 429


def test_audit_entry_has_no_content_and_a_file_outside_uploads_is_skipped(companion_db, companion_client, uploads, tmp_path_factory) -> None:
    from app.models import Resume

    me = make_user(companion_db, "me6@example.com")
    populate(companion_db, me, uploads)
    outside = tmp_path_factory.mktemp("elsewhere") / "secret.txt"
    outside.write_text("outside-file-content")
    resume = companion_db.scalar(select(Resume).where(Resume.user_id == me.id))
    resume.file_path = str(outside)
    companion_db.commit()
    login(companion_client, me)

    response = _export(companion_client)

    archive = _open(response)
    assert not [n for n in archive.namelist() if n.startswith("resumes/")]
    assert b"outside-file-content" not in response.content
    row = companion_db.scalars(select(AuditLog).where(AuditLog.event_type == "account.export")).one()
    assert row.outcome == "SUCCESS" and not row.details_json and SECRET not in str(row.details_json)
