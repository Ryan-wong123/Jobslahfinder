"""Shared fixtures and helpers for Companion tests (SQLite, all tables, real HTTP stack, no network)."""
from collections.abc import Generator

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.rate_limit import AUTH_RATE_LIMITER
from app.main import app
from app.models import User, UserProfile
from app.models.enums import UserRole
from app.security.passwords import hash_password

USER_PASSWORD = "StrongPass123"
ADMIN_PASSWORD = "AdminPass123"


@pytest.fixture()
def companion_db() -> Generator[Session, None, None]:
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def companion_client(companion_db: Session) -> Generator[TestClient, None, None]:
    AUTH_RATE_LIMITER.clear()

    def override_get_db() -> Generator[Session, None, None]:
        yield companion_db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    AUTH_RATE_LIMITER.clear()


def make_user(db: Session, email: str, role: UserRole = UserRole.USER) -> User:
    user = User(
        email=email,
        password_hash=hash_password(ADMIN_PASSWORD if role == UserRole.ADMIN else USER_PASSWORD),
        role=role.value,
        is_active=True,
        failed_login_count=0,
    )
    user.profile = UserProfile()
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(client: TestClient, user: User) -> None:
    """Sign in through the real endpoints, including two-factor setup, so cookies and checks are genuine."""
    password = ADMIN_PASSWORD if user.role == UserRole.ADMIN.value else USER_PASSWORD
    response = client.post("/auth/login", json={"email": user.email, "password": password})
    assert response.status_code == 200
    if response.json().get("requires_2fa_setup"):
        setup = client.get("/auth/2fa/setup")
        assert setup.status_code == 200
        confirm = client.post("/auth/2fa/confirm", json={"code": pyotp.TOTP(setup.json()["secret"]).now()})
        assert confirm.status_code == 200
