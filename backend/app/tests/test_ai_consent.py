"""AI consent (T069/T070, FR-035, SC-010, research R-13)."""
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.rate_limit import AUTH_RATE_LIMITER
from app.models import Application, AuditLog, UserAiConsent
from app.models.enums import UserRole
from app.services import ai_consent, ai_gateway
from app.services.ai_gateway import UntrustedBlock, generate_json
from app.services.links import application_dedupe_key
from app.tests.companion_support import (  # noqa: F401  (fixtures)
    companion_client,
    companion_db,
    login,
    make_user,
)

CURRENT = ai_consent.CURRENT_NOTICE_VERSION
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


@pytest.fixture()
def provider_calls(monkeypatch):
    calls: list[tuple] = []

    def fake(settings, system_instruction, contents):
        calls.append((system_instruction, contents))
        return '{"ok": true}'

    monkeypatch.setattr(ai_gateway, "_call_provider", fake)
    return calls


def run_ai(db, user):
    return generate_json(
        db, user_id=user.id, feature="test", instructions="Do the task.",
        blocks=[UntrustedBlock(label="JOB_TEXT", text="posting", max_chars=100)], schema=SCHEMA,
    )


def audit_rows(db, event):
    return list(db.scalars(select(AuditLog).where(AuditLog.event_type == event).order_by(AuditLog.id)))


# ------------------------------------------------------------------------------------------- HTTP surface

def test_requires_authentication(companion_client) -> None:
    assert companion_client.get("/me/ai-consent").status_code == 401
    response = companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    assert response.status_code == 401


def test_status_before_any_consent(companion_client, companion_db) -> None:
    login(companion_client, make_user(companion_db, "a@example.com"))
    body = companion_client.get("/me/ai-consent").json()
    assert body["consented"] is False
    assert body["notice_version"] is None and body["consented_at"] is None and body["withdrawn_at"] is None
    assert body["current_notice_version"] == CURRENT
    notice = body["notice_text"]
    for required in ("job posting", "skills", "third-party", "withdraw", "never send your name", "suggestions"):
        assert required in notice


def test_grant_then_status_then_withdraw(companion_client, companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    login(companion_client, user)
    granted = companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    assert granted.status_code == 200
    body = granted.json()
    assert body["consented"] is True and body["notice_version"] == CURRENT
    assert body["consented_at"] is not None and body["withdrawn_at"] is None
    assert companion_client.get("/me/ai-consent").json()["consented"] is True

    withdrawn = companion_client.put("/me/ai-consent", json={"consent": False, "notice_version": CURRENT})
    assert withdrawn.status_code == 200
    body = withdrawn.json()
    assert body["consented"] is False and body["withdrawn_at"] is not None
    assert companion_db.scalar(select(UserAiConsent).where(UserAiConsent.user_id == user.id)) is not None


def test_grant_with_stale_notice_version_is_409_and_stores_nothing(companion_client, companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    login(companion_client, user)
    response = companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": "0.1"})
    assert response.status_code == 409
    assert companion_db.scalar(select(UserAiConsent).where(UserAiConsent.user_id == user.id)) is None
    assert audit_rows(companion_db, "ai_consent.grant") == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"consent": True},
        {"notice_version": CURRENT},
        {"consent": "yes", "notice_version": CURRENT},
        {"consent": 1, "notice_version": CURRENT},
        {"consent": "true", "notice_version": CURRENT},
        {"consent": True, "notice_version": ""},
        {"consent": True, "notice_version": "v" * 21},
        {"consent": True, "notice_version": "1.0; drop table"},
        {"consent": True, "notice_version": CURRENT, "user_id": 2},
        {"consent": True, "notice_version": CURRENT, "extra": "x"},
        [],
    ],
)
def test_validation_failures_return_generic_422(companion_client, companion_db, payload) -> None:
    login(companion_client, make_user(companion_db, "a@example.com"))
    response = companion_client.put("/me/ai-consent", json=payload)
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}
    assert companion_db.scalar(select(UserAiConsent)) is None


def test_consent_rows_are_private_to_their_owner(companion_client, companion_db) -> None:
    a = make_user(companion_db, "a@example.com")
    b = make_user(companion_db, "b@example.com")
    login(companion_client, a)
    companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    companion_client.post("/auth/logout")
    companion_client.cookies.clear()
    login(companion_client, b)
    assert companion_client.get("/me/ai-consent").json()["consented"] is False
    # B's withdraw or grant never touches A's row; there is no id parameter to tamper with.
    companion_client.put("/me/ai-consent", json={"consent": False, "notice_version": CURRENT})
    row_a = companion_db.scalar(select(UserAiConsent).where(UserAiConsent.user_id == a.id))
    assert row_a is not None and row_a.withdrawn_at is None
    assert ai_consent.has_current_consent(companion_db, a.id) is True
    assert ai_consent.has_current_consent(companion_db, b.id) is False


def test_consent_changes_are_rate_limited(companion_client, companion_db) -> None:
    login(companion_client, make_user(companion_db, "a@example.com"))
    codes = [
        companion_client.put("/me/ai-consent", json={"consent": bool(i % 2), "notice_version": CURRENT}).status_code
        for i in range(25)
    ]
    assert codes.count(429) >= 1 and codes[0] == 200


def test_admin_cannot_read_another_users_consent(companion_client, companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    admin = make_user(companion_db, "admin@example.com", UserRole.ADMIN)
    login(companion_client, user)
    companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    companion_client.post("/auth/logout")
    companion_client.cookies.clear()
    login(companion_client, admin)
    assert companion_client.get("/me/ai-consent").json()["consented"] is False
    assert ai_consent.has_current_consent(companion_db, admin.id) is False


# ----------------------------------------------------------------------------- gateway enforcement (SC-010)

def test_no_provider_request_without_consent(companion_db, provider_calls) -> None:
    user = make_user(companion_db, "a@example.com")
    for _ in range(5):
        with pytest.raises(HTTPException) as caught:
            run_ai(companion_db, user)
        assert caught.value.status_code == 403
        assert caught.value.detail == "AI consent required"
    assert provider_calls == []


def test_request_succeeds_with_consent_and_stops_after_withdrawal(companion_db, provider_calls) -> None:
    user = make_user(companion_db, "a@example.com")
    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    assert run_ai(companion_db, user) == {"ok": True}
    assert len(provider_calls) == 1
    ai_consent.set_consent(companion_db, None, user, consent=False, notice_version=CURRENT)
    with pytest.raises(HTTPException) as caught:
        run_ai(companion_db, user)
    assert caught.value.status_code == 403
    assert len(provider_calls) == 1


def test_stale_notice_version_blocks_ai_until_reconsent(companion_db, provider_calls, monkeypatch) -> None:
    user = make_user(companion_db, "a@example.com")
    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    assert run_ai(companion_db, user) == {"ok": True}

    # The owner materially changes the notice: bump the version.
    monkeypatch.setattr(ai_consent, "CURRENT_NOTICE_VERSION", "2.0")
    assert ai_consent.has_current_consent(companion_db, user.id) is False
    with pytest.raises(HTTPException) as caught:
        run_ai(companion_db, user)
    assert caught.value.status_code == 403
    status = ai_consent.consent_status(companion_db, user)
    assert status["consented"] is False and status["notice_version"] == CURRENT
    assert status["current_notice_version"] == "2.0"

    with pytest.raises(HTTPException) as stale:  # answering the old notice is refused
        ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    assert stale.value.status_code == 409

    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version="2.0")
    assert run_ai(companion_db, user) == {"ok": True}
    row = companion_db.scalar(select(UserAiConsent).where(UserAiConsent.user_id == user.id))
    assert row.notice_version == "2.0" and row.withdrawn_at is None
    assert len(companion_db.scalars(select(UserAiConsent)).all()) == 1  # one row per user, updated in place


def test_regrant_after_withdrawal_clears_the_withdrawal(companion_db, provider_calls) -> None:
    user = make_user(companion_db, "a@example.com")
    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    ai_consent.set_consent(companion_db, None, user, consent=False, notice_version=CURRENT)
    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    assert ai_consent.has_current_consent(companion_db, user.id) is True
    assert run_ai(companion_db, user) == {"ok": True}


def test_withdraw_without_any_consent_is_harmless(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    status = ai_consent.set_consent(companion_db, None, user, consent=False, notice_version="anything-else")
    assert status["consented"] is False and status["withdrawn_at"] is None
    assert companion_db.scalar(select(UserAiConsent)) is None


def test_withdrawal_keeps_existing_results(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    ai_consent.set_consent(companion_db, None, user, consent=True, notice_version=CURRENT)
    application = Application(user_id=user.id, title="T", company="C", status="SAVED",
                              dedupe_key=application_dedupe_key("T", "C"))
    companion_db.add(application)
    companion_db.commit()
    from app.models import Draft
    companion_db.add(Draft(application_id=application.id, user_id=user.id, kind="COVER_LETTER",
                           generated_text="Existing generated letter"))
    companion_db.commit()
    ai_consent.set_consent(companion_db, None, user, consent=False, notice_version=CURRENT)
    assert companion_db.scalar(select(Draft)).generated_text == "Existing generated letter"


def test_non_ai_features_do_not_need_consent(companion_db) -> None:
    """Deterministic helpers never touch the gateway, so they work for a user who never consented."""
    from app.services.links import validate_link

    user = make_user(companion_db, "a@example.com")
    assert ai_consent.has_current_consent(companion_db, user.id) is False
    assert validate_link("https://example.com/job").url
    assert application_dedupe_key("T", "C")
    application = Application(user_id=user.id, title="T", company="C", status="SAVED",
                              dedupe_key=application_dedupe_key("T", "C"))
    companion_db.add(application)
    companion_db.commit()  # tracker data is stored with no consent row at all


# ---------------------------------------------------------------------------------------------- audit

def test_grant_and_withdraw_are_audited_without_content(companion_client, companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    login(companion_client, user)
    companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    companion_client.put("/me/ai-consent", json={"consent": False, "notice_version": CURRENT})
    (grant,) = audit_rows(companion_db, "ai_consent.grant")
    (withdraw,) = audit_rows(companion_db, "ai_consent.withdraw")
    for entry in (grant, withdraw):
        assert entry.user_id == user.id and entry.outcome == "SUCCESS"
        assert entry.target_type == "ai_consent" and entry.target_id is not None
        assert entry.details_json == {"notice_version": CURRENT}
        text = f"{entry.details_json} {entry.user_agent}"
        assert ai_consent.NOTICE_TEXT[:40] not in text and "password" not in text.lower()


def test_audit_details_never_include_notice_text_or_email(companion_client, companion_db) -> None:
    user = make_user(companion_db, "private.person@example.com")
    login(companion_client, user)
    companion_client.put("/me/ai-consent", json={"consent": True, "notice_version": CURRENT})
    for entry in audit_rows(companion_db, "ai_consent.grant"):
        assert user.email not in str(entry.details_json)
        assert "third-party" not in str(entry.details_json)
