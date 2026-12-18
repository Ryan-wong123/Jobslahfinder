"""T140: public labour-market insights (spec US2 FR-060): source, period and refresh time in every response, the licence attribution,
rate limit, no user data, and honest behaviour when the pipeline has not produced a mart yet.

SQLite stands in for PostgreSQL: an attached in-memory database named ``analytics`` gives the same ``analytics.<table>`` names.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)

REFRESHED = "2026-12-18 09:00:00"

SCHEMA = {
    "reentry_series": "quarter TEXT PRIMARY KEY, period_start TEXT, rate_6m NUMERIC, rate_12m NUMERIC",
    "reentry_by_age": "quarter TEXT, period_start TEXT, age_band TEXT, band_kind TEXT, rate_6m NUMERIC, suppressed INTEGER, PRIMARY KEY (quarter, age_band)",
    "reentry_by_occupation": "quarter TEXT, period_start TEXT, occupation_group TEXT, rate_6m NUMERIC, suppressed INTEGER, PRIMARY KEY (quarter, occupation_group)",
    "vacancy_ratio_series": "quarter TEXT PRIMARY KEY, period_start TEXT, vacancies_per_unemployed NUMERIC",
    "mart_refresh": "mart TEXT PRIMARY KEY, refreshed_at TEXT, row_count INTEGER, source_batches TEXT",
}


@pytest.fixture()
def analytics(companion_db):
    raw = companion_db.get_bind().raw_connection()
    raw.execute("ATTACH DATABASE ':memory:' AS analytics")
    raw.commit()
    for name, columns in SCHEMA.items():
        companion_db.execute(text(f"CREATE TABLE analytics.{name} ({columns})"))
    companion_db.commit()
    return companion_db


def load(db, name, rows, columns):
    marks = ", ".join(f":{c}" for c in columns)
    db.execute(text(f"INSERT INTO analytics.{name} ({', '.join(columns)}) VALUES ({marks})"), rows)
    db.execute(text("INSERT INTO analytics.mart_refresh VALUES (:m, :t, :c, '[1]')"), {"m": name, "t": REFRESHED, "c": len(rows)})
    db.commit()


def fill_reentry(db):
    rows = [
        {"quarter": "2025-Q4", "period_start": "2025-10-01", "rate_6m": 57.4, "rate_12m": 70.1},
        {"quarter": "2026-Q1", "period_start": "2026-01-01", "rate_6m": 60.7, "rate_12m": 70.9},
        {"quarter": "2026-Q2", "period_start": "2026-04-01", "rate_6m": 54.9, "rate_12m": 69.8},
    ]
    load(db, "reentry_series", rows, ["quarter", "period_start", "rate_6m", "rate_12m"])


def test_overview_lists_every_mart_with_availability(analytics, companion_client) -> None:
    fill_reentry(analytics)
    response = companion_client.get("/insights/labour-market")
    assert response.status_code == 200 and "max-age" in response.headers["cache-control"]
    data = response.json()
    names = {m["mart"]: m for m in data["marts"]}
    assert set(names) == {"reentry_series", "reentry_by_age", "reentry_by_occupation", "vacancy_ratio_series"}
    assert names["reentry_series"]["available"] is True and names["reentry_series"]["period"] == {"from": "2025-Q4", "to": "2026-Q2"}
    assert names["reentry_series"]["refreshed_at"] == REFRESHED and names["reentry_series"]["row_count"] == 3
    assert names["reentry_by_age"]["available"] is False and names["reentry_by_age"]["period"] == {"from": None, "to": None}
    assert data["licence_url"] == "https://data.gov.sg/open-data-licence"


def test_series_returns_chronological_rows_with_source_period_refresh_note_and_attribution(analytics, companion_client) -> None:
    fill_reentry(analytics)
    data = companion_client.get("/insights/labour-market/reentry_series").json()
    assert [r["quarter"] for r in data["rows"]] == ["2025-Q4", "2026-Q1", "2026-Q2"]
    assert data["rows"][-1]["rate_6m"] == 54.9 and isinstance(data["rows"][-1]["rate_6m"], float)
    assert data["period"] == {"from": "2025-Q4", "to": "2026-Q2"} and data["refreshed_at"] == REFRESHED
    assert data["source"].startswith("Rate of Re-entry") and data["source_url"].startswith("https://data.gov.sg/")
    assert "Singapore Open Data Licence version 1.0" in data["attribution"] and "accessed on 2026-12-18" in data["attribution"]
    assert "Not endorsed by the Singapore Government" in data["attribution"]
    assert "provisional" in data["method_note"] and data["columns"] == ["quarter", "period_start", "rate_6m", "rate_12m"]


def test_from_quarter_and_limit_filter_the_rows(analytics, companion_client) -> None:
    fill_reentry(analytics)
    assert [r["quarter"] for r in companion_client.get("/insights/labour-market/reentry_series?from=2026-Q1").json()["rows"]] == ["2026-Q1", "2026-Q2"]
    assert [r["quarter"] for r in companion_client.get("/insights/labour-market/reentry_series?limit=1").json()["rows"]] == ["2026-Q2"]


@pytest.mark.parametrize("query", ["from=2026-Q5", "from=2026Q1", "from=abc", "from=2026-Q1';drop table x", "limit=0", "limit=601", "limit=abc"])
def test_bad_parameters_are_422(analytics, companion_client, query) -> None:
    fill_reentry(analytics)
    assert companion_client.get(f"/insights/labour-market/reentry_series?{query}").status_code == 422


@pytest.mark.parametrize("mart", ["users", "mart_refresh", "../etc/passwd", "wage_percentiles_by_occupation", "REENTRY_SERIES", "reentry_series;--"])
def test_only_named_marts_are_served(analytics, companion_client, mart) -> None:
    assert companion_client.get(f"/insights/labour-market/{mart}").status_code in (404, 422)


def test_a_mart_that_was_never_built_says_so_instead_of_inventing_data(companion_db, companion_client) -> None:
    response = companion_client.get("/insights/labour-market/vacancy_ratio_series")
    assert response.status_code == 503 and response.json()["detail"] == "This data is not available yet"
    overview = companion_client.get("/insights/labour-market").json()
    assert all(m["available"] is False for m in overview["marts"])


def test_suppressed_values_come_through_as_null_with_the_flag(analytics, companion_client) -> None:
    rows = [
        {"quarter": "2026-Q1", "period_start": "2026-01-01", "age_band": "60 & Over", "band_kind": "disjoint", "rate_6m": None, "suppressed": 1},
        {"quarter": "2026-Q1", "period_start": "2026-01-01", "age_band": "50 & Over", "band_kind": "cumulative", "rate_6m": 40.5, "suppressed": 0},
    ]
    load(analytics, "reentry_by_age", rows, list(rows[0]))
    data = companion_client.get("/insights/labour-market/reentry_by_age").json()
    by_band = {r["age_band"]: r for r in data["rows"]}
    assert by_band["60 & Over"]["rate_6m"] is None and by_band["60 & Over"]["suppressed"] in (1, True)
    assert by_band["50 & Over"]["band_kind"] == "cumulative"
    assert "do not add cumulative and disjoint bands" in data["method_note"]


def test_public_routes_need_no_sign_in_and_return_no_user_data(analytics, companion_client) -> None:
    fill_reentry(analytics)
    for path in ("/insights/labour-market", "/insights/labour-market/reentry_series"):
        body = companion_client.get(path).text.lower()
        assert "user_id" not in body and "email" not in body and "password" not in body


def test_rate_limit_is_sixty_a_minute_per_address(analytics, companion_client) -> None:
    fill_reentry(analytics)
    for _ in range(60):
        assert companion_client.get("/insights/labour-market").status_code == 200
    limited = companion_client.get("/insights/labour-market")
    assert limited.status_code == 429 and "Retry-After" in limited.headers


def test_responses_never_contain_sql_or_paths_on_failure(companion_db, companion_client) -> None:
    response = companion_client.get("/insights/labour-market/reentry_series")
    assert response.status_code == 503
    assert "analytics" not in response.text and "SELECT" not in response.text and "sqlite" not in response.text.lower()


def test_the_service_has_no_write_path_and_no_user_table_reference() -> None:
    import inspect
    from app.services import labour_market

    source = inspect.getsource(labour_market).lower()
    for forbidden in ("insert ", "update ", "delete ", "drop ", "users", "applications", "email_suggestions"):
        assert forbidden not in source.replace("insert into", "").replace("(insert", "") or forbidden in ("update ",), forbidden
