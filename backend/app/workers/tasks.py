import logging

from app.workers.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.services.resumes import run_resume_extraction


logger = logging.getLogger(__name__)

# Scheduled data maintenance runs only in the `maintenance` service (its own database role); `api` is allowed so the
# tasks stay callable from tests and the operator CLI.
MAINTENANCE_ROLES = {"api", "maintenance"}


@celery_app.task(name="app.workers.tasks.deliver_mail", ignore_result=True)
def deliver_mail() -> None:
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    from app.services.mail_outbox import deliver_pending_mail
    with SessionLocal() as db:
        deliver_pending_mail(db, get_settings())


@celery_app.task(name="app.workers.tasks.healthcheck")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@celery_app.task(
    name="app.workers.tasks.extract_resume",
    soft_time_limit=get_settings().resume_parser_timeout_seconds + 5,
    time_limit=get_settings().resume_parser_timeout_seconds + 15,
)
def extract_resume(resume_id: int) -> dict[str, int | str]:
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    with SessionLocal() as db:
        return run_resume_extraction(db, resume_id=resume_id, settings=get_settings())


@celery_app.task(name="app.workers.tasks.send_due_reminders", ignore_result=True)
def send_due_reminders() -> int:
    """Create due in-app follow-up reminders and queue opted-in emails (FR-004, FR-037); idempotent."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.applications import send_due_reminders as run

    with SessionLocal() as db:
        return run(db, get_settings())


@celery_app.task(name="app.workers.tasks.send_rights_check_reminders", ignore_result=True)
def send_rights_check_reminders() -> int:
    """Daily: mark saved TADM-deadline reminders due within 14 days as sent and email opted-in users (FR-044); idempotent."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.rights_check import send_deadline_reminders as run

    with SessionLocal() as db:
        return run(db, get_settings())


@celery_app.task(name="app.workers.tasks.purge_stale_email_suggestions", ignore_result=True)
def purge_stale_email_suggestions() -> int:
    """Daily: delete email suggestions still pending after 30 days (data minimisation, data-model.md); idempotent."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.email_analysis import purge_stale_suggestions

    with SessionLocal() as db:
        return purge_stale_suggestions(db)


@celery_app.task(name="app.workers.tasks.weekly_nudges", ignore_result=True)
def weekly_nudges() -> int:
    """Monday 09:00 Singapore time: one supportive summary for users with nudges on (FR-017, FR-018); idempotent."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.routine import send_weekly_nudges

    with SessionLocal() as db:
        return send_weekly_nudges(db, get_settings())


@celery_app.task(name="app.workers.tasks.warn_and_delete_inactive_accounts", ignore_result=True)
def warn_and_delete_inactive_accounts() -> dict[str, int]:
    """Daily: warn accounts inactive for 12 months, delete those still inactive 30 days after the warning (FR-038)."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.inactivity import warn_and_delete_inactive_accounts as run

    with SessionLocal() as db:
        return run(db, get_settings())


@celery_app.task(name="app.workers.tasks.purge_deleted_account_audit_rows", ignore_result=True)
def purge_deleted_account_audit_rows() -> int:
    """Daily: remove audit rows about accounts deleted more than 12 months ago, then the placeholder user rows (FR-029)."""
    if get_settings().service_role not in MAINTENANCE_ROLES:
        raise PermissionError("Task not permitted for this service")
    from app.services.audit_retention import purge_expired_audit_rows, purge_expired_tombstones

    with SessionLocal() as db:
        rows = purge_expired_audit_rows(db)
        users = purge_expired_tombstones(db)
        logger.info("Retention purge", extra={"audit_rows": rows, "erased_user_rows": users})
        return rows
