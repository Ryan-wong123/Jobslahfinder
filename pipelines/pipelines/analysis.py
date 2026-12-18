"""Reproducible labour-market findings computed from the ``analytics`` marts (spec FR-058, SC-103).

``collect`` runs fixed SQL against the marts and ``render_markdown`` turns the numbers into ``docs/ANALYSIS.md``. The document has no
timestamps and names each source by checksum prefix, so regenerating it from the same data gives the same bytes, and a test compares
the committed file with a fresh run on the committed fixtures. Every sentence is a template filled with a measured number.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

AGE_ORDER = ["Below 30", "30 - 39", "40 - 49", "50 - 59", "60 & Over"]
INCOME_LIMIT = 5000  # Jobseeker Support: average gross monthly income of S$5,000 or less (rules/schemes.yml)


def _f(value: Any) -> float | None:
    return None if value is None else float(value)


def collect(conn: Connection) -> dict[str, Any]:
    q = lambda sql, **p: conn.execute(text(sql), p)
    latest_q = q("SELECT max(quarter) FROM analytics.reentry_series").scalar_one()
    previous_q = q("SELECT max(quarter) FROM analytics.reentry_series WHERE quarter < :q", q=latest_q).scalar_one()
    row = q("SELECT rate_6m, rate_12m FROM analytics.reentry_series WHERE quarter = :q", q=latest_q).one()
    prev = q("SELECT rate_6m FROM analytics.reentry_series WHERE quarter = :q", q=previous_q).scalar_one()
    series = {
        "latest_quarter": latest_q, "previous_quarter": previous_q, "latest_6m": _f(row[0]), "latest_12m": _f(row[1]), "previous_6m": _f(prev),
        "quarters": q("SELECT count(*) FROM analytics.reentry_series").scalar_one(),
        "first_quarter": q("SELECT min(quarter) FROM analytics.reentry_series").scalar_one(),
        "lower_quarters": q("SELECT count(*) FROM analytics.reentry_series WHERE rate_6m < :r", r=row[0]).scalar_one(),
        "peak": dict(zip(("quarter", "rate"), q("SELECT quarter, rate_6m FROM analytics.reentry_series ORDER BY rate_6m DESC, quarter LIMIT 1").one())),
        "avg_2010_2019": _f(q("SELECT avg(rate_6m) FROM analytics.reentry_series WHERE quarter BETWEEN '2010-Q1' AND '2019-Q4'").scalar_one()),
    }
    ages = {
        r[0]: (_f(r[1]), _f(r[2]))
        for r in q(
            "SELECT a.age_band, a.rate_6m, b.rate_6m FROM analytics.reentry_by_age a LEFT JOIN analytics.reentry_by_age b "
            "ON b.age_band = a.age_band AND b.quarter = :p WHERE a.quarter = :q AND a.band_kind = 'disjoint'", q=latest_q, p=previous_q,
        )
    }
    occupations = {
        r[0]: (_f(r[1]), _f(r[2]))
        for r in q(
            "SELECT a.occupation_group, a.rate_6m, b.rate_6m FROM analytics.reentry_by_occupation a LEFT JOIN analytics.reentry_by_occupation b "
            "ON b.occupation_group = a.occupation_group AND b.quarter = :p WHERE a.quarter = :q", q=latest_q, p=previous_q,
        )
    }
    vq = q("SELECT max(quarter) FROM analytics.vacancy_ratio_series").scalar_one()
    vacancy = {
        "latest_quarter": vq, "latest": _f(q("SELECT vacancies_per_unemployed FROM analytics.vacancy_ratio_series WHERE quarter = :q", q=vq).scalar_one()),
        "peak": dict(zip(("quarter", "ratio"), q("SELECT quarter, vacancies_per_unemployed FROM analytics.vacancy_ratio_series ORDER BY 2 DESC, 1 LIMIT 1").one())),
        "trough": dict(zip(("quarter", "ratio"), q("SELECT quarter, vacancies_per_unemployed FROM analytics.vacancy_ratio_series ORDER BY 2, 1 LIMIT 1").one())),
        "corr_all": q("SELECT corr(r.rate_6m, v.vacancies_per_unemployed), count(*) FROM analytics.reentry_series r JOIN analytics.vacancy_ratio_series v USING (quarter)").one(),
        "corr_2010": q("SELECT corr(r.rate_6m, v.vacancies_per_unemployed), count(*) FROM analytics.reentry_series r JOIN analytics.vacancy_ratio_series v USING (quarter) WHERE quarter >= '2010-Q1'").one(),
    }
    for key in ("peak", "trough"):
        vacancy[key]["ratio"] = _f(vacancy[key]["ratio"])
    series["peak"]["rate"] = _f(series["peak"]["rate"])
    wage = {
        "occupations": q("SELECT count(*) FROM analytics.wage_percentiles_by_occupation").scalar_one(),
        "year": q("SELECT max(year) FROM analytics.wage_percentiles_by_occupation").scalar_one(),
        "median_of_medians": _f(q("SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY gross_median) FROM analytics.wage_percentiles_by_occupation").scalar_one()),
        "at_or_below_limit": q("SELECT count(*) FROM analytics.wage_percentiles_by_occupation WHERE gross_median <= :l", l=INCOME_LIMIT).scalar_one(),
        "highest": dict(zip(("occupation", "median"), q("SELECT occupation, gross_median FROM analytics.wage_percentiles_by_occupation ORDER BY gross_median DESC, occupation LIMIT 1").one())),
        "lowest": dict(zip(("occupation", "median"), q("SELECT occupation, gross_median FROM analytics.wage_percentiles_by_occupation ORDER BY gross_median, occupation LIMIT 1").one())),
    }
    for key in ("highest", "lowest"):
        wage[key]["median"] = _f(wage[key]["median"])
    sources = [
        (r[0], r[1]) for r in q(
            "SELECT s.key, left(b.sha256, 12) FROM lake_raw.batches b JOIN lake_raw.sources s ON s.id = b.source_id WHERE b.status = 'promoted' ORDER BY s.key"
        )
    ]
    return {"series": series, "ages": ages, "occupations": occupations, "vacancy": vacancy, "wage": wage, "sources": sources}


def _pp(value: float | None) -> str:
    return "n/a (suppressed)" if value is None else f"{value:.1f}%"


def _change(now: float | None, before: float | None) -> str:
    if now is None or before is None:
        return "no comparison (a figure was suppressed)"
    delta = now - before
    return f"{'up' if delta > 0 else 'down' if delta < 0 else 'unchanged'}{'' if delta == 0 else f' {abs(delta):.1f} points'} from {before:.1f}%"


def _r(value: Decimal | float | None) -> str:
    return "n/a" if value is None else f"{float(value):.2f}"


def render_markdown(data: dict[str, Any]) -> str:
    s, v, w = data["series"], data["vacancy"], data["wage"]
    low_rank = s["lower_quarters"] + 1
    lines = [
        "# Labour-market analysis (generated)",
        "",
        "Generated by `python -m pipelines analyse` from the `analytics` marts. Do not edit by hand: a test regenerates this file from the",
        "committed fixtures and fails if it differs. Every number below is measured from official Ministry of Manpower data on data.gov.sg.",
        "",
        "## 1. Re-entry after retrenchment",
        "",
        f"- In {s['latest_quarter']}, {_pp(s['latest_6m'])} of retrenched residents were back in work within 6 months and {_pp(s['latest_12m'])} within 12 months.",
        f"- Over the {s['quarters']} quarters from {s['first_quarter']}, that six-month rate is the **{'lowest' if s['lower_quarters'] == 0 else f'number {low_rank} from the bottom'}** "
        f"({s['lower_quarters']} quarters were lower). The previous quarter, {s['previous_quarter']}, was {_pp(s['previous_6m'])}; the series peak was "
        f"{_pp(s['peak']['rate'])} in {s['peak']['quarter']}; the 2010-2019 average was {_pp(s['avg_2010_2019'])}.",
        "",
        "## 2. Who is re-entering slowest",
        "",
        f"Six-month re-entry rate by age band in {s['latest_quarter']} (change from {s['previous_quarter']}):",
        "",
    ]
    lines += [f"- {band}: {_pp(data['ages'][band][0])}, {_change(*data['ages'][band])}" for band in AGE_ORDER if band in data["ages"]]
    lines += ["", f"By broad occupation group in {s['latest_quarter']}:", ""]
    lines += [f"- {group}: {_pp(rate)}, {_change(rate, before)}" for group, (rate, before) in sorted(data["occupations"].items(), key=lambda kv: (kv[1][0] is None, kv[1][0] or 0))]
    lines += [
        "",
        "## 3. Vacancies against unemployed people",
        "",
        f"- {v['latest_quarter']}: {v['latest']:.2f} vacancies for each unemployed person. The series peak was {v['peak']['ratio']:.2f} in {v['peak']['quarter']} "
        f"and the trough {v['trough']['ratio']:.2f} in {v['trough']['quarter']}.",
        f"- Correlation between the quarterly six-month re-entry rate and the vacancy ratio: r = {_r(v['corr_all'][0])} over {v['corr_all'][1]} quarters, and "
        f"r = {_r(v['corr_2010'][0])} over {v['corr_2010'][1]} quarters since 2010-Q1. **This is not evidence of cause**: two slow-moving series share trends, "
        "and a ratio of vacancies to unemployed people says nothing about whether vacancies match the skills, pay or location of people who were retrenched.",
        "",
        "## 4. Pay (resident occupational wages)",
        "",
        f"- {w['occupations']} occupations ({w['year']} survey). The median of the occupations' median gross monthly wages is S${w['median_of_medians']:,.0f}.",
        f"- {w['at_or_below_limit']} of {w['occupations']} occupations ({100 * w['at_or_below_limit'] / w['occupations']:.1f}%) have a median gross monthly wage of S${INCOME_LIMIT:,} or less. "
        "That is the income ceiling in the SkillsFuture Jobseeker Support rules, shown for context only: eligibility depends on the person's own average income, "
        "employment history, property and how the job ended, not on an occupation's median.",
        f"- Highest median: {w['highest']['occupation']} (S${w['highest']['median']:,.0f}); lowest: {w['lowest']['occupation']} (S${w['lowest']['median']:,.0f}).",
        "",
        "## Method and limits",
        "",
        "- Rates are published percentages of retrenched residents and are re-estimated as people find work after the follow-up window, so the latest quarters can move.",
        "- A figure MOM suppresses because of small numbers (marker `s`) is stored as missing, never as zero, and age and occupation comparisons skip it.",
        "- Age bands are the disjoint bands only; the cumulative bands (40 & Over, 50 & Over) are not added to them.",
        "- Wage data cover full-time resident employees of private-sector establishments with at least 25 employees and exclude bonuses.",
        "- The small number of quarters and the shared trends mean the correlation above should not be used for prediction.",
        "",
        "## Sources and reproduction",
        "",
    ]
    lines += [f"- `{key}` (file checksum {sha}...)" for key, sha in data["sources"]]
    lines += [
        "",
        "Contains information from the Ministry of Manpower datasets listed in `pipelines/sources.yml`, accessed via data.gov.sg and made available under the terms of the",
        "Singapore Open Data Licence version 1.0 (https://data.gov.sg/open-data-licence). Not endorsed by the Singapore Government.",
        "",
        "Reproduce: `python -m pipelines run` then `python -m pipelines analyse --write docs/ANALYSIS.md` (or run the tests, which do both on the committed fixtures).",
        "",
    ]
    return "\n".join(lines)
