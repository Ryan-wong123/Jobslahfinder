"""Remove the discontinued FastJobs and JobStreet job sources and their data.

Both portals were removed from the application because they block automated
access. This deletes their job_sources rows, scraping runs and job postings.

Safety: if any user-owned record (saved job, recommendation, cover letter or
application-history entry) still points at one of these postings, the migration
aborts instead of cascading the delete, so a person's data is never removed
silently. On a database with none of these sources it does nothing.
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_remove_discontinued_sources"
down_revision = "0010_security_recovery"
branch_labels = None
depends_on = None

DISCONTINUED_SOURCES = ("JobStreet", "FastJobs")
USER_REFERENCES = ("saved_jobs", "recommendations", "cover_letters", "application_history")


def _in_clause(statement: str) -> sa.sql.elements.TextClause:
    return sa.text(statement).bindparams(sa.bindparam("ids", expanding=True))


def upgrade() -> None:
    bind = op.get_bind()
    source_ids = [
        row[0]
        for row in bind.execute(
            sa.text("SELECT id FROM job_sources WHERE source_name IN :names").bindparams(
                sa.bindparam("names", expanding=True)
            ),
            {"names": list(DISCONTINUED_SOURCES)},
        )
    ]
    if not source_ids:
        return

    posting_ids = [
        row[0]
        for row in bind.execute(
            _in_clause("SELECT id FROM job_postings WHERE source_id IN :ids"), {"ids": source_ids}
        )
    ]
    if posting_ids:
        for table in USER_REFERENCES:
            referenced = bind.execute(
                _in_clause(f"SELECT count(*) FROM {table} WHERE job_id IN :ids"),  # noqa: S608 - fixed table names
                {"ids": posting_ids},
            ).scalar()
            if referenced:
                raise RuntimeError(
                    f"Refusing to remove discontinued sources: {referenced} row(s) in {table} "
                    "reference their job postings. Review and resolve them first."
                )

    # Children before parents: runs and postings reference job_sources without cascade.
    bind.execute(_in_clause("DELETE FROM scraping_runs WHERE source_id IN :ids"), {"ids": source_ids})
    bind.execute(_in_clause("DELETE FROM job_postings WHERE source_id IN :ids"), {"ids": source_ids})
    bind.execute(_in_clause("DELETE FROM job_sources WHERE id IN :ids"), {"ids": source_ids})


def downgrade() -> None:
    # The removed rows cannot be reconstructed; restore from backup if needed.
    pass
