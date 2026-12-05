"""Companion settings (T003): safe defaults and range validation."""
import pytest

from app.core.config import Settings

BASE = {
    "DATABASE_URL": "postgresql+psycopg://test_user:test_password@localhost:5432/test_db",
    "REDIS_URL": "redis://localhost:6379/15",
    "SESSION_SECRET": "test_session_secret_value_at_least_32_chars",
    "PASSWORD_RESET_SECRET": "test_reset_secret_value_at_least_32_chars",
    "UPLOAD_DIR": "/tmp/jobapp-test-uploads",
    "APP_ENV": "test",
}


def build(**overrides) -> Settings:
    return Settings(_env_file=None, **{**BASE, **overrides})


def test_defaults() -> None:
    settings = build()
    assert settings.ai_provider == "gemini"
    assert settings.ai_max_posting_chars == 20000
    assert settings.ai_max_profile_chars == 4000
    assert settings.ai_max_answer_chars == 4000
    assert settings.ai_rate_limit_per_hour == 20 and settings.ai_rate_limit_per_day == 100


@pytest.mark.parametrize(
    "name,value",
    [
        ("AI_PROVIDER", "openai"),
        ("AI_MAX_OUTPUT_TOKENS", "10"),
        ("AI_MAX_OUTPUT_TOKENS", "99999"),
        ("AI_TIMEOUT_SECONDS", "0"),
        ("AI_MAX_POSTING_CHARS", "20001"),
        ("AI_MAX_PROFILE_CHARS", "4001"),
        ("AI_MAX_ANSWER_CHARS", "4001"),
        ("AI_RATE_LIMIT_PER_HOUR", "0"),
        ("AI_RATE_LIMIT_PER_DAY", "0"),
        ("APPLICATION_CREATE_RATE_LIMIT_PER_HOUR", "0"),
        ("CHECK_IN_RATE_LIMIT_PER_DAY", "101"),
        ("LIST_RATE_LIMIT_PER_MINUTE", "1"),
        ("REMINDER_INTERVAL_MINUTES", "0"),
        ("REMINDER_INTERVAL_MINUTES", "1441"),
    ],
)
def test_rejects_out_of_range_values(name: str, value: str) -> None:
    with pytest.raises(ValueError):
        build(**{name: value})


def test_production_requires_a_provider_key_for_the_ai_gateway() -> None:
    production = {
        "APP_ENV": "production",
        "DATA_ENCRYPTION_SECRET": "d" * 40,
        "AUTH_REDIS_URL": "redis://localhost:6379/14",
        "FRONTEND_BASE_URL": "https://jobs.realdomain.test",
        "SMTP_HOST": "smtp.realdomain.test",
        "SMTP_FROM_EMAIL": "noreply@realdomain.test",
        "SESSION_SECRET": "s" * 40,
        "PASSWORD_RESET_SECRET": "p" * 40,
        "RESUME_EXTRACTION_PROVIDER": "local",
        "COVER_LETTER_GENERATION_PROVIDER": "local",
    }
    with pytest.raises(ValueError):
        build(**production)
    assert build(**production, AI_PROVIDER="local").ai_provider == "local"
    assert build(**production, GEMINI_API_KEY="k" * 20).ai_provider == "gemini"
