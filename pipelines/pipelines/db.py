"""Database helpers for the pipeline: engine from the environment, schema bootstrap, raw landing. SQLAlchemy Core with bound
parameters only; identifiers come from validated contracts (``contracts.py`` allows plain lower-case names), never from data."""
from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import Connection

from pipelines.contracts import Contract
from pipelines.fetch import FetchedFile

DDL = Path(__file__).with_name("ddl.sql")
SQL_TYPES = {"int": "integer", "number": "numeric(16,4)", "text": "text", "quarter": "text"}


def engine_from_env() -> Engine:
    url = os.environ.get("PIPELINE_DATABASE_URL")
    if not url:
        raise RuntimeError("PIPELINE_DATABASE_URL is not set")
    return create_engine(url, pool_pre_ping=True)


SCHEMAS = ("lake_raw", "lake_staging", "analytics")
METADATA_TABLES = ("sources", "batches", "raw_rows", "pipeline_runs", "pipeline_check_results")
METADATA_INDEX = "ix_check_results_run"


def schema_in_place(conn: Connection) -> bool:
    """True when the three schemas, the five run-metadata tables and their index already exist (created by Alembic revision 0014a)."""
    schemas = {r[0] for r in conn.execute(text("SELECT nspname FROM pg_namespace WHERE nspname = ANY(:n)"), dict(n=list(SCHEMAS)))}
    tables = {r[0] for r in conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'lake_raw'"))}
    index = conn.execute(text("SELECT 1 FROM pg_indexes WHERE schemaname = 'lake_raw' AND indexname = :i"), dict(i=METADATA_INDEX)).first()
    return set(SCHEMAS) <= schemas and set(METADATA_TABLES) <= tables and index is not None


def ensure_schema(conn: Connection) -> None:
    """Create the three schemas and the run-metadata tables if they are missing (the same objects as Alembic revision 0014a).

    In production the migration owns these objects and the pipeline's role may not create schemas or indexes on them: PostgreSQL checks the CREATE
    privilege on the database (and table ownership for an index) before it looks at ``IF NOT EXISTS``, so running the DDL against existing objects fails
    with "permission denied". When everything is already in place nothing is executed.
    """
    if schema_in_place(conn):
        return
    for statement in DDL.read_text(encoding="utf-8").split(";\n"):
        if statement.strip():
            conn.execute(text(statement))


def staging_ddl(contract: Contract) -> str:
    columns = ["batch_id bigint NOT NULL"]
    for column in contract.columns:
        columns.append(f"{column.name} {SQL_TYPES[column.type]}{'' if column.nullable else ' NOT NULL'}")
    for item in contract.derived:
        columns.append(f"{item['name']} date")
    key = contract.unique[0] if contract.unique else ()
    if key:
        columns.append(f"PRIMARY KEY ({', '.join(key)})")
    return f"CREATE TABLE IF NOT EXISTS lake_staging.{contract.staging_table} ({', '.join(columns)})"


def ensure_staging(conn: Connection, contract: Contract) -> None:
    conn.execute(text(staging_ddl(contract)))


def parse_csv(content: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """Decode (UTF-8, BOM tolerated) and split a CSV. A file that is not valid UTF-8 raises ValueError."""
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("file is not UTF-8") from error
    reader = csv.reader(io.StringIO(decoded))
    try:
        header = next(reader)
    except StopIteration:
        return [], []
    header = [h.strip() for h in header]
    rows = []
    for values in reader:
        if not values:
            continue
        # A short row is padded with None, a long row keeps its extra values under no name, so validation sees both as faults.
        row: dict[str, Any] = {name: (values[i] if i < len(values) else None) for i, name in enumerate(header)}
        if len(values) > len(header):
            row["__extra__"] = ",".join(values[len(header):])
        rows.append(row)
    return header, rows


def upsert_source(conn: Connection, *, key: str, publisher: str, licence: str, dataset_id: str | None, cadence_days: int, verified_on) -> int:
    return conn.execute(
        text(
            """
            INSERT INTO lake_raw.sources (key, publisher, licence, dataset_id, cadence_days, verified_on)
            VALUES (:key, :publisher, :licence, :dataset_id, :cadence_days, :verified_on)
            ON CONFLICT (key) DO UPDATE SET publisher = EXCLUDED.publisher, licence = EXCLUDED.licence,
                dataset_id = EXCLUDED.dataset_id, cadence_days = EXCLUDED.cadence_days, verified_on = EXCLUDED.verified_on
            RETURNING id
            """
        ),
        dict(key=key, publisher=publisher, licence=licence, dataset_id=dataset_id, cadence_days=cadence_days, verified_on=verified_on),
    ).scalar_one()


def land(conn: Connection, source_id: int, fetched: FetchedFile) -> tuple[int, bool, str]:
    """Store the batch and its raw rows once per ``(source, sha256)``. Returns ``(batch_id, is_new, status)``."""
    header, rows = parse_csv(fetched.content)
    inserted = conn.execute(
        text(
            """
            INSERT INTO lake_raw.batches (source_id, source_url, fetched_at, sha256, bytes, row_count, header, status)
            VALUES (:source_id, :url, :at, :sha, :bytes, :rows, CAST(:header AS jsonb), 'landed')
            ON CONFLICT (source_id, sha256) DO NOTHING
            RETURNING id
            """
        ),
        dict(source_id=source_id, url=fetched.source_url, at=fetched.fetched_at, sha=fetched.sha256, bytes=fetched.bytes,
             rows=len(rows), header=json.dumps(header)),
    ).scalar_one_or_none()
    if inserted is None:
        batch_id, status = conn.execute(
            text("SELECT id, status FROM lake_raw.batches WHERE source_id = :s AND sha256 = :h"),
            dict(s=source_id, h=fetched.sha256),
        ).one()
        return batch_id, False, status
    if rows:
        conn.execute(
            text("INSERT INTO lake_raw.raw_rows (batch_id, row_number, payload) VALUES (:b, :n, CAST(:p AS jsonb))"),
            [dict(b=inserted, n=index, p=json.dumps(row)) for index, row in enumerate(rows, start=1)],
        )
    return inserted, True, "landed"


def load_raw(conn: Connection, batch_id: int) -> tuple[list[str], list[dict[str, str]]]:
    header = conn.execute(text("SELECT header FROM lake_raw.batches WHERE id = :b"), dict(b=batch_id)).scalar_one()
    rows = [
        r[0] for r in conn.execute(
            text("SELECT payload FROM lake_raw.raw_rows WHERE batch_id = :b ORDER BY row_number"), dict(b=batch_id)
        )
    ]
    return list(header), rows
