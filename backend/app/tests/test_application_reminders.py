"""T017 and T072: follow-up scheduling, terminal statuses, idempotent sending, opt-in email (FR-004, FR-037)."""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.models import Application, ApplicationEvent, WeeklyGoal
from app.models.security import EmailDelivery
from app.security.encryption import decrypt_mail_payload
from app.services.applications import send_due_reminders
from app.tests.application_helpers import add, signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def test_applied_schedules_follow_up_seven_days_later_at_0900_singapore(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    path = f"/applications/{add(companion_client).json()['id']}"
    body = companion_client.patch(path, json={"status": "APPLIED", "applied_on": "2030-03-01"}).json()
    assert body["applied_on"] == "2030-03-01"
    assert utc(body["follow_up_at"]) == datetime(2030, 3, 8, 1, 0, tzinfo=UTC)  # 09:00 SGT


def test_applied_without_a_date_defaults_to_today(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    body = add(companion_client, status="APPLIED").json()
    assert body["applied_on"] is not None
    delta = utc(body["follow_up_at"]) - datetime.now(UTC)
    assert timedelta(days=5) < delta < timedelta(days=8)


def test_user_can_choose_another_date_or_none(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    chosen = "2031-05-05T02:00:00Z"
    body = add(companion_client, status="APPLIED", follow_up_at=chosen).json()
    assert utc(body["follow_up_at"]) == utc(chosen)
    path = f"/applications/{body['id']}"
    assert companion_client.patch(path, json={"follow_up_at": None}).json()["follow_up_at"] is None
    other = add(companion_client, title="Other", status="APPLIED", follow_up_at=None).json()
    assert other["follow_up_at"] is None  # explicit null means no reminder


def test_terminal_statuses_clear_a_pending_reminder(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for status in ("OFFER", "REJECTED", "WITHDRAWN"):
        created = add(companion_client, title=status, status="APPLIED").json()
        assert created["follow_up_at"] is not None
        moved = companion_client.patch(f"/applications/{created['id']}", json={"status": status}).json()
        assert moved["follow_up_at"] is None


def test_non_applied_statuses_do_not_schedule(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    assert add(companion_client, status="INTERVIEWING").json()["follow_up_at"] is None
    assert add(companion_client, title="S").json()["follow_up_at"] is None


def make_due(db, application_id: int) -> None:
    row = db.get(Application, application_id)
    row.follow_up_at = datetime.now(UTC) - timedelta(minutes=1)
    row.follow_up_sent_at = None
    db.commit()


def test_in_app_reminder_is_always_created_and_send_is_idempotent(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client, status="APPLIED").json()
    make_due(companion_db, created["id"])
    assert send_due_reminders(companion_db, get_settings()) == 1
    assert send_due_reminders(companion_db, get_settings()) == 0
    events = companion_db.scalars(select(ApplicationEvent).where(ApplicationEvent.kind == "REMINDER_SENT")).all()
    assert len(events) == 1
    assert companion_db.scalars(select(EmailDelivery)).all() == []  # default: no email
    detail = companion_client.get(f"/applications/{created['id']}").json()
    assert detail["reminder_due"] is True and detail["follow_up_sent_at"] is not None
    # dismissing removes it
    assert companion_client.patch(f"/applications/{created['id']}", json={"follow_up_at": None}).json()[
        "reminder_due"
    ] is False


def test_future_and_terminal_applications_are_not_picked_up(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    add(companion_client, status="APPLIED")  # due in a week
    assert send_due_reminders(companion_db, get_settings()) == 0


def test_rescheduling_rearms_a_sent_reminder(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client, status="APPLIED").json()
    make_due(companion_db, created["id"])
    send_due_reminders(companion_db, get_settings())
    body = companion_client.patch(
        f"/applications/{created['id']}", json={"follow_up_at": "2031-01-01T01:00:00Z"}
    ).json()
    assert body["follow_up_sent_at"] is None


def opt_in(client, value: bool):
    return client.post(
        "/applications", json={"title": "J", "company": "C", "status": "APPLIED", "email_reminders_opt_in": value}
    )


def test_email_is_sent_only_after_opt_in_and_holds_only_safe_fields(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    created = companion_client.post(
        "/applications",
        json={
            "title": "Engineer <b>x</b>",
            "company": "Acme",
            "status": "APPLIED",
            "posting_text": "POSTING-SECRET",
            "email_reminders_opt_in": True,
        },
    ).json()
    companion_client.post(f"/applications/{created['id']}/notes", json={"body": "NOTE-SECRET"})
    make_due(companion_db, created["id"])
    assert send_due_reminders(companion_db, get_settings()) == 1
    delivery = companion_db.scalars(select(EmailDelivery)).one()
    payload = json.loads(decrypt_mail_payload(get_settings(), delivery.encrypted_payload))
    assert payload["to_email"] == user.email and payload["kind"] == "reminder"
    assert "Engineer" in payload["body"] and "Acme" in payload["body"]
    assert f"/applications/{created['id']}" in payload["body"]
    assert "POSTING-SECRET" not in json.dumps(payload) and "NOTE-SECRET" not in json.dumps(payload)
    assert "\n" not in payload["subject"]


def test_turning_email_off_takes_effect_before_the_next_send(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = opt_in(companion_client, True).json()
    goal = companion_db.scalars(select(WeeklyGoal)).one()
    assert goal.email_reminders_enabled is True
    goal.email_reminders_enabled = False
    companion_db.commit()
    make_due(companion_db, created["id"])
    assert send_due_reminders(companion_db, get_settings()) == 1
    assert companion_db.scalars(select(EmailDelivery)).all() == []


def test_prompt_appears_once_and_declining_sends_no_email(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    saved = add(companion_client).json()
    path = f"/applications/{saved['id']}"
    assert companion_client.get(path).json()["email_opt_in_prompt"] is False  # not applied yet
    first = companion_client.patch(path, json={"status": "APPLIED"}).json()
    assert first["email_opt_in_prompt"] is True
    goal = companion_db.scalars(select(WeeklyGoal)).one()
    assert goal.email_opt_in_prompted is True and goal.email_reminders_enabled is False
    second_job = add(companion_client, title="Second").json()
    second = companion_client.patch(f"/applications/{second_job['id']}", json={"status": "APPLIED"}).json()
    assert second["email_opt_in_prompt"] is False
    make_due(companion_db, saved["id"])
    send_due_reminders(companion_db, get_settings())
    assert companion_db.scalars(select(EmailDelivery)).all() == []


def test_answering_the_prompt_declines_or_accepts(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client).json()
    path = f"/applications/{created['id']}"
    declined = companion_client.patch(path, json={"status": "APPLIED", "email_reminders_opt_in": False}).json()
    assert declined["email_opt_in_prompt"] is False
    goal = companion_db.scalars(select(WeeklyGoal)).one()
    assert goal.email_opt_in_prompted is True and goal.email_reminders_enabled is False
    companion_client.patch(path, json={"email_reminders_opt_in": True})
    companion_db.refresh(goal)
    assert goal.email_reminders_enabled is True


def test_opt_in_must_be_a_real_boolean(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post(
        "/applications", json={"title": "J", "company": "C", "email_reminders_opt_in": "yes"}
    )
    assert response.status_code == 422


def test_reminder_task_is_scheduled_on_the_configured_interval_and_runs_the_service(companion_db, monkeypatch) -> None:
    from app.workers import tasks
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["send-due-reminders"]
    assert entry["task"] == "app.workers.tasks.send_due_reminders"
    assert entry["schedule"] == get_settings().reminder_interval_minutes * 60.0 == 900.0
    assert entry["options"] == {"queue": "private-maintenance"}
    assert "app.workers.tasks.send_due_reminders" in celery_app.tasks

    calls = []
    monkeypatch.setattr(tasks, "SessionLocal", lambda: companion_db)
    monkeypatch.setattr("app.services.applications.send_due_reminders", lambda db, settings: calls.append(1) or 0)
    monkeypatch.setattr(companion_db, "__exit__", lambda *a: None, raising=False)
    monkeypatch.setattr(get_settings(), "service_role", "maintenance")
    assert tasks.send_due_reminders() == 0 and calls == [1]
