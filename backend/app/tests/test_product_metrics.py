"""T183: administrator product metrics are aggregate counts with small groups hidden, never from content columns (spec FR-068, FR-031)."""
from __future__ import annotations

import inspect

import pytest

from app.models.application import Application
from app.models.enums import UserRole
from app.services import product_metrics as pm
from app.tests.application_helpers import audit_events
from app.tests.companion_support import companion_client, companion_db, login, make_user  # noqa: F401  (fixtures)


def test_suppression_hides_small_groups_and_a_complement() -> None:
    assert pm.suppress({"a": 25, "b": 10}) == {"a": {"count": 25, "suppressed": False}, "b": {"count": 10, "suppressed": False}}
    one = pm.suppress({"a": 25, "b": 4, "c": 12, "d": 30})
    assert one["b"]["count"] is None and one["c"]["count"] is None  # b hidden, so the smallest other group c is hidden too
    assert one["a"]["count"] == 25 and one["d"]["count"] == 30
    two = pm.suppress({"a": 25, "b": 4, "c": 9})
    assert two["b"]["suppressed"] and two["c"]["suppressed"] and not two["a"]["suppressed"]
    assert pm.suppress({"a": 0})["a"] == {"count": None, "suppressed": True}  # a single group, zero is small too


def test_nothing_in_the_service_reads_a_content_column() -> None:
    source = inspect.getsource(pm)
    import re

    columns = set(re.findall(r"\b(?:User|Application|EmailSuggestion|RightsCheck|ActivityLogEntry)\.(\w+)", source))
    assert columns == {"role", "status", "state"}, columns  # the only model columns referenced are enumerated ones


def test_route_is_admin_only_audited_and_counts_correctly(companion_db, companion_client) -> None:
    assert companion_client.get("/admin/data/product-metrics").status_code == 401
    user = make_user(companion_db, "member@example.com")
    for i in range(12):
        companion_db.add(Application(user_id=user.id, title=f"Secret title {i}", company="Secret Co", status="APPLIED" if i < 11 else "SAVED", dedupe_key=f"{i:064d}"))
    companion_db.commit()
    login(companion_client, user)
    assert companion_client.get("/admin/data/product-metrics").status_code == 403
    companion_client.post("/auth/logout")
    admin = make_user(companion_db, "boss@example.com", UserRole.ADMIN)
    login(companion_client, admin)
    r = companion_client.get("/admin/data/product-metrics")
    assert r.status_code == 200
    data = r.json()
    apps = data["applications_by_status"]
    assert apps["APPLIED"] == {"count": 11, "suppressed": False}
    assert apps["SAVED"]["suppressed"] is True and apps["SAVED"]["count"] is None  # 1 saved
    assert all(apps[s]["suppressed"] for s in ("INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN"))
    assert data["users_by_role"]["USER"]["suppressed"] is True  # one member
    assert "Secret" not in r.text and "member@example.com" not in r.text and data["min_group_size"] == 10
    events = audit_events(companion_db, "admin.product_metrics_view")
    assert len(events) == 1 and events[0].user_id == admin.id
