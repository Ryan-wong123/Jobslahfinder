"""T078: smoke checks for SC-001, SC-002 and SC-011 (the performance policy needs measured evidence, not assertions).

These run on the in-memory test stack with a mocked AI provider, so they prove the application code adds no
meaningful delay. They do not measure the real provider or the production server. Budgets are the success criteria
themselves (30 s, 20 s, 120 s), so a failure means a real regression, not a flaky tight threshold. Timings are printed
(use ``pytest -s``) for the record.
"""
import json
import time
from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.main import app
from app.models import Application
from app.services import ai_gateway
from app.tests.application_helpers import add, add_profile, consent, signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401

SC_001_SECONDS = 30
SC_002_SECONDS = 20
SC_011_SECONDS = 120
PROVIDER_DELAY = 0.3  # a stand-in for network time; the budget still has a large margin


@pytest.fixture()
def slow_provider(monkeypatch):
    def fake(settings, system_instruction, contents):
        time.sleep(PROVIDER_DELAY)
        return json.dumps({"suggestions": ["Add a Docker project to your resume."]})

    monkeypatch.setattr(ai_gateway, "_call_provider", fake)


def test_sc_001_add_a_job_and_see_it_on_the_board(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    started = time.perf_counter()
    created = add(companion_client, title="Data Analyst", company="Acme", posting_text="SQL and Python " * 50)
    board = companion_client.get("/applications/board")
    elapsed = time.perf_counter() - started
    print(f"SC-001 add + board: {elapsed:.3f}s (budget {SC_001_SECONDS}s)")
    assert created.status_code == 201 and board.status_code == 200
    assert any(item["id"] == created.json()["id"] for rows in board.json()["columns"].values() for item in rows)
    assert elapsed < SC_001_SECONDS


def test_sc_002_fit_check_with_suggestions_returns_in_time(companion_db, companion_client, slow_provider) -> None:
    user = signed_in(companion_db, companion_client)
    add_profile(companion_db, user, ["python", "sql"])
    consent(companion_client)
    application = add(companion_client, posting_text="Python, SQL and Docker. " * 200).json()
    started = time.perf_counter()
    response = companion_client.post(f"/applications/{application['id']}/fit-check", json={"include_suggestions": True})
    elapsed = time.perf_counter() - started
    print(f"SC-002 fit check (mock provider {PROVIDER_DELAY}s): {elapsed:.3f}s (budget {SC_002_SECONDS}s)")
    assert response.status_code == 201 and response.json()["suggestions"]
    assert PROVIDER_DELAY <= elapsed < SC_002_SECONDS


def test_sc_011_export_of_1000_applications_is_ready_in_time(companion_db, companion_client, tmp_path) -> None:
    import hashlib

    from app.core.config import get_settings as settings_dependency

    user = signed_in(companion_db, companion_client)
    companion_db.add_all(
        Application(
            user_id=user.id, title=f"Role {i}", company="Acme", status="SAVED", posting_text="text " * 100,
            dedupe_key=hashlib.sha256(f"perf|{i}".encode()).hexdigest(), applied_on=datetime.now(UTC).date(),
        )
        for i in range(1000)
    )
    companion_db.commit()
    settings = get_settings().model_copy(update={"upload_dir": tmp_path})
    app.dependency_overrides[settings_dependency] = lambda: settings
    try:
        from app.tests.companion_support import USER_PASSWORD

        started = time.perf_counter()
        response = companion_client.post("/me/export", json={"password": USER_PASSWORD})
        elapsed = time.perf_counter() - started
    finally:
        app.dependency_overrides.pop(settings_dependency, None)
    print(f"SC-011 export of 1000 applications: {elapsed:.3f}s, {len(response.content)} bytes (budget {SC_011_SECONDS}s)")
    assert response.status_code == 200 and elapsed < SC_011_SECONDS
