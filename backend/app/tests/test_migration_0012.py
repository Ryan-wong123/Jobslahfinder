"""Migration 0012: tables, constraints, per-user backfill counts, isolation between users, idempotent re-run.

Needs a reachable PostgreSQL (CI provides one through DATABASE_URL). Without one the module is skipped, never
faked: SQLite cannot run these migrations. Each test builds its own throw-away schema, so nothing leaks.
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
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

BACKEND = Path(__file__).resolve().parents[2]
MIGRATION_FILE = BACKEND / "alembic" / "versions" / "0012_companion_additive.py"
NEW_TABLES = {
    "applications", "application_events", "fit_checks", "drafts", "interview_preps",
    "practice_answers", "weekly_goals", "check_ins", "guidance_items", "user_ai_consents",
}


def _load_migration():
    spec = importlib.util.spec_from_file_location("migration_0012_under_test", MIGRATION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _admin_engine():
    url = os.environ["DATABASE_URL"]
    engine = sa.create_engine(url, poolclass=sa.pool.NullPool)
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
    """A connection whose search_path is a fresh schema, migrated to revision 0011."""
    engine = _admin_engine()
    schema = f"mig_{uuid.uuid4().hex[:12]}"
    with engine.begin() as conn:
        conn.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
    scoped = sa.create_engine(
        os.environ["DATABASE_URL"],
        poolclass=sa.pool.NullPool,
        connect_args={"options": f"-csearch_path={schema}"},
    )
    conn = scoped.connect()
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, "0011_remove_discontinued_sources")
    conn.commit()
    try:
        yield conn, cfg
    finally:
        conn.rollback()
        conn.close()
        scoped.dispose()
        with engine.begin() as admin:
            admin.execute(sa.text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


def _insert(conn, table: str, **values) -> int:
    columns = ", ".join(values)
    params = ", ".join(f":{key}" for key in values)
    return conn.execute(
        sa.text(f"INSERT INTO {table} ({columns}) VALUES ({params}) RETURNING id"), values
    ).scalar()


def _seed_legacy(conn) -> dict:
    """Two users with overlapping jobs so any cross-user leak shows up in the counts."""
    ts = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
    users = {}
    for name in ("a", "b", "c"):
        users[name] = _insert(
            conn, "users", email=f"{name}@example.test", password_hash="x", role="USER",
            is_active=True, failed_login_count=0, totp_enabled=False,
        )
    source = _insert(conn, "job_sources", source_name="MyCareersFuture", base_url="https://example.test", is_enabled=True)
    jobs = {}
    for key, title in {
        "shared": "Data Analyst",
        "only_a": "Backend Engineer",
        "letter_only": "QA Engineer",
        "long": "T" * 250,
        "http": "Support Lead",
        "unsaved": "Unsaved Role",
    }.items():
        jobs[key] = _insert(
            conn, "job_postings", source_id=source, external_job_id=key, title=title, company="Acme Pte Ltd" if key != "long" else "C" * 250,
            location="Singapore" if key != "long" else "L" * 200,
            job_url=("http://insecure.example.test/job" if key == "http" else f"https://jobs.example.test/{key}#frag"),
            description=("D" * 25000 if key == "long" else f"Description for {key}"),
            salary_min=4000, salary_max=5000, salary_currency="SGD", salary_period="month",
            content_hash=key, is_active=True, is_suspicious=False,
        )
    # user A: saved shared, only_a, long, http; cover letter on shared (edited) and on letter_only (never saved)
    for key in ("shared", "only_a", "long", "http"):
        conn.execute(sa.text("INSERT INTO saved_jobs (user_id, job_id, saved_at) VALUES (:u, :j, :t)"),
                     {"u": users["a"], "j": jobs[key], "t": ts})
    # user B: saved shared only (same job as A) and has a cover letter on it
    conn.execute(sa.text("INSERT INTO saved_jobs (user_id, job_id, saved_at) VALUES (:u, :j, :t)"),
                 {"u": users["b"], "j": jobs["shared"], "t": ts})
    letters = [
        (users["a"], jobs["shared"], "A generated shared", "A edited shared"),
        (users["a"], jobs["letter_only"], "A generated letter-only", None),
        (users["b"], jobs["shared"], "B generated shared", None),
    ]
    for user_id, job_id, generated, edited in letters:
        _insert(conn, "cover_letters", user_id=user_id, job_id=job_id, generated_text=generated,
                edited_text=edited, version_no=1, created_at=ts, updated_at=ts)
    # history: user C saved then unsaved a job (no saved_jobs row), plus a refresh. Must create nothing.
    for action in ("job_saved", "job_unsaved", "recommendations_refreshed"):
        _insert(conn, "application_history", user_id=users["c"], job_id=jobs["unsaved"] if action != "recommendations_refreshed" else None,
                action_type=action, action_time=ts)
    conn.commit()
    return {"users": users, "jobs": jobs}


def _expect_rejected(conn, table: str, row: dict) -> None:
    """The insert must fail because of a CHECK constraint or a column length, not for some unrelated reason."""
    with pytest.raises(sa.exc.DBAPIError) as caught:
        _insert(conn, table, **row)
    conn.rollback()
    message = str(caught.value.orig).lower()
    assert "check constraint" in message or "too long" in message, message


def _upgrade(conn, cfg) -> None:
    command.upgrade(cfg, "0012_companion_additive")
    conn.commit()


def _count(conn, sql: str, **params) -> int:
    return conn.execute(sa.text(sql), params).scalar()


def test_creates_all_tables_and_columns_without_touching_old_tables(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    before = {t: _count(conn, f"select count(*) from {t}") for t in
              ("users", "saved_jobs", "cover_letters", "application_history", "job_postings", "recommendations")}
    _upgrade(conn, cfg)
    inspector = sa.inspect(conn)
    assert NEW_TABLES <= set(inspector.get_table_names())
    user_columns = {c["name"] for c in inspector.get_columns("users")}
    assert {"inactivity_warned_at", "migration_notice_dismissed_at"} <= user_columns
    after = {t: _count(conn, f"select count(*) from {t}") for t in before}
    assert after == before, "migration must not change or remove any old row"
    assert seeded["users"]


def test_guidance_table_is_created_empty(pg) -> None:
    conn, cfg = pg
    _upgrade(conn, cfg)
    assert _count(conn, "select count(*) from guidance_items") == 0


def test_backfill_counts_per_user_and_no_cross_user_rows(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    users, jobs = seeded["users"], seeded["jobs"]
    _upgrade(conn, cfg)

    def apps(user_key):
        return _count(conn, "select count(*) from applications where user_id = :u", u=users[user_key])

    # A: shared, only_a, long, http (saved) + letter_only (cover letter only) = 5. B: shared = 1. C: nothing.
    assert apps("a") == 5
    assert apps("b") == 1
    assert apps("c") == 0
    assert _count(conn, "select count(*) from applications where status <> 'SAVED'") == 0
    assert _count(conn, "select count(*) from application_events where user_id = :u", u=users["a"]) == 5
    assert _count(conn, "select count(*) from application_events where user_id = :u", u=users["b"]) == 1
    # Drafts: A has two letters, B has one; each on that user's own application.
    assert _count(conn, "select count(*) from drafts where user_id = :u", u=users["a"]) == 2
    assert _count(conn, "select count(*) from drafts where user_id = :u", u=users["b"]) == 1
    # No draft or event may reference an application owned by a different user.
    assert _count(conn, "select count(*) from drafts d join applications a on a.id = d.application_id where a.user_id <> d.user_id") == 0
    assert _count(conn, "select count(*) from application_events e join applications a on a.id = e.application_id where a.user_id <> e.user_id") == 0
    # Same shared job, two users: each has their own application and their own letter text.
    a_text = conn.execute(sa.text(
        "select d.generated_text, d.edited_text from drafts d join applications a on a.id = d.application_id "
        "where a.user_id = :u and a.migrated_from_job_id = :j"), {"u": users["a"], "j": jobs["shared"]}).one()
    b_text = conn.execute(sa.text(
        "select d.generated_text, d.edited_text from drafts d join applications a on a.id = d.application_id "
        "where a.user_id = :u and a.migrated_from_job_id = :j"), {"u": users["b"], "j": jobs["shared"]}).one()
    assert tuple(a_text) == ("A generated shared", "A edited shared")
    assert tuple(b_text) == ("B generated shared", None)
    # A job that was saved and then unsaved (no saved_jobs row) is not resurrected.
    assert _count(conn, "select count(*) from applications where migrated_from_job_id = :j", j=jobs["unsaved"]) == 0


def test_backfilled_fields_fit_limits_and_keys_match_application_logic(pg) -> None:
    from app.services.links import application_dedupe_key, validate_link

    conn, cfg = pg
    seeded = _seed_legacy(conn)
    users, jobs = seeded["users"], seeded["jobs"]
    _upgrade(conn, cfg)
    row = conn.execute(sa.text(
        "select * from applications where user_id = :u and migrated_from_job_id = :j"),
        {"u": users["a"], "j": jobs["shared"]}).mappings().one()
    assert row["title"] == "Data Analyst" and row["company"] == "Acme Pte Ltd"
    assert row["status"] == "SAVED" and row["source_label"] == "MyCareersFuture"
    assert row["salary_text"] == "SGD 4,000-5,000 per month"
    expected_link = validate_link("https://jobs.example.test/shared#frag")
    assert row["link_url"] == expected_link.url and row["link_key"] == expected_link.link_key
    assert "#" not in row["link_url"]
    assert row["dedupe_key"] == application_dedupe_key("Data Analyst", "Acme Pte Ltd")
    assert row["posting_text"] == "Description for shared"

    long_row = conn.execute(sa.text(
        "select * from applications where user_id = :u and migrated_from_job_id = :j"),
        {"u": users["a"], "j": jobs["long"]}).mappings().one()
    assert len(long_row["title"]) == 200 and len(long_row["company"]) == 200
    assert len(long_row["location"]) == 120 and len(long_row["posting_text"]) == 20000

    http_row = conn.execute(sa.text(
        "select link_url, link_key from applications where user_id = :u and migrated_from_job_id = :j"),
        {"u": users["a"], "j": jobs["http"]}).one()
    assert tuple(http_row) == (None, None), "a non-https legacy link is dropped, never kept or fetched"


def test_backfill_is_idempotent(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    _upgrade(conn, cfg)
    snapshot = {t: _count(conn, f"select count(*) from {t}") for t in ("applications", "application_events", "drafts")}
    assert snapshot == {"applications": 6, "application_events": 6, "drafts": 3}
    migration = _load_migration()
    created = migration.backfill(conn)
    conn.commit()
    assert created == {"applications": 0, "application_events": 0, "drafts": 0, "applied": 0}
    again = {t: _count(conn, f"select count(*) from {t}") for t in snapshot}
    assert again == snapshot
    # create_tables and add_user_columns are also safe to repeat.
    from alembic.operations import Operations
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        migration.create_tables(conn)
        migration.add_user_columns(conn)
    conn.commit()
    assert {t: _count(conn, f"select count(*) from {t}") for t in snapshot} == snapshot


def test_user_created_applications_survive_a_rerun(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    _upgrade(conn, cfg)
    manual = _insert(conn, "applications", user_id=seeded["users"]["b"], title="Manual", company="Co", status="SAVED",
                     dedupe_key="0" * 64)
    conn.commit()
    _load_migration().backfill(conn)
    conn.commit()
    assert _count(conn, "select count(*) from applications where id = :i", i=manual) == 1
    assert _count(conn, "select count(*) from applications where user_id = :u", u=seeded["users"]["b"]) == 2


def test_oversized_cover_letter_stops_the_migration_without_changes(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    _insert(conn, "cover_letters", user_id=seeded["users"]["b"], job_id=seeded["jobs"]["only_a"],
            generated_text="ok", edited_text="E" * 8001, version_no=1)
    conn.commit()
    with pytest.raises(RuntimeError, match="1 cover letter"):
        command.upgrade(cfg, "0012_companion_additive")
    conn.rollback()
    assert "applications" not in sa.inspect(conn).get_table_names()
    assert _count(conn, "select count(*) from cover_letters") == 4


def test_applied_history_rule_marks_applications_applied_when_such_rows_exist(pg, monkeypatch) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    users, jobs = seeded["users"], seeded["jobs"]
    # Synthetic action: proves the mapping path works if legacy data ever contains an applied action.
    when = datetime(2026, 4, 2, 10, 0, tzinfo=timezone.utc)
    _insert(conn, "application_history", user_id=users["a"], job_id=jobs["only_a"], action_type="job_applied", action_time=when)
    _insert(conn, "application_history", user_id=users["b"], job_id=jobs["letter_only"], action_type="job_applied", action_time=when)
    conn.commit()
    migration = _load_migration()
    monkeypatch.setattr(migration, "APPLIED_HISTORY_ACTIONS", frozenset({"job_applied"}))
    from alembic.operations import Operations
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        migration.create_tables(conn)
        migration.add_user_columns(conn)
        result = migration.backfill(conn)
    conn.commit()
    assert result["applied"] == 2
    a_app = conn.execute(sa.text("select status, applied_on from applications where user_id=:u and migrated_from_job_id=:j"),
                         {"u": users["a"], "j": jobs["only_a"]}).one()
    assert a_app[0] == "APPLIED" and str(a_app[1]) == "2026-04-02"
    # User B's history row creates B's own application (history is matched on user_id), never A's.
    assert _count(conn, "select count(*) from applications where user_id=:u and status='APPLIED'", u=users["b"]) == 1
    assert _count(conn, "select count(*) from applications where user_id=:u and status='APPLIED'", u=users["a"]) == 1


def test_check_constraints_reject_bad_rows(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    _upgrade(conn, cfg)
    user = seeded["users"]["c"]
    good = dict(user_id=user, title="T", company="C", status="SAVED", dedupe_key="a" * 64)
    bad_rows = [
        {**good, "status": "BOGUS"},
        {**good, "title": "   "},
        {**good, "title": "x" * 201},
        {**good, "link_url": "http://insecure.example.test"},
        {**good, "link_url": "javascript:alert(1)"},
        {**good, "dedupe_key": "short"},
        {**good, "posting_text": "x" * 20001},
    ]
    for row in bad_rows:
        _expect_rejected(conn, "applications", row)
    ok = _insert(conn, "applications", **{**good, "posting_text": "x" * 20000})
    conn.commit()
    for table, row in [
        ("fit_checks", dict(application_id=ok, user_id=user, matched_skills="[]", missing_skills="[]", match_ratio=1.5, ai_used=False)),
        ("fit_checks", dict(application_id=ok, user_id=user, matched_skills='["a"]', missing_skills="{}", match_ratio=0.5, ai_used=False)),
        ("fit_checks", dict(application_id=ok, user_id=user, matched_skills=str(["s"] * 51).replace("'", '"'), missing_skills="[]", match_ratio=0.5, ai_used=False)),
        ("fit_checks", dict(application_id=ok, user_id=user, matched_skills="[]", missing_skills="[]", match_ratio=0.5, ai_used=False, suggestions=str(["s"] * 6).replace("'", '"'))),
        ("drafts", dict(application_id=ok, user_id=user, kind="COVER_LETTER", generated_text="x" * 8001)),
        ("drafts", dict(application_id=ok, user_id=user, kind="COVER_LETTER", generated_text="")),
        ("drafts", dict(application_id=ok, user_id=user, kind="SHORT_ANSWER", generated_text="x")),
        ("interview_preps", dict(application_id=ok, user_id=user, questions=str([{"id": i} for i in range(11)]).replace("'", '"'))),
        ("weekly_goals", dict(user_id=user, target_per_week=0)),
        ("weekly_goals", dict(user_id=user, target_per_week=51)),
        ("check_ins", dict(user_id=user, rating=6)),
        ("check_ins", dict(user_id=user, rating=3, note="n" * 1001)),
        ("guidance_items", dict(slug="s", kind="GUIDE", title="t", summary="s", official_url="https://mom.gov.sg/x", published=True)),
        ("guidance_items", dict(slug="s", kind="GUIDE", title="t", summary="s", official_url="http://mom.gov.sg/x")),
        ("user_ai_consents", dict(user_id=user, notice_version="v" * 21, consented_at=datetime.now(timezone.utc))),
    ]:
        _expect_rejected(conn, table, row)
    # Boundary values that must be accepted.
    _insert(conn, "weekly_goals", user_id=user, target_per_week=50)
    assert _count(conn, "select email_reminders_enabled::int from weekly_goals where user_id=:u", u=user) == 0, "email reminders default off (FR-037)"
    _insert(conn, "guidance_items", slug="ok", kind="GUIDE", title="t", summary="s", official_url="https://mom.gov.sg/x",
            published=True, last_reviewed_on=datetime(2026, 1, 1).date())
    conn.commit()


def test_account_deletion_cascades_through_every_new_table(pg) -> None:
    conn, cfg = pg
    seeded = _seed_legacy(conn)
    _upgrade(conn, cfg)
    user = seeded["users"]["a"]
    app_id = conn.execute(sa.text("select id from applications where user_id=:u limit 1"), {"u": user}).scalar()
    prep = _insert(conn, "interview_preps", application_id=app_id, user_id=user, questions="[]")
    _insert(conn, "practice_answers", prep_id=prep, user_id=user, question_id=1, answer_text="a")
    _insert(conn, "fit_checks", application_id=app_id, user_id=user, matched_skills="[]", missing_skills="[]", match_ratio=0.5, ai_used=False)
    _insert(conn, "weekly_goals", user_id=user, target_per_week=3)
    _insert(conn, "check_ins", user_id=user, rating=3)
    _insert(conn, "user_ai_consents", user_id=user, notice_version="1.0", consented_at=datetime.now(timezone.utc))
    conn.commit()
    conn.execute(sa.text("delete from users where id = :u"), {"u": user})
    conn.commit()
    for table in NEW_TABLES - {"guidance_items"}:
        assert _count(conn, f"select count(*) from {table} where user_id = :u", u=user) == 0, table if table != "practice_answers" else table
    assert _count(conn, "select count(*) from practice_answers pa where not exists (select 1 from interview_preps p where p.id = pa.prep_id)") == 0


def test_models_match_the_migrated_schema(pg) -> None:
    from app.models import Base

    conn, cfg = pg
    _upgrade(conn, cfg)
    ctx = MigrationContext.configure(
        conn, opts={"compare_type": True, "include_object": lambda obj, name, type_, reflected, compare_to:
                    (name in NEW_TABLES) if type_ == "table" else True}
    )
    diff = compare_metadata(ctx, Base.metadata)

    def relevant(item) -> bool:
        # Ignore differences on tables that already existed before 0012, which this migration does not own.
        entries = item if isinstance(item, list) else [item]
        for entry in entries:
            op_name = entry[0]
            target = entry[1]
            table = getattr(target, "table", None)
            table_name = table.name if table is not None else getattr(target, "name", None)
            if op_name in {"add_column", "remove_column"}:
                table_name = entry[2]
            if table_name in NEW_TABLES:
                return True
            if op_name in {"add_column", "remove_column"} and entry[2] == "users":
                column = entry[3]
                return column.name in {"inactivity_warned_at", "migration_notice_dismissed_at"}
        return False

    drift = [item for item in diff if relevant(item)]
    assert drift == [], f"models and migration disagree: {drift}"


def test_downgrade_removes_only_new_objects(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    _upgrade(conn, cfg)
    command.downgrade(cfg, "0011_remove_discontinued_sources")
    conn.commit()
    inspector = sa.inspect(conn)
    assert NEW_TABLES.isdisjoint(set(inspector.get_table_names()))
    assert not {"inactivity_warned_at", "migration_notice_dismissed_at"} & {c["name"] for c in inspector.get_columns("users")}
    assert _count(conn, "select count(*) from saved_jobs") == 5
    assert _count(conn, "select count(*) from cover_letters") == 3
