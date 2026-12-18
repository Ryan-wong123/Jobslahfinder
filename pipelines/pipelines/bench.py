"""Synthetic scale benchmark (task T144, spec FR-062).

The official tables are small (hundreds to a few thousand rows), so this command shows how the *same layered design* behaves at scale
on clearly labelled **synthetic** data: raw rows are generated inside PostgreSQL (nothing is held in Python memory), validated with
set-based SQL that mirrors the contract rules (types, ranges, uniqueness, percentile order), staged with typed casts, and aggregated
into a mart. It does not exercise the Python row validator or the HTTP fetcher, and its numbers are throughput evidence only: they
say nothing about the labour market. Everything happens in a throw-away schema that is dropped afterwards.
"""
from __future__ import annotations

import resource
import time
import uuid
from typing import Any, Callable

from sqlalchemy import Engine, text

OCCUPATIONS = 500  # about the number of occupations in the official wage table


def run_benchmark(engine: Engine, rows: int, *, clock: Callable[[], float] = time.perf_counter) -> dict[str, Any]:
    if not 100 <= rows <= 50_000_000:
        raise ValueError("rows must be between 100 and 50,000,000")
    schema = f"bench_{uuid.uuid4().hex[:10]}"
    timings: dict[str, float] = {}
    result: dict[str, Any] = {"synthetic": True, "rows": rows}

    def step(name: str, fn):
        start = clock()
        value = fn()
        timings[name] = round(clock() - start, 3)
        return value

    with engine.connect() as raw_conn:
        conn = raw_conn.execution_options(isolation_level="AUTOCOMMIT")
        try:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
            step("generate_raw", lambda: conn.execute(text(
                f"""
                CREATE TABLE {schema}.raw AS
                SELECT g AS row_number,
                       (2000 + (g % 26))::text AS year,
                       'occupation ' || ((g % {OCCUPATIONS}) + 1)::text AS occ_desc,
                       round((3000 + random() * 2000)::numeric, 2)::text AS p25,
                       round((5000 + random() * 3000)::numeric, 2)::text AS p50,
                       round((8000 + random() * 6000)::numeric, 2)::text AS p75
                FROM generate_series(1, {rows}) AS g
                """)))
            conn.execute(text(f"ALTER TABLE {schema}.raw ADD PRIMARY KEY (row_number)"))
            checks = step("validate_sql", lambda: conn.execute(text(
                f"""
                SELECT
                  count(*) FILTER (WHERE year !~ '^[0-9]{{4}}$' OR p25 !~ '^[0-9]+(\\.[0-9]+)?$' OR p50 !~ '^[0-9]+(\\.[0-9]+)?$' OR p75 !~ '^[0-9]+(\\.[0-9]+)?$') AS bad_type,
                  count(*) FILTER (WHERE p25::numeric > p50::numeric OR p50::numeric > p75::numeric) AS bad_order,
                  count(*) FILTER (WHERE p25::numeric < 0 OR p75::numeric > 500000) AS bad_range,
                  count(*) - count(DISTINCT (year, occ_desc, row_number)) AS duplicates
                FROM {schema}.raw
                """)).one())
            result["checks"] = dict(zip(("bad_type", "bad_order", "bad_range", "duplicates"), checks))
            step("stage_typed", lambda: conn.execute(text(
                f"""
                CREATE TABLE {schema}.staging AS
                SELECT row_number, year::int AS year, occ_desc, p25::numeric(16,4) AS p25, p50::numeric(16,4) AS p50, p75::numeric(16,4) AS p75
                FROM {schema}.raw
                """)))
            step("build_mart", lambda: conn.execute(text(
                f"""
                CREATE TABLE {schema}.mart AS
                SELECT year, occ_desc AS occupation, count(*) AS observations,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY p50) AS median_p50,
                       avg(p25) AS avg_p25, avg(p75) AS avg_p75
                FROM {schema}.staging GROUP BY year, occ_desc
                """)))
            result["layer_rows"] = {
                layer: conn.execute(text(f"SELECT count(*) FROM {schema}.{layer}")).scalar_one() for layer in ("raw", "staging", "mart")
            }
            result["table_bytes"] = {
                layer: conn.execute(text(f"SELECT pg_total_relation_size('{schema}.{layer}')")).scalar_one() for layer in ("raw", "staging", "mart")
            }
        finally:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    total = round(sum(timings.values()), 3)
    result["seconds"] = {**timings, "total": total}
    result["rows_per_second"] = int(rows / total) if total else None
    result["client_peak_rss_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return result
