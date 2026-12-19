"""T200: `validate` and `promote` for a single landed batch (T130): validate changes nothing, promote only makes a batch live when every
error-level check passes, and refuses a superseded or unknown batch. Needs PostgreSQL (skipped when unreachable)."""
from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from pipelines import cli
from pipelines.local import LocalFiles
from pipelines.runner import Pipeline
from tests.test_pipeline_e2e import corrupt_percentiles, fingerprint, scalar

KEY = "mom_resident_occupational_wages_2025"
TABLES = ("lake_raw.batches", "lake_raw.raw_rows", "lake_raw.pipeline_runs", "lake_raw.pipeline_check_results", "lake_staging.occupational_wages", "analytics.wage_percentiles_by_occupation")


def make(engine, registry, contracts, directory):
    return Pipeline(engine, registry, contracts, LocalFiles(directory))


def batch_of(engine, status=None):
    sql = "select b.id from lake_raw.batches b join lake_raw.sources s on s.id = b.source_id where s.key = :k" + (" and b.status = :s" if status else "") + " order by b.id desc limit 1"
    return scalar(engine, sql, k=KEY, s=status)


def landed_bad_batch(engine, registry, contracts, fixture_dir):
    """Run once with good data, then land a corrupted file and reset it to 'landed' as if it had only been downloaded."""
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    corrupt_percentiles(fixture_dir)
    pipeline.run()
    bad = batch_of(engine, "quarantined")
    with engine.begin() as conn:
        conn.execute(text("UPDATE lake_raw.batches SET status = 'landed' WHERE id = :b"), dict(b=bad))
    return pipeline, bad


def test_validate_reports_checks_and_changes_nothing(engine, registry, contracts, fixture_dir) -> None:
    pipeline, bad = landed_bad_batch(engine, registry, contracts, fixture_dir)
    good = batch_of(engine, "promoted")
    before = {t: fingerprint(engine, t) for t in TABLES}
    ok = pipeline.validate_batch(good)
    broken = pipeline.validate_batch(bad)
    assert ok.ok and not broken.ok
    assert "rule.gross_percentiles_ordered" in [c.name for c in broken.failed]
    assert {t: fingerprint(engine, t) for t in TABLES} == before  # read-only
    assert scalar(engine, "select status from lake_raw.batches where id = :b", b=bad) == "landed"


def test_promote_a_failing_batch_quarantines_it_and_keeps_the_live_data(engine, registry, contracts, fixture_dir) -> None:
    pipeline, bad = landed_bad_batch(engine, registry, contracts, fixture_dir)
    live = {t: fingerprint(engine, t) for t in ("lake_staging.occupational_wages", "analytics.wage_percentiles_by_occupation")}
    report = pipeline.promote_batch(bad)
    assert report.outcome == "failed" and report.sources[0].status == "quarantined" and report.marts == {}
    assert "rule.gross_percentiles_ordered" in report.sources[0].failed_checks
    assert scalar(engine, "select status from lake_raw.batches where id = :b", b=bad) == "quarantined"
    assert {t: fingerprint(engine, t) for t in live} == live
    assert scalar(engine, "select outcome from lake_raw.pipeline_runs where id = :r", r=report.run_id) == "failed"


def test_promote_a_good_landed_batch_makes_it_live_and_rebuilds_marts(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    old = batch_of(engine, "promoted")
    # a second, valid version of the same file: a trailing blank line gives new bytes (a new checksum) without changing any data
    path = fixture_dir / f"{KEY}.csv"
    path.write_text(path.read_text(encoding="utf-8-sig").rstrip("\n") + "\n\n", encoding="utf-8")
    from pipelines import db

    fetched = LocalFiles(fixture_dir).download_dataset(registry.sources[KEY])
    with engine.begin() as conn:
        source_id = scalar(engine, "select id from lake_raw.sources where key = :k", k=KEY)
        new, is_new, status = db.land(conn, source_id, fetched)
    assert is_new and status == "landed" and new != old
    report = pipeline.promote_batch(new)
    assert report.outcome == "success" and report.sources[0].status == "promoted"
    assert set(report.marts) >= {"wage_percentiles_by_occupation"}
    assert scalar(engine, "select status from lake_raw.batches where id = :b", b=new) == "promoted"
    assert scalar(engine, "select status from lake_raw.batches where id = :b", b=old) == "superseded"
    assert scalar(engine, "select count(*) from lake_raw.batches where status = 'promoted'") == 6


def test_promote_refuses_a_superseded_or_unknown_batch_and_reports_a_live_one_unchanged(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    live = batch_of(engine, "promoted")
    again = pipeline.promote_batch(live)
    assert again.sources[0].status == "unchanged" and again.outcome == "success"
    with engine.begin() as conn:
        conn.execute(text("UPDATE lake_raw.batches SET status = 'superseded' WHERE id = :b"), dict(b=live))
    runs_before = scalar(engine, "select count(*) from lake_raw.pipeline_runs")
    with pytest.raises(ValueError, match="superseded"):
        pipeline.promote_batch(live)
    with pytest.raises(ValueError, match="no such batch"):
        pipeline.promote_batch(999999)
    with pytest.raises(ValueError, match="no such batch"):
        pipeline.validate_batch(999999)
    assert scalar(engine, "select count(*) from lake_raw.pipeline_runs") == runs_before  # a refused promote leaves no run behind


def test_cli_commands_and_exit_codes(engine, registry, contracts, fixture_dir, monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli, "engine_from_env", lambda: engine)
    pipeline, bad = landed_bad_batch(engine, registry, contracts, fixture_dir)
    good = batch_of(engine, "promoted")
    assert cli.main(["batches", "--limit", "3", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 3
    assert cli.main(["batches", "--limit", "0"]) == 2
    assert cli.main(["validate", str(good)]) == 0 and "ok" in capsys.readouterr().out
    assert cli.main(["validate", str(bad)]) == 1 and "rule.gross_percentiles_ordered" in capsys.readouterr().out
    assert cli.main(["validate", "999999"]) == 2
    assert cli.main(["promote", str(bad), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["result"]["status"] == "quarantined"
    assert cli.main(["promote", str(good)]) == 0 and "unchanged" in capsys.readouterr().out


# ---- production privilege model (found by the first live run) ----

def test_schema_in_place_is_detected_and_ensure_schema_then_runs_no_ddl(engine, registry, contracts, fixture_dir) -> None:
    import uuid

    from pipelines import db

    role = f"pipeline_limited_{uuid.uuid4().hex[:8]}"  # roles are cluster-wide, so use a unique name and drop it afterwards
    with engine.begin() as conn:
        assert db.schema_in_place(conn) is False
        db.ensure_schema(conn)
        assert db.schema_in_place(conn) is True
    # a role that may not create schemas or indexes (as in production) must still be able to run the pipeline against existing objects
    with engine.begin() as conn:
        conn.execute(text(f"CREATE ROLE {role} LOGIN PASSWORD 'x' NOSUPERUSER NOCREATEDB NOCREATEROLE"))
        conn.execute(text(f"GRANT USAGE, CREATE ON SCHEMA lake_raw, lake_staging, analytics TO {role}"))
        conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA lake_raw, lake_staging, analytics TO {role}"))
        conn.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA lake_raw, lake_staging, analytics TO {role}"))
    limited_url = engine.url.set(username=role, password="x")
    import sqlalchemy as sa

    limited = sa.create_engine(limited_url, poolclass=sa.pool.NullPool)
    try:
        with limited.begin() as conn:
            with pytest.raises(sa.exc.ProgrammingError):
                conn.execute(text("CREATE SCHEMA IF NOT EXISTS lake_raw"))  # the failure seen in production
        with limited.begin() as conn:
            db.ensure_schema(conn)  # no error: nothing is executed
        report = Pipeline(limited, registry, contracts, LocalFiles(fixture_dir)).run()
        assert report.outcome == "success" and all(r.status == "promoted" for r in report.sources)
    finally:
        limited.dispose()
        with engine.begin() as conn:
            conn.execute(text(f"DROP OWNED BY {role}"))
            conn.execute(text(f"DROP ROLE {role}"))
