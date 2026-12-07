import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from sqlalchemy import select

from app.workers.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.job import JobSource, ScrapingRun
from app.models.enums import ScrapingRunStatus
from app.services.resumes import run_resume_extraction
from app.services.scraping import ScrapingError, run_scraper_for_source


logger = logging.getLogger(__name__)

# Each live scrape drives a headless Chromium inside a memory/PID-limited
# container. Running several at once exhausts it and fails every source, so the
# weekly run scrapes one source at a time.
MAX_WEEKLY_SCRAPE_WORKERS = 1
# Live browser scrapes legitimately run for several minutes; the global Celery
# limits (540s/600s) were killing them. Keep hard limits below the broker
# visibility timeout (3600s) to avoid duplicate redelivery.
SCRAPE_TASK_SOFT_LIMIT_SECONDS = 900
SCRAPE_TASK_HARD_LIMIT_SECONDS = 960
WEEKLY_SCRAPE_SOFT_LIMIT_SECONDS = 3300
WEEKLY_SCRAPE_HARD_LIMIT_SECONDS = 3420


@celery_app.task(
    name="app.workers.tasks.run_pending_scraping",
    soft_time_limit=SCRAPE_TASK_SOFT_LIMIT_SECONDS,
    time_limit=SCRAPE_TASK_HARD_LIMIT_SECONDS,
)
def run_pending_scraping():
    with SessionLocal() as db:
        run = db.scalar(select(ScrapingRun).where(ScrapingRun.status == ScrapingRunStatus.PENDING.value)
            .order_by(ScrapingRun.id).with_for_update(skip_locked=True).limit(1))
        if run is None:
            return
        run.status = ScrapingRunStatus.RUNNING.value
        db.commit()
        source = db.get(JobSource, run.source_id)
        try:
            run_scraper_for_source(db, source=source, existing_run=run)
        except Exception as exc:
            from app.services.scraping import describe_scraping_error, fail_scraping_run
            logger.exception("Pending scraping run %s failed unexpectedly", run.id)
            db.rollback()
            fail_scraping_run(db, run=run, error_detail=describe_scraping_error(exc))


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
    name="app.workers.tasks.run_mock_scraper",
    soft_time_limit=SCRAPE_TASK_SOFT_LIMIT_SECONDS,
    time_limit=SCRAPE_TASK_HARD_LIMIT_SECONDS,
)
def run_mock_scraper(source_id: int) -> dict[str, int | str]:
    with SessionLocal() as db:
        source = db.get(JobSource, source_id)
        if source is None:
            return {"status": "not_found", "source_id": source_id}
        run = run_scraper_for_source(db, source=source)
        return {"status": run.status, "source_id": source_id, "scraping_run_id": run.id}


@celery_app.task(
    name="app.workers.tasks.run_weekly_scraping",
    soft_time_limit=WEEKLY_SCRAPE_SOFT_LIMIT_SECONDS,
    time_limit=WEEKLY_SCRAPE_HARD_LIMIT_SECONDS,
)
def run_weekly_scraping() -> dict[str, int | list[dict[str, int | str]]]:
    with SessionLocal() as db:
        sources = list(
            db.scalars(
                select(JobSource)
                .where(JobSource.is_enabled.is_(True))
                .order_by(JobSource.source_name)
            ).all()
        )

    def scrape_source(source_id: int) -> dict[str, int | str]:
        with SessionLocal() as source_db:
            source = source_db.get(JobSource, source_id)
            if source is None:
                return {"source_id": source_id, "status": "not_found"}
            try:
                run = run_scraper_for_source(source_db, source=source)
                return {
                    "source_id": source.id,
                    "scraping_run_id": run.id,
                    "status": run.status,
                }
            except ScrapingError:
                return {"source_id": source.id, "status": "skipped"}

    results: list[dict[str, int | str]] = []
    if sources:
        max_workers = min(MAX_WEEKLY_SCRAPE_WORKERS, len(sources))
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_source_id = {
                executor.submit(scrape_source, source.id): source.id for source in sources
            }
            for future in as_completed(future_to_source_id):
                source_id = future_to_source_id[future]
                try:
                    results.append(future.result())
                except Exception:
                    results.append({"source_id": source_id, "status": "skipped"})

    results.sort(key=lambda result: int(result["source_id"]))
    return {"sources_checked": len(results), "results": results}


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
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    from app.services.applications import send_due_reminders as run

    with SessionLocal() as db:
        return run(db, get_settings())


@celery_app.task(name="app.workers.tasks.weekly_nudges", ignore_result=True)
def weekly_nudges() -> int:
    """Monday 09:00 Singapore time: one supportive summary for users with nudges on (FR-017, FR-018); idempotent."""
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    from app.services.routine import send_weekly_nudges

    with SessionLocal() as db:
        return send_weekly_nudges(db, get_settings())


@celery_app.task(name="app.workers.tasks.warn_and_delete_inactive_accounts", ignore_result=True)
def warn_and_delete_inactive_accounts() -> dict[str, int]:
    """Daily: warn accounts inactive for 12 months, delete those still inactive 30 days after the warning (FR-038)."""
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    from app.services.inactivity import warn_and_delete_inactive_accounts as run

    with SessionLocal() as db:
        return run(db, get_settings())


@celery_app.task(name="app.workers.tasks.purge_deleted_account_audit_rows", ignore_result=True)
def purge_deleted_account_audit_rows() -> int:
    """Daily: remove audit rows about accounts deleted more than 12 months ago (FR-029)."""
    if get_settings().service_role not in {"api", "worker"}:
        raise PermissionError("Task not permitted for this service")
    from app.services.audit_retention import purge_expired_audit_rows

    with SessionLocal() as db:
        return purge_expired_audit_rows(db)
