from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import UTC, datetime
import inspect
import logging
import re
import threading
from typing import Any

from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.enums import AuditOutcome, ScrapingRunStatus
from app.models.job import JobSource, ScrapingRun
from app.scrapers.fastjobs import fetch_fastjobs_jobs
from app.scrapers.jobslah import fetch_jobslah_jobs
from app.scrapers.jobstreet import fetch_jobstreet_jobs
from app.scrapers.mycareersfuture import fetch_mycareersfuture_jobs
from app.services.audit import create_audit_log
from app.services.jobs import JobValidationError, normalize_job, store_normalized_job, validate_source_base_url


logger = logging.getLogger(__name__)

GENERIC_SCRAPING_ERROR = "Scraping failed for source."
LIVE_BROWSER_MAX_ATTEMPTS = 2
MAX_ERROR_DETAIL_LENGTH = 300
_URL_CREDENTIALS = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s@]+@")
_SECRET_ASSIGNMENT = re.compile(r"(?i)\b(password|passwd|token|secret|api[_-]?key|authorization)\b\s*[=:]\s*\S+")
_HEX_ADDRESS = re.compile(r"\b0x[0-9a-f]{6,}\b", re.IGNORECASE)
DEFAULT_SCRAPER_TIMEOUT_SECONDS = 15


class ScrapingError(RuntimeError):
    pass


ScraperFetcher = Callable[..., list[dict[str, Any]]]
SCRAPER_ADAPTERS: dict[str, ScraperFetcher] = {
    "JobStreet": fetch_jobstreet_jobs,
    "MyCareersFuture": fetch_mycareersfuture_jobs,
    "JobsLah": fetch_jobslah_jobs,
    "FastJobs": fetch_fastjobs_jobs,
}
LIVE_BROWSER_SOURCES = frozenset(SCRAPER_ADAPTERS)
LIVE_BROWSER_SOURCE_LOCKS = {source_name: threading.Lock() for source_name in LIVE_BROWSER_SOURCES}


def describe_scraping_error(exc: BaseException) -> str:
    """Short, admin-facing failure reason: exception type plus the first message line.

    Stack traces, credentials in URLs and secret-looking assignments are removed so the
    text is safe to store and show on the admin scraping page and in the audit log.
    """
    root = exc
    while isinstance(root, ScrapingError) and root.__cause__ is not None and str(root.__cause__).strip():
        root = root.__cause__
    message = next((line.strip() for line in str(root).splitlines() if line.strip()), "")
    message = re.sub(r"^Message:\s*", "", message)
    message = _URL_CREDENTIALS.sub(r"\1", message)
    message = _SECRET_ASSIGNMENT.sub(r"\1=[REDACTED]", message)
    message = _HEX_ADDRESS.sub("", message)
    message = "".join(ch for ch in message if ch.isprintable())
    detail = f"{type(root).__name__}: {message}" if message else type(root).__name__
    return detail[:MAX_ERROR_DETAIL_LENGTH]


def lock_job_source(db: Session, source_id: int) -> None:
    # Advisory transaction locks avoid granting UPDATE on source configuration
    # to the scraper merely to use SELECT ... FOR UPDATE.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(source_id)))


def utc_now() -> datetime:
    return datetime.now(UTC)


def mock_jobs_for_source(source: JobSource) -> list[dict[str, Any]]:
    adapter = SCRAPER_ADAPTERS.get(source.source_name)
    if adapter is not None:
        return call_fetcher(adapter, source, timeout_seconds=DEFAULT_SCRAPER_TIMEOUT_SECONDS)
    raise ScrapingError("No mock scraper is configured for this source.")


def call_fetcher(fetcher: ScraperFetcher, source: JobSource, *, timeout_seconds: int) -> list[dict[str, Any]]:
    signature = inspect.signature(fetcher)
    has_source = "source" in signature.parameters
    has_timeout = "timeout_seconds" in signature.parameters
    if has_source and has_timeout:
        return fetcher(source=source, timeout_seconds=timeout_seconds)
    if has_timeout:
        return fetcher(timeout_seconds=timeout_seconds)
    if has_source:
        return fetcher(source=source)
    return fetcher(source)


def fetch_with_timeout(fetcher: ScraperFetcher, source: JobSource, *, timeout_seconds: int) -> list[dict[str, Any]]:
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(call_fetcher, fetcher, source, timeout_seconds=timeout_seconds)
    try:
        return future.result(timeout=timeout_seconds)
    except FutureTimeoutError as exc:
        future.cancel()
        raise ScrapingError("Scraper request timed out.") from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def fetch_with_retry(
    fetcher: ScraperFetcher,
    source: JobSource,
    *,
    timeout_seconds: int,
    max_retries: int,
) -> tuple[list[dict[str, Any]], int]:
    attempts = 0
    while attempts <= max_retries:
        attempts += 1
        try:
            return fetch_with_timeout(fetcher, source, timeout_seconds=timeout_seconds), attempts
        except Exception as exc:
            if attempts > max_retries:
                raise ScrapingError("Scraper failed after retry limit.") from exc
    raise ScrapingError("Scraper failed after retry limit.")


def fetch_live_browser_with_retry(
    fetcher: ScraperFetcher,
    source: JobSource,
    *,
    timeout_seconds: int,
    max_retries: int,
) -> tuple[list[dict[str, Any]], int]:
    attempts = 0
    while True:
        attempts += 1
        try:
            return call_fetcher(fetcher, source, timeout_seconds=timeout_seconds), attempts
        except Exception as exc:
            logger.warning(
                "Live scrape attempt %s/%s failed for %s (%s): %s",
                attempts,
                max_retries + 1,
                source.source_name,
                type(exc).__name__,
                str(exc)[:300],
            )
            if attempts > max_retries:
                raise


def start_scraping_run(db: Session, *, source: JobSource) -> ScrapingRun:
    run = ScrapingRun(
        source_id=source.id,
        status=ScrapingRunStatus.RUNNING.value,
        jobs_retrieved=0,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def queue_scraping_run(db: Session, *, source: JobSource, request=None, user_id=None) -> ScrapingRun:
    settings = get_settings()
    validate_source_base_url(source.source_name, source.base_url, settings)
    lock_job_source(db, source.id)
    if not source.is_enabled or has_running_scrape_for_source(db, source=source):
        raise ScrapingError("Source unavailable.")
    run = ScrapingRun(source_id=source.id, status=ScrapingRunStatus.PENDING.value, jobs_retrieved=0)
    db.add(run)
    db.flush()
    create_audit_log(db, event_type="admin.scraping_run.trigger", outcome=AuditOutcome.SUCCESS,
        request=request, user_id=user_id, target_type="scraping_run", target_id=run.id,
        details={"source_id": source.id, "status": "PENDING"})
    db.commit()
    return run


def has_running_scrape_for_source(db: Session, *, source: JobSource) -> bool:
    running_run = db.scalar(
        select(ScrapingRun.id).where(
            ScrapingRun.source_id == source.id,
            ScrapingRun.status.in_([ScrapingRunStatus.RUNNING.value, ScrapingRunStatus.PENDING.value]),
        )
    )
    return running_run is not None


def complete_scraping_run(
    db: Session,
    *,
    run: ScrapingRun,
    jobs_retrieved: int,
    request: Any | None = None,
    user_id: int | None = None,
) -> ScrapingRun:
    run.status = ScrapingRunStatus.SUCCESS.value
    run.completed_at = utc_now()
    run.jobs_retrieved = jobs_retrieved
    run.error_message = None
    create_audit_log(
        db,
        event_type="scraping_run.completed",
        outcome=AuditOutcome.SUCCESS,
        request=request,
        user_id=user_id,
        target_type="scraping_run",
        target_id=run.id,
        details={"source_id": run.source_id, "jobs_retrieved": jobs_retrieved},
    )
    db.commit()
    db.refresh(run)
    return run


def fail_scraping_run(
    db: Session,
    *,
    run: ScrapingRun,
    request: Any | None = None,
    user_id: int | None = None,
    error_detail: str | None = None,
) -> ScrapingRun:
    run.status = ScrapingRunStatus.FAILED.value
    run.completed_at = utc_now()
    run.jobs_retrieved = 0
    run.error_message = (
        f"{GENERIC_SCRAPING_ERROR} Reason: {error_detail}" if error_detail else GENERIC_SCRAPING_ERROR
    )
    create_audit_log(
        db,
        event_type="scraping_run.failed",
        outcome=AuditOutcome.FAILURE,
        request=request,
        user_id=user_id,
        target_type="scraping_run",
        target_id=run.id,
        details={"source_id": run.source_id, "reason": "scraper_error", "error": error_detail},
    )
    db.commit()
    db.refresh(run)
    return run


def run_scraper_for_source(
    db: Session,
    *,
    source: JobSource,
    fetcher: ScraperFetcher | None = None,
    request: Any | None = None,
    user_id: int | None = None,
    settings: Settings | None = None,
    timeout_seconds: int | None = None,
    max_retries: int | None = None,
    existing_run: ScrapingRun | None = None,
) -> ScrapingRun:
    if not source.is_enabled:
        raise ScrapingError("Source is disabled.")
    active_settings = settings or get_settings()
    try:
        validate_source_base_url(source.source_name, source.base_url, active_settings)
    except Exception as exc:
        raise ScrapingError("Source is not approved for scraping.") from exc

    selected_fetcher = fetcher or SCRAPER_ADAPTERS.get(source.source_name)
    if selected_fetcher is None:
        raise ScrapingError("No scraper adapter is configured for this source.")
    is_live_browser_scraper = fetcher is None and source.source_name in LIVE_BROWSER_SOURCES

    request_timeout = timeout_seconds or active_settings.scraping_request_timeout_seconds
    retry_limit = (
        active_settings.scraping_max_retries
        if max_retries is None
        else max(0, min(max_retries, 5))
    )
    if is_live_browser_scraper:
        # Live browser scrapes run inline (an abandoned timeout thread would leave
        # Chromium running), so allow at most one extra sequential attempt.
        retry_limit = min(retry_limit, LIVE_BROWSER_MAX_ATTEMPTS - 1)

    # Serialize scheduling across API and worker processes, not just local threads.
    lock_job_source(db, source.id)
    if existing_run is None and has_running_scrape_for_source(db, source=source):
        raise ScrapingError("A scraping run is already running for this source.")

    run = existing_run or start_scraping_run(db, source=source)
    lock_acquired = False
    source_lock = LIVE_BROWSER_SOURCE_LOCKS.get(source.source_name)
    try:
        if is_live_browser_scraper and source_lock is not None:
            lock_acquired = source_lock.acquire(blocking=False)
            if not lock_acquired:
                raise ScrapingError("A live browser scrape is already running for this source.")
            raw_jobs, attempts = fetch_live_browser_with_retry(
                selected_fetcher, source, timeout_seconds=request_timeout, max_retries=retry_limit
            )
        else:
            raw_jobs, attempts = fetch_with_retry(
                selected_fetcher,
                source,
                timeout_seconds=request_timeout,
                max_retries=retry_limit,
            )
        jobs_retrieved = 0
        for raw_job in raw_jobs:
            try:
                normalized = normalize_job(raw_job, source)
            except JobValidationError:
                continue
            store_normalized_job(db, source=source, normalized_job=normalized, request=request)
            jobs_retrieved += 1
        run = complete_scraping_run(
            db,
            run=run,
            jobs_retrieved=jobs_retrieved,
            request=request,
            user_id=user_id,
        )
        create_audit_log(
            db,
            event_type="scraping_run.retry_policy",
            outcome=AuditOutcome.SUCCESS,
            request=request,
            user_id=user_id,
            target_type="scraping_run",
            target_id=run.id,
            details={
                "source_id": run.source_id,
                "attempts": attempts,
                "max_retries": retry_limit,
                "timeout_seconds": request_timeout,
            },
        )
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        # Internal diagnostics only; the stored/user-facing message stays generic.
        logger.error(
            "Scraping run failed for source %s (%s): %s",
            source.source_name,
            type(exc).__name__,
            str(exc)[:300],
            exc_info=True,
        )
        db.rollback()
        run = db.merge(run)
        return fail_scraping_run(
            db, run=run, request=request, user_id=user_id, error_detail=describe_scraping_error(exc)
        )
    finally:
        if lock_acquired and source_lock is not None:
            source_lock.release()


def get_scraping_run(db: Session, run_id: int) -> ScrapingRun | None:
    return db.scalar(select(ScrapingRun).where(ScrapingRun.id == run_id))
