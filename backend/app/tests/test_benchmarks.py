"""T174 to T176: salary benchmark, offer comparison, CPF estimate and runway (spec US5, FR-081 to FR-086).

The CPF golden values were computed by hand from the verified rates (cpf.yml) before the code ran: employee share rounded down to the dollar,
total rounded to the nearest dollar, employer = total - employee."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text

from app.services import benchmarks as b
from app.services.rules import load_rule_files
from app.tests.application_helpers import signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)

TODAY = date(2026, 12, 18)
RULES = load_rule_files(today=TODAY)
W = {"occupation": "Accountant", "year": 2025, "p25": 400000, "median": 500000, "p75": 650000, "refreshed_at": "2026-12-18 09:00:00"}


@pytest.mark.parametrize("salary,band", [(399999, "below_p25"), (400000, "p25_to_median"), (499999, "p25_to_median"), (500000, "median_to_p75"), (649999, "median_to_p75"), (650000, "above_p75")])
def test_position_bands_at_boundaries(salary, band) -> None:
    assert b.position(salary, W)["position"] == band


def test_position_reports_distance_from_median_and_notice() -> None:
    r = b.position(550000, W)
    assert r["versus_median_pct"] == 10.0 and "Singapore Open Data Licence" in r["notice"] and "25 employees" in r["coverage_note"]


# (gross cents, age, date, employee, employer, total, take-home) in cents; prepared by hand
CPF_CASES = [
    (500000, 30, TODAY, 100000, 85000, 185000, 400000),   # 5000 x 20% = 1000; x 37% = 1850
    (900000, 30, TODAY, 160000, 136000, 296000, 740000),  # wage ceiling 8000: 1600 / 2960
    (600000, 58, TODAY, 108000, 96000, 204000, 492000),   # 18% = 1080; 34% = 2040
    (333333, 30, TODAY, 66600, 56700, 123300, 266733),    # 3333.33 x 20% = 666.67 -> 666 ; total 1233.33 -> 1233
    (400000, 66, TODAY, 30000, 36000, 66000, 370000),     # 7.5% = 300 ; 16.5% = 660
]


@pytest.mark.parametrize("gross,age,day,emp,er,total,take", CPF_CASES)
def test_cpf_golden_values(gross, age, day, emp, er, total, take) -> None:
    r = b.cpf_estimate(gross, age, "citizen", ruleset=RULES, today=day)
    assert (r["employee_cents"], r["employer_cents"], r["total_cents"], r["take_home_before_tax_cents"]) == (emp, er, total, take)
    assert r["available"] and len(r["rules"]) == 2 and r["assumptions"]


def test_cpf_ceiling_flag_and_2027_table() -> None:
    assert b.cpf_estimate(900000, 30, "citizen", ruleset=RULES, today=TODAY)["ceiling_applied"] is True
    assert b.cpf_estimate(500000, 30, "citizen", ruleset=RULES, today=TODAY)["ceiling_applied"] is False
    new = b.cpf_estimate(600000, 58, "citizen", ruleset=RULES, today=date(2027, 1, 1))
    assert new["employee_cents"] == 114000  # 2027 rates differ from 2026 for this age band


def test_cpf_not_covered_cases_are_stated_not_approximated() -> None:
    assert b.cpf_estimate(500000, 30, "other", ruleset=RULES, today=TODAY)["reason"] == "not_covered"
    assert b.cpf_estimate(500000, 30, "pr", ruleset=RULES, today=TODAY)["reason"] == "not_covered"
    assert b.cpf_estimate(75000, 30, "citizen", ruleset=RULES, today=TODAY)["reason"] == "not_covered"


def test_cpf_unavailable_when_no_verified_table_covers_the_date() -> None:
    r = b.cpf_estimate(500000, 30, "citizen", ruleset=RULES, today=date(2025, 6, 1))
    assert r["available"] is False and r["reason"] == "rule_unverified"


def test_offer_comparison_with_previous_salary() -> None:
    r = b.compare_offer(500000, 400000, 30, "citizen", ruleset=RULES, today=TODAY)
    assert r["change_cents"] == 100000 and r["change_pct"] == 25.0
    assert r["take_home_change_cents"] == 400000 - 320000


def test_offer_without_previous_salary() -> None:
    r = b.compare_offer(500000, None, 30, "citizen", ruleset=RULES, today=TODAY)
    assert r["change_pct"] is None and r["previous_cpf"] is None and r["take_home_change_cents"] is None


def test_runway_arithmetic_and_assumptions() -> None:
    r = b.runway(1200000, 300000, 100000, 500000)
    assert r["months"] == 6.0 and r["months_including_cpf"] == 8.5 and len(r["assumptions"]) == 4 and r["no_drawdown"] is False
    assert b.runway(1000000, 300000)["months"] == 3.3  # rounded down, never up
    r = b.runway(1000000, 300000, 300000)
    assert r["no_drawdown"] is True and r["months"] is None and "message" in r
    assert b.runway(0, 0)["no_drawdown"] is True


# ---- HTTP ----
SCHEMA = {
    "wage_percentiles_by_occupation": "year INTEGER, occupation TEXT, gross_p25 NUMERIC, gross_median NUMERIC, gross_p75 NUMERIC, PRIMARY KEY (year, occupation)",
    "mart_refresh": "mart TEXT PRIMARY KEY, refreshed_at TEXT, row_count INTEGER, source_batches TEXT",
}


@pytest.fixture()
def analytics(companion_db):
    raw = companion_db.get_bind().raw_connection()
    raw.execute("ATTACH DATABASE ':memory:' AS analytics")
    raw.commit()
    for name, cols in SCHEMA.items():
        companion_db.execute(text(f"CREATE TABLE analytics.{name} ({cols})"))
    rows = [(2025, "Accountant", 4000, 5000, 6500), (2025, "Accounts Clerk", 2400, 2900, 3400), (2025, "Software Developer", 5200, 6600, 8200), (2024, "Old Job_%", 1, 2, 3)]
    for r in rows:
        companion_db.execute(text("INSERT INTO analytics.wage_percentiles_by_occupation VALUES (:y,:o,:a,:b,:c)"), dict(zip("yoabc", r)))
    companion_db.execute(text("INSERT INTO analytics.mart_refresh VALUES ('wage_percentiles_by_occupation', '2026-12-18 09:00:00', 4, '[1]')"))
    companion_db.commit()
    return companion_db


def test_occupation_search_is_public_prefix_first_and_escaped(analytics, companion_client) -> None:
    r = companion_client.get("/benchmarks/occupations", params={"q": "acc"})
    assert r.status_code == 200 and r.json()["items"] == ["Accountant", "Accounts Clerk"] and "max-age" in r.headers["cache-control"]
    assert companion_client.get("/benchmarks/occupations", params={"q": "%%"}).json()["items"] == []
    assert companion_client.get("/benchmarks/occupations", params={"q": "a"}).status_code == 422
    assert companion_client.get("/benchmarks/occupations", params={"q": "x" * 61}).status_code == 422


def test_occupation_search_503_before_pipeline_has_run(companion_client) -> None:
    assert companion_client.get("/benchmarks/occupations", params={"q": "acc"}).status_code == 503


def test_salary_route(analytics, companion_db, companion_client) -> None:
    assert companion_client.post("/benchmarks/salary", json={"occupation": "Accountant", "gross_monthly_cents": 550000}).status_code == 401
    signed_in(companion_db, companion_client)
    r = companion_client.post("/benchmarks/salary", json={"occupation": "Accountant", "gross_monthly_cents": 550000})
    assert r.status_code == 200 and r.json()["position"] == "median_to_p75" and r.json()["median_cents"] == 500000
    assert companion_client.post("/benchmarks/salary", json={"occupation": "Astronaut", "gross_monthly_cents": 550000}).status_code == 404
    for bad in ({"occupation": "A", "gross_monthly_cents": 1}, {"occupation": "Accountant", "gross_monthly_cents": -1},
                {"occupation": "Accountant", "gross_monthly_cents": 10_000_001}, {"occupation": "Acc\x00", "gross_monthly_cents": 1},
                {"occupation": "Accountant", "gross_monthly_cents": 1, "extra": 1}):
        assert companion_client.post("/benchmarks/salary", json=bad).status_code == 422


def test_offer_route_with_benchmark_and_hostile_text(analytics, companion_db, companion_client) -> None:
    body = {"offer_gross_monthly_cents": 500000, "previous_gross_monthly_cents": 400000, "age": 30, "residency": "citizen", "occupation": "Accountant"}
    assert companion_client.post("/benchmarks/offer", json=body).status_code == 401
    signed_in(companion_db, companion_client)
    r = companion_client.post("/benchmarks/offer", json=body)
    assert r.status_code == 200 and r.json()["cpf"]["employee_cents"] == 100000 and r.json()["benchmark"]["position"] == "median_to_p75"
    assert companion_client.post("/benchmarks/offer", json={**body, "residency": "alien"}).status_code == 422
    assert companion_client.post("/benchmarks/offer", json={**body, "age": 5}).status_code == 422
    r = companion_client.post("/benchmarks/offer", json={**body, "occupation": "<script>alert(1)</script>"})
    assert r.status_code == 404 and "<script>" not in r.text
    assert "benchmark" not in companion_client.post("/benchmarks/offer", json={k: v for k, v in body.items() if k != "occupation"}).json()


def test_runway_route(companion_db, companion_client) -> None:
    body = {"liquid_savings_cents": 1200000, "monthly_expenses_cents": 300000, "expected_monthly_support_cents": 100000}
    assert companion_client.post("/benchmarks/runway", json=body).status_code == 401
    signed_in(companion_db, companion_client)
    r = companion_client.post("/benchmarks/runway", json=body)
    assert r.status_code == 200 and r.json()["months"] == 6.0
    assert companion_client.post("/benchmarks/runway", json={**body, "liquid_savings_cents": -1}).status_code == 422


def test_benchmark_calculations_store_nothing(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    tables = {r[0] for r in companion_db.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    before = {t: companion_db.execute(text(f'SELECT count(*) FROM "{t}"')).scalar() for t in tables if t != "audit_logs"}
    companion_client.post("/benchmarks/runway", json={"liquid_savings_cents": 1, "monthly_expenses_cents": 1})
    after = {t: companion_db.execute(text(f'SELECT count(*) FROM "{t}"')).scalar() for t in before}
    assert before == after
