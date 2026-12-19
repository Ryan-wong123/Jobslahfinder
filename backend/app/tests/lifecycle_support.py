"""Helpers shared by the Phase 12 tests: give a user data in every user-owned table (not collected as tests)."""
import hashlib
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import func, select

from app.models import (
    ActivityLogEntry, Application, ApplicationEvent, ApplicationStatusEvent, AuditLog, CheckIn, Draft, EmailSuggestion,
    FitCheck, InsightSettings, InterviewPrep, JobRoleRoadmap, PracticeAnswer, Resume, ResumeExtraction, RightsCheck,
    UserAiConsent, WeeklyGoal,
)

SECRET = "SENTINEL-private-text-7f3a"  # appears in every content field; must never leak where it should not

USER_TABLES = {
    "applications": Application, "application_events": ApplicationEvent, "fit_checks": FitCheck, "drafts": Draft,
    "interview_preps": InterviewPrep, "weekly_goals": WeeklyGoal, "check_ins": CheckIn,
    "user_ai_consents": UserAiConsent, "job_role_roadmaps": JobRoleRoadmap, "resumes": Resume,
    "application_status_events": ApplicationStatusEvent, "rights_checks": RightsCheck,
    "activity_log_entries": ActivityLogEntry, "email_suggestions": EmailSuggestion, "insight_settings": InsightSettings,
}


def populate(db, user, upload_dir: Path, tag: str = "a") -> None:
    """One row (at least) in every user-owned table, with sentinel text in each content field."""
    application = Application(
        user_id=user.id, title=f"Role {tag}", company="Acme", status="APPLIED", posting_text=f"{SECRET} posting",
        dedupe_key=hashlib.sha256(f"acme|role {tag}|{user.id}".encode()).hexdigest(), applied_on=datetime.now(UTC).date(),
    )
    db.add(application)
    db.flush()
    db.add(ApplicationEvent(application_id=application.id, user_id=user.id, kind="NOTE", body=f"{SECRET} note"))
    db.add(FitCheck(application_id=application.id, user_id=user.id, matched_skills=["python"], missing_skills=["sql"], match_ratio=0.5,
                    suggestions=[f"{SECRET} suggestion"], ai_used=True))
    db.add(Draft(application_id=application.id, user_id=user.id, kind="COVER_LETTER", generated_text=f"{SECRET} letter"))
    prep = InterviewPrep(application_id=application.id, user_id=user.id, questions=[{"id": 1, "text": f"{SECRET} question"}],
                         negotiation_notes=f"{SECRET} notes")
    db.add(prep)
    db.flush()
    db.add(PracticeAnswer(prep_id=prep.id, user_id=user.id, question_id=1, answer_text=f"{SECRET} answer", feedback_text="fb"))
    db.add(WeeklyGoal(user_id=user.id, target_per_week=3))
    db.add(CheckIn(user_id=user.id, rating=3, note=f"{SECRET} checkin"))
    db.add(UserAiConsent(user_id=user.id, notice_version="1.0", consented_at=datetime.now(UTC)))
    db.add(JobRoleRoadmap(user_id=user.id, target_role="Engineer", target_level="MID", timeline_months=6,
                          roadmap_json={"steps": []}, notes=f"{SECRET} roadmap"))
    db.add(ApplicationStatusEvent(user_id=user.id, application_id=application.id, from_status=None, to_status="APPLIED",
                                  source="MANUAL"))
    db.add(RightsCheck(user_id=user.id, years_of_service_months=72, monthly_salary_cents=500000,
                       contract_benefit_clause="NONE", company_size_band="GTE10", last_day_of_employment=datetime.now(UTC).date(),
                       tadm_deadline=datetime.now(UTC).date(), rules_version="2026-12-18"))
    db.add(ActivityLogEntry(user_id=user.id, activity_type="OTHER", occurred_on=datetime.now(UTC).date(),
                            note=f"{SECRET} activity", application_id=application.id))
    db.add(EmailSuggestion(user_id=user.id, content_hash=hashlib.sha256(f"email-{tag}-{user.id}".encode()).hexdigest(),
                           sender_domain="example.test", predicted_stage="REJECTED", confidence=0.9, model_version="t",
                           excerpt=f"{SECRET} excerpt", candidates=[], state="PENDING"))
    db.add(InsightSettings(user_id=user.id, no_reply_days=21))
    path = upload_dir / f"resume-{user.id}-{tag}.pdf"
    path.write_bytes(b"%PDF fake " + SECRET.encode())
    resume = Resume(user_id=user.id, original_filename="cv.pdf", stored_filename=path.name, file_path=str(path),
                    file_hash=("h" * 63) + tag[:1], mime_type="application/pdf", file_size_bytes=path.stat().st_size,
                    upload_status="STORED")
    db.add(resume)
    db.flush()
    db.add(ResumeExtraction(resume_id=resume.id, skills_json={"items": ["python"]}, experience_json={"items": []},
                            education_json={"items": []}, years_experience=2.0, processing_status="COMPLETED",
                            processed_at=datetime.now(UTC)))
    db.commit()


def count_rows(db, user_id: int) -> dict[str, int]:
    counts = {name: db.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))
              for name, model in USER_TABLES.items()}
    counts["practice_answers"] = db.scalar(select(func.count()).select_from(PracticeAnswer).where(PracticeAnswer.user_id == user_id))
    counts["extractions"] = db.scalar(
        select(func.count()).select_from(ResumeExtraction).join(Resume).where(Resume.user_id == user_id)
    )
    return counts


def audit_count(db, user_id: int) -> int:
    return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.user_id == user_id))
