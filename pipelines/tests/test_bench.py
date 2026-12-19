"""T144: the synthetic benchmark runs the same layers, finds no faults in clean synthetic data, labels itself synthetic and cleans up."""
from __future__ import annotations

import json

import pytest
from sqlalchemy import text

from pipelines.bench import OCCUPATIONS, run_benchmark


def test_benchmark_on_a_small_synthetic_set(engine) -> None:
    result = run_benchmark(engine, 5000)
    assert result["synthetic"] is True and result["rows"] == 5000
    assert result["checks"] == {"bad_type": 0, "bad_order": 0, "bad_range": 0, "duplicates": 0}
    assert result["layer_rows"]["raw"] == result["layer_rows"]["staging"] == 5000
    assert result["layer_rows"]["mart"] == 5000  # 5,000 rows is below lcm(26 years, 500 occupations) = 6,500, so every pair is distinct
    assert set(result["seconds"]) == {"generate_raw", "validate_sql", "stage_typed", "build_mart", "total"}
    assert result["rows_per_second"] > 0 and result["client_peak_rss_mib"] > 0
    json.dumps(result)  # serialisable


def test_benchmark_drops_its_schema_and_touches_nothing_else(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE SCHEMA keepme"))
    run_benchmark(engine, 500)
    with engine.connect() as conn:
        schemas = {r[0] for r in conn.execute(text("SELECT schema_name FROM information_schema.schemata"))}
    assert "keepme" in schemas and not any(s.startswith("bench_") for s in schemas)


@pytest.mark.parametrize("rows", [0, 99, 50_000_001, -5])
def test_benchmark_refuses_unreasonable_sizes(engine, rows) -> None:
    with pytest.raises(ValueError):
        run_benchmark(engine, rows)


def test_the_cli_reports_a_usage_error_for_a_bad_size(engine, monkeypatch, capsys) -> None:
    from pipelines.cli import main

    monkeypatch.setenv("PIPELINE_DATABASE_URL", engine.url.render_as_string(hide_password=False))
    assert main(["bench", "--rows", "10"]) == 2
    assert "usage error" in capsys.readouterr().err
    assert main(["bench", "--rows", "1000"]) == 0
    assert json.loads(capsys.readouterr().out)["synthetic"] is True
