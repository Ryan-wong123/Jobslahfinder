"""Companion rate-limit presets (T012, FR-028): limits come from settings and are per user."""
import pytest
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.rate_limit import AUTH_RATE_LIMITER
from app.security import rate_limit as presets


@pytest.fixture(autouse=True)
def clean_limiter():
    AUTH_RATE_LIMITER.clear()
    yield
    AUTH_RATE_LIMITER.clear()


def exhaust(call, user_id: int, allowed: int) -> None:
    for _ in range(allowed):
        call(user_id)
    with pytest.raises(HTTPException) as caught:
        call(user_id)
    assert caught.value.status_code == 429


def test_defaults_match_the_specification() -> None:
    settings = get_settings()
    assert settings.ai_rate_limit_per_hour == 20
    assert settings.ai_rate_limit_per_day == 100
    assert settings.application_create_rate_limit_per_hour == 60
    assert settings.check_in_rate_limit_per_day == 10
    assert settings.list_rate_limit_per_minute == 120
    assert settings.reminder_interval_minutes == 15


def test_ai_limit_is_20_per_hour_per_user() -> None:
    exhaust(presets.limit_ai_actions, 1, 20)
    presets.limit_ai_actions(2)  # another user is unaffected


def test_ai_daily_limit_applies_across_hours(monkeypatch) -> None:
    settings = get_settings().model_copy(update={"ai_rate_limit_per_hour": 1000, "ai_rate_limit_per_day": 100})
    for _ in range(100):
        presets.limit_ai_actions(7, settings)
    with pytest.raises(HTTPException) as caught:
        presets.limit_ai_actions(7, settings)
    assert caught.value.status_code == 429


def test_application_create_limit_is_60_per_hour() -> None:
    exhaust(presets.limit_application_create, 3, 60)


def test_check_in_limit_is_10_per_day() -> None:
    exhaust(presets.limit_check_in, 4, 10)


def test_list_limit_is_120_per_minute() -> None:
    exhaust(presets.limit_list, 5, 120)


def test_consent_change_limit() -> None:
    exhaust(presets.limit_consent_change, 6, 20)


def test_limits_are_independent_per_preset() -> None:
    exhaust(presets.limit_check_in, 8, 10)
    presets.limit_application_create(8)
    presets.limit_ai_actions(8)
