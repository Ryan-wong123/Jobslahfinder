"""Pipeline run history and data-quality view for administrators (spec FR-059). Reads only pipeline metadata (``lake_raw`` run,
batch, source and check tables): counts and check names, never raw rows, never any user table."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

STALE_FACTOR = 1.5


class NotAvailable(Exception):
    """The pipeline metadata tables are missing or unreadable (the pipeline has never run here)."""


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def list_runs(db: Session, *, page: int, page_size: int) -> dict[str, Any]:
    try:
        total = db.execute(text("SELECT count(*) FROM lake_raw.pipeline_runs")).scalar_one()
        rows = db.execute(
            text(
                "SELECT id, started_at, finished_at, outcome, git_sha, rows_by_layer FROM lake_raw.pipeline_runs "
                "ORDER BY id DESC LIMIT :limit OFFSET :offset"
            ),
            {"limit": page_size, "offset": (page - 1) * page_size},
        ).mappings().all()
    except (ProgrammingError, OperationalError) as error:
        db.rollback()
        raise NotAvailable from error
    items = []
    for row in rows:
        layers = row["rows_by_layer"]
        if isinstance(layers, str):  # SQLite returns JSON as text; PostgreSQL jsonb returns a mapping
            try:
                layers = json.loads(layers)
            except ValueError:
                layers = {}
        layers = layers if isinstance(layers, dict) else {}
        items.append({
            "id": row["id"], "started_at": _plain(row["started_at"]), "finished_at": _plain(row["finished_at"]),
            "outcome": row["outcome"], "git_sha": row["git_sha"],
            "rows": {layer: sum(v.values()) if isinstance(v, dict) else v for layer, v in layers.items()},
        })
    return {"items": items, "page": page, "page_size": page_size, "total": total}


def quality(db: Session, *, now: datetime | None = None) -> dict[str, Any]:
    now = _aware(now or datetime.now(timezone.utc))
    try:
        run = db.execute(
            text("SELECT id, started_at, finished_at, outcome FROM lake_raw.pipeline_runs ORDER BY id DESC LIMIT 1")
        ).mappings().first()
        sources = db.execute(
            text(
                "SELECT s.key, s.cadence_days, s.licence, s.dataset_id, b.fetched_at, b.row_count FROM lake_raw.sources s "
                "LEFT JOIN lake_raw.batches b ON b.source_id = s.id AND b.status = 'promoted' ORDER BY s.key"
            )
        ).mappings().all()
        quarantined = db.execute(text("SELECT count(*) FROM lake_raw.batches WHERE status = 'quarantined'")).scalar_one()
        checks: list[Any] = []
        if run is not None:
            checks = db.execute(
                text(
                    "SELECT check_name, severity, passed, observed FROM lake_raw.pipeline_check_results WHERE run_id = :r ORDER BY id"
                ),
                {"r": run["id"]},
            ).mappings().all()
    except (ProgrammingError, OperationalError) as error:
        db.rollback()
        raise NotAvailable from error
    source_rows = []
    for row in sources:
        fetched = row["fetched_at"]
        if isinstance(fetched, str):
            fetched = datetime.fromisoformat(fetched)
        age = None if fetched is None else round((now - _aware(fetched)).total_seconds() / 86400, 1)
        source_rows.append({
            "source": row["key"], "dataset_id": row["dataset_id"], "licence": row["licence"], "cadence_days": row["cadence_days"],
            "last_promoted_at": _plain(fetched), "rows": row["row_count"], "age_days": age,
            "stale": age is None or age > STALE_FACTOR * row["cadence_days"],
        })
    failed = [
        {"check": c["check_name"], "severity": c["severity"], "observed": c["observed"]}
        for c in checks if not c["passed"]
    ]
    return {
        "latest_run": None if run is None else {
            "id": run["id"], "started_at": _plain(run["started_at"]), "finished_at": _plain(run["finished_at"]), "outcome": run["outcome"]
        },
        "checks": {"total": len(checks), "failed": len(failed)},
        "failed_checks": failed,
        "quarantined_batches": quarantined,
        "sources": source_rows,
        "stale_sources": [s["source"] for s in source_rows if s["stale"]],
    }
