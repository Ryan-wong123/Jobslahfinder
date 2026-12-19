"""Salary benchmark, offer comparison, CPF estimate and runway (spec US5, FR-081 to FR-086).

* **Benchmark**: where a gross monthly salary sits against the official 25th, median and 75th percentiles for an occupation, read from the
  ``analytics`` mart built from MOM's Resident Occupational Wages (private-sector establishments with at least 25 employees, excluding bonuses).
  No percentile number is invented: the position is one of four bands plus the percentage difference from the median.
* **CPF and take-home**: from verified CPF rate records for Singapore Citizens and Permanent Residents in the third year or later, on monthly wages
  above S$750, using the Ordinary Wage ceiling. The employee share is rounded down to the dollar and the total to the nearest dollar, as CPF does.
  Anything outside that scope is reported as not available, never approximated. Take-home is before income tax.
* **Runway**: arithmetic on amounts the user types; nothing is stored. No AI is involved anywhere in this module (FR-086).
"""
from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.services.rules import RuleSet, get_rules

CPF_TABLES = ("cpf.rates.citizen_or_pr_third_year_onwards.2026", "cpf.rates.citizen_or_pr_third_year_onwards.2027")
CEILING_RULE = "cpf.ordinary_wage_ceiling"
CPF_MIN_MONTHLY_WAGE_CENTS = 75_000  # rates in the verified tables apply to monthly wages above S$750
WAGE_LIMITS = "private-sector establishments with at least 25 employees; full-time resident employees; monthly wages excluding bonuses"
WAGE_NOTICE = (
    "Contains information from Resident Occupational Wages, June 2025 accessed on the date shown from Ministry of Manpower via data.gov.sg, which is made "
    "available under the terms of the Singapore Open Data Licence version 1.0 https://data.gov.sg/open-data-licence. Not endorsed by the Singapore Government."
)


class NotAvailable(Exception):
    """The wage mart does not exist yet (the pipeline has not run)."""


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_occupations(db: Session, query: str, limit: int = 20) -> list[str]:
    term = " ".join(query.lower().split())
    try:
        rows = db.execute(
            text(
                "SELECT occupation FROM analytics.wage_percentiles_by_occupation "
                "WHERE year = (SELECT max(year) FROM analytics.wage_percentiles_by_occupation) AND lower(occupation) LIKE :any ESCAPE '\\' "
                "ORDER BY CASE WHEN lower(occupation) LIKE :prefix ESCAPE '\\' THEN 0 ELSE 1 END, occupation LIMIT :limit"
            ),
            {"any": f"%{_escape_like(term)}%", "prefix": f"{_escape_like(term)}%", "limit": max(1, min(limit, 20))},
        ).all()
    except (ProgrammingError, OperationalError) as error:
        db.rollback()
        raise NotAvailable from error
    return [r[0] for r in rows]


def occupation_wages(db: Session, occupation: str) -> dict[str, Any] | None:
    try:
        row = db.execute(
            text(
                "SELECT occupation, year, gross_p25, gross_median, gross_p75 FROM analytics.wage_percentiles_by_occupation "
                "WHERE occupation = :o AND year = (SELECT max(year) FROM analytics.wage_percentiles_by_occupation)"
            ),
            {"o": occupation},
        ).first()
        refreshed = db.execute(text("SELECT refreshed_at FROM analytics.mart_refresh WHERE mart = 'wage_percentiles_by_occupation'")).scalar()
    except (ProgrammingError, OperationalError) as error:
        db.rollback()
        raise NotAvailable from error
    if row is None:
        return None
    to_cents = lambda value: int((Decimal(str(value)) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {"occupation": row[0], "year": int(row[1]), "p25": to_cents(row[2]), "median": to_cents(row[3]), "p75": to_cents(row[4]), "refreshed_at": str(refreshed) if refreshed else None}


def position(salary_cents: int, wages: dict[str, Any]) -> dict[str, Any]:
    p25, median, p75 = wages["p25"], wages["median"], wages["p75"]
    if salary_cents < p25:
        band = "below_p25"
    elif salary_cents < median:
        band = "p25_to_median"
    elif salary_cents < p75:
        band = "median_to_p75"
    else:
        band = "above_p75"
    versus = None if median == 0 else round((salary_cents - median) / median * 100, 1)
    return {
        "position": band, "versus_median_pct": versus, "p25_cents": p25, "median_cents": median, "p75_cents": p75, "occupation": wages["occupation"],
        "dataset_year": wages["year"], "refreshed_at": wages["refreshed_at"], "coverage_note": WAGE_LIMITS, "notice": WAGE_NOTICE,
        "explanation": {
            "below_p25": "Your figure is below the 25th percentile: fewer than a quarter of employees in this occupation earn less.",
            "p25_to_median": "Your figure is between the 25th percentile and the median.",
            "median_to_p75": "Your figure is between the median and the 75th percentile.",
            "above_p75": "Your figure is at or above the 75th percentile: about a quarter of employees in this occupation earn this much or more.",
        }[band],
    }


def _rate_row(table: list[dict], age: int) -> dict:
    for row in table:
        if "age_up_to" in row and age <= row["age_up_to"]:
            return row
    return next(row for row in table if "age_above" in row)


def cpf_estimate(gross_monthly_cents: int, age: int, residency: str, *, ruleset: RuleSet | None = None, today: date | None = None) -> dict[str, Any]:
    ruleset, today = ruleset or get_rules(), today or date.today()
    if residency == "other":
        return {"available": False, "reason": "not_covered", "message": "CPF contributions apply to Singapore Citizens and Permanent Residents. This estimate does not cover work pass holders."}
    if residency == "pr":
        return {"available": False, "reason": "not_covered", "message": "Permanent Residents in their first two years have different rates. This estimate covers Singapore Citizens and Permanent Residents from the third year, so it is not shown for PRs here."}
    if gross_monthly_cents <= CPF_MIN_MONTHLY_WAGE_CENTS:
        return {"available": False, "reason": "not_covered", "message": "This estimate covers monthly wages above S$750; lower wages use different rates."}
    table = next((ruleset.lookup(key, today) for key in CPF_TABLES if ruleset.lookup(key, today).available), None)
    ceiling = ruleset.lookup(CEILING_RULE, today)
    if table is None or not ceiling.available:
        return {"available": False, "reason": "rule_unverified", "message": "The CPF rates could not be checked against a verified official source. Please use the CPF Board calculator."}
    row = _rate_row(table.rule.value, age)
    subject = min(gross_monthly_cents, int(ceiling.rule.value["monthly_sgd"]) * 100)
    total = int((Decimal(subject) * Decimal(str(row["total_pct"])) / 100 / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))  # dollars
    employee = int(Decimal(subject) * Decimal(str(row["employee_pct"])) / 100 // 100)  # dollars, cents dropped
    employer = total - employee
    take_home = gross_monthly_cents - employee * 100
    return {
        "available": True, "subject_wage_cents": subject, "ceiling_applied": subject < gross_monthly_cents, "employee_cents": employee * 100,
        "employer_cents": employer * 100, "total_cents": total * 100, "take_home_before_tax_cents": take_home,
        "rates": {"employee_pct": row["employee_pct"], "employer_pct": row["employer_pct"], "total_pct": row["total_pct"]}, "rules": [table.rule.citation(), ceiling.rule.citation()],
        "assumptions": ["Singapore Citizen or Permanent Resident from the third year", "age band for the age you entered", "ordinary wages only (no bonus)", "before income tax and other deductions"],
    }


def compare_offer(offer_cents: int, previous_cents: int | None, age: int, residency: str, *, ruleset: RuleSet | None = None, today: date | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "offer_gross_monthly_cents": offer_cents, "previous_gross_monthly_cents": previous_cents,
        "change_pct": None, "change_cents": None, "cpf": cpf_estimate(offer_cents, age, residency, ruleset=ruleset, today=today),
        "previous_cpf": None, "take_home_change_cents": None,
    }
    if previous_cents:
        result["change_cents"] = offer_cents - previous_cents
        result["change_pct"] = round((offer_cents - previous_cents) / previous_cents * 100, 1)
        result["previous_cpf"] = cpf_estimate(previous_cents, age, residency, ruleset=ruleset, today=today)
        if result["cpf"]["available"] and result["previous_cpf"]["available"]:
            result["take_home_change_cents"] = result["cpf"]["take_home_before_tax_cents"] - result["previous_cpf"]["take_home_before_tax_cents"]
    return result


def runway(liquid_savings_cents: int, monthly_expenses_cents: int, expected_monthly_support_cents: int = 0, include_cpf_cents: int | None = None) -> dict[str, Any]:
    net_burn = monthly_expenses_cents - expected_monthly_support_cents
    result: dict[str, Any] = {
        "net_monthly_spend_cents": max(net_burn, 0),
        "assumptions": [
            "Savings are only what you could use right away: cash and easily withdrawn deposits",
            "Your spending and any support stay the same every month",
            "Income from any new job, tax, interest and one-off bills are not included",
            "CPF is retirement and housing money; it is shown separately and is not counted unless you choose to",
        ],
        "months": None, "months_including_cpf": None, "no_drawdown": False,
    }
    if net_burn <= 0:
        result["no_drawdown"] = True
        result["message"] = "Your expected support covers your spending, so your savings are not used up under these assumptions."
        return result
    result["months"] = math.floor(liquid_savings_cents / net_burn * 10) / 10
    if include_cpf_cents:
        result["months_including_cpf"] = math.floor((liquid_savings_cents + include_cpf_cents) / net_burn * 10) / 10
    return result
