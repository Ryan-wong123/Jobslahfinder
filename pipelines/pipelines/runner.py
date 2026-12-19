"""Run orchestration: fetch, land, validate, stage, promote, build marts, record the run (FR-054 to FR-059, FR-062).

Each source is processed in its own transaction, so a bad file is quarantined without touching the data already live, and the
last promoted batch of every source keeps feeding the marts. The same input twice changes nothing (idempotent by checksum).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

from sqlalchemy import Engine, text
from sqlalchemy.engine import Connection

from pipelines import db
from pipelines.config import Registry, Source
from pipelines.contracts import Contract, validate
from pipelines.fetch import FetchError, FetchedFile

MARTS_DIR = Path(__file__).resolve().parents[1] / "marts"
REQUIRES = re.compile(r"^--\s*requires:\s*(.+)$", re.MULTILINE)


def split_statements(sql: str) -> list[str]:
    """Split a mart file into statements: comment-only lines dropped, one statement per terminating semicolon."""
    body = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
    return [part.strip() for part in body.split(";") if part.strip()]


class Downloader(Protocol):
    def download_dataset(self, source: Source) -> FetchedFile: ...


@dataclass
class SourceResult:
    key: str
    status: str  # promoted | unchanged | quarantined | fetch_failed | skipped
    batch_id: int | None = None
    rows: int = 0
    failed_checks: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass
class RunReport:
    run_id: int
    outcome: str
    sources: list[SourceResult]
    marts: dict[str, int]
    rows_by_layer: dict[str, Any]


def git_sha() -> str | None:
    value = os.environ.get("GIT_SHA")
    if value:
        return value[:40]
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip()[:40] or None
    except (OSError, subprocess.SubprocessError):
        return None


class Pipeline:
    def __init__(
        self,
        engine: Engine,
        registry: Registry,
        contracts: dict[str, Contract],
        downloader: Downloader,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        marts_dir: Path = MARTS_DIR,
    ) -> None:
        self.engine, self.registry, self.contracts, self.downloader, self._now, self.marts_dir = (
            engine, registry, contracts, downloader, now, marts_dir
        )

    # ---------------------------------------------------------------------------------------------------------------------
    def run(self, keys: list[str] | None = None, *, force: bool = False) -> RunReport:
        with self.engine.begin() as conn:
            db.ensure_schema(conn)
            run_id = conn.execute(
                text("INSERT INTO lake_raw.pipeline_runs (started_at, git_sha) VALUES (:t, :g) RETURNING id"),
                dict(t=self._now(), g=git_sha()),
            ).scalar_one()
        results = [self._process(run_id, source, force=force) for source in self._selected(keys)]
        marts = self._build_marts()
        failed = [r for r in results if r.status in {"quarantined", "fetch_failed"}]
        ok = [r for r in results if r.status in {"promoted", "unchanged"}]
        outcome = "success" if not failed else ("partial" if ok else "failed")
        with self.engine.begin() as conn:
            layers = self._row_counts(conn)
            conn.execute(
                text("UPDATE lake_raw.pipeline_runs SET finished_at = :t, outcome = :o, rows_by_layer = CAST(:r AS jsonb) WHERE id = :i"),
                dict(t=self._now(), o=outcome, r=json.dumps(layers), i=run_id),
            )
        return RunReport(run_id, outcome, results, marts, layers)

    def _selected(self, keys: list[str] | None) -> list[Source]:
        sources = [s for s in self.registry.sources.values() if s.downloadable]
        if keys:
            unknown = set(keys) - {s.key for s in sources}
            if unknown:
                raise ValueError(f"not a verified source: {sorted(unknown)}")
            sources = [s for s in sources if s.key in keys]
        return [s for s in sources if s.key in self.contracts]

    # ---------------------------------------------------------------------------------------------------------------------
    def _process(self, run_id: int, source: Source, *, force: bool) -> SourceResult:
        contract = self.contracts[source.key]
        try:
            fetched = self.downloader.download_dataset(source)
        except FetchError as error:
            return SourceResult(source.key, "fetch_failed", detail=error.reason)
        try:
            db.parse_csv(fetched.content)
        except ValueError:
            return SourceResult(source.key, "quarantined", failed_checks=["file.encoding"], detail="not_utf8")
        with self.engine.begin() as conn:
            source_id = db.upsert_source(
                conn, key=source.key, publisher=source.publisher, licence=self.registry.licences[source.licence]["name"],
                dataset_id=source.dataset_id, cadence_days=source.cadence_days, verified_on=source.verified_on,
            )
            batch_id, is_new, status = db.land(conn, source_id, fetched)
            if status == "promoted" and not force:
                return SourceResult(source.key, "unchanged", batch_id, rows=self._batch_rows(conn, batch_id))
            return self._validate_and_promote(conn, run_id, source.key, contract, source_id, batch_id)

    def _validate_and_promote(self, conn: Connection, run_id: int, key: str, contract: Contract, source_id: int, batch_id: int) -> SourceResult:
        """Validate a landed batch against its contract, record the checks, then quarantine it or promote it (shared by ``run`` and ``promote_batch``)."""
        header, raw_rows = db.load_raw(conn, batch_id)
        result = validate(contract, header, raw_rows, previous_row_count=self._previous_rows(conn, source_id, batch_id))
        conn.execute(text("DELETE FROM lake_raw.pipeline_check_results WHERE run_id = :r AND batch_id = :b"), dict(r=run_id, b=batch_id))
        conn.execute(
            text("INSERT INTO lake_raw.pipeline_check_results (run_id, batch_id, check_name, severity, passed, observed) VALUES (:r, :b, :n, :s, :p, CAST(:o AS jsonb))"),
            [dict(r=run_id, b=batch_id, n=c.name, s=c.severity, p=c.passed, o=json.dumps(c.observed)) for c in result.checks],
        )
        if not result.ok:
            conn.execute(text("UPDATE lake_raw.batches SET status = 'quarantined' WHERE id = :b"), dict(b=batch_id))
            return SourceResult(key, "quarantined", batch_id, rows=len(raw_rows), failed_checks=[c.name for c in result.failed if c.severity == "error"])
        self._promote(conn, contract, source_id, batch_id, result.rows)
        return SourceResult(key, "promoted", batch_id, rows=len(result.rows))

    @staticmethod
    def _previous_rows(conn: Connection, source_id: int, batch_id: int) -> int | None:
        return conn.execute(
            text("SELECT row_count FROM lake_raw.batches WHERE source_id = :s AND status IN ('promoted', 'superseded') AND id <> :b ORDER BY id DESC LIMIT 1"),
            dict(s=source_id, b=batch_id),
        ).scalar_one_or_none()

    # ---------------------------------------------------------------------------------------------------------------------
    def _batch(self, conn: Connection, batch_id: int):
        row = conn.execute(
            text("SELECT b.id, b.status, b.source_id, s.key FROM lake_raw.batches b JOIN lake_raw.sources s ON s.id = b.source_id WHERE b.id = :b"),
            dict(b=batch_id),
        ).mappings().first()
        if row is None:
            raise ValueError(f"no such batch: {batch_id}")
        if row["key"] not in self.contracts:
            raise ValueError(f"no data contract for source {row['key']}")
        return row, self.contracts[row["key"]]

    def validate_batch(self, batch_id: int):
        """Check a landed batch against its contract without changing anything (read-only). Returns the contract's ``ValidationResult``."""
        with self.engine.connect() as conn:
            row, contract = self._batch(conn, batch_id)
            header, raw_rows = db.load_raw(conn, batch_id)
            return validate(contract, header, raw_rows, previous_row_count=self._previous_rows(conn, row["source_id"], batch_id))

    def promote_batch(self, batch_id: int) -> RunReport:
        """Validate a landed or quarantined batch and, only if every error-level check passes, make it the live batch for its source and rebuild the marts.

        A batch that is already live is reported as ``unchanged``; a superseded batch is refused because a newer batch is live. A batch that fails stays or becomes quarantined.
        """
        with self.engine.begin() as conn:
            db.ensure_schema(conn)
            row, contract = self._batch(conn, batch_id)
            run_id = conn.execute(
                text("INSERT INTO lake_raw.pipeline_runs (started_at, git_sha) VALUES (:t, :g) RETURNING id"), dict(t=self._now(), g=git_sha()),
            ).scalar_one()
            if row["status"] == "superseded":
                raise ValueError("batch is superseded by a newer live batch; promote refused")
            if row["status"] == "promoted":
                result = SourceResult(row["key"], "unchanged", batch_id, rows=self._batch_rows(conn, batch_id))
            else:
                result = self._validate_and_promote(conn, run_id, row["key"], contract, row["source_id"], batch_id)
        marts = self._build_marts() if result.status == "promoted" else {}
        outcome = "failed" if result.status == "quarantined" else "success"
        with self.engine.begin() as conn:
            layers = self._row_counts(conn)
            conn.execute(
                text("UPDATE lake_raw.pipeline_runs SET finished_at = :t, outcome = :o, rows_by_layer = CAST(:r AS jsonb) WHERE id = :i"),
                dict(t=self._now(), o=outcome, r=json.dumps(layers), i=run_id),
            )
        return RunReport(run_id, outcome, [result], marts, layers)

    @staticmethod
    def _batch_rows(conn: Connection, batch_id: int) -> int:
        return conn.execute(text("SELECT row_count FROM lake_raw.batches WHERE id = :b"), dict(b=batch_id)).scalar_one()

    def _promote(self, conn: Connection, contract: Contract, source_id: int, batch_id: int, rows: list[dict[str, Any]]) -> None:
        db.ensure_staging(conn, contract)
        table = f"lake_staging.{contract.staging_table}"
        conn.execute(text(f"DELETE FROM {table}"))
        names = [c.name for c in contract.columns] + [d["name"] for d in contract.derived]
        values = ", ".join(
            f"CAST(:{n} AS date)" if n in {d["name"] for d in contract.derived} else f":{n}" for n in names
        )
        if rows:
            conn.execute(
                text(f"INSERT INTO {table} (batch_id, {', '.join(names)}) VALUES (:batch_id, {values})"),
                [{**row, "batch_id": batch_id} for row in rows],
            )
        conn.execute(text("UPDATE lake_raw.batches SET status = 'superseded' WHERE source_id = :s AND status = 'promoted' AND id <> :b"), dict(s=source_id, b=batch_id))
        conn.execute(text("UPDATE lake_raw.batches SET status = 'promoted' WHERE id = :b"), dict(b=batch_id))

    # ---------------------------------------------------------------------------------------------------------------------
    def _build_marts(self) -> dict[str, int]:
        built: dict[str, int] = {}
        for path in sorted(self.marts_dir.glob("*.sql")):
            sql = path.read_text(encoding="utf-8")
            match = REQUIRES.search(sql)
            required = [t.strip() for t in match.group(1).split(",")] if match else []
            name = path.stem
            with self.engine.begin() as conn:
                have = {
                    r[0] for r in conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'lake_staging'"))
                }
                populated = all(
                    t in have and conn.execute(text(f"SELECT 1 FROM lake_staging.{t} LIMIT 1")).first() is not None for t in required
                )
                if not populated:
                    continue  # keep whatever mart is already live
                conn.execute(text(f"DROP TABLE IF EXISTS analytics.{name}"))
                for statement in split_statements(sql):
                    conn.execute(text(statement))
                count = conn.execute(text(f"SELECT count(*) FROM analytics.{name}")).scalar_one()
                batches = [
                    r[0] for r in conn.execute(
                        text("SELECT b.id FROM lake_raw.batches b WHERE b.status = 'promoted' ORDER BY b.id")
                    )
                ]
                conn.execute(text("CREATE TABLE IF NOT EXISTS analytics.mart_refresh (mart text PRIMARY KEY, refreshed_at timestamptz NOT NULL, row_count integer NOT NULL, source_batches jsonb NOT NULL)"))
                conn.execute(
                    text(
                        "INSERT INTO analytics.mart_refresh (mart, refreshed_at, row_count, source_batches) VALUES (:m, :t, :c, CAST(:b AS jsonb)) "
                        "ON CONFLICT (mart) DO UPDATE SET refreshed_at = EXCLUDED.refreshed_at, row_count = EXCLUDED.row_count, source_batches = EXCLUDED.source_batches"
                    ),
                    dict(m=name, t=self._now(), c=count, b=json.dumps(batches)),
                )
                built[name] = count
        return built

    def _row_counts(self, conn: Connection) -> dict[str, Any]:
        def counts(schema: str) -> dict[str, int]:
            tables = [r[0] for r in conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = :s AND table_type = 'BASE TABLE'"), dict(s=schema))]
            return {t: conn.execute(text(f'SELECT count(*) FROM {schema}."{t}"')).scalar_one() for t in sorted(tables)}

        return {"raw": counts("lake_raw"), "staging": counts("lake_staging"), "analytics": counts("analytics")}
