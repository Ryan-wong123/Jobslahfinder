"""T142: administrator pipeline views (spec FR-059): admin only, metadata only, stale sources flagged, audited without content.

SQLite stands in for PostgreSQL with an attached in-memory database named ``lake_raw``."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.models.enums import UserRole
from app.services import admin_data
from app.tests.application_helpers import audit_events
from app.tests.companion_support import companion_client, companion_db, login, make_user  # noqa: F401  (fixtures)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
DDL = [
    "CREATE TABLE lake_raw.sources (id INTEGER PRIMARY KEY, key TEXT, publisher TEXT, licence TEXT, dataset_id TEXT, cadence_days INTEGER, verified_on TEXT)",
    "CREATE TABLE lake_raw.batches (id INTEGER PRIMARY KEY, source_id INTEGER, source_url TEXT, fetched_at TEXT, sha256 TEXT, bytes INTEGER, row_count INTEGER, header TEXT, status TEXT)",
    "CREATE TABLE lake_raw.pipeline_runs (id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, outcome TEXT, git_sha TEXT, rows_by_layer TEXT)",
    "CREATE TABLE lake_raw.pipeline_check_results (id INTEGER PRIMARY KEY, run_id INTEGER, batch_id INTEGER, check_name TEXT, severity TEXT, passed INTEGER, observed TEXT)",
]


@pytest.fixture()
def lake(companion_db):
    raw = companion_db.get_bind().raw_connection()
    raw.execute("ATTACH DATABASE ':memory:' AS lake_raw")
    raw.commit()
    for statement in DDL:
        companion_db.execute(text(statement))
    companion_db.commit()
    return companion_db


def seed(db, *, fresh_days=10, stale_days=400):
    iso = lambda days: (NOW - timedelta(days=days)).isoformat()
    db.execute(text("INSERT INTO lake_raw.sources VALUES (1, 'wages', 'MOM', 'SODL', 'd_1', 365, '2026-12-18'), (2, 'vacancy', 'MOM', 'SODL', 'd_2', 100, '2026-12-18'), (3, 'never', 'MOM', 'SODL', 'd_3', 100, NULL)"))
    db.execute(text("INSERT INTO lake_raw.batches VALUES (1, 1, 'u', :a, :h, 10, 523, '[]', 'promoted'), (2, 2, 'u', :b, :h, 10, 114, '[]', 'promoted'), (3, 1, 'u', :a, :h2, 10, 5, '[]', 'quarantined')"), {"a": iso(fresh_days), "b": iso(stale_days), "h": "a" * 64, "h2": "b" * 64})
    db.execute(text("INSERT INTO lake_raw.pipeline_runs VALUES (1, :s, :f, 'failed', 'abc', :r), (2, :s2, :f2, 'partial', 'def', :r)"), {"s": iso(30), "f": iso(30), "s2": iso(1), "f2": iso(1), "r": json.dumps({"raw": {"batches": 3, "raw_rows": 700}, "analytics": {"reentry_series": 106}})})
    db.execute(text("INSERT INTO lake_raw.pipeline_check_results VALUES (1, 2, 3, 'rule.gross_percentiles_ordered', 'error', 0, :o), (2, 2, 1, 'rows.min', 'error', 1, :o2), (3, 2, 3, 'col.x.suppressed_marker', 'info', 1, :o2)"), {"o": json.dumps({"violating_rows": 2}), "o2": json.dumps({"rows": 523})})
    db.commit()


def admin_client(db, client):
    admin = make_user(db, "boss@example.com", UserRole.ADMIN)
    login(client, admin)
    return admin


def test_quality_reports_the_latest_run_failed_checks_and_stale_sources(lake, companion_client) -> None:
    seed(lake)
    admin_client(lake, companion_client)
    data = companion_client.get("/admin/data/quality").json()
    assert data["available"] is True and data["latest_run"]["id"] == 2 and data["latest_run"]["outcome"] == "partial"
    assert data["checks"] == {"total": 3, "failed": 1} and data["quarantined_batches"] == 1
    assert data["failed_checks"] == [{"check": "rule.gross_percentiles_ordered", "severity": "error", "observed": {"violating_rows": 2}}] or data["failed_checks"][0]["check"] == "rule.gross_percentiles_ordered"
    by_source = {s["source"]: s for s in data["sources"]}
    assert by_source["wages"]["stale"] is False and by_source["wages"]["rows"] == 523
    assert by_source["vacancy"]["stale"] is True  # 400 days old against a 100 day cadence
    assert by_source["never"]["stale"] is True and by_source["never"]["last_promoted_at"] is None
    assert set(data["stale_sources"]) == {"vacancy", "never"}


def test_runs_are_listed_newest_first_with_layer_totals_and_paginated(lake, companion_client) -> None:
    seed(lake)
    admin_client(lake, companion_client)
    data = companion_client.get("/admin/data/runs?page_size=1").json()
    assert data["total"] == 2 and [r["id"] for r in data["items"]] == [2]
    assert data["items"][0]["rows"] == {"raw": 703, "analytics": 106}
    assert [r["id"] for r in companion_client.get("/admin/data/runs?page=2&page_size=1").json()["items"]] == [1]


@pytest.mark.parametrize("query", ["page=0", "page=10001", "page_size=0", "page_size=101", "page=x"])
def test_pagination_limits(lake, companion_client, query) -> None:
    admin_client(lake, companion_client)
    assert companion_client.get(f"/admin/data/runs?{query}").status_code == 422


def test_when_the_pipeline_has_never_run_the_views_say_so(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    quality = companion_client.get("/admin/data/quality").json()
    runs = companion_client.get("/admin/data/runs").json()
    assert quality["available"] is False and quality["sources"] == [] and runs["available"] is False and runs["items"] == []


def test_non_admins_and_visitors_are_refused(companion_db, companion_client) -> None:
    for path in ("/admin/data/runs", "/admin/data/quality"):
        assert companion_client.get(path).status_code == 401
    member = make_user(companion_db, "member@example.com")
    login(companion_client, member)
    for path in ("/admin/data/runs", "/admin/data/quality"):
        assert companion_client.get(path).status_code == 403
    denied = audit_events(companion_db, "authorization.denied")  # the existing admin gate's event name
    assert [e.user_id for e in denied] == [member.id, member.id] and {e.details_json["reason"] for e in denied} == {"admin_role_required"}


def test_each_view_is_audited_by_name_only(lake, companion_client) -> None:
    seed(lake)
    admin = admin_client(lake, companion_client)
    companion_client.get("/admin/data/quality")
    companion_client.get("/admin/data/runs")
    events = audit_events(lake, "admin.data_view")
    assert [e.details_json for e in events] == [{"view": "quality"}, {"view": "runs"}] and {e.user_id for e in events} == {admin.id}


def test_responses_carry_no_raw_rows_or_user_data(lake, companion_client) -> None:
    seed(lake)
    admin_client(lake, companion_client)
    body = (companion_client.get("/admin/data/quality").text + companion_client.get("/admin/data/runs").text).lower()
    for forbidden in ("payload", "user_id", "password", "email", "posting"):
        assert forbidden not in body


def test_service_reads_only_pipeline_metadata() -> None:
    import inspect

    source = inspect.getsource(admin_data).lower()
    assert "raw_rows" not in source and "users" not in source and "from applications" not in source
    for write in ("insert ", "update ", "delete ", "drop "):
        assert write not in source


def test_quality_is_computed_against_the_given_clock(lake) -> None:
    seed(lake)
    soon = admin_data.quality(lake, now=NOW + timedelta(days=200))
    assert {s["source"]: s["stale"] for s in soon["sources"]}["wages"] is False  # 210 days of a 365 day cadence
    later = admin_data.quality(lake, now=NOW + timedelta(days=600))
    assert {s["source"]: s["stale"] for s in later["sources"]}["wages"] is True
