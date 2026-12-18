"""T134: data contracts and batch validation, including the seeded faults (FR-055, FR-056, SC-102).

The good files are the real downloads under ``tests/fixtures``. Faults are injected into copies of those files at test time, so no
fabricated data is ever committed as if it were real."""
from __future__ import annotations

import csv
import io
from decimal import Decimal
from pathlib import Path

import pytest

from pipelines.contracts import ContractError, load_contracts, parse_contract, quarter_start, validate

FIXTURES = Path(__file__).parent / "fixtures"
CONTRACTS = load_contracts()
FILES = {
    "mom_resident_occupational_wages_2025": "resident_occupational_wages_2025.csv",
    "mom_reentry_6m_quarterly_overall": "reentry_6m_quarterly_overall.csv",
    "mom_reentry_12m_quarterly_overall": "reentry_12m_quarterly_overall.csv",
    "mom_reentry_6m_quarterly_by_age": "reentry_6m_quarterly_by_age.csv",
    "mom_job_vacancy_to_unemployed_ratio_quarterly": "job_vacancy_to_unemployed_ratio_quarterly.csv",
}


def read(name: str):
    text = (FIXTURES / name).read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader.fieldnames or []), [dict(r) for r in reader]


def result(source: str, header=None, rows=None, **kw):
    h, r = read(FILES[source])
    return validate(CONTRACTS[source], header if header is not None else h, rows if rows is not None else r, **kw)


def failing(res):
    return {c.name for c in res.failed}


@pytest.mark.parametrize("source", sorted(FILES))
def test_the_real_files_satisfy_their_contracts(source) -> None:
    res = result(source)
    assert res.ok, [(c.name, c.observed) for c in res.failed]
    assert len(res.rows) >= CONTRACTS[source].min_rows


def test_every_shipped_contract_has_a_registry_source_and_parses() -> None:
    from pipelines.config import load_registry

    registry = load_registry()
    assert set(CONTRACTS) == {s.key for s in registry.sources.values() if s.downloadable}
    for key, contract in CONTRACTS.items():
        assert set(contract.column_names) == set(registry.sources[key].columns)


def test_types_are_exact_decimals_and_derived_period_start_is_added() -> None:
    res = result("mom_reentry_6m_quarterly_overall")
    first = res.rows[0]
    assert first["quarter"] == "2000-Q1" and first["reentry_rate_6mth"] == Decimal("77.2") and first["period_start"] == "2000-01-01"
    assert res.rows[-1]["period_start"] == "2026-04-01"
    wages = result("mom_resident_occupational_wages_2025").rows[0]
    assert wages["year"] == 2025 and isinstance(wages["mthly_gross_wage_50_pctile"], Decimal)


def test_the_suppression_marker_is_typed_null_and_reported_not_failed() -> None:
    res = result("mom_reentry_6m_quarterly_by_age")
    assert res.ok
    marker = next(c for c in res.checks if c.name == "col.reentry_rate_6mth.suppressed_marker")
    assert marker.severity == "info" and marker.observed["suppressed_rows"] == 11
    assert sum(1 for r in res.rows if r["reentry_rate_6mth"] is None) == 11


# ----------------------------------------------------------------- seeded faults (10 or more) -------------------------------

WAGES = "mom_resident_occupational_wages_2025"


def wages_with(mutate):
    header, rows = read(FILES[WAGES])
    header, rows = mutate(header, [dict(r) for r in rows])
    return result(WAGES, header, rows)


def test_fault_missing_column() -> None:
    res = wages_with(lambda h, r: ([c for c in h if c != "occ_desc"], r))
    assert "schema.columns" in failing(res) and res.rows == []


def test_fault_extra_column() -> None:
    res = wages_with(lambda h, r: (h + ["surprise"], r))
    assert "schema.columns" in failing(res)


def test_fault_duplicate_header() -> None:
    res = wages_with(lambda h, r: (h + [h[0]], r))
    assert "schema.columns" in failing(res)


def test_fault_text_in_a_numeric_column() -> None:
    def mutate(h, r):
        r[3]["mthly_gross_wage_50_pctile"] = "n.a."
        return h, r
    assert "col.mthly_gross_wage_50_pctile.type" in failing(wages_with(mutate))


def test_fault_percentile_order_broken() -> None:
    def mutate(h, r):
        r[5]["mthly_gross_wage_25_pctile"], r[5]["mthly_gross_wage_75_pctile"] = "9999", "100"
        return h, r
    assert "rule.gross_percentiles_ordered" in failing(wages_with(mutate))


def test_fault_duplicate_key() -> None:
    def mutate(h, r):
        r.append(dict(r[0]))
        return h, r
    assert "unique.year+occ_desc" in failing(wages_with(mutate))


def test_fault_empty_file() -> None:
    res = wages_with(lambda h, r: (h, []))
    assert "rows.min" in failing(res)


def test_fault_truncated_rows() -> None:
    res = wages_with(lambda h, r: (h, r[:50]))
    assert "rows.min" in failing(res)


def test_fault_blank_required_value() -> None:
    def mutate(h, r):
        r[7]["occ_desc"] = "   "
        return h, r
    assert "col.occ_desc.null" in failing(wages_with(mutate))


def test_fault_value_out_of_range_and_negative() -> None:
    def mutate(h, r):
        r[1]["mthly_basic_wage_50_pctile"] = "-5"
        r[2]["mthly_basic_wage_75_pctile"] = "9999999"
        return h, r
    assert "col.mthly_basic_wage_50_pctile.range" in failing(wages_with(mutate))


def test_fault_mixed_reference_years() -> None:
    def mutate(h, r):
        r[0]["year"] = "2024"
        return h, r
    assert "rule.single_reference_year" in failing(wages_with(mutate))


def test_fault_header_shifted_one_column() -> None:
    def mutate(h, r):
        shifted = h[1:] + h[:1]
        return shifted, [{k: v for k, v in zip(shifted, row.values())} for row in r]
    res = wages_with(mutate)
    assert not res.ok


@pytest.mark.parametrize("bad", ["1e3", "NaN", "Infinity", "12,5", "0x10", "7.1234567", "1" * 30])
def test_fault_exotic_numbers_are_refused(bad) -> None:
    def mutate(h, r):
        r[0]["mthly_gross_wage_50_pctile"] = bad
        return h, r
    assert "col.mthly_gross_wage_50_pctile.type" in failing(wages_with(mutate))


def test_fault_too_long_text() -> None:
    def mutate(h, r):
        r[0]["occ_desc"] = "x" * 201
        return h, r
    assert "col.occ_desc.length" in failing(wages_with(mutate))


# series files

REENTRY = "mom_reentry_6m_quarterly_overall"


def test_fault_missing_quarter_breaks_continuity() -> None:
    h, r = read(FILES[REENTRY])
    res = validate(CONTRACTS[REENTRY], h, r[:40] + r[41:])
    assert "series.contiguous_periods" in failing(res)
    assert next(c for c in res.checks if c.name == "series.contiguous_periods").observed["missing_periods"] == 1


def test_fault_bad_quarter_format_and_rate_over_100() -> None:
    h, r = read(FILES[REENTRY])
    r[3]["quarter"] = "2000-Q5"
    r[4]["reentry_rate_6mth"] = "101.5"
    res = validate(CONTRACTS[REENTRY], h, r)
    assert {"col.quarter.type", "col.reentry_rate_6mth.range"} <= failing(res)


def test_unknown_age_band_is_refused() -> None:
    h, r = read(FILES["mom_reentry_6m_quarterly_by_age"])
    r[0]["age1"] = "Teenagers"
    assert "col.age1.enum" in failing(validate(CONTRACTS["mom_reentry_6m_quarterly_by_age"], h, r))


def test_suppression_marker_is_not_allowed_where_the_contract_does_not_say_so() -> None:
    h, r = read(FILES[REENTRY])
    r[0]["reentry_rate_6mth"] = "s"
    assert "col.reentry_rate_6mth.type" in failing(validate(CONTRACTS[REENTRY], h, r))


def test_a_large_drop_against_the_previous_batch_is_flagged() -> None:
    h, r = read(FILES[REENTRY])
    ok = validate(CONTRACTS[REENTRY], h, r, previous_row_count=len(r))
    assert ok.ok
    bad = validate(CONTRACTS[REENTRY], h, r, previous_row_count=len(r) * 2)
    assert "rows.not_far_below_previous" in failing(bad)


def test_observed_values_hold_counts_never_row_contents() -> None:
    def mutate(h, r):
        r[0]["occ_desc"] = "SENSITIVE-" + "x" * 300
        return h, r
    res = wages_with(mutate)
    assert "SENSITIVE" not in repr([c.observed for c in res.checks])


def test_quarter_start() -> None:
    assert [quarter_start(q) for q in ("2000-Q1", "2026-Q2", "2025-Q3", "2025-Q4")] == ["2000-01-01", "2026-04-01", "2025-07-01", "2025-10-01"]
    with pytest.raises(ValueError):
        quarter_start("2025-Q0")


@pytest.mark.parametrize(
    "document",
    [
        None, {}, {"source": "s", "staging_table": "Bad-Name", "min_rows": 1, "columns": [{"name": "a", "type": "int"}]},
        {"source": "s", "staging_table": "t", "min_rows": 1, "columns": [{"name": "a", "type": "blob"}]},
        {"source": "s", "staging_table": "t", "min_rows": 1, "columns": [{"name": "a", "type": "int"}, {"name": "a", "type": "int"}]},
        {"source": "s", "staging_table": "t", "min_rows": 1, "columns": [{"name": "a", "type": "int"}], "unique": [["b"]]},
        {"source": "s", "staging_table": "t", "min_rows": 1, "columns": [{"name": "a", "type": "int"}], "row_rules": [{"name": "x", "type": "ordered", "columns": ["z"]}]},
        {"source": "s", "staging_table": "t", "min_rows": 1, "columns": [{"name": "a; drop table x", "type": "int"}]},
    ],
)
def test_malformed_contracts_are_rejected(document) -> None:
    with pytest.raises(ContractError):
        parse_contract(document)
