"""Command line entry point: ``python -m pipelines <command>`` (contracts/api.md "Non-HTTP interfaces"). Never exposed over HTTP.

Commands
  run [--source KEY ...] [--from-dir DIR] [--force]   fetch (or read local files), validate, stage, promote, build marts
  report [--json]                                      latest run, per-source state, failed checks and source freshness
  batches [--limit N] [--json]                         recent landed batches with id, source, status and row count (ids for validate and promote)
  validate BATCH_ID [--json]                           check one landed batch against its contract; changes nothing (exit 1 if an error-level check fails)
  promote BATCH_ID [--json]                            validate a landed or quarantined batch and, only if it passes, make it the live batch and rebuild the marts
  analyse [--write PATH]                               reproducible findings from the analytics marts (docs/ANALYSIS.md)
  bench [--rows N]                                     synthetic scale benchmark (throughput evidence only, never real data)
  sources                                              the verified sources and the download allowlist
Exit status is 0 on success, 1 when any source failed or was quarantined, 2 on usage or configuration errors.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from pipelines.config import RegistryError, load_registry
from pipelines.contracts import ContractError, load_contracts
from pipelines.db import engine_from_env
from pipelines.fetch import Fetcher
from pipelines.local import LocalFiles
from pipelines.runner import Pipeline

STALE_FACTOR = 1.5  # a source is stale past 1.5 times its cadence (FR-059)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m pipelines", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the pipeline")
    run.add_argument("--source", action="append", dest="sources", help="only this verified source key (repeatable)")
    run.add_argument("--from-dir", type=Path, help="read <source key>.csv files from this directory instead of the network")
    run.add_argument("--force", action="store_true", help="re-validate and re-promote even when the checksum is unchanged")
    run.add_argument("--json", action="store_true", help="print the result as JSON")
    report = sub.add_parser("report", help="show the latest run and source freshness")
    report.add_argument("--json", action="store_true")
    analyse = sub.add_parser("analyse", help="print the reproducible labour-market findings (Markdown) from the marts")
    analyse.add_argument("--write", type=Path, help="write the Markdown to this file instead of printing it")
    bench = sub.add_parser("bench", help="synthetic scale benchmark through the same layers (clearly labelled synthetic)")
    bench.add_argument("--rows", type=int, default=1_000_000, help="synthetic rows to generate (100 to 50,000,000)")
    sub.add_parser("sources", help="list verified sources and the allowlist")
    batches = sub.add_parser("batches", help="list recent landed batches")
    batches.add_argument("--limit", type=int, default=20, help="how many batches to show (1 to 200)")
    batches.add_argument("--json", action="store_true")
    validate_cmd = sub.add_parser("validate", help="check one landed batch against its contract without changing anything")
    validate_cmd.add_argument("batch_id", type=int)
    validate_cmd.add_argument("--json", action="store_true")
    promote_cmd = sub.add_parser("promote", help="validate a batch and make it live only if it passes")
    promote_cmd.add_argument("batch_id", type=int)
    promote_cmd.add_argument("--json", action="store_true")
    return parser


def freshness(rows: list[dict], now: datetime) -> list[dict]:
    """Add ``age_days`` and ``stale`` to per-source rows (``fetched_at`` is the last promoted batch)."""
    result = []
    for row in rows:
        fetched = row["fetched_at"]
        age = None if fetched is None else (now - fetched).total_seconds() / 86400
        result.append({**row, "age_days": None if age is None else round(age, 1),
                       "stale": age is None or age > STALE_FACTOR * row["cadence_days"]})
    return result


def collect_report(engine, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    with engine.connect() as conn:
        run = conn.execute(text("SELECT id, started_at, finished_at, outcome, git_sha, rows_by_layer FROM lake_raw.pipeline_runs ORDER BY id DESC LIMIT 1")).mappings().first()
        sources = [dict(r) for r in conn.execute(text(
            """
            SELECT s.key, s.cadence_days, s.licence, b.id AS batch_id, b.fetched_at, b.row_count
            FROM lake_raw.sources s
            LEFT JOIN lake_raw.batches b ON b.source_id = s.id AND b.status = 'promoted'
            ORDER BY s.key
            """)).mappings()]
        failed = [dict(r) for r in conn.execute(text(
            "SELECT c.check_name, c.observed, b.source_id FROM lake_raw.pipeline_check_results c JOIN lake_raw.batches b ON b.id = c.batch_id "
            "WHERE c.run_id = :r AND NOT c.passed ORDER BY c.id"), dict(r=run["id"] if run else 0)).mappings()] if run else []
        quarantined = conn.execute(text("SELECT count(*) FROM lake_raw.batches WHERE status = 'quarantined'")).scalar_one()
    return {
        "latest_run": None if run is None else {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in dict(run).items()},
        "sources": [{**s, "fetched_at": s["fetched_at"].isoformat() if s["fetched_at"] else None, **{k: v for k, v in f.items() if k in ("age_days", "stale")}}
                    for s, f in zip(sources, freshness(sources, now))],
        "failed_checks": failed,
        "quarantined_batches": quarantined,
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        registry = load_registry()
        contracts = load_contracts()
    except (RegistryError, ContractError) as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "sources":
        for source in registry.sources.values():
            print(f"{source.status:30} {source.key}")
        print("allowlist: " + ", ".join(f"{h.host}{h.path_prefixes}" for h in registry.allowed_hosts.values()))
        return 0

    try:
        engine = engine_from_env()
    except RuntimeError as error:
        print(f"configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "report":
        data = collect_report(engine)
        print(json.dumps(data, indent=2, default=str) if args.json else _format_report(data))
        return 0

    if args.command == "batches":
        if not 1 <= args.limit <= 200:
            print("usage error: --limit must be 1 to 200", file=sys.stderr)
            return 2
        with engine.connect() as conn:
            rows = [dict(r) for r in conn.execute(text(
                "SELECT b.id, s.key AS source, b.status, b.row_count, b.fetched_at FROM lake_raw.batches b JOIN lake_raw.sources s ON s.id = b.source_id "
                "ORDER BY b.id DESC LIMIT :n"), dict(n=args.limit)).mappings()]
        if args.json:
            print(json.dumps(rows, indent=2, default=str))
        else:
            for r in rows:
                print(f"{r['id']:>6}  {r['status']:11} {r['source']}  rows={r['row_count']}  fetched {r['fetched_at']}")
        return 0

    if args.command in {"validate", "promote"}:
        pipeline = Pipeline(engine, registry, contracts, LocalFiles(Path(".")))  # these commands never download
        try:
            if args.command == "validate":
                result = pipeline.validate_batch(args.batch_id)
                checks = [{"name": c.name, "severity": c.severity, "passed": c.passed, "observed": c.observed} for c in result.checks]
                if args.json:
                    print(json.dumps({"batch_id": args.batch_id, "ok": result.ok, "checks": checks}, indent=2, default=str))
                else:
                    print(f"batch {args.batch_id}: {'ok' if result.ok else 'FAILED'} ({sum(1 for c in checks if c['passed'])} of {len(checks)} checks passed)")
                    for c in checks:
                        if not c["passed"]:
                            print(f"  {c['severity']:7} {c['name']}  observed={c['observed']}")
                return 0 if result.ok else 1
            report = pipeline.promote_batch(args.batch_id)
        except ValueError as error:
            print(f"refused: {error}", file=sys.stderr)
            return 2
        item = report.sources[0]
        if args.json:
            print(json.dumps({"run_id": report.run_id, "outcome": report.outcome, "result": item.__dict__, "marts": report.marts}, indent=2, default=str))
        else:
            extra = f" failed checks: {', '.join(item.failed_checks)}" if item.failed_checks else ""
            print(f"run {report.run_id}: {report.outcome}; batch {item.batch_id} {item.status}{extra}")
            if report.marts:
                print("  marts: " + ", ".join(f"{k}={v}" for k, v in report.marts.items()))
        return 0 if report.outcome == "success" else 1

    if args.command == "bench":
        from pipelines.bench import run_benchmark

        try:
            print(json.dumps(run_benchmark(engine, args.rows), indent=2))
        except ValueError as error:
            print(f"usage error: {error}", file=sys.stderr)
            return 2
        return 0

    if args.command == "analyse":
        from pipelines.analysis import collect, render_markdown

        with engine.connect() as conn:
            markdown = render_markdown(collect(conn))
        if args.write:
            args.write.write_text(markdown, encoding="utf-8")
        else:
            print(markdown)
        return 0

    downloader = LocalFiles(args.from_dir) if args.from_dir else Fetcher(registry)
    try:
        report = Pipeline(engine, registry, contracts, downloader).run(args.sources, force=args.force)
    finally:
        close = getattr(downloader, "close", None)
        if close:
            close()
    if args.json:
        print(json.dumps({"run_id": report.run_id, "outcome": report.outcome, "marts": report.marts,
                          "sources": [r.__dict__ for r in report.sources], "rows_by_layer": report.rows_by_layer}, indent=2, default=str))
    else:
        print(f"run {report.run_id}: {report.outcome}")
        for r in report.sources:
            extra = f" failed checks: {', '.join(r.failed_checks)}" if r.failed_checks else (f" ({r.detail})" if r.detail else "")
            print(f"  {r.status:13} {r.key}  rows={r.rows}{extra}")
        print("  marts: " + ", ".join(f"{k}={v}" for k, v in report.marts.items()))
    return 0 if report.outcome == "success" else 1


def _format_report(data: dict) -> str:
    run = data["latest_run"]
    lines = ["no run recorded yet"] if run is None else [f"latest run {run['id']}: {run['outcome']} (started {run['started_at']})"]
    for s in data["sources"]:
        flag = "STALE" if s["stale"] else "fresh"
        lines.append(f"  {flag:5} {s['key']}  rows={s['row_count']}  age_days={s['age_days']}  cadence={s['cadence_days']}")
    lines.append(f"  failed checks in the latest run: {len(data['failed_checks'])}; quarantined batches: {data['quarantined_batches']}")
    return "\n".join(lines)
