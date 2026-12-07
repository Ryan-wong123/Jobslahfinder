"""T077: no admin response carries posting text, notes, drafts, check-ins, resume text or prompts (FR-031, R-10)."""
import re

from app.models.enums import AuditOutcome
from app.services.audit import create_audit_log
from app.main import app
from app.models.enums import UserRole
from app.tests.companion_support import companion_client, companion_db, login, make_user  # noqa: F401
from app.tests.lifecycle_support import SECRET, populate


def _admin_get_paths() -> list[str]:
    """Read the routes from the OpenAPI document (routers are included lazily, so app.routes is not enough)."""
    schema = app.openapi()["paths"]
    return sorted(
        re.sub(r"\{[^}]+\}", "{id}", path) for path, methods in schema.items()
        if path.startswith("/admin") and "get" in methods
    )


def test_every_admin_read_route_is_covered() -> None:
    paths = _admin_get_paths()
    assert "/admin/users" in paths and "/admin/audit-logs" in paths and "/admin/users/{id}" in paths


def test_no_admin_get_response_contains_private_user_content(companion_db, companion_client, tmp_path) -> None:
    user = make_user(companion_db, "member@example.com")
    admin = make_user(companion_db, "boss@example.com", UserRole.ADMIN)
    populate(companion_db, user, tmp_path)
    create_audit_log(companion_db, event_type="application.create", outcome=AuditOutcome.SUCCESS, user_id=user.id,
                     target_type="application", target_id="1", details={"note": "safe"})
    companion_db.commit()
    login(companion_client, admin)

    for path in _admin_get_paths():
        url = path.replace("{id}", str(user.id))
        response = companion_client.get(url)
        assert response.status_code in (200, 404, 422), (url, response.status_code)
        assert SECRET not in response.text, f"{url} leaked private content"
        for field in ("posting_text", "generated_text", "answer_text", "negotiation_notes", "resume_text", "raw_text"):
            assert f'"{field}"' not in response.text, f"{url} exposes {field}"


def test_admin_user_detail_never_lists_user_content_fields(companion_db, companion_client, tmp_path) -> None:
    user = make_user(companion_db, "member2@example.com")
    admin = make_user(companion_db, "boss2@example.com", UserRole.ADMIN)
    populate(companion_db, user, tmp_path)
    login(companion_client, admin)
    body = companion_client.get(f"/admin/users/{user.id}").json()
    assert SECRET not in str(body)
    assert not {"applications", "drafts", "check_ins", "notes", "resumes"} & set(body)
