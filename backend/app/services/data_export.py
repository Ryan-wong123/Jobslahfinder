"""Build the "download my data" ZIP for one user (FR-039, research R-15).

Only explicitly listed columns are exported, so password hashes, tokens, internal file paths and other users' rows
can never appear by accident. Everything is selected by ``user_id`` (or through the user's own resumes).
"""
import json
import tempfile
import zipfile
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path, PurePosixPath
from typing import IO, Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ActivityLogEntry, Application, ApplicationEvent, ApplicationStatusEvent, CheckIn, Draft, EmailSuggestion, FitCheck,
    InsightSettings, InterviewPrep, JobRoleRoadmap, PracticeAnswer, Resume, ResumeExtraction, RightsCheck, User,
    UserAiConsent, UserProfile, WeeklyGoal,
)

CHUNK = 64 * 1024
SPOOL_LIMIT = 2 * 1024 * 1024

COLUMNS: dict[type, tuple[str, ...]] = {
    User: ("email", "role", "created_at", "last_login_at"),
    UserProfile: ("full_name", "phone", "location", "summary", "skills_json"),
    Resume: ("id", "original_filename", "mime_type", "file_size_bytes", "uploaded_at"),
    ResumeExtraction: ("resume_id", "extracted_text", "skills_json", "experience_json", "education_json",
                       "years_experience", "processed_at"),
    Application: ("id", "title", "company", "link_url", "posting_text", "location", "salary_text", "source_label",
                  "status", "applied_on", "interview_at", "follow_up_at", "created_at", "updated_at"),
    ApplicationEvent: ("id", "application_id", "kind", "body", "from_status", "to_status", "created_at"),
    FitCheck: ("id", "application_id", "matched_skills", "missing_skills", "match_ratio", "suggestions", "ai_used",
               "created_at"),
    Draft: ("id", "application_id", "kind", "prompt_label", "generated_text", "edited_text", "created_at", "updated_at"),
    InterviewPrep: ("id", "application_id", "questions", "negotiation_notes", "created_at", "updated_at"),
    PracticeAnswer: ("id", "prep_id", "question_id", "answer_text", "feedback_text", "created_at"),
    WeeklyGoal: ("target_per_week", "nudges_enabled", "email_reminders_enabled", "week_starts_on"),
    CheckIn: ("id", "rating", "note", "created_at"),
    UserAiConsent: ("notice_version", "consented_at", "withdrawn_at"),
    JobRoleRoadmap: ("id", "target_role", "target_level", "timeline_months", "roadmap_json", "notes", "created_at"),
    # Re-entry companion (FR-039 amended). Email suggestions export the stored excerpt only: raw email text is never kept.
    ApplicationStatusEvent: ("id", "application_id", "from_status", "to_status", "occurred_at", "source"),
    RightsCheck: ("id", "years_of_service_months", "monthly_salary_cents", "pre_cut_monthly_salary_cents",
                  "offered_benefit_cents", "contract_benefit_clause",
                  "contract_benefit_cents", "company_size_band", "last_day_of_employment", "tadm_deadline", "rules_version",
                  "remind_enabled", "created_at"),
    ActivityLogEntry: ("id", "activity_type", "occurred_on", "note", "application_id", "created_at"),
    EmailSuggestion: ("id", "sender_domain", "received_on", "predicted_stage", "confidence", "model_version", "excerpt",
                      "candidates", "state", "confirmed_application_id", "dismiss_reason", "created_at", "decided_at"),
    InsightSettings: ("no_reply_days",),
}


def _plain(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _row(model: type, obj: Any) -> dict[str, Any]:
    return {name: _plain(getattr(obj, name, None)) for name in COLUMNS[model]}


def _rows(db: Session, model: type, *where: Any) -> list[dict[str, Any]]:
    order = getattr(model, "id", None)
    query = select(model).where(*where)
    if order is not None:
        query = query.order_by(order)
    return [_row(model, obj) for obj in db.scalars(query).all()]


def collect_user_data(db: Session, user: User) -> dict[str, Any]:
    uid = user.id
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == uid))
    resume_ids = list(db.scalars(select(Resume.id).where(Resume.user_id == uid)).all())
    return {
        "account": _row(User, user),
        "profile": _row(UserProfile, profile) if profile else None,
        "resumes": _rows(db, Resume, Resume.user_id == uid),
        "resume_extractions": _rows(db, ResumeExtraction, ResumeExtraction.resume_id.in_(resume_ids)) if resume_ids else [],
        "applications": _rows(db, Application, Application.user_id == uid),
        "application_events": _rows(db, ApplicationEvent, ApplicationEvent.user_id == uid),
        "fit_checks": _rows(db, FitCheck, FitCheck.user_id == uid),
        "drafts": _rows(db, Draft, Draft.user_id == uid),
        "interview_preps": _rows(db, InterviewPrep, InterviewPrep.user_id == uid),
        "practice_answers": _rows(db, PracticeAnswer, PracticeAnswer.user_id == uid),
        "weekly_goal": next(iter(_rows(db, WeeklyGoal, WeeklyGoal.user_id == uid)), None),
        "check_ins": _rows(db, CheckIn, CheckIn.user_id == uid),
        "ai_consent": next(iter(_rows(db, UserAiConsent, UserAiConsent.user_id == uid)), None),
        "roadmaps": _rows(db, JobRoleRoadmap, JobRoleRoadmap.user_id == uid),
        "application_status_events": _rows(db, ApplicationStatusEvent, ApplicationStatusEvent.user_id == uid),
        "rights_checks": _rows(db, RightsCheck, RightsCheck.user_id == uid),
        "activity_log_entries": _rows(db, ActivityLogEntry, ActivityLogEntry.user_id == uid),
        "email_suggestions": _rows(db, EmailSuggestion, EmailSuggestion.user_id == uid),
        "insight_settings": next(iter(_rows(db, InsightSettings, InsightSettings.user_id == uid)), None),
    }


def _safe_name(name: str) -> str:
    base = PurePosixPath(name.replace("\\", "/")).name.strip().lstrip(".")
    cleaned = "".join(c if c.isalnum() or c in "._- " else "_" for c in base)
    return cleaned[:100] or "resume"


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def build_export(db: Session, user: User, upload_dir: Path) -> IO[bytes]:
    """Return a rewound temporary file holding the ZIP (kept off memory above ``SPOOL_LIMIT``). Caller closes it."""
    data = collect_user_data(db, user)
    buffer = tempfile.SpooledTemporaryFile(max_size=SPOOL_LIMIT)  # noqa: SIM115 - closed by stream_and_close
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.json", json.dumps(data, indent=2, ensure_ascii=False))
        for resume in db.scalars(select(Resume).where(Resume.user_id == user.id).order_by(Resume.id)).all():
            path = Path(resume.file_path)
            if _inside(path, upload_dir) and path.is_file():  # never read outside the upload directory
                archive.write(path, f"resumes/{resume.id}-{_safe_name(resume.original_filename)}")
    buffer.seek(0)
    return buffer


def stream_and_close(buffer: IO[bytes]) -> Iterator[bytes]:
    try:
        while chunk := buffer.read(CHUNK):
            yield chunk
    finally:
        buffer.close()
