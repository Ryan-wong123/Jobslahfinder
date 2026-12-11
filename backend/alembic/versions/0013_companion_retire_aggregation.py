"""Retire the job aggregation tables (tasks.md T058, data-model.md "Tables retired in migration 0013").

DESTRUCTIVE. Drops ``application_history``, ``recommendations``, ``saved_jobs``, ``cover_letters``, ``scraping_runs``,
``job_postings`` and ``job_sources`` (in foreign-key order), plus the PostgreSQL enum ``scraping_run_status`` and any
``job_*`` enum if one exists in the current schema. Nothing else is touched: ``users``, ``resumes``,
``resume_extractions``, ``job_role_roadmaps``, ``audit_logs`` and every companion table keep their rows.

Safety check, run before anything is dropped: every ``(user_id, job_id)`` pair in ``saved_jobs`` and ``cover_letters``
must have an application with ``migrated_from_job_id`` set (created by 0012), and every cover letter must have its
``COVER_LETTER`` draft. If not, the migration raises with counts only (no personal data) and drops nothing. Note that a
user who deleted a migrated application after 0012 makes the check fail for that pair; the operator then decides, because
dropping would lose the only remaining copy.

Each drop is guarded (``IF EXISTS``), so a run that was interrupted part-way can finish.

Chain: 0012 -> 0012a_companion_guidance_seed -> 0012b_companion_audit_retention -> 0013_retire_aggregation.
The revision id is shorter than the file name on purpose: ``alembic_version.version_num`` is varchar(32) and
``0013_companion_retire_aggregation`` has 33 characters.
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_retire_aggregation"
down_revision = "0012b_companion_audit_retention"
branch_labels = None
depends_on = None

# Foreign-key order: children before parents.
RETIRED_TABLES = (
    "application_history",
    "recommendations",
    "saved_jobs",
    "cover_letters",
    "scraping_runs",
    "job_postings",
    "job_sources",
)


def _has_table(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _count(bind, sql: str) -> int:
    return int(bind.execute(sa.text(sql)).scalar() or 0)


def safety_check(bind) -> None:
    """Raise if any saved job or cover letter has not been carried into the Companion tables."""
    problems: list[str] = []
    if _has_table(bind, "saved_jobs") and _has_table(bind, "applications"):
        missing = _count(
            bind,
            """
            SELECT count(*) FROM saved_jobs s
            WHERE NOT EXISTS (
                SELECT 1 FROM applications a WHERE a.user_id = s.user_id AND a.migrated_from_job_id = s.job_id
            )
            """,
        )
        if missing:
            problems.append(f"{missing} saved job(s) without a migrated application")
    if _has_table(bind, "cover_letters") and _has_table(bind, "applications"):
        missing = _count(
            bind,
            """
            SELECT count(*) FROM cover_letters l
            WHERE NOT EXISTS (
                SELECT 1 FROM applications a WHERE a.user_id = l.user_id AND a.migrated_from_job_id = l.job_id
            )
            """,
        )
        if missing:
            problems.append(f"{missing} cover letter(s) without a migrated application")
        if _has_table(bind, "drafts"):
            missing = _count(
                bind,
                """
                SELECT count(*) FROM cover_letters l
                WHERE NOT EXISTS (
                    SELECT 1 FROM drafts d JOIN applications a ON a.id = d.application_id
                    WHERE d.user_id = l.user_id AND a.migrated_from_job_id = l.job_id
                      AND d.kind = 'COVER_LETTER' AND d.created_at = l.created_at
                )
                """,
            )
            if missing:
                problems.append(f"{missing} cover letter(s) without a migrated draft")
    elif (_has_table(bind, "saved_jobs") or _has_table(bind, "cover_letters")) and not _has_table(bind, "applications"):
        problems.append("the applications table is missing")
    if problems:
        raise RuntimeError(
            "Migration 0013 refused to drop the old job tables and changed nothing: " + "; ".join(problems) + "."
        )


def drop_retired_objects(bind) -> None:
    for table in RETIRED_TABLES:
        op.execute(sa.text(f'DROP TABLE IF EXISTS "{table}"'))  # nosec B608 - constant names from this file
    enums = bind.execute(
        sa.text(
            "SELECT t.typname FROM pg_type t WHERE t.typtype = 'e' AND t.typnamespace = current_schema()::regnamespace "
            "AND (t.typname = 'scraping_run_status' OR t.typname LIKE 'job\\_%')"
        )
    ).scalars().all()
    for name in enums:
        op.execute(sa.text(f'DROP TYPE IF EXISTS "{name}"'))  # nosec B608 - names read from pg_type for this schema


def upgrade() -> None:
    bind = op.get_bind()
    safety_check(bind)
    drop_retired_objects(bind)


def downgrade() -> None:
    """Intentionally a no-op: the dropped data cannot be rebuilt. Roll back by restoring the pre-deploy backup."""
