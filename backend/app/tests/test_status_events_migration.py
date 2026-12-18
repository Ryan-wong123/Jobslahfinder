"""Migration 0014 / 0014a: new tables, constraints, per-user backfill counts, isolation, idempotent re-run (task T112).

Needs a reachable PostgreSQL (CI provides one through DATABASE_URL); without one the module is skipped, never faked.
Each test builds its own throw-away schema, so nothing leaks.
"""
from __future__ import annotations

import importlib.util
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

BACKEND = Path(__file__).resolve().parents[2]
MIGRATION_FILE = BACKEND / "alembic" / "versions" / "0014_reentry_additive.py"
NEW_TABLES = {
    "application_status_events", "insight_settings", "rights_checks", "activity_log_entries", "email_suggestions",
    "rule_records",
}
USER_OWNED = NEW_TABLES - {"rule_records"}
PLATFORM_SCHEMAS = ("lake_raw", "lake_staging", "analytics")


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0014_under_test", MIGRATION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _admin_engine():
    engine = sa.create_engine(os.environ["DATABASE_URL"], poolclass=sa.pool.NullPool)
    try:
        with engine.connect() as conn:
            if conn.dialect.name != "postgresql":
                pytest.skip("PostgreSQL required")
            conn.execute(sa.text("select 1"))
    except sa.exc.SQLAlchemyError:
        pytest.skip("PostgreSQL is not reachable; migration tests not run")
    return engine


@pytest.fixture()
def pg():
    """A connection on a fresh schema migrated to revision 0013, with the platform schemas cleaned afterwards."""
    engine = _admin_engine()
    schema = f"mig_{uuid.uuid4().hex[:12]}"
    with engine.begin() as conn:
        # Revision 0014a creates fixed-name schemas that a search_path cannot scope. Never touch a database that already
        # holds them (it may hold real pipeline data): skip instead of risking it.
        present = conn.execute(
            sa.text("select count(*) from information_schema.schemata where schema_name in :names").bindparams(
                sa.bindparam("names", expanding=True)
            ),
            {"names": list(PLATFORM_SCHEMAS)},
        ).scalar()
        if present:
            engine.dispose()
            pytest.skip("platform schemas already exist in this database; use a disposable database for migration tests")
        conn.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    scoped = sa.create_engine(
        os.environ["DATABASE_URL"], poolclass=sa.pool.NullPool, connect_args={"options": f"-csearch_path={schema}"}
    )
    conn = scoped.connect()
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, "0013_retire_aggregation")
    conn.commit()
    try:
        yield conn, cfg
    finally:
        conn.rollback()
        conn.close()
        scoped.dispose()
        with engine.begin() as admin:
            admin.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
            # Created by this test only (the fixture skipped if they existed), so removing them is safe.
            for name in PLATFORM_SCHEMAS:
                admin.execute(sa.text(f"DROP SCHEMA IF EXISTS {name} CASCADE"))
        engine.dispose()


def _insert(conn, table: str, **values) -> int:
    returning = "user_id" if table == "insight_settings" else "id"
    columns = ", ".join(values)
    params = ", ".join(f":{key}" for key in values)
    return conn.execute(
        sa.text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING {returning}"), values
    ).scalar()


def _count(conn, sql: str, **params) -> int:
    return conn.execute(sa.text(sql), params).scalar()


def _seed(conn) -> dict:
    ts = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
    users = {
        name: _insert(
            conn, "users", email=f"{name}@example.test", password_hash="x", role="USER", is_active=True,
            failed_login_count=0, totp_enabled=False,
        )
        for name in ("a", "b", "c")
    }
    def application(user, title, status):
        return _insert(
            conn, "applications", user_id=user, title=title, company="Acme", status=status,
            dedupe_key=uuid.uuid4().hex + uuid.uuid4().hex, created_at=ts, updated_at=ts,
        )
    apps = {
        "a1": application(users["a"], "Analyst", "SAVED"),
        "a2": application(users["a"], "Engineer", "APPLIED"),
        "a3": application(users["a"], "Designer", "REJECTED"),
        "b1": application(users["b"], "Analyst", "INTERVIEWING"),
    }
    conn.commit()
    return {"users": users, "apps": apps}


def _upgrade(conn, cfg, revision: str = "head") -> None:
    command.upgrade(cfg, revision)
    conn.commit()


def test_creates_every_new_table_without_touching_existing_rows(pg) -> None:
    conn, cfg = pg
    _seed(conn)
    before = {t: _count(conn, f"select count(*) from {t}") for t in ("users", "applications", "application_events")}
    _upgrade(conn, cfg, "0014_reentry_additive")
    assert NEW_TABLES <= set(sa.inspect(conn).get_table_names())
    assert {t: _count(conn, f"select count(*) from {t}") for t in before} == before


def test_backfill_counts_per_user_and_status_and_no_cross_user_rows(pg) -> None:
    conn, cfg = pg
    seeded = _seed(conn)
    users, apps = seeded["users"], seeded["apps"]
    _upgrade(conn, cfg, "0014_reentry_additive")

    def events(user_key):
        return _count(conn, "select count(*) from application_status_events where user_id = :u", u=users[user_key])

    assert events("a") == 3 and events("b") == 1 and events("c") == 0
    assert _count(conn, "select count(*) from application_status_events where source <> 'MIGRATION'") == 0
    assert _count(conn, "select count(*) from application_status_events where from_status is not null") == 0
    assert (
        _count(
            conn,
            "select count(*) from application_status_events e join applications a on a.id = e.application_id "
            "where a.user_id <> e.user_id or e.to_status <> a.status",
        )
        == 0
    )
    assert conn.execute(
        sa.text("select to_status from application_status_events where application_id = :a"), {"a": apps["a3"]}
    ).scalar() == "REJECTED"


def test_backfill_is_idempotent(pg) -> None:
    conn, cfg = pg
    _seed(conn)
    _upgrade(conn, cfg, "0014_reentry_additive")
    before = _count(conn, "select count(*) from application_status_events")
    conn.execute(sa.text(_load_migration().BACKFILL_SQL))
    conn.commit()
    assert _count(conn, "select count(*) from application_status_events") == before == 4


def test_downgrade_removes_only_new_objects_and_upgrade_restores(pg) -> None:
    conn, cfg = pg
    _seed(conn)
    _upgrade(conn, cfg)
    command.downgrade(cfg, "0013_retire_aggregation")
    conn.commit()
    tables = set(sa.inspect(conn).get_table_names())
    assert not (NEW_TABLES & tables)
    assert {"users", "applications", "application_events"} <= tables
    assert _count(conn, "select count(*) from applications") == 4
    _upgrade(conn, cfg)
    assert _count(conn, "select count(*) from application_status_events") == 4


def test_platform_schemas_and_metadata_tables_exist_and_hold_no_user_columns(pg) -> None:
    conn, cfg = pg
    _upgrade(conn, cfg)
    inspector = sa.inspect(conn)
    assert {"lake_raw", "lake_staging", "analytics"} <= set(inspector.get_schema_names())
    assert {"sources", "batches", "raw_rows", "pipeline_runs", "pipeline_check_results"} <= set(
        inspector.get_table_names(schema="lake_raw")
    )
    columns = {
        column["name"]
        for table in inspector.get_table_names(schema="lake_raw")
        for column in inspector.get_columns(table, schema="lake_raw")
    }
    assert "user_id" not in columns, "pipeline tables must carry no user reference"


def _reject(conn, table: str, row: dict) -> None:
    with pytest.raises(sa.exc.DBAPIError) as caught:
        _insert(conn, table, **row)
    conn.rollback()
    message = str(caught.value.orig).lower()
    assert "check constraint" in message or "violates" in message or "too long" in message, message


def test_constraints_reject_bad_values(pg) -> None:
    conn, cfg = pg
    seeded = _seed(conn)
    user, app = seeded["users"]["a"], seeded["apps"]["a1"]
    _upgrade(conn, cfg, "0014_reentry_additive")
    _reject(conn, "application_status_events", {"user_id": user, "application_id": app, "to_status": "BOGUS", "source": "MANUAL"})
    _reject(conn, "application_status_events", {"user_id": user, "application_id": app, "to_status": "APPLIED", "source": "ROBOT"})
    _reject(conn, "insight_settings", {"user_id": user, "no_reply_days": 3})
    base = {
        "user_id": user, "years_of_service_months": 72, "monthly_salary_cents": 500000, "company_size_band": "GTE10",
        "last_day_of_employment": "2026-12-01", "tadm_deadline": "2027-06-01", "rules_version": "t",
    }
    _reject(conn, "rights_checks", {**base, "contract_benefit_clause": "AMOUNT"})  # amount clause needs an amount
    _reject(conn, "rights_checks", {**base, "contract_benefit_clause": "NONE", "contract_benefit_cents": 100})
    _reject(conn, "rights_checks", {**base, "contract_benefit_clause": "NONE", "years_of_service_months": 721})
    _reject(conn, "activity_log_entries", {"user_id": user, "activity_type": "NOT_AN_ACTIVITY", "occurred_on": "2026-12-01"})
    _reject(conn, "activity_log_entries", {"user_id": user, "activity_type": "OTHER", "occurred_on": "2026-12-01", "note": "n" * 201})
    suggestion = {
        "user_id": user, "content_hash": "a" * 64, "predicted_stage": "REJECTED", "confidence": 0.9,
        "model_version": "t", "candidates": "[]", "state": "PENDING",
    }
    _reject(conn, "email_suggestions", {**suggestion, "candidates": '[1,2,3,4]'})
    _reject(conn, "email_suggestions", {**suggestion, "confidence": 1.5})
    _reject(conn, "email_suggestions", {**suggestion, "excerpt": "x" * 201})
    _insert(conn, "email_suggestions", **suggestion)
    conn.commit()
    _reject(conn, "email_suggestions", suggestion)  # same user and content hash twice
    _reject(
        conn, "rule_records",
        {"rule_key": "k", "kind": "CPF", "value_json": "{}", "source_url": "http://insecure.example.test",
         "verified_on": "2026-12-18", "verified_by": "t", "valid_from": "2026-01-01", "version": "1"},
    )
    _reject(
        conn, "rule_records",
        {"rule_key": "k", "kind": "CPF", "value_json": "{}", "source_url": "https://ok.example.test",
         "verified_on": "2026-12-18", "verified_by": "t", "valid_from": "2026-06-01", "valid_until": "2026-01-01", "version": "1"},
    )


def test_account_deletion_cascades_through_every_user_owned_new_table(pg) -> None:
    conn, cfg = pg
    seeded = _seed(conn)
    user, app = seeded["users"]["a"], seeded["apps"]["a1"]
    _upgrade(conn, cfg)
    _insert(conn, "insight_settings", user_id=user, no_reply_days=14)
    _insert(conn, "rights_checks", user_id=user, years_of_service_months=72, monthly_salary_cents=500000,
            contract_benefit_clause="NONE", company_size_band="GTE10", last_day_of_employment="2026-12-01",
            tadm_deadline="2027-06-01", rules_version="t")
    _insert(conn, "activity_log_entries", user_id=user, activity_type="OTHER", occurred_on="2026-12-01")
    _insert(conn, "email_suggestions", user_id=user, content_hash="b" * 64, predicted_stage="OTHER", confidence=0.5,
            model_version="t", candidates="[]", state="PENDING")
    conn.commit()
    conn.execute(sa.text("delete from users where id = :u"), {"u": user})
    conn.commit()
    for table in USER_OWNED:
        assert _count(conn, f"select count(*) from {table} where user_id = :u", u=user) == 0, table
    assert app  # silence unused warning; the application rows cascade too
