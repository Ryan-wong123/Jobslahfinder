from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.config import get_settings
from app.core.rate_limit import AUTH_RATE_LIMITER
from app.main import app
from app.models.account import PasswordResetToken, Session as UserSession, User, UserProfile
from app.models.audit import AuditLog
from app.models.enums import AuditOutcome, UserRole
from app.models.resume import Resume, ResumeExtraction
from app.security.passwords import hash_password
from app.security.tokens import hash_token
from app.services.audit import create_audit_log


USER_PASSWORD = "StrongPass123"
ADMIN_PASSWORD = "AdminPass123"


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    AUTH_RATE_LIMITER.clear()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    AUTH_RATE_LIMITER.clear()


def create_user(db_session: Session, *, email: str, role: UserRole = UserRole.USER) -> User:
    user = User(
        email=email,
        password_hash=hash_password(ADMIN_PASSWORD if role == UserRole.ADMIN else USER_PASSWORD),
        role=role.value,
        is_active=True,
        failed_login_count=0,
    )
    user.profile = UserProfile()
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login(client: TestClient, *, email: str, password: str) -> None:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    if response.json().get("requires_2fa_setup"):
        setup_response = client.get("/auth/2fa/setup")
        assert setup_response.status_code == 200
        code = pyotp.TOTP(setup_response.json()["secret"]).now()
        confirm_response = client.post("/auth/2fa/confirm", json={"code": code})
        assert confirm_response.status_code == 200


def assert_no_sensitive_fields(value: object) -> None:
    serialized = str(value)
    blocked = [
        "password_hash",
        "session_token_hash",
        "token_hash",
        "raw-resume-secret",
        "cover-letter-secret",
        "full-prompt-secret",
        "api-key-secret",
        "Traceback",
    ]
    for token in blocked:
        assert token not in serialized


@pytest.mark.parametrize(
    "method,path,json_body",
    [
        ("get", "/admin/users", None),
        ("get", "/admin/users/1", None),
        ("patch", "/admin/users/1", {"is_active": False}),
        ("get", "/admin/audit-logs", None),
        ("get", "/admin/health", None),
    ],
)
def test_admin_routes_reject_unauthenticated_requests(
    client: TestClient, method: str, path: str, json_body: dict | None
) -> None:
    response = getattr(client, method)(path, json=json_body) if json_body else getattr(client, method)(path)

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required."}


@pytest.mark.parametrize(
    "method,path,json_body",
    [
        ("get", "/admin/users", None),
        ("get", "/admin/users/1", None),
        ("patch", "/admin/users/1", {"is_active": False}),
        ("get", "/admin/audit-logs", None),
        ("get", "/admin/health", None),
    ],
)
def test_normal_user_cannot_access_admin_routes_and_denials_are_audited(
    client: TestClient, db_session: Session, method: str, path: str, json_body: dict | None
) -> None:
    user = create_user(db_session, email="user@example.com")
    login(client, email=user.email, password=USER_PASSWORD)

    response = getattr(client, method)(path, json=json_body) if json_body else getattr(client, method)(path)

    assert response.status_code == 403
    assert response.json() == {"detail": "Access denied."}
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "authorization.denied").order_by(AuditLog.id.desc())
    )
    assert audit is not None
    assert audit.user_id == user.id
    assert audit.target_type == "admin"
    assert audit.outcome == "DENIED"


def test_admin_can_list_users_with_safe_fields_only(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    db_session.add(
        UserSession(
            user_id=user.id,
            session_token_hash="stored-session-token-hash",
            expires_at=admin.created_at,
        )
    )
    db_session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash="stored-reset-token-hash",
            expires_at=admin.created_at,
        )
    )
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get("/admin/users?page=1&page_size=20")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert {"id", "email", "role", "is_active", "created_at", "last_login_at"} == set(body["items"][0])
    assert_no_sensitive_fields(body)


def test_admin_user_detail_returns_safe_metadata_counts(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    db_session.add(
        Resume(
            user_id=user.id,
            original_filename="resume.pdf",
            stored_filename="stored-detail.pdf",
            file_path="/protected/stored-detail.pdf",
            file_hash="detail-hash",
            mime_type="application/pdf",
            file_size_bytes=100,
            upload_status="STORED",
        )
    )
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get(f"/admin/users/{user.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == user.email
    assert body["resume_count"] == 1
    assert not {"saved_job_count", "recommendation_count", "cover_letter_count", "application_history_count"} & set(body)
    assert_no_sensitive_fields(body)


def test_admin_can_deactivate_and_reactivate_user_with_audit(
    client: TestClient, db_session: Session
) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    deactivate = client.patch(f"/admin/users/{user.id}", json={"is_active": False})
    reactivate = client.patch(f"/admin/users/{user.id}", json={"is_active": True})

    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False
    assert reactivate.status_code == 200
    assert reactivate.json()["is_active"] is True
    audits = db_session.scalars(select(AuditLog).where(AuditLog.event_type == "admin.user.update")).all()
    assert len(audits) == 2
    assert all(audit.user_id == admin.id for audit in audits)
    assert_no_sensitive_fields([audit.details_json for audit in audits])


def test_admin_cannot_deactivate_self_or_last_admin(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.patch(f"/admin/users/{admin.id}", json={"is_active": False})

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid admin update."}


def test_admin_can_list_audit_logs_with_safe_metadata_only(
    client: TestClient, db_session: Session
) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    resume = Resume(
        user_id=user.id,
        original_filename="resume.pdf",
        stored_filename="stored.pdf",
        file_path="/protected/stored.pdf",
        file_hash="hash",
        mime_type="application/pdf",
        file_size_bytes=100,
        upload_status="STORED",
    )
    db_session.add(resume)
    db_session.flush()
    db_session.add(
        ResumeExtraction(
            resume_id=resume.id,
            extracted_text="raw-resume-secret",
            processing_status="COMPLETED",
        )
    )
    create_audit_log(
        db_session,
        event_type="cover_letter.generate",
        outcome=AuditOutcome.SUCCESS,
        user_id=user.id,
        target_type="draft",
        target_id=1,
        details={
            "token": "raw-token-secret",
            "password_hash": user.password_hash,
            "prompt": "metadata only",
            "result": "draft_created",
        },
    )
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get("/admin/audit-logs?event_type=cover_letter.generate&outcome=SUCCESS")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["details_json"] == {"result": "draft_created"}
    assert_no_sensitive_fields(body)


def test_admin_audit_logs_exclude_risk_engine_admin_events(
    client: TestClient, db_session: Session
) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    app_log = AuditLog(
        event_type="admin.user.update",
        outcome=AuditOutcome.SUCCESS.value,
        user_id=admin.id,
        target_type="user",
        target_id=admin.id,
    )
    risk_log = AuditLog(
        event_type="risk_engine.config_update",
        outcome=AuditOutcome.SUCCESS.value,
        user_id=admin.id,
        target_type="risk_config",
    )
    risk_assessment_log = AuditLog(
        event_type="auth.risk_engine_assessment",
        outcome=AuditOutcome.SUCCESS.value,
        user_id=admin.id,
        target_type="user",
        target_id=admin.id,
    )
    db_session.add_all([app_log, risk_log, risk_assessment_log])
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get("/admin/audit-logs?event_type=admin.user.update")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert [item["event_type"] for item in body["items"]] == ["admin.user.update"]

    risk_response = client.get("/admin/audit-logs?event_type=risk_engine.config_update")
    assert risk_response.status_code == 200
    assert risk_response.json()["total"] == 0

    risk_assessment_response = client.get("/admin/audit-logs?event_type=auth.risk_engine_assessment")
    assert risk_assessment_response.status_code == 200
    assert risk_assessment_response.json()["total"] == 0


def test_admin_audit_log_date_filters(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    old_log = AuditLog(
        event_type="old.event",
        outcome=AuditOutcome.SUCCESS.value,
        created_at=datetime.now(UTC) - timedelta(days=3),
    )
    new_log = AuditLog(
        event_type="auth.logout",
        outcome=AuditOutcome.SUCCESS.value,
        created_at=datetime.now(UTC),
    )
    db_session.add_all([old_log, new_log])
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)
    created_from = (datetime.now(UTC) - timedelta(days=1)).isoformat()

    response = client.get("/admin/audit-logs", params={"created_from": created_from})

    assert response.status_code == 200
    body = response.json()
    event_types = {item["event_type"] for item in body["items"]}
    assert "auth.logout" in event_types
    assert "old.event" not in event_types


def test_admin_health_returns_safe_dependency_statuses(client: TestClient, db_session: Session) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get("/admin/health")

    assert response.status_code == 200
    body = response.json()
    assert body["database"]["status"] in {"ok", "unavailable"}
    assert body["redis"]["status"] in {"ok", "unavailable"}
    assert body["worker"]["status"] in {"ok", "unavailable"}
    assert_no_sensitive_fields(body)


def test_stale_admin_session_is_rejected_and_audited(client: TestClient, db_session: Session) -> None:
    settings = get_settings()
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    admin.totp_enabled = True
    admin.totp_confirmed_at = datetime.now(UTC)
    token = "stale-admin-session-token"
    db_session.add(
        UserSession(
            user_id=admin.id,
            session_token_hash=hash_token(token, settings.session_secret),
            created_at=datetime.now(UTC) - timedelta(minutes=settings.admin_session_max_age_minutes + 1),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    db_session.commit()
    client.cookies.set(settings.session_cookie_name, token)

    response = client.get("/admin/health")

    assert response.status_code == 401
    assert response.json() == {"detail": "Admin authentication required."}
    audit = db_session.scalar(select(AuditLog).where(AuditLog.event_type == "authorization.denied"))
    assert audit is not None
    assert audit.details_json == {"reason": "admin_recent_session_required"}


@pytest.mark.parametrize(
    "path",
    [
        "/admin/users?page=0",
        "/admin/audit-logs?user_id=-1",
        "/admin/audit-logs?created_from=2026-01-02T00:00:00Z&created_to=2026-01-01T00:00:00Z",
    ],
)
def test_admin_list_endpoint_pagination_and_filters_are_validated(
    client: TestClient, db_session: Session, path: str
) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.get(path)

    assert response.status_code == 422
    assert_no_sensitive_fields(response.json())


def test_admin_can_delete_user_and_erase_their_data(client: TestClient, db_session: Session) -> None:
    from app.models.application import Application
    from app.models.audit import AuditLog as AL
    from app.services.accounts import is_deleted_account

    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    user_id = user.id
    db_session.add(Application(user_id=user_id, company="Acme", title="Dev", status="SAVED", dedupe_key="a" * 64))
    db_session.add(AL(user_id=user_id, event_type="application.create", outcome=AuditOutcome.SUCCESS,
                      ip_address="1.2.3.4", details_json={"x": 1}))
    db_session.commit()
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    response = client.delete(f"/admin/users/{user_id}")

    assert response.status_code == 204
    db_session.expire_all()
    erased = db_session.get(User, user_id)
    assert is_deleted_account(erased) and erased.is_active is False
    assert db_session.scalars(select(Application).where(Application.user_id == user_id)).all() == []
    row = db_session.scalars(select(AL).where(AL.user_id == user_id, AL.event_type == "application.create")).one()
    assert row.ip_address is None and row.details_json is None
    own = db_session.scalars(select(AL).where(AL.user_id == user_id, AL.event_type == "account.deletion")).one()
    assert own.subject_deleted_at is not None and own.details_json is None  # anchors the 12-month retention clock
    audit = db_session.scalars(select(AL).where(AL.event_type == "admin.user.delete")).one()
    assert audit.user_id == admin.id and audit.target_id == user_id
    assert "target@example.com" not in str(audit.details_json)
    # Erased accounts look like missing ones.
    assert client.delete(f"/admin/users/{user_id}").status_code == 404


def test_admin_cannot_delete_self_other_admin_or_unknown_and_user_cannot_delete(
    client: TestClient, db_session: Session
) -> None:
    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    other_admin = create_user(db_session, email="admin2@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    login(client, email=admin.email, password=ADMIN_PASSWORD)

    assert client.delete(f"/admin/users/{admin.id}").status_code == 400
    assert client.delete(f"/admin/users/{other_admin.id}").status_code == 400
    assert client.delete("/admin/users/999999").status_code == 404
    assert client.delete("/admin/users/0").status_code == 422

    client.post("/auth/logout")
    login(client, email=user.email, password=USER_PASSWORD)
    assert client.delete(f"/admin/users/{other_admin.id}").status_code == 403


def test_unauthenticated_admin_delete_is_rejected(client: TestClient) -> None:
    assert client.delete("/admin/users/1").status_code in {401, 403}


def test_admin_cannot_reactivate_or_change_an_erased_account(client: TestClient, db_session: Session) -> None:
    from app.services.accounts import is_deleted_account

    admin = create_user(db_session, email="admin@example.com", role=UserRole.ADMIN)
    user = create_user(db_session, email="target@example.com")
    login(client, email=admin.email, password=ADMIN_PASSWORD)
    assert client.delete(f"/admin/users/{user.id}").status_code == 204

    for payload in ({"is_active": True}, {"is_active": False}):
        assert client.patch(f"/admin/users/{user.id}", json=payload).status_code == 404
    db_session.expire_all()
    erased = db_session.get(User, user.id)
    assert is_deleted_account(erased) and erased.is_active is False  # still removable by the retention job
