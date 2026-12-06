"""Small helpers shared by the Phase 3 application tests (not collected as tests)."""
from sqlalchemy import select

from app.models import AuditLog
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
