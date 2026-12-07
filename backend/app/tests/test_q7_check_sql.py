"""T027 support: the Q-7 comparison script runs on PostgreSQL and tells a correct migration from a damaged one."""
from pathlib import Path

import sqlalchemy as sa

from app.tests.test_migration_0012 import BACKEND, _seed_legacy, _upgrade, pg  # noqa: F401  (fixture reuse)

SCRIPT = BACKEND.parent / "infra" / "scripts" / "q7-migration-check.sql"


def _run(conn) -> dict:
    """Execute the script's three queries (psql meta-commands and the transaction are psql-only, so skip those)."""
    text = "\n".join(line for line in SCRIPT.read_text().splitlines() if not line.startswith(("\\", "--")))
    statements = [s.strip() for s in text.split(";") if s.strip() and s.strip() not in {"BEGIN", "SET TRANSACTION READ ONLY", "ROLLBACK"}]
    results = []
    for statement in statements:
        result = conn.execute(sa.text(statement))
        if result.returns_rows:
            results.append(result.mappings().all())
    conn.commit()
    return {"per_user": results[0], "totals": results[1][0], "orphans": results[2][0]}


def test_script_is_read_only_and_prints_no_identifiers() -> None:
    text = "\n".join(l for l in SCRIPT.read_text().splitlines() if not l.lstrip().startswith("--")).upper()
    assert "SET TRANSACTION READ ONLY" in text and text.rstrip().endswith("ROLLBACK;")
    for word in ("INSERT ", "UPDATE ", "DELETE ", "DROP TABLE", "TRUNCATE", "ALTER "):
        assert word not in text, word
    assert "EMAIL" not in text and "'U' ||" in text


def test_correct_migration_reports_ok_per_user_and_in_total(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    _upgrade(conn, cfg)
    out = _run(conn)
    assert out["totals"]["verdict"] == "OK" and out["totals"]["total_problems"] == 0
    assert out["totals"]["expected_applications"] == out["totals"]["migrated_applications"] > 0
    assert [row["usr"] for row in out["per_user"]] == [f"u{i}" for i in range(1, len(out["per_user"]) + 1)]
    assert all(row["verdict"] == "OK" for row in out["per_user"])
    assert out["orphans"]["saved_jobs_without_posting"] == 0


def test_damage_is_reported(pg) -> None:
    conn, cfg = pg
    _seed_legacy(conn)
    _upgrade(conn, cfg)
    conn.execute(sa.text("delete from applications where id = (select min(id) from applications where migrated_from_job_id is not null)"))
    conn.execute(sa.text("update drafts set edited_text = 'changed' where id = (select min(id) from drafts)"))
    conn.commit()
    out = _run(conn)
    assert out["totals"]["verdict"] == "PROBLEM" and out["totals"]["total_problems"] >= 2
    assert any(row["verdict"] == "PROBLEM" for row in out["per_user"])
