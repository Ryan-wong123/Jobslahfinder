"""Migration 0012b: audit rows keep the numeric user id without a foreign key, plus a deletion marker (T082). Needs PostgreSQL."""
import sqlalchemy as sa
from alembic import command

from app.tests.test_migration_0012 import _count, _upgrade, pg  # noqa: F401  (fixture reuse)

PREVIOUS = "0012a_companion_guidance_seed"
HEAD = "0012b_companion_audit_retention"


def _user_fks(conn) -> list[dict]:
    return [fk for fk in sa.inspect(conn).get_foreign_keys("audit_logs") if fk["constrained_columns"] == ["user_id"]]


def _audit_row(conn, user_id) -> None:
    conn.execute(sa.text(
        "insert into audit_logs (user_id, event_type, outcome, created_at) values (:u, 'account.deletion', 'SUCCESS', now())"
    ), {"u": user_id})


def test_upgrade_drops_the_user_foreign_key_and_adds_the_marker(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, PREVIOUS)
    conn.commit()
    assert _user_fks(conn)
    command.upgrade(cfg, HEAD)
    conn.commit()
    assert not _user_fks(conn)
    columns = {c["name"]: c for c in sa.inspect(conn).get_columns("audit_logs")}
    assert "subject_deleted_at" in columns and columns["subject_deleted_at"]["nullable"]
    assert "ix_audit_logs_subject_deleted_at" in {i["name"] for i in sa.inspect(conn).get_indexes("audit_logs")}


def test_rows_for_a_missing_user_id_can_now_be_stored_and_existing_rows_are_kept(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, PREVIOUS)
    user_id = conn.execute(sa.text(
        "insert into users (email, password_hash, role, is_active, failed_login_count, totp_enabled) "
        "values ('a@example.test', 'x', 'USER', true, 0, false) returning id"
    )).scalar()
    _audit_row(conn, user_id)
    conn.commit()
    command.upgrade(cfg, HEAD)
    conn.commit()
    _audit_row(conn, 987654)  # an id with no users row: impossible while the foreign key existed
    conn.commit()
    assert _count(conn, "select count(*) from audit_logs where user_id is not null") == 2
    assert _count(conn, "select count(*) from audit_logs where subject_deleted_at is not null") == 0


def test_downgrade_restores_the_foreign_key_and_nulls_orphans(pg) -> None:
    conn, cfg = pg
    command.upgrade(cfg, HEAD)
    _audit_row(conn, 987654)
    conn.commit()
    command.downgrade(cfg, PREVIOUS)
    conn.commit()
    assert _user_fks(conn)
    assert _count(conn, "select count(*) from audit_logs where user_id = 987654") == 0
    assert "subject_deleted_at" not in {c["name"] for c in sa.inspect(conn).get_columns("audit_logs")}
    command.upgrade(cfg, HEAD)  # and the upgrade can run again
    conn.commit()
    assert not _user_fks(conn)
