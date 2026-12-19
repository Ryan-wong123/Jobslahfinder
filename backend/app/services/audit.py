from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.rate_limit import get_client_ip
from app.models.audit import AuditLog
from app.models.enums import AuditOutcome
from app.security.text import sanitize_text


class AuditEvent:
    """Event names introduced by the Job Search Companion (contracts/api.md). Details never carry content."""

    AUTHZ_DENIED = "authz.denied"
    AI_CONSENT_GRANT = "ai_consent.grant"
    AI_CONSENT_WITHDRAW = "ai_consent.withdraw"
    APPLICATION_CREATE = "application.create"
    APPLICATION_UPDATE = "application.update"
    APPLICATION_STATUS_CHANGE = "application.status_change"
    APPLICATION_DELETE = "application.delete"
    APPLICATION_NOTE_ADD = "application.note_add"
    APPLICATION_DUPLICATE_BLOCKED = "application.duplicate_blocked"
    FIT_CHECK_RUN = "fit_check.run"
    FIT_CHECK_RANK = "fit_check.rank"
    DRAFT_GENERATE = "draft.generate"
    DRAFT_EDIT = "draft.edit"
    DRAFT_DELETE = "draft.delete"
    INTERVIEW_PREP_GENERATE = "interview_prep.generate"
    INTERVIEW_PREP_FEEDBACK = "interview_prep.feedback"
    INTERVIEW_PREP_DELETE = "interview_prep.delete"
    ROUTINE_GOAL_SET = "routine.goal_set"
    CHECKIN_CREATE = "checkin.create"
    CHECKIN_DELETE = "checkin.delete"
    ADMIN_GUIDANCE_UPDATE = "admin.guidance_update"
    ACCOUNT_EXPORT = "account.export"
    ACCOUNT_INACTIVITY_WARNED = "account.inactivity_warned"
    ACCOUNT_INACTIVITY_DELETED = "account.inactivity_deleted"
    # Re-entry companion (contracts/api.md "New audit events"). Details carry identifiers, stages and counts only, never text.
    RIGHTS_CHECK_SAVE = "rights_check.save"
    RIGHTS_CHECK_DELETE = "rights_check.delete"
    ACTIVITY_CREATE = "activity.create"
    ACTIVITY_UPDATE = "activity.update"
    ACTIVITY_DELETE = "activity.delete"
    EMAIL_SUGGESTION_ANALYZE = "email_suggestion.analyze"
    EMAIL_SUGGESTION_CONFIRM = "email_suggestion.confirm"
    EMAIL_SUGGESTION_DISMISS = "email_suggestion.dismiss"
    INSIGHT_SETTINGS_UPDATE = "insight_settings.update"
    ADMIN_PRODUCT_METRICS_VIEW = "admin.product_metrics_view"
    ADMIN_DATA_VIEW = "admin.data_view"


SENSITIVE_DETAIL_KEYS = {
    "api_key",
    "authorization",
    "cover_letter",
    "cover_letter_text",
    "edited_cover_letter",
    "edited_text",
    "extracted_text",
    "full_resume_text",
    "generated_cover_letter",
    "password",
    "password_hash",
    "private_key",
    "prompt",
    "full_prompt",
    "raw_prompt",
    "ai_prompt",
    "raw_resume_text",
    "resume_content",
    "resume_text",
    "current_password",
    "generated_text",
    "posting_text",
    "answer_text",
    "feedback_text",
    "negotiation_notes",
    "note",
    "notes",
    "body",
    "excerpt",
    "email_text",
    "email_body",
    "subject",
    "new_password",
    "secret",
    "reset_token",
    "session_token",
    "token",
}
MAX_AUDIT_DETAIL_TEXT_LENGTH = 4096
MAX_AUDIT_USER_AGENT_LENGTH = 1024
MAX_AUDIT_DETAIL_KEY_LENGTH = 128
MAX_AUDIT_DETAIL_CONTAINER_ITEMS = 50
MAX_AUDIT_DETAIL_DEPTH = 6
AUDIT_DETAIL_TRUNCATED_MARKER = "[TRUNCATED]"


def is_sensitive_detail_key(key: str) -> bool:
    normalized = key.lower()
    return normalized in SENSITIVE_DETAIL_KEYS or any(
        marker in normalized
        for marker in ("api_key", "apikey", "password", "private_key", "prompt", "secret", "token")
    )


def safe_detail_key(key: Any) -> str:
    cleaned = sanitize_text(
        key,
        field_name="audit detail key",
        max_length=MAX_AUDIT_DETAIL_KEY_LENGTH,
        empty_to_none=False,
        html_policy="allow",
        overflow="truncate",
        control_policy="strip",
        collapse_whitespace=False,
        allow_multiline=False,
    )
    return cleaned or "detail"


def safe_detail_value(key: str, value: Any, *, depth: int = 0) -> Any:
    if is_sensitive_detail_key(key):
        return "[REDACTED]"
    if depth >= MAX_AUDIT_DETAIL_DEPTH:
        return AUDIT_DETAIL_TRUNCATED_MARKER
    if isinstance(value, dict):
        return safe_details(value, depth=depth + 1)
    if isinstance(value, list):
        safe_items = [
            safe_detail_value("", item, depth=depth + 1)
            for item in value[:MAX_AUDIT_DETAIL_CONTAINER_ITEMS]
        ]
        if len(value) > MAX_AUDIT_DETAIL_CONTAINER_ITEMS:
            safe_items.append(AUDIT_DETAIL_TRUNCATED_MARKER)
        return safe_items
    if isinstance(value, str):
        return sanitize_text(
            value,
            field_name="audit detail",
            max_length=MAX_AUDIT_DETAIL_TEXT_LENGTH,
            empty_to_none=False,
            html_policy="allow",
            overflow="truncate",
            control_policy="strip",
            collapse_whitespace=False,
            allow_multiline=True,
        )
    return value


def safe_details(details: dict[str, Any] | None, *, depth: int = 0) -> dict[str, Any] | None:
    if details is None:
        return None
    safe: dict[str, Any] = {}
    omitted_count = 0
    for index, (key, value) in enumerate(details.items()):
        if index >= MAX_AUDIT_DETAIL_CONTAINER_ITEMS:
            omitted_count += 1
            continue
        original_key = str(key)
        safe[safe_detail_key(original_key)] = safe_detail_value(original_key, value, depth=depth)
    if omitted_count:
        safe[AUDIT_DETAIL_TRUNCATED_MARKER] = f"{omitted_count} omitted"
    return safe


def create_audit_log(
    db: Session,
    *,
    event_type: str,
    outcome: AuditOutcome,
    request: Request | None = None,
    user_id: int | None = None,
    target_type: str | None = None,
    target_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    user_agent = request.headers.get("user-agent") if request else None
    safe_user_agent = (
        sanitize_text(
            user_agent,
            field_name="user_agent",
            max_length=MAX_AUDIT_USER_AGENT_LENGTH,
            empty_to_none=True,
            html_policy="allow",
            overflow="truncate",
            control_policy="strip",
            collapse_whitespace=True,
            allow_multiline=False,
        )
        if user_agent
        else None
    )
    audit_log = AuditLog(
        user_id=user_id,
        event_type=event_type,
        target_type=target_type,
        target_id=target_id,
        ip_address=get_client_ip(request) if request else None,
        user_agent=safe_user_agent,
        outcome=outcome.value,
        details_json=safe_details(details),
    )
    db.add(audit_log)
    return audit_log
