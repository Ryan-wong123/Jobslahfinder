"""T138: the whole pipeline on the real fixtures with no network: raw -> staging -> analytics, idempotence, quarantine, supersession
(FR-054 to FR-059, SC-102). Needs PostgreSQL (skipped when unreachable)."""
from __future__ import annotations

import hashlib
import json

import pytest
from sqlalchemy import text

from pipelines.fetch import FetchError
from pipelines.local import LocalFiles
from pipelines.runner import Pipeline, split_statements

SOURCES = 6
MARTS = {"wage_percentiles_by_occupation", "reentry_series", "reentry_by_age", "reentry_by_occupation", "vacancy_ratio_series"}


def make(engine, registry, contracts, directory, downloader=None):
    return Pipeline(engine, registry, contracts, downloader or LocalFiles(directory))


def scalar(engine, sql, **params):
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar()


def fingerprint(engine, table):
    with engine.connect() as conn:
        rows = conn.execute(text(f"SELECT * FROM {table} ORDER BY 1, 2")).fetchall()
    return hashlib.sha256(repr(rows).encode()).hexdigest(), len(rows)


def test_first_run_builds_every_layer(engine, registry, contracts, fixture_dir) -> None:
    report = make(engine, registry, contracts, fixture_dir).run()
    assert report.outcome == "success"
    assert [r.status for r in report.sources] == ["promoted"] * SOURCES
    assert set(report.marts) == MARTS
    assert report.rows_by_layer["raw"]["batches"] == SOURCES
    assert report.rows_by_layer["staging"]["occupational_wages"] == 523
    assert report.rows_by_layer["analytics"]["wage_percentiles_by_occupation"] == 523
    assert report.rows_by_layer["analytics"]["reentry_series"] == 106
    assert scalar(engine, "select count(*) from lake_raw.batches where status = 'promoted'") == SOURCES
    assert scalar(engine, "select count(*) from lake_raw.pipeline_check_results where not passed") == 0
    assert scalar(engine, "select count(*) from lake_raw.pipeline_check_results") > 50
    run = scalar(engine, "select outcome from lake_raw.pipeline_runs order by id desc limit 1")
    assert run == "success"


def test_marts_hold_the_published_numbers(engine, registry, contracts, fixture_dir) -> None:
    make(engine, registry, contracts, fixture_dir).run()
    row = scalar(engine, "select rate_6m || '/' || rate_12m from analytics.reentry_series where quarter = '2026-Q2'")
    assert row == "54.9000/69.8000"  # matches MOM's 54.9% six-month re-entry for 2Q 2026
    assert str(scalar(engine, "select vacancies_per_unemployed from analytics.vacancy_ratio_series where quarter = '2026-Q2'")) == "1.4800"
    assert scalar(engine, "select gross_median from analytics.wage_percentiles_by_occupation where occupation = 'managing director/chief executive officer'") == 13000
    assert scalar(engine, "select count(*) from analytics.reentry_by_age where suppressed") == 11
    assert scalar(engine, "select count(*) from analytics.reentry_by_age where suppressed and rate_6m is not null") == 0
    assert scalar(engine, "select count(distinct age_band) from analytics.reentry_by_age where band_kind = 'disjoint'") == 5
    assert scalar(engine, "select count(distinct age_band) from analytics.reentry_by_age where band_kind = 'cumulative'") == 2
    assert scalar(engine, "select count(*) from analytics.reentry_by_occupation where suppressed") == 2
    assert str(scalar(engine, "select period_start from analytics.reentry_series where quarter = '2026-Q2'")) == "2026-04-01"
    refresh = scalar(engine, "select count(*) from analytics.mart_refresh")
    assert refresh == len(MARTS)


def test_rerun_on_unchanged_input_changes_nothing(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    tables = [
        "lake_raw.raw_rows", "lake_staging.occupational_wages", "lake_staging.reentry_6m_by_age", "analytics.reentry_series",
        "analytics.wage_percentiles_by_occupation",
    ]
    before = {t: fingerprint(engine, t) for t in tables}
    batches = scalar(engine, "select count(*) from lake_raw.batches")
    again = pipeline.run()
    assert [r.status for r in again.sources] == ["unchanged"] * SOURCES and again.outcome == "success"
    assert {t: fingerprint(engine, t) for t in tables} == before
    assert scalar(engine, "select count(*) from lake_raw.batches") == batches
    # zero duplicate rows in every layer: each primary key is unique
    assert scalar(engine, "select count(*) - count(distinct (year, occupation)) from analytics.wage_percentiles_by_occupation") == 0
    assert scalar(engine, "select count(*) - count(distinct (batch_id, row_number)) from lake_raw.raw_rows") == 0
    assert scalar(engine, "select count(*) - count(distinct quarter) from lake_staging.reentry_6m_overall") == 0
    assert scalar(engine, "select count(*) - count(distinct (quarter, age1)) from lake_staging.reentry_6m_by_age") == 0


def corrupt_percentiles(directory):
    path = directory / "mom_resident_occupational_wages_2025.csv"
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    header = lines[0].split(",")
    cells = lines[5].split(",")
    g25, g75 = header.index("mthly_gross_wage_25_pctile"), header.index("mthly_gross_wage_75_pctile")
    cells[g25], cells[g75] = "99999", "1"
    lines[5] = ",".join(cells)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_a_bad_file_is_quarantined_and_the_last_good_data_stays_live(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    live = {t: fingerprint(engine, t) for t in ("lake_staging.occupational_wages", "analytics.wage_percentiles_by_occupation")}
    corrupt_percentiles(fixture_dir)
    report = pipeline.run()
    bad = next(r for r in report.sources if r.key == "mom_resident_occupational_wages_2025")
    assert bad.status == "quarantined" and "rule.gross_percentiles_ordered" in bad.failed_checks
    assert report.outcome == "partial"
    assert {t: fingerprint(engine, t) for t in live} == live  # nothing live changed
    assert scalar(engine, "select status from lake_raw.batches where id = :b", b=bad.batch_id) == "quarantined"
    failed = scalar(engine, "select count(*) from lake_raw.pipeline_check_results where batch_id = :b and not passed", b=bad.batch_id)
    assert failed >= 1
    # the other five sources are unaffected
    assert sum(1 for r in report.sources if r.status == "unchanged") == SOURCES - 1
    # the earlier good batch is still the promoted one
    assert scalar(engine, "select count(*) from lake_raw.batches b join lake_raw.sources s on s.id = b.source_id where s.key = 'mom_resident_occupational_wages_2025' and b.status = 'promoted'") == 1


def test_the_same_bad_file_twice_stays_quarantined_and_lands_once(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    corrupt_percentiles(fixture_dir)
    first, second = pipeline.run(), pipeline.run()
    for report in (first, second):
        assert next(r for r in report.sources if r.key == "mom_resident_occupational_wages_2025").status == "quarantined"
    assert scalar(engine, "select count(*) from lake_raw.batches where status = 'quarantined'") == 1


def test_a_new_good_batch_replaces_staging_and_supersedes_the_old_one(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    path = fixture_dir / "mom_job_vacancy_to_unemployed_ratio_quarterly.csv"
    path.write_text(path.read_text(encoding="utf-8-sig").rstrip("\n") + "\n2026-Q3,1.51\n", encoding="utf-8")
    report = pipeline.run()
    changed = next(r for r in report.sources if r.key == "mom_job_vacancy_to_unemployed_ratio_quarterly")
    assert changed.status == "promoted" and changed.rows == 115
    assert scalar(engine, "select count(*) from lake_staging.vacancy_ratio") == 115
    assert str(scalar(engine, "select vacancies_per_unemployed from analytics.vacancy_ratio_series where quarter = '2026-Q3'")) == "1.5100"
    statuses = scalar(engine, "select string_agg(b.status, ',' order by b.id) from lake_raw.batches b join lake_raw.sources s on s.id = b.source_id where s.key = 'mom_job_vacancy_to_unemployed_ratio_quarterly'")
    assert statuses == "superseded,promoted"
    assert scalar(engine, "select count(*) from lake_staging.vacancy_ratio where batch_id = (select id from lake_raw.batches where status = 'promoted' and row_count = 115)") == 115


def test_raw_batches_are_immutable_across_runs(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    before = fingerprint(engine, "lake_raw.raw_rows")
    path = fixture_dir / "mom_reentry_12m_quarterly_overall.csv"
    path.write_text(path.read_text(encoding="utf-8-sig").rstrip("\n") + "\n2026-Q3,70.1\n", encoding="utf-8")
    pipeline.run()
    with engine.connect() as conn:
        old = conn.execute(text("select count(*) from lake_raw.raw_rows where batch_id in (select id from lake_raw.batches where status = 'superseded')")).scalar()
    assert old == 106  # the superseded batch keeps its raw rows
    assert fingerprint(engine, "lake_raw.raw_rows")[1] == before[1] + 107


@pytest.mark.parametrize(
    "content,failed",
    [
        (b"", "schema.columns"),
        (b"quarter,reentry_rate_6mth\n", "rows.min"),
        (b"just some text\nwith no commas\n", "schema.columns"),
        (b"\xff\xfe\x00bad bytes", "file.encoding"),
    ],
)
def test_garbage_files_are_quarantined_not_loaded(engine, registry, contracts, fixture_dir, content, failed) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    pipeline.run()
    live = fingerprint(engine, "lake_staging.reentry_6m_overall")
    (fixture_dir / "mom_reentry_6m_quarterly_overall.csv").write_bytes(content)
    report = pipeline.run()
    result = next(r for r in report.sources if r.key == "mom_reentry_6m_quarterly_overall")
    assert result.status == "quarantined" and failed in result.failed_checks
    assert fingerprint(engine, "lake_staging.reentry_6m_overall") == live


def test_a_fetch_failure_skips_only_that_source(engine, registry, contracts, fixture_dir) -> None:
    (fixture_dir / "mom_reentry_6m_quarterly_by_age.csv").unlink()
    report = make(engine, registry, contracts, fixture_dir).run()
    assert report.outcome == "partial"
    statuses = {r.key: r.status for r in report.sources}
    assert statuses["mom_reentry_6m_quarterly_by_age"] == "fetch_failed"
    assert list(statuses.values()).count("promoted") == SOURCES - 1
    assert "reentry_by_age" not in report.marts and "reentry_series" in report.marts


def test_running_a_single_source_and_refusing_unknown_ones(engine, registry, contracts, fixture_dir) -> None:
    pipeline = make(engine, registry, contracts, fixture_dir)
    report = pipeline.run(["mom_reentry_6m_quarterly_overall"])
    assert [r.key for r in report.sources] == ["mom_reentry_6m_quarterly_overall"]
    with pytest.raises(ValueError):
        pipeline.run(["mom_resident_occupational_wages_by_sex_2025"])  # not verified
    with pytest.raises(ValueError):
        pipeline.run(["not_a_source"])


def test_check_results_hold_counts_never_row_contents(engine, registry, contracts, fixture_dir) -> None:
    make(engine, registry, contracts, fixture_dir).run()
    with engine.connect() as conn:
        observed = conn.execute(text("select string_agg(observed::text, ' ') from lake_raw.pipeline_check_results")).scalar()
    assert "managing director" not in observed and "Professionals" not in observed


def test_the_staging_ddl_comes_from_the_contract(engine, registry, contracts, fixture_dir) -> None:
    make(engine, registry, contracts, fixture_dir).run()
    with engine.connect() as conn:
        columns = {r[0]: (r[1], r[2]) for r in conn.execute(text("select column_name, data_type, is_nullable from information_schema.columns where table_schema = 'lake_staging' and table_name = 'reentry_6m_by_age'"))}
    assert columns["reentry_rate_6mth"] == ("numeric", "YES")  # nullable: the suppression marker becomes NULL
    assert columns["age1"] == ("text", "NO") and columns["period_start"][0] == "date" and "batch_id" in columns


def test_split_statements_drops_comments_and_empty_parts() -> None:
    assert split_statements("-- c\nCREATE TABLE a AS SELECT 1;\n-- d\nALTER TABLE a ADD PRIMARY KEY (x);\n") == [
        "CREATE TABLE a AS SELECT 1", "ALTER TABLE a ADD PRIMARY KEY (x)",
    ]


def test_run_metadata_is_recorded(engine, registry, contracts, fixture_dir) -> None:
    report = make(engine, registry, contracts, fixture_dir).run()
    with engine.connect() as conn:
        row = conn.execute(text("select outcome, started_at, finished_at, rows_by_layer from lake_raw.pipeline_runs where id = :i"), dict(i=report.run_id)).one()
    assert row[0] == "success" and row[2] >= row[1]
    assert json.loads(json.dumps(row[3]))["raw"]["raw_rows"] > 1000


# ------------------------------------------------------------------------------------------------ CLI and report ------------

def test_cli_run_from_a_directory_and_report(engine, registry, contracts, fixture_dir, monkeypatch, capsys) -> None:
    from pipelines.cli import main

    monkeypatch.setenv("PIPELINE_DATABASE_URL", engine.url.render_as_string(hide_password=False))
    assert main(["run", "--from-dir", str(fixture_dir)]) == 0
    out = capsys.readouterr().out
    assert "run 1: success" in out and out.count("promoted") == SOURCES
    assert main(["run", "--from-dir", str(fixture_dir), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["outcome"] == "success" and all(s["status"] == "unchanged" for s in data["sources"])
    assert main(["report", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["latest_run"]["outcome"] == "success" and len(report["sources"]) == SOURCES
    assert report["quarantined_batches"] == 0 and not report["failed_checks"]


def test_cli_exit_status_is_one_when_a_source_is_quarantined(engine, registry, contracts, fixture_dir, monkeypatch, capsys) -> None:
    from pipelines.cli import main

    monkeypatch.setenv("PIPELINE_DATABASE_URL", engine.url.render_as_string(hide_password=False))
    corrupt_percentiles(fixture_dir)
    assert main(["run", "--from-dir", str(fixture_dir)]) == 1
    assert "quarantined" in capsys.readouterr().out
    assert main(["report"]) == 0
    assert "quarantined batches: 1" in capsys.readouterr().out


def test_cli_configuration_errors_exit_two(monkeypatch, capsys) -> None:
    from pipelines.cli import main

    monkeypatch.delenv("PIPELINE_DATABASE_URL", raising=False)
    assert main(["run"]) == 2 and "PIPELINE_DATABASE_URL" in capsys.readouterr().err
    assert main(["sources"]) == 0 and "allowlist: api-open.data.gov.sg" in capsys.readouterr().out


def test_freshness_flags_sources_older_than_one_and_a_half_cadences() -> None:
    from datetime import datetime, timedelta, timezone
    from pipelines.cli import freshness

    now = datetime(2026, 12, 18, tzinfo=timezone.utc)
    rows = [
        {"key": "a", "cadence_days": 100, "fetched_at": now - timedelta(days=149)},
        {"key": "b", "cadence_days": 100, "fetched_at": now - timedelta(days=151)},
        {"key": "c", "cadence_days": 100, "fetched_at": None},
    ]
    assert [r["stale"] for r in freshness(rows, now)] == [False, True, True]
