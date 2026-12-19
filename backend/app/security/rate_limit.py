"""Companion rate-limit presets built on the existing Redis limiter (research R-12, FR-028).

The limits come from settings so they can be tuned without code changes. Counters are keyed per user, so one
user's activity never consumes another user's allowance. Every function raises ``HTTPException`` (429, or 503 when
Redis is down, never silently allowing the request) and returns ``None`` otherwise.
"""
from app.core.config import Settings, get_settings
from app.core.rate_limit import check_rate_limit

HOUR = 3600
DAY = 86400
MINUTE = 60


def limit_ai_actions(user_id: int, settings: Settings | None = None) -> None:
    """At most ``AI_RATE_LIMIT_PER_HOUR`` per hour and ``AI_RATE_LIMIT_PER_DAY`` per day per user (FR-028)."""
    settings = settings or get_settings()
    check_rate_limit(f"companion:ai:hour:user:{user_id}", settings.ai_rate_limit_per_hour, HOUR, settings)
    check_rate_limit(f"companion:ai:day:user:{user_id}", settings.ai_rate_limit_per_day, DAY, settings)


def limit_application_create(user_id: int, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    check_rate_limit(
        f"companion:application-create:user:{user_id}", settings.application_create_rate_limit_per_hour, HOUR, settings
    )


def limit_check_in(user_id: int, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    check_rate_limit(f"companion:check-in:user:{user_id}", settings.check_in_rate_limit_per_day, DAY, settings)


def limit_list(user_id: int, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    check_rate_limit(f"companion:list:user:{user_id}", settings.list_rate_limit_per_minute, MINUTE, settings)


def limit_consent_change(user_id: int, settings: Settings | None = None) -> None:
    """Consent changes are cheap but audited; keep a small ceiling so the audit log cannot be flooded."""
    check_rate_limit(f"companion:consent:user:{user_id}", 20, HOUR, settings)


def limit_rights_evaluate(user_id: int, settings: Settings | None = None) -> None:
    """Rights Check calculations: 30 per hour per user (contracts/api.md)."""
    check_rate_limit(f"reentry:rights-evaluate:user:{user_id}", 30, HOUR, settings)


def limit_email_analyze(user_id: int, settings: Settings | None = None) -> None:
    """Email analysis: 30 per hour and 150 per day per user (contracts/api.md, FR-069)."""
    check_rate_limit(f"reentry:email-analyze:hour:user:{user_id}", 30, HOUR, settings)
    check_rate_limit(f"reentry:email-analyze:day:user:{user_id}", 150, DAY, settings)


def limit_insights_me(user_id: int, settings: Settings | None = None) -> None:
    check_rate_limit(f"reentry:insights-me:user:{user_id}", 60, HOUR, settings)


def limit_benchmarks(user_id: int, settings: Settings | None = None) -> None:
    check_rate_limit(f"reentry:benchmarks:user:{user_id}", 120, HOUR, settings)


def limit_public_insights(client_ip: str, settings: Settings | None = None) -> None:
    """Public labour-market routes: 60 per minute per client address (contracts/api.md)."""
    check_rate_limit(f"reentry:public-insights:ip:{client_ip}", 60, MINUTE, settings)


__all__ = [
    "limit_ai_actions",
    "limit_benchmarks",
    "limit_email_analyze",
    "limit_insights_me",
    "limit_public_insights",
    "limit_rights_evaluate",
    "limit_application_create",
    "limit_check_in",
    "limit_consent_change",
    "limit_list",
]


def limit_redflags(user_id: int, settings: Settings | None = None) -> None:
    """Posting warning-sign checks: 60 per hour per user (contracts/api.md)."""
    check_rate_limit(f"reentry:redflags:user:{user_id}", 60, HOUR, settings)
