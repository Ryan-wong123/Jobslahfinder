"""Retrenchment Rights Check (spec US1, FR-040 to FR-045, research R-02).

Pure calculation from verified rule records (``app/data/rules/retrenchment.yml``). Nothing is hard-coded about the law: the
advisory norm, the 2-year service threshold, the 5-working-day notification, the 10-employee threshold and the 6-month TADM
window are all read from rules, and any block whose rule is missing, unverified or expired is returned as
``{"available": false, ...}`` instead of a guess. Wording is neutral: a figure below the advisory norm is "below the advisory
norm", never an accusation, and the benefit is described as not mandated by law (MOM).
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.models.enums import CompanySizeBand, ContractBenefitClause
from app.services.rules import DISCLAIMER, RuleSet, get_rules

MONTHS_PER_YEAR = Decimal(12)
CENT = Decimal(1)

RULE_MIN_SERVICE = "retrench.benefit.min_service_years"
RULE_NORM = "retrench.benefit.norm_per_year_of_service"
RULE_UNION = "retrench.benefit.norm_unionised"
RULE_CONTRACT = "retrench.benefit.contract_governs"
RULE_BASIS = "retrench.benefit.salary_basis"
RULE_CPF = "retrench.benefit.cpf"
RULE_NOTIFY = "retrench.notify.mom"
RULE_FINAL_PAY = "retrench.final_pay"
RULE_TADM = "tadm.claim.window"
ALL_RULES = (RULE_MIN_SERVICE, RULE_NORM, RULE_UNION, RULE_CONTRACT, RULE_BASIS, RULE_CPF, RULE_NOTIFY, RULE_FINAL_PAY, RULE_TADM)

# Official pages only (approved hosts). TADM information lives on the TAL/TAFEP site.
LINKS = {
    "mom_responsible_retrenchment": "https://www.mom.gov.sg/employment-practices/retrenchment/responsible-retrenchment",
    "mom_unpaid_retrenchment_benefit": "https://www.mom.gov.sg/faq/retrenchment/what-should-i-do-if-i-did-not-receive-retrenchment-benefit-from-my-company",
    "jobseeker_support": "https://www.swda.gov.sg/home/individuals/funding-training-allowance/jobseeker-support",
}


@dataclass(frozen=True)
class RightsInput:
    years_of_service_months: int
    monthly_salary_cents: int
    last_day_of_employment: date
    contract_benefit_clause: ContractBenefitClause = ContractBenefitClause.NONE
    company_size_band: CompanySizeBand = CompanySizeBand.GTE10
    offered_benefit_cents: int | None = None
    contract_benefit_cents: int | None = None
    pre_cut_monthly_salary_cents: int | None = None


def add_months(value: date, months: int) -> date:
    """Calendar month arithmetic that clamps to the end of a shorter month (31 Aug + 6 months = 28 Feb)."""
    index = value.year * 12 + (value.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def _cents(value: Decimal) -> int:
    return int(value.quantize(CENT, rounding=ROUND_HALF_UP))


def benefit_for(basis_cents: int, months_of_service: int, months_of_salary_per_year: Decimal) -> int:
    """basis x (months of service / 12) x months of salary per year, to the nearest cent, half up."""
    return _cents(Decimal(basis_cents) * Decimal(months_of_service) / MONTHS_PER_YEAR * months_of_salary_per_year)


def _unavailable(lookup) -> dict[str, Any]:
    return lookup.unavailable()


def evaluate(data: RightsInput, *, ruleset: RuleSet | None = None, today: date | None = None) -> dict[str, Any]:
    ruleset = ruleset or get_rules()
    today = today or date.today()
    used: dict[str, Any] = {}

    def rule(key: str):
        lookup = ruleset.lookup(key, today)
        if lookup.available:
            used[key] = lookup.rule
        return lookup

    # --- basis salary ---------------------------------------------------------------------------------------------------
    basis_lookup = rule(RULE_BASIS)
    basis = data.monthly_salary_cents
    basis_note = None
    if data.pre_cut_monthly_salary_cents is not None:
        if basis_lookup.available and basis_lookup.rule.value.get("use_salary_before_cut_if_cut_shortly_before"):
            basis = data.pre_cut_monthly_salary_cents
            basis_note = (
                "You said your salary was cut shortly before the retrenchment, so the salary before the cut is used "
                "as the basis, as MOM describes."
            )
        else:
            basis_note = "The salary-before-a-cut rule could not be confirmed, so your current salary is used."

    # --- benefit ---------------------------------------------------------------------------------------------------------
    service = rule(RULE_MIN_SERVICE)
    norm = rule(RULE_NORM)
    union = rule(RULE_UNION)
    contract = rule(RULE_CONTRACT)
    benefit: dict[str, Any] = {"basis_monthly_salary_cents": basis, "basis_note": basis_note, "mandated_by_law": None}
    if contract.available:
        benefit["mandated_by_law"] = bool(contract.rule.value.get("mandated_by_law", False))
        benefit["governing_terms"] = "Your employment contract or collective agreement governs the amount; if it says nothing, it is negotiated."
    months = data.years_of_service_months
    min_years = service.rule.value["years"] if service.available else None
    meets_threshold = None if min_years is None else months >= min_years * 12
    benefit["service_threshold"] = (
        _unavailable(service)
        if not service.available
        else {
            "available": True, "min_years": min_years, "met": meets_threshold,
            "explanation": (
                f"MOM describes the retrenchment benefit as expected from {min_years} years of service. "
                + ("Your service meets that." if meets_threshold else
                   "With less service, an ex-gratia (goodwill) payment may still be offered, and your contract may give more.")
            ),
        }
    )

    reference: dict[str, Any] | None = None
    if data.contract_benefit_clause is ContractBenefitClause.AMOUNT and data.contract_benefit_cents is not None:
        reference = {"kind": "contract", "min_cents": data.contract_benefit_cents, "max_cents": data.contract_benefit_cents,
                     "note": "The amount in your employment contract applies."}
    elif data.contract_benefit_clause is ContractBenefitClause.UNION_AGREEMENT:
        if union.available and meets_threshold is not False:
            value = benefit_for(basis, months, Decimal(str(union.rule.value["months_of_salary"])))
            reference = {"kind": "union_norm", "min_cents": value, "max_cents": value,
                         "note": "Where a collective agreement states the amount, MOM gives 1 month of salary per year of service as the norm."}
        elif not union.available:
            benefit["union_norm"] = _unavailable(union)

    advisory: dict[str, Any] | None = None
    if norm.available and meets_threshold is not False:
        low = benefit_for(basis, months, Decimal(str(norm.rule.value["min_months_of_salary"])))
        high = benefit_for(basis, months, Decimal(str(norm.rule.value["max_months_of_salary"])))
        advisory = {"kind": "advisory_norm", "min_cents": low, "max_cents": high,
                    "note": "MOM's prevailing norm is 2 weeks to 1 month of salary per year of service, depending on the company's finances and industry. It is advice, not a legal minimum. Partial years are pro-rated by month, so this is an estimate."}
    elif not norm.available:
        benefit["advisory_norm"] = _unavailable(norm)

    chosen = reference or advisory
    benefit["norm_range_cents"] = (
        {"min": advisory["min_cents"], "max": advisory["max_cents"]} if advisory else None
    )
    benefit["reference"] = chosen
    comparison = "not_comparable"
    if data.offered_benefit_cents is not None and chosen is not None:
        offered = data.offered_benefit_cents
        if offered < chosen["min_cents"]:
            comparison = "below_norm"
        elif offered > chosen["max_cents"]:
            comparison = "above_norm"
        else:
            comparison = "within_norm"
    benefit["comparison"] = comparison
    benefit["comparison_text"] = {
        "below_norm": "Your offer is below the figure above. That is a reason to ask your employer or union how the amount was worked out; it does not by itself mean anything was done wrongly.",
        "within_norm": "Your offer is within the figure above.",
        "above_norm": "Your offer is above the figure above.",
        "not_comparable": "Enter an offered amount, with enough service for a figure to apply, to compare.",
    }[comparison]

    # --- notification -----------------------------------------------------------------------------------------------------
    notify = rule(RULE_NOTIFY)
    if notify.available:
        v = notify.rule.value
        if data.company_size_band is CompanySizeBand.GTE10:
            notification: dict[str, Any] = {
                "available": True, "applies": True,
                "text": f"An employer with at least {v['min_employees']} employees must notify MOM within {v['working_days']} working days after telling the employee about the retrenchment.",
            }
        else:
            notification = {
                "available": True, "applies": False,
                "text": f"Employers with fewer than {v['min_employees']} employees are not required to notify MOM, but are strongly encouraged to.",
            }
    else:
        notification = _unavailable(notify)

    # --- TADM -------------------------------------------------------------------------------------------------------------
    tadm_lookup = rule(RULE_TADM)
    if tadm_lookup.available:
        window = int(tadm_lookup.rule.value["months_from_last_day_of_employment"])
        deadline = add_months(data.last_day_of_employment, window)
        contractual = data.contract_benefit_clause is not ContractBenefitClause.NONE
        tadm: dict[str, Any] = {
            "available": True,
            "deadline": deadline.isoformat(),
            "days_left": (deadline - today).days,
            "applies_to_your_situation": contractual,
            "text": (
                f"A claim to TADM for retrenchment benefit that your contract or collective agreement provides for and that was not paid "
                f"must be filed within {window} months of your last day of employment."
            ),
            "scope_note": (
                "Your inputs say your contract or agreement provides for a benefit, so this window applies to it."
                if contractual else
                "Your inputs say nothing is provided in your contract or agreement. In that case the amount is negotiated; the "
                "advisory norm alone is not something TADM enforces."
            ),
        }
    else:
        deadline = None
        tadm = _unavailable(tadm_lookup)

    # --- other points -----------------------------------------------------------------------------------------------------
    cpf = rule(RULE_CPF)
    final_pay = rule(RULE_FINAL_PAY)
    other: dict[str, Any] = {}
    if cpf.available and cpf.rule.value.get("cpf_payable_on_benefit") is False:
        other["cpf"] = "Neither you nor your employer pays CPF contributions on a retrenchment benefit."
    if final_pay.available:
        other["final_pay"] = "On your last day of work you should be paid all salary, including unused annual leave and notice pay."

    next_steps = [
        "Keep your employment contract, retrenchment letter and payslips together.",
        "Ask in writing how the benefit was worked out, and whether a union agreement applies.",
        "If a contract or agreement provides for a benefit that is unpaid, you can file with TADM before the deadline above.",
        "Look at SkillsFuture Jobseeker Support and career coaching early; support is easier to use soon after job loss.",
    ]
    resources = [
        {"label": "MOM: responsible retrenchment", "url": LINKS["mom_responsible_retrenchment"]},
        {"label": "MOM: if retrenchment benefit is not paid", "url": LINKS["mom_unpaid_retrenchment_benefit"]},
        {"label": "SkillsFuture Jobseeker Support", "url": LINKS["jobseeker_support"]},
    ]

    rules_cited = [r.citation() for r in used.values()]
    return {
        "benefit": benefit,
        "notification": notification,
        "tadm": tadm,
        "other": other,
        "next_steps": next_steps,
        "resources": resources,
        "rules": rules_cited,
        "rules_version": ruleset.version(list(used)) if used else None,
        "disclaimer": DISCLAIMER,
        "_deadline": deadline,
    }


def public_result(result: dict[str, Any]) -> dict[str, Any]:
    """The result without internal keys (those starting with an underscore)."""
    return {key: value for key, value in result.items() if not key.startswith("_")}


REMINDER_WINDOW_DAYS = 14


def send_deadline_reminders(db, settings, *, today: date | None = None, limit: int = 200) -> int:
    """Mark due TADM-deadline reminders as sent and email only users who opted in (FR-044, FR-037); idempotent.

    A saved check is due when the user asked for a reminder, none was sent yet, and the deadline is within
    ``REMINDER_WINDOW_DAYS`` and not yet past. The in-product reminder is the read-time ``reminder_due`` flag, so it
    appears whether or not email is on. The email holds the deadline and a link back only: no figures, no inputs.
    """
    from sqlalchemy import select

    from app.models.account import User
    from app.models.rights import RightsCheck
    from app.models.routine import WeeklyGoal
    from app.services.mail_outbox import queue_mail

    from datetime import datetime, timedelta, timezone

    today = today or date.today()
    due = db.scalars(
        select(RightsCheck)
        .where(
            RightsCheck.remind_enabled.is_(True),
            RightsCheck.reminder_sent_at.is_(None),
            RightsCheck.tadm_deadline >= today,
            RightsCheck.tadm_deadline <= today + timedelta(days=REMINDER_WINDOW_DAYS),
        )
        .order_by(RightsCheck.tadm_deadline, RightsCheck.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    sent = 0
    for check in due:
        check.reminder_sent_at = datetime.now(timezone.utc)
        goal = db.scalar(select(WeeklyGoal).where(WeeklyGoal.user_id == check.user_id))
        user = db.get(User, check.user_id)
        if goal is not None and goal.email_reminders_enabled and user is not None and user.is_active:
            link = f"{settings.frontend_base_url.rstrip('/')}/rights"
            queue_mail(
                db, settings, user_id=user.id, kind="reminder", to_email=user.email,
                subject="A deadline you saved is coming up",
                body=(
                    "A retrenchment-related deadline you saved is coming up.\n\n"
                    f"Deadline: {check.tadm_deadline.strftime('%d %b %Y')}\n\n"
                    f"Open it here: {link}\n\n"
                    "This is general information, not legal advice. You can turn these emails off any time in your settings."
                ),
            )
        db.commit()
        sent += 1
    return sent
