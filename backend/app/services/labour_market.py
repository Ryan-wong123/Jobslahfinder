"""Public labour-market insights read from the ``analytics`` marts built by the offline pipeline (spec US2, FR-058, FR-060).

Only public, licensed, aggregate data lives here: no user table is touched. Every response carries its source, period, refresh time,
the Singapore Open Data Licence attribution notice and a "method and limits" note. If the pipeline has not produced a mart yet the
route says so instead of inventing data.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import column, func, select, table, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

LICENCE_URL = "https://data.gov.sg/open-data-licence"
QUARTER_RE = re.compile(r"^\d{4}-Q[1-4]$")
MAX_ROWS = 600


@dataclass(frozen=True)
class MartInfo:
    name: str
    title: str
    description: str
    source_title: str
    source_url: str
    period_column: str
    order_by: str
    columns: tuple[str, ...]
    method_note: str


MARTS: dict[str, MartInfo] = {
    m.name: m
    for m in (
        MartInfo(
            "reentry_series", "Re-entry into employment after retrenchment",
            "Share of retrenched residents who were back in employment within 6 and within 12 months, by quarter of retrenchment.",
            "Rate of Re-entry Into Employment (6 and 12 Months Post-Retrenchment), Quarterly (MOM, via data.gov.sg)",
            "https://data.gov.sg/datasets/d_4d3ce3e889fdf1da6bd6e9d52667db91/view", "quarter", "quarter",
            ("quarter", "period_start", "rate_6m", "rate_12m"),
            "Rates are percentages of retrenched residents. The most recent quarters are provisional because people can still find work "
            "after the follow-up window closes. Seasonal hiring patterns affect single quarters, so look at the trend.",
        ),
        MartInfo(
            "reentry_by_age", "Six-month re-entry by age band",
            "Share of retrenched residents back in employment within 6 months, by age band and quarter.",
            "Rate of Re-entry Into Employment (6 Months Post-Retrenchment) By Age, Quarterly (MOM, via data.gov.sg)",
            "https://data.gov.sg/datasets/d_9548bb2124143f77b76c51ee8c895b69/view", "quarter", "quarter, age_band",
            ("quarter", "period_start", "age_band", "band_kind", "rate_6m", "suppressed"),
            "MOM publishes disjoint bands (Below 30, 30 - 39, 40 - 49, 50 - 59, 60 & Over) and cumulative bands (40 & Over, 50 & Over); "
            "do not add cumulative and disjoint bands together. A missing rate means MOM suppressed the figure because the numbers were small.",
        ),
        MartInfo(
            "reentry_by_occupation", "Six-month re-entry by occupation group",
            "Share of retrenched residents back in employment within 6 months, by broad occupation group and quarter.",
            "Rate of Re-entry Into Employment (6 Months Post-Retrenchment) By Occupation, Quarterly (MOM, via data.gov.sg)",
            "https://data.gov.sg/datasets/d_5b3e5df23ff572d2a545229cebc7b151/view", "quarter", "quarter, occupation_group",
            ("quarter", "period_start", "occupation_group", "rate_6m", "suppressed"),
            "Occupation groups are broad (PMETs; clerical, sales and service; production and transport). A missing rate means MOM suppressed "
            "the figure because the numbers were small.",
        ),
        MartInfo(
            "vacancy_ratio_series", "Job vacancies per unemployed person",
            "Job vacancies for the whole economy divided by the number of unemployed persons, by quarter.",
            "Job Vacancy to Unemployed Person Ratio - Quarterly (MOM, via data.gov.sg)",
            "https://data.gov.sg/datasets/d_80c0cf251ee9a26d240808297f52c820/view", "quarter", "quarter",
            ("quarter", "period_start", "vacancies_per_unemployed"),
            "A ratio above 1 means there are more vacancies than unemployed people. It does not say the vacancies match the skills, "
            "locations or pay of the people looking.",
        ),
    )
}


class NotAvailable(Exception):
    """The mart table does not exist yet (the pipeline has not run) or cannot be read."""


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _refresh(db: Session, name: str) -> tuple[str | None, int | None]:
    try:
        row = db.execute(text("SELECT refreshed_at, row_count FROM analytics.mart_refresh WHERE mart = :m"), {"m": name}).first()
    except (ProgrammingError, OperationalError):
        db.rollback()
        return None, None
    if row is None:
        return None, None
    return _plain(row[0]), row[1]


def attribution(title: str, refreshed_at: str | None) -> str:
    accessed = (refreshed_at or "")[:10] or "the date shown"
    return (
        f"Contains information from {title} accessed on {accessed} from Ministry of Manpower via data.gov.sg, which is made available "
        f"under the terms of the Singapore Open Data Licence version 1.0 {LICENCE_URL}. Not endorsed by the Singapore Government."
    )


def _mart_table(info: MartInfo):
    """A Core table for an analytics mart, built from the fixed registry above (never from request text), so no SQL string is assembled."""
    return table(info.name, *(column(c) for c in info.columns), schema="analytics")


def overview(db: Session) -> dict[str, Any]:
    items = []
    for info in MARTS.values():
        refreshed_at, count = _refresh(db, info.name)
        period: dict[str, str | None] = {"from": None, "to": None}
        if refreshed_at is not None:
            try:
                mart = _mart_table(info)
                row = db.execute(select(func.min(mart.c[info.period_column]), func.max(mart.c[info.period_column]))).first()
                period = {"from": row[0], "to": row[1]}
            except (ProgrammingError, OperationalError):
                db.rollback()
        items.append({
            "mart": info.name, "title": info.title, "description": info.description, "source": info.source_title,
            "source_url": info.source_url, "available": refreshed_at is not None, "refreshed_at": refreshed_at,
            "row_count": count, "period": period,
        })
    return {"marts": items, "licence_url": LICENCE_URL, "disclaimer": "General information from official statistics, not advice."}


def read_mart(db: Session, name: str, *, from_quarter: str | None = None, limit: int = MAX_ROWS) -> dict[str, Any]:
    info = MARTS[name]
    refreshed_at, count = _refresh(db, name)
    if refreshed_at is None:
        raise NotAvailable(name)
    mart = _mart_table(info)
    query = select(*mart.c)
    if from_quarter is not None:
        if not QUARTER_RE.match(from_quarter):
            raise ValueError("bad quarter")
        query = query.where(mart.c[info.period_column] >= from_quarter)
    # newest first with the limit, then restored to chronological order below
    query = query.order_by(*(mart.c[c.strip()].desc() for c in info.order_by.split(","))).limit(max(1, min(limit, MAX_ROWS)))
    try:
        rows = db.execute(query).all()
    except (ProgrammingError, OperationalError) as error:
        db.rollback()
        raise NotAvailable(name) from error
    data = [dict(zip(info.columns, map(_plain, row))) for row in reversed(rows)]
    periods = [r[info.period_column] for r in data]
    return {
        "mart": name, "title": info.title, "description": info.description, "source": info.source_title, "source_url": info.source_url,
        "refreshed_at": refreshed_at, "row_count": count, "returned": len(data),
        "period": {"from": min(periods) if periods else None, "to": max(periods) if periods else None},
        "columns": list(info.columns), "rows": data, "method_note": info.method_note,
        "attribution": attribution(info.source_title, refreshed_at), "licence_url": LICENCE_URL,
    }
