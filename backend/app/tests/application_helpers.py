"""Small helpers shared by the Phase 3 application tests (not collected as tests)."""
from datetime import UTC, datetime

from sqlalchemy import select

from app.models import AuditLog, Resume, ResumeExtraction
from app.tests.companion_support import login, make_user


def signed_in(db, client, email="owner@example.com"):
    user = make_user(db, email)
    login(client, user)
    return user


def add(client, **overrides):
    body = {"title": "Backend Engineer", "company": "Acme Pte Ltd", **overrides}
    return client.post("/applications", json=body)


def audit_events(db, event_type):
    return list(db.scalars(select(AuditLog).where(AuditLog.event_type == event_type).order_by(AuditLog.id)))


def add_profile(db, user, skills, *, status="COMPLETED", upload="STORED", years=3.0):
    resume = Resume(
        user_id=user.id, original_filename="cv.pdf", stored_filename=f"{user.id}-{len(skills)}-{status}.pdf",
        file_path="/nonexistent", file_hash="h" * 64, mime_type="application/pdf", file_size_bytes=10,
        upload_status=upload,
    )
    db.add(resume)
    db.flush()
    db.add(ResumeExtraction(
        resume_id=resume.id, skills_json={"items": skills}, experience_json={"items": []},
        education_json={"items": []}, years_experience=years, processing_status=status,
        processed_at=datetime.now(UTC),
    ))
    db.commit()
    return resume


def consent(client):
    assert client.put("/me/ai-consent", json={"consent": True, "notice_version": "1.0"}).status_code == 200
