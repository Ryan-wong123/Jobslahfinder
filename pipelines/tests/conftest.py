"""Shared fixtures. The database tests need a reachable PostgreSQL (CI provides one through DATABASE_URL); without one they are
skipped, never faked. Each test gets a throw-away database, so nothing leaks between tests or into a real database."""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa

from pipelines.config import load_registry
from pipelines.contracts import load_contracts

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_NAMES = {
    "mom_resident_occupational_wages_2025": "resident_occupational_wages_2025.csv",
    "mom_reentry_6m_quarterly_overall": "reentry_6m_quarterly_overall.csv",
    "mom_reentry_12m_quarterly_overall": "reentry_12m_quarterly_overall.csv",
    "mom_reentry_6m_quarterly_by_age": "reentry_6m_quarterly_by_age.csv",
    "mom_reentry_6m_quarterly_by_occupation": "reentry_6m_quarterly_by_occupation.csv",
    "mom_job_vacancy_to_unemployed_ratio_quarterly": "job_vacancy_to_unemployed_ratio_quarterly.csv",
}


@pytest.fixture(scope="session")
def registry():
    return load_registry()


@pytest.fixture(scope="session")
def contracts():
    return load_contracts()


def _admin_url() -> str:
    url = os.environ.get("PIPELINE_TEST_ADMIN_URL") or os.environ.get("DATABASE_URL") or ""
    if not url.startswith("postgresql"):
        pytest.skip("no PostgreSQL URL (set PIPELINE_TEST_ADMIN_URL or DATABASE_URL)")
    return url


@pytest.fixture()
def engine():
    """A fresh empty database on the server named by the admin URL, dropped afterwards."""
    admin_url = sa.engine.make_url(_admin_url())
    admin = sa.create_engine(admin_url, isolation_level="AUTOCOMMIT", poolclass=sa.pool.NullPool)
    try:
        with admin.connect() as conn:
            conn.execute(sa.text("select 1"))
    except sa.exc.SQLAlchemyError:
        pytest.skip("PostgreSQL is not reachable; pipeline database tests not run")
    name = f"pipeline_test_{uuid.uuid4().hex[:12]}"
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    test_engine = sa.create_engine(admin_url.set(database=name), poolclass=sa.pool.NullPool)
    try:
        yield test_engine
    finally:
        test_engine.dispose()
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture()
def fixture_dir(tmp_path):
    """A writable copy of the real fixtures, named by source key, so tests can corrupt copies freely."""
    for key, name in FIXTURE_NAMES.items():
        (tmp_path / f"{key}.csv").write_bytes((FIXTURES / name).read_bytes())
    return tmp_path
