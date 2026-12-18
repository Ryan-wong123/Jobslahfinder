"""Migration 0013: drops exactly the retired aggregation tables and enums, keeps everything else, refuses unsafe data.

Needs PostgreSQL (CI provides one through DATABASE_URL); skipped, never faked, without it. The fixtures and the legacy
seed are reused from the 0012 migration tests: each test builds its own throw-away schema at revision 0011.
"""
import importlib.util
import json

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.tests.test_migration_0012 import BACKEND, NEW_TABLES, _count, _insert, _seed_legacy, pg  # noqa: F401

PREVIOUS = "0012b_companion_audit_retention"
HEAD = "0013_retire_aggregation"
RETIRED = {
    "application_history", "recommendations", "saved_jobs", "cover_letters", "scraping_runs", "job_postings", "job_sources",
}
KEPT_OLD = {"users", "resumes", "resume_extractions", "job_role_roadmaps", "audit_logs", "user_profiles", "sessions"}
ENUMS = ("scraping_run_status", "job_status_example")


def _load_migration():
    path = BACKEND / "alembic" / "versions" / "0013_companion_retire_aggregation.py"
    spec = importlib.util.spec_from_file_location("migration_0013_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tables(conn) -> set[str]:
    return set(sa.inspect(conn).get_table_names())


def _enums(conn) -> set[str]:
    return set(conn.execute(sa.text(
        "select typname from pg_type where typtype = 'e' and typnamespace = current_schema()::regnamespace"
    )).scalars())


def _seed_kept_tables(conn, seeded: dict) -> None:
    """Rows in the tables 0013 must not touch: resumes, extractions, a roadmap and audit rows, per user."""
    for name, user_id in seeded["users"].items():
        resume_id = _insert(
            conn, "resumes", user_id=user_id, original_filename=f"{name}.pdf", stored_filename=f"{name}-stored.pdf",
            file_path=f"/protected/{name}.pdf", file_hash=f"hash-{name}", mime_type="application/pdf",
            file_size_bytes=10, upload_status="STORED",
        )
        _insert(conn, "resume_extractions", resume_id=resume_id, extracted_text=f"text {name}", processing_status="COMPLETED")
        _insert(conn, "job_role_roadmaps", user_id=user_id, target_role="Analyst", target_level="Mid", timeline_months=6,
                roadmap_json=json.dumps({"milestones": []}), status="ACTIVE")
        for _ in range(2 if name == "a" else 1):
            conn.execute(sa.text(
                "insert into audit_logs (user_id, event_type, outcome, created_at) values (:u, 'auth.login', 'SUCCESS', now())"
            ), {"u": user_id})
    conn.commit()


def _per_user(conn, tables: list[str]) -> dict:
    return {
        table: sorted(conn.execute(sa.text(f"select user_id, count(*) from {table} group by user_id order by user_id")).all())
        for table in tables
    }


def test_upgrade_drops_exactly_the_retired_tables_and_enums(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    for name in ENUMS:  # production has none today; prove they would be removed if present
        conn.execute(sa.text(f"create type {name} as enum ('A', 'B')"))
    conn.execute(sa.text("create type unrelated_status as enum ('X')"))
    conn.commit()
    command.upgrade(cfg, PREVIOUS)
    conn.commit()
    before = _tables(conn)
    assert RETIRED <= before
    command.upgrade(cfg, HEAD)
    conn.commit()
    after = _tables(conn)
    assert before - after == RETIRED, "exactly the retired tables are dropped"
    assert after - before == set()
    assert (NEW_TABLES | KEPT_OLD) <= after
    assert _enums(conn) == {"unrelated_status"}, "scraping_run_status and job_* enums go, other enums stay"


def test_kept_tables_and_companion_rows_survive_with_the_same_per_user_counts(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    _seed_kept_tables(conn, seeded)
    command.upgrade(cfg, PREVIOUS)
    conn.commit()
    tables = ["resumes", "resume_extractions", "job_role_roadmaps", "audit_logs", "applications", "application_events", "drafts"]
    before = _per_user(conn, [t for t in tables if t != "resume_extractions"])
    users_before = _count(conn, "select count(*) from users")
    extractions_before = _count(conn, "select count(*) from resume_extractions")
    assert _count(conn, "select count(*) from applications") == 6  # 5 for user A, 1 for user B (see the 0012 tests)
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert _per_user(conn, [t for t in tables if t != "resume_extractions"]) == before
    assert _count(conn, "select count(*) from users") == users_before == 3
    assert _count(conn, "select count(*) from resume_extractions") == extractions_before == 3


def test_refuses_and_drops_nothing_when_a_saved_job_has_no_application(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    command.upgrade(cfg, PREVIOUS)
    conn.execute(sa.text("delete from applications where user_id = :u and migrated_from_job_id = :j"),
                 {"u": seeded["users"]["b"], "j": seeded["jobs"]["shared"]})
    conn.commit()
    before = {t: _count(conn, f"select count(*) from {t}") for t in RETIRED}
    with pytest.raises(RuntimeError, match=r"1 saved job\(s\) without a migrated application") as caught:
        command.upgrade(cfg, HEAD)
    conn.rollback()
    message = str(caught.value)
    assert "@example" not in message and "Data Analyst" not in message, "counts only, no personal data"
    assert RETIRED <= _tables(conn)
    assert {t: _count(conn, f"select count(*) from {t}") for t in RETIRED} == before
    assert _count(conn, "select version_num = :v from alembic_version", v=PREVIOUS) == 1


def test_refuses_when_a_cover_letter_has_no_draft(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    command.upgrade(cfg, PREVIOUS)
    conn.execute(sa.text("delete from drafts where id = (select min(id) from drafts)"))
    conn.commit()
    with pytest.raises(RuntimeError, match=r"1 cover letter\(s\) without a migrated draft"):
        command.upgrade(cfg, HEAD)
    conn.rollback()
    assert RETIRED <= _tables(conn)


def test_refuses_when_a_cover_letter_has_no_application(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    command.upgrade(cfg, PREVIOUS)
    conn.execute(sa.text("delete from applications where user_id = :u and migrated_from_job_id = :j"),
                 {"u": seeded["users"]["a"], "j": seeded["jobs"]["letter_only"]})
    conn.commit()
    with pytest.raises(RuntimeError, match=r"1 cover letter\(s\) without a migrated application"):
        command.upgrade(cfg, HEAD)
    conn.rollback()
    assert RETIRED <= _tables(conn)


def test_empty_old_tables_pass_the_check(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert RETIRED.isdisjoint(_tables(conn))


def test_a_partly_finished_earlier_run_can_complete(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    command.upgrade(cfg, PREVIOUS)
    conn.execute(sa.text("drop table application_history"))
    conn.execute(sa.text("drop table recommendations"))
    conn.commit()
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert RETIRED.isdisjoint(_tables(conn))


def test_drop_step_is_safe_to_repeat(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    conn.commit()
    migration = _load_migration()
    with Operations.context(MigrationContext.configure(conn)):
        migration.safety_check(conn)
        migration.drop_retired_objects(conn)
    conn.commit()
    assert RETIRED.isdisjoint(_tables(conn))


def test_downgrade_is_a_documented_no_op(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    command.upgrade(cfg, HEAD)
    conn.commit()
    tables_before = _tables(conn)
    applications = _count(conn, "select count(*) from applications")
    command.downgrade(cfg, PREVIOUS)
    conn.commit()
    assert _tables(conn) == tables_before and RETIRED.isdisjoint(_tables(conn))
    assert _count(conn, "select count(*) from applications") == applications
    assert "restor" in (_load_migration().downgrade.__doc__ or "").lower()


def test_models_match_the_schema_after_the_retirement(pg) -> None:
    from app.models import Base

    conn, cfg = pg
    # The models now also describe the re-entry tables, so compare after revision 0014 (not 0014a: that one creates fixed-name
    # schemas, which this throw-away-schema fixture must not leave behind). This also proves 0014 matches its models exactly.
    command.upgrade(cfg, "0014_reentry_additive")
    conn.commit()
    assert RETIRED.isdisjoint(Base.metadata.tables), "the models for the retired tables are gone"
    diff = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    table_drift = [
        entry for item in diff for entry in (item if isinstance(item, list) else [item])
        if entry[0] in {"add_table", "remove_table"}
    ]
    assert table_drift == [], f"tables and models disagree: {table_drift}"


def test_migration_file_chains_after_0012b_with_a_short_revision_id() -> None:
    migration = _load_migration()
    assert migration.revision == HEAD and len(migration.revision) < 32
    assert migration.down_revision == PREVIOUS
