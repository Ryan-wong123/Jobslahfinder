"""The data-maintenance jobs run only in the `maintenance` service, never in the resume worker (research.md R-16)."""
import fnmatch
from pathlib import Path

import pytest

from app.core.config import Settings
from app.workers import tasks
from app.workers.celery_app import celery_app

MAINTENANCE_TASKS = {
    "app.workers.tasks.send_due_reminders",
    "app.workers.tasks.weekly_nudges",
    "app.workers.tasks.warn_and_delete_inactive_accounts",
    "app.workers.tasks.purge_deleted_account_audit_rows",
    "app.workers.tasks.send_rights_check_reminders",  # re-entry: saved TADM-deadline reminders read user data
    "app.workers.tasks.purge_stale_email_suggestions",  # re-entry: deletes user-owned rows
}


def test_beat_sends_user_data_jobs_to_the_maintenance_queue_only() -> None:
    schedule = celery_app.conf.beat_schedule
    routed = {entry["task"] for entry in schedule.values() if entry.get("options", {}).get("queue") == "private-maintenance"}
    assert routed == MAINTENANCE_TASKS
    # Mail delivery stays with the worker (it needs the SMTP credentials and only reads the outbox).
    assert schedule["deliver-account-mail"].get("options") is None


@pytest.mark.parametrize("name", sorted(MAINTENANCE_TASKS))
def test_worker_and_beat_roles_refuse_maintenance_jobs(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    function = getattr(tasks, name.rsplit(".", 1)[1])
    for role in ("worker", "beat"):
        monkeypatch.setattr(tasks, "get_settings", lambda role=role: Settings(_env_file=None, SERVICE_ROLE=role))
        with pytest.raises(PermissionError):
            function()


def test_maintenance_service_role_is_accepted_and_isolated_from_auth_keys() -> None:
    first = Settings(_env_file=None, SERVICE_ROLE="maintenance")
    second = Settings(_env_file=None, SERVICE_ROLE="maintenance")
    assert first.service_role == "maintenance"
    # Like the worker and scheduler, it gets throwaway signing keys, never the API's.
    assert first.session_secret != second.session_secret


def test_every_queue_name_is_allowed_by_the_redis_broker_acl() -> None:
    """Production Redis lets the broker user touch only some key patterns; an unlisted queue name fails at start-up
    with NoPermissionError (this took the maintenance service down on 2026-12-11)."""
    start_script = Path(__file__).resolve().parents[3] / "infra/redis/start.sh"
    broker_line = next(line for line in start_script.read_text().splitlines() if line.startswith("user broker "))
    patterns = [token[1:] for token in broker_line.split() if token.startswith("~")]
    assert patterns, "no key patterns found for the broker user"
    queues = {celery_app.conf.task_default_queue}
    queues |= {entry["options"]["queue"] for entry in celery_app.conf.beat_schedule.values() if entry.get("options")}
    assert "private-maintenance" in queues
    for queue in queues:
        assert any(fnmatch.fnmatchcase(queue, pattern) for pattern in patterns), queue
