"""Data platform schemas and pipeline metadata tables (specs/001-job-search-companion/data-model.md, FR-054, FR-057).

Creates the three layers in separate schemas (``lake_raw``, ``lake_staging``, ``analytics``) and the pipeline metadata tables
in ``lake_raw``. These hold public data and run metadata only: no user data and no foreign keys to user tables. Roles and
grants are not created here; ``infra/scripts/provision-db-roles.sh`` provisions ``jobapp_pipeline`` and its limited privileges
(the migration owner usually lacks CREATE ROLE rights and role passwords must never appear in a migration).

Idempotent (``IF NOT EXISTS``); ``downgrade()`` drops only the objects created here.
"""
from __future__ import annotations

from alembic import op

revision = "0014a_data_platform_schemas"
down_revision = "0014_reentry_additive"
branch_labels = None
depends_on = None

SCHEMAS = ("lake_raw", "lake_staging", "analytics")


def upgrade() -> None:
    for schema in SCHEMAS:
        op.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS lake_raw.sources (
            id serial PRIMARY KEY,
            key varchar(120) NOT NULL UNIQUE,
            publisher varchar(200) NOT NULL,
            licence varchar(200) NOT NULL,
            dataset_id varchar(80),
            cadence_days integer NOT NULL CHECK (cadence_days > 0),
            verified_on date,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS lake_raw.batches (
            id bigserial PRIMARY KEY,
            source_id integer NOT NULL REFERENCES lake_raw.sources (id),
            source_url varchar(300) NOT NULL,
            fetched_at timestamptz NOT NULL,
            sha256 char(64) NOT NULL CHECK (length(sha256) = 64),
            bytes integer NOT NULL CHECK (bytes >= 0),
            row_count integer NOT NULL CHECK (row_count >= 0),
            header jsonb NOT NULL DEFAULT '[]'::jsonb,
            status varchar(20) NOT NULL CHECK (status IN ('landed', 'quarantined', 'promoted', 'superseded')),
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_batches_source_sha UNIQUE (source_id, sha256)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS lake_raw.raw_rows (
            batch_id bigint NOT NULL REFERENCES lake_raw.batches (id),
            row_number integer NOT NULL CHECK (row_number >= 1),
            payload jsonb NOT NULL,
            PRIMARY KEY (batch_id, row_number)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS lake_raw.pipeline_runs (
            id bigserial PRIMARY KEY,
            started_at timestamptz NOT NULL,
            finished_at timestamptz,
            outcome varchar(20) CHECK (outcome IN ('success', 'partial', 'failed')),
            git_sha varchar(40),
            rows_by_layer jsonb NOT NULL DEFAULT '{}'::jsonb
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS lake_raw.pipeline_check_results (
            id bigserial PRIMARY KEY,
            run_id bigint NOT NULL REFERENCES lake_raw.pipeline_runs (id),
            batch_id bigint REFERENCES lake_raw.batches (id),
            check_name varchar(120) NOT NULL,
            severity varchar(10) NOT NULL CHECK (severity IN ('error', 'warning', 'info')),
            passed boolean NOT NULL,
            observed jsonb NOT NULL DEFAULT '{}'::jsonb
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_check_results_run ON lake_raw.pipeline_check_results (run_id)")


def downgrade() -> None:
    for schema in reversed(SCHEMAS):
        op.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
