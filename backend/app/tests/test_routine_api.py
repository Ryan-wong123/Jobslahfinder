"""T045: weekly goal, progress, streak, check-ins, nudges (FR-015 to FR-018, FR-037)."""
import json
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import AuditLog, CheckIn, EmailDelivery, User, WeeklyGoal
from app.security.encryption import decrypt_mail_payload
from app.services import routine as routine_service
from app.services.applications import send_due_reminders
from app.tests.application_helpers import add, audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db, make_user  # noqa: F401  (fixtures)

WEDNESDAY = date(2026, 12, 9)  # week runs Monday 7 Dec to Sunday 13 Dec
FORBIDDEN = ("fail", "behind", "lazy", "miss", "lost", "only", "must", "should", "shame", "guilt", "give up", "urgent", "falling")


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr(routine_service, "today_sgt", lambda: WEDNESDAY)


def apply_on(client, day: date, title: str = "Job") -> None:
    response = add(client, title=title, status="APPLIED", applied_on=day.isoformat())
    assert response.status_code == 201, response.text


def set_goal(client, target=2, **extra):
    return client.put("/routine/goal", json={"target_per_week": target, **extra})


def test_default_view_stores_nothing(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    body = companion_client.get("/routine").json()
    assert body["goal_set"] is False and body["target_per_week"] == 5
    assert body["applied_this_week"] == 0 and body["streak_weeks"] == 0
    assert body["week_start"] == "2026-12-07" and body["week_end"] == "2026-12-13"
    assert body["email_reminders_enabled"] is False
    assert companion_db.scalar(select(WeeklyGoal)) is None


def test_goal_bounds_and_strict_types(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for payload in [
        {}, {"target_per_week": 0}, {"target_per_week": 51}, {"target_per_week": "5"}, {"target_per_week": 5.5},
        {"target_per_week": True}, {"target_per_week": 3, "nudges_enabled": "yes"},
        {"target_per_week": 3, "email_reminders_enabled": 1}, {"target_per_week": 3, "extra": 1},
    ]:
        response = companion_client.put("/routine/goal", json=payload)
        assert response.status_code == 422, payload
        assert response.json() == {"detail": "Invalid request."}
    assert set_goal(companion_client, 1).json()["target_per_week"] == 1
    assert set_goal(companion_client, 50).json()["target_per_week"] == 50


def test_goal_keeps_omitted_preferences_and_is_audited_without_content(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    body = set_goal(companion_client, 3, nudges_enabled=False, email_reminders_enabled=True).json()
    assert body["nudges_enabled"] is False and body["email_reminders_enabled"] is True
    assert body["email_opt_in_prompted"] is True and body["nudge"] is None
    again = set_goal(companion_client, 4).json()
    assert again["target_per_week"] == 4 and again["nudges_enabled"] is False and again["email_reminders_enabled"] is True
    entries = audit_events(companion_db, "routine.goal_set")
    assert len(entries) == 2
    assert entries[0].details_json == {"target_per_week": 3, "nudges_enabled": False, "email_reminders_enabled": True}


def test_email_is_off_unless_explicitly_enabled(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    assert set_goal(companion_client, 2).json()["email_reminders_enabled"] is False
    assert set_goal(companion_client, 2, email_reminders_enabled=True).json()["email_reminders_enabled"] is True
    assert set_goal(companion_client, 2, email_reminders_enabled=False).json()["email_reminders_enabled"] is False


def test_progress_counts_only_this_singapore_week(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    set_goal(companion_client, 2)
    apply_on(companion_client, date(2026, 12, 7), "Mon")
    apply_on(companion_client, date(2026, 12, 6), "Previous Sunday")
    apply_on(companion_client, date(2026, 12, 14), "Next Monday")
    body = companion_client.get("/routine").json()
    assert body["applied_this_week"] == 1 and body["goal_met"] is False
    apply_on(companion_client, date(2026, 12, 8), "Tue")
    body = companion_client.get("/routine").json()
    assert body["applied_this_week"] == 2 and body["goal_met"] is True


def test_week_start_handles_boundaries() -> None:
    assert routine_service.week_start(date(2026, 12, 7)) == date(2026, 12, 7)
    assert routine_service.week_start(date(2026, 12, 13)) == date(2026, 12, 7)
    assert routine_service.week_start(date(2026, 12, 14)) == date(2026, 12, 14)
    assert routine_service.week_start(date(2026, 12, 9), starts_on=7) == date(2026, 12, 6)


def test_streak_counts_consecutive_weeks_and_resets_without_shaming(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    set_goal(companion_client, 2)
    for week_offset in (1, 2):
        for index in range(2):
            apply_on(companion_client, date(2026, 12, 8) - timedelta(weeks=week_offset), f"w{week_offset}-{index}")
    body = companion_client.get("/routine").json()
    assert body["streak_weeks"] == 2  # this week still in progress and does not break it
    assert "2 weeks in a row" in body["streak_message"]
    for index in range(2):
        apply_on(companion_client, date(2026, 12, 8), f"now-{index}")
    assert companion_client.get("/routine").json()["streak_weeks"] == 3
    # A gap three weeks back ends the run there; a missed last week resets it to zero.
    apply_on(companion_client, date(2026, 11, 3), "old")
    assert companion_client.get("/routine").json()["streak_weeks"] == 3


def test_missed_week_resets_streak_with_neutral_wording(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    set_goal(companion_client, 2)
    for index in range(2):
        apply_on(companion_client, date(2026, 11, 24), f"two-weeks-ago-{index}")
    body = companion_client.get("/routine").json()
    assert body["streak_weeks"] == 0
    assert body["streak_message"] == routine_service.STREAK_NONE
    for text in (body["streak_message"], routine_service.NUDGE_TEXT, routine_service.streak_message(1), routine_service.streak_message(5)):
        assert not any(word in text.lower() for word in FORBIDDEN), text


def test_streak_message_singular(companion_db, companion_client) -> None:
    assert "1 week in a row" in routine_service.streak_message(1)


def test_check_in_create_list_delete_and_audit_without_note(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    created = companion_client.post("/routine/check-ins", json={"rating": 4, "note": "  felt hopeful, secret note  "})
    assert created.status_code == 201
    body = created.json()
    assert body["rating"] == 4 and body["note"] == "felt hopeful, secret note" and set(body) == {"id", "rating", "note", "created_at"}
    assert companion_db.get(CheckIn, body["id"]).user_id == user.id
    entry = audit_events(companion_db, "checkin.create")[0]
    assert entry.details_json == {"rating": 4} and "secret" not in str(entry.details_json)
    blank = companion_client.post("/routine/check-ins", json={"rating": 2, "note": "   "}).json()
    assert blank["note"] is None
    listed = companion_client.get("/routine/check-ins").json()
    assert [row["id"] for row in listed] == [blank["id"], body["id"]]
    assert companion_client.get("/routine/check-ins?page_size=1").json()[0]["id"] == blank["id"]
    assert companion_client.get("/routine/check-ins?page=2&page_size=1").json()[0]["id"] == body["id"]
    assert companion_client.delete(f"/routine/check-ins/{body['id']}").status_code == 204
    assert companion_db.get(CheckIn, body["id"]) is None
    assert len(audit_events(companion_db, "checkin.delete")) == 1


@pytest.mark.parametrize(
    "payload",
    [{}, {"rating": 0}, {"rating": 6}, {"rating": "3"}, {"rating": True}, {"rating": 3.5},
     {"rating": 3, "note": "x" * 1001}, {"rating": 3, "note": "a\x00b"}, {"rating": 3, "extra": 1}, {"rating": 3, "note": 5}],
)
def test_check_in_validation(companion_db, companion_client, payload) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post("/routine/check-ins", json=payload)
    assert response.status_code == 422 and response.json() == {"detail": "Invalid request."}
    assert companion_db.scalar(select(CheckIn)) is None


def test_list_pagination_limits(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for query in ("page=0", "page_size=0", "page_size=101", "page=10001", "page_size=abc"):
        assert companion_client.get(f"/routine/check-ins?{query}").status_code == 422, query


def test_check_in_rate_limit_is_ten_per_day(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for _ in range(10):
        assert companion_client.post("/routine/check-ins", json={"rating": 3}).status_code == 201
    blocked = companion_client.post("/routine/check-ins", json={"rating": 3})
    assert blocked.status_code == 429
    assert len(companion_db.scalars(select(CheckIn)).all()) == 10


def test_check_ins_are_private_and_foreign_access_is_a_plain_404(companion_db, companion_client) -> None:
    owner = make_user(companion_db, "other@example.com")
    mine = CheckIn(user_id=owner.id, rating=5, note="theirs only")
    companion_db.add(mine)
    companion_db.commit()
    signed_in(companion_db, companion_client)
    assert companion_client.get("/routine/check-ins").json() == []
    foreign = companion_client.delete(f"/routine/check-ins/{mine.id}")
    missing = companion_client.delete("/routine/check-ins/99999")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Not found"}
    assert companion_db.get(CheckIn, mine.id) is not None
    assert len(audit_events(companion_db, "authz.denied")) == 2


def test_unauthenticated_requests_are_rejected(companion_client) -> None:
    for method, path, body in [
        ("get", "/routine", None), ("put", "/routine/goal", {"target_per_week": 3}),
        ("post", "/routine/check-ins", {"rating": 3}), ("get", "/routine/check-ins", None),
        ("delete", "/routine/check-ins/1", None),
    ]:
        response = getattr(companion_client, method)(path, **({"json": body} if body else {}))
        assert response.status_code == 401, (method, path)


def test_routine_openapi_surface_is_exact(companion_client) -> None:
    paths = {p: sorted(m) for p, m in companion_client.get("/openapi.json").json()["paths"].items() if p.startswith("/routine")}
    assert paths == {
        "/routine": ["get"], "/routine/goal": ["put"],
        "/routine/check-ins": ["get", "post"], "/routine/check-ins/{check_in_id}": ["delete"],
    }


def _mail(db) -> list[dict]:
    settings = get_settings()
    return [json.loads(decrypt_mail_payload(settings, row.encrypted_payload)) for row in db.scalars(select(EmailDelivery))]


MONDAY_0900_SGT = datetime(2026, 12, 14, 1, 0, tzinfo=UTC)


def test_nudge_goes_only_to_users_with_nudges_and_email_on_once_a_week(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    set_goal(companion_client, 3, nudges_enabled=True, email_reminders_enabled=True)
    apply_on(companion_client, date(2026, 12, 8), "Dev")
    companion_client.post("/routine/check-ins", json={"rating": 1, "note": "private worry"})
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 1
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 0
    mail = _mail(companion_db)
    assert len(mail) == 1 and mail[0]["kind"] == "nudge" and mail[0]["to_email"] == user.email
    assert "applied to 1 application." in mail[0]["body"] and "private worry" not in json.dumps(mail[0])
    assert "Dev" not in mail[0]["body"]
    assert not any(word in (mail[0]["body"] + mail[0]["subject"]).lower() for word in FORBIDDEN)
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT + timedelta(days=7)) == 1


def test_no_nudge_when_nudges_off_or_email_off_or_inactive(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    set_goal(companion_client, 3, nudges_enabled=False, email_reminders_enabled=True)
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 0
    set_goal(companion_client, 3, nudges_enabled=True, email_reminders_enabled=False)
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 0
    set_goal(companion_client, 3, email_reminders_enabled=True)
    user = companion_db.get(User, user.id)
    user.is_active = False
    companion_db.commit()
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 0
    assert companion_db.scalar(select(EmailDelivery)) is None


def test_nudges_off_still_delivers_follow_up_reminders(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    set_goal(companion_client, 3, nudges_enabled=False, email_reminders_enabled=True)
    created = add(companion_client, status="APPLIED", follow_up_at="2026-12-01T01:00:00Z").json()
    assert routine_service.send_weekly_nudges(companion_db, get_settings(), now=MONDAY_0900_SGT) == 0
    assert send_due_reminders(companion_db, get_settings(), now=MONDAY_0900_SGT) == 1
    kinds = [item["kind"] for item in _mail(companion_db)]
    assert kinds == ["reminder"]
    assert companion_client.get(f"/applications/{created['id']}").json()["follow_up_sent_at"] is not None


def test_routine_view_hides_nudge_text_when_off(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    assert companion_client.get("/routine").json()["nudge"] == routine_service.NUDGE_TEXT
    assert set_goal(companion_client, 2, nudges_enabled=False).json()["nudge"] is None


def test_weekly_nudges_is_scheduled_monday_0900_singapore() -> None:
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["weekly-wellbeing-nudges"]
    assert entry["task"] == "app.workers.tasks.weekly_nudges"
    schedule = entry["schedule"]
    assert schedule.hour == {1} and schedule.minute == {0} and schedule.day_of_week == {1}  # 01:00 UTC Monday = 09:00 SGT
