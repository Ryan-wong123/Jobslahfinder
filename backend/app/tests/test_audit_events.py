"""Companion audit event names and content redaction (T013, constitution I, contracts/api.md)."""
import re

from app.main import app
from app.services.audit import AuditEvent, safe_details


def event_names() -> dict[str, str]:
    return {k: v for k, v in vars(AuditEvent).items() if k.isupper()}


def test_event_names_follow_the_contract_and_are_unique() -> None:
    names = event_names()
    values = list(names.values())
    assert len(values) == len(set(values)) == 35
    for value in values:
        assert re.fullmatch(r"[a-z_]+\.[a-z_]+", value), value
    expected = {
        "authz.denied", "ai_consent.grant", "ai_consent.withdraw", "application.create", "application.update",
        "application.status_change", "application.delete", "application.note_add", "application.duplicate_blocked",
        "fit_check.run", "fit_check.rank", "draft.generate", "draft.edit", "draft.delete",
        "interview_prep.generate", "interview_prep.feedback", "interview_prep.delete", "routine.goal_set",
        "checkin.create", "checkin.delete", "admin.guidance_update", "account.export",
        "account.inactivity_warned", "account.inactivity_deleted",
        # re-entry companion (contracts/api.md "New audit events")
        "rights_check.save", "rights_check.delete", "activity.create", "activity.update", "activity.delete",
        "email_suggestion.analyze", "email_suggestion.confirm", "email_suggestion.dismiss", "insight_settings.update",
        "admin.product_metrics_view", "admin.data_view",
    }
    assert set(values) == expected


def test_content_fields_are_redacted_from_audit_details() -> None:
    details = {
        "application_id": 7,
        "status": "APPLIED",
        "posting_text": "full posting",
        "generated_text": "letter",
        "edited_text": "edit",
        "answer_text": "my answer",
        "feedback_text": "feedback",
        "negotiation_notes": "notes",
        "note": "private check-in",
        "body": "note body",
        "prompt": "full prompt",
        "password": "pw",
    }
    safe = safe_details(details)
    assert safe["application_id"] == 7 and safe["status"] == "APPLIED"
    for key in details:
        if key not in {"application_id", "status"}:
            assert safe[key] == "[REDACTED]", key


def test_companion_routes_are_registered_on_the_app() -> None:
    paths = app.openapi()["paths"]
    assert {"get", "put"} <= set(paths["/me/ai-consent"])
