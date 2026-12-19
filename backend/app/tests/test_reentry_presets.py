"""T116: new audit event names, content-free audit details, and the new rate-limit presets (contracts/api.md)."""
import pytest
from fastapi import HTTPException

from app.security import rate_limit as presets
from app.services.audit import AuditEvent, safe_detail_value

NEW_EVENTS = {
    "rights_check.save", "rights_check.delete", "activity.create", "activity.update", "activity.delete",
    "email_suggestion.analyze", "email_suggestion.confirm", "email_suggestion.dismiss", "insight_settings.update",
    "admin.product_metrics_view", "admin.data_view",
}


def test_every_contract_audit_event_exists_and_is_unique() -> None:
    values = [v for k, v in vars(AuditEvent).items() if not k.startswith("_")]
    assert NEW_EVENTS <= set(values)
    assert len(values) == len(set(values))


@pytest.mark.parametrize("key", ["excerpt", "email_text", "email_body", "subject", "note", "body"])
def test_text_bearing_audit_detail_keys_are_redacted(key) -> None:
    assert safe_detail_value(key, "private words from an email") == "[REDACTED]"


@pytest.mark.parametrize("key", ["stage", "model_version", "count", "application_id"])
def test_identifier_keys_survive(key) -> None:
    assert safe_detail_value(key, "REJECTED") == "REJECTED"


@pytest.mark.parametrize(
    "preset,limit",
    [
        (presets.limit_rights_evaluate, 30), (presets.limit_email_analyze, 30), (presets.limit_insights_me, 60),
        (presets.limit_benchmarks, 120),
    ],
)
def test_user_presets_return_429_after_their_ceiling_and_are_per_user(preset, limit) -> None:
    for _ in range(limit):
        preset(1)
    with pytest.raises(HTTPException) as caught:
        preset(1)
    assert caught.value.status_code == 429
    preset(2)  # another user is unaffected


def test_public_insights_limit_is_per_address() -> None:
    for _ in range(60):
        presets.limit_public_insights("203.0.113.9")
    with pytest.raises(HTTPException) as caught:
        presets.limit_public_insights("203.0.113.9")
    assert caught.value.status_code == 429
    presets.limit_public_insights("203.0.113.10")


def test_email_analyze_also_has_a_daily_ceiling() -> None:
    for _ in range(5):
        for _ in range(30):
            try:
                presets.limit_email_analyze(7)
            except HTTPException:
                break
    with pytest.raises(HTTPException):
        presets.limit_email_analyze(7)
