"""Support Navigator (spec US4, FR-046 to FR-048, research R-10): which Singapore support schemes does this person appear to qualify for?

Deterministic rule trees over a small typed profile. Every criterion and number comes from verified rule records (``app/data/rules/schemes.yml``);
a scheme whose rule is missing, unverified or expired returns ``unavailable`` (the official page is shown, no verdict). Verdicts are
``eligible``, ``not_eligible`` (naming the first failing condition) or ``confirm_with_agency`` (a needed fact is missing, or the scheme decides case
by case). They are guidance, not decisions: the agency decides. No machine learning, no network, nothing stored.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from app.services.rules import DISCLAIMER, RuleSet, get_rules


class Residency(StrEnum):
    CITIZEN = "citizen"
    PR = "pr"
    OTHER = "other"


class EndReason(StrEnum):
    RETRENCHED = "retrenched"
    BUSINESS_CLOSURE = "business_closure"
    DISMISSED = "dismissed"
    DISMISSED_ILLNESS = "dismissed_illness"
    RESIGNED = "resigned"
    CONTRACT_ENDED = "contract_ended"
    STILL_EMPLOYED = "still_employed"
    OTHER = "other"


# Official wording: "retrenchment, cessation of business, dismissals or termination due to illness, injury or accident".
INVOLUNTARY = {EndReason.RETRENCHED, EndReason.BUSINESS_CLOSURE, EndReason.DISMISSED, EndReason.DISMISSED_ILLNESS}
CASE_BY_CASE = {EndReason.CONTRACT_ENDED, EndReason.OTHER}

SCHEMES = {
    "jobseeker_support": "SkillsFuture Jobseeker Support",
    "skillsfuture_level_up": "SkillsFuture Level-Up (mid-career)",
    "mid_career_pathways": "Mid-Career Pathways Programme",
    "career_conversion": "Career Conversion Programmes",
    "grit": "Graduate Industry Traineeships (GRIT)",
    "career_health_sg": "Career Health SG coaching",
}
RULE_KEYS = {
    "jobseeker_support": "jobseeker_support.eligibility",
    "skillsfuture_level_up": "skillsfuture_level_up.mid_career",
    "mid_career_pathways": "mid_career_pathways_programme",
    "career_conversion": "career_conversion_programmes",
    "grit": "grit.eligibility",
    "career_health_sg": "career_health_sg.coaching",
}


@dataclass(frozen=True)
class Profile:
    residency: Residency
    age: int
    employment_end_reason: EndReason
    months_worked_past_year: int
    avg_gross_monthly_income_cents: int | None = None
    property_annual_value_cents: int | None = None
    received_js_payout_past_3_years: bool | None = None
    currently_unemployed: bool | None = None
    graduated_year: int | None = None
    completed_ns_year: int | None = None
    has_prior_work_experience: bool | None = None


def _verdict(scheme: str, verdict: str, rule, *, failing: str | None = None, unknown: list[str] | None = None, summary: str = "", extra: dict | None = None) -> dict[str, Any]:
    return {
        "scheme_key": scheme, "name": SCHEMES[scheme], "verdict": verdict, "failing_condition": failing, "unknown_conditions": unknown or [],
        "summary": summary, "official_url": rule.source_url, "rules": [rule.citation()], **(extra or {}),
    }


def _finish(scheme: str, rule, fails: list[str], unknown: list[str], eligible_summary: str, extra: dict | None = None) -> dict[str, Any]:
    if fails:
        return _verdict(scheme, "not_eligible", rule, failing=fails[0], summary=f"Based on your answers you do not appear to meet this condition: {fails[0]}.", extra=extra)
    if unknown:
        return _verdict(scheme, "confirm_with_agency", rule, unknown=unknown, summary="We cannot tell from your answers. Please confirm with the agency: " + "; ".join(unknown) + ".", extra=extra)
    return _verdict(scheme, "eligible", rule, summary=eligible_summary, extra=extra)


def _jobseeker_support(p: Profile, rule) -> dict[str, Any]:
    v = rule.value
    fails, unknown = [], []
    if p.residency.value not in v["residency"]:
        fails.append("You must be a Singapore Citizen or Permanent Resident.")
    if p.age < v["min_age"]:
        fails.append(f"You must be at least {v['min_age']} years old.")
    if p.employment_end_reason is EndReason.STILL_EMPLOYED:
        fails.append("You must have lost your job for an involuntary reason.")
    elif p.employment_end_reason in INVOLUNTARY:
        pass
    elif p.employment_end_reason in CASE_BY_CASE:
        unknown.append("whether the way your job ended counts as involuntary")
    else:
        fails.append("You must have lost your job for an involuntary reason such as retrenchment, closure of the business, dismissal or illness.")
    limit = v["max_avg_gross_monthly_income_sgd"]
    if p.avg_gross_monthly_income_cents is None:
        unknown.append(f"your average gross monthly income over the past 12 months (the limit is S${limit:,})")
    elif p.avg_gross_monthly_income_cents > limit * 100:
        fails.append(f"Your average gross monthly income in the past 12 months must be S${limit:,} or less.")
    if p.months_worked_past_year < v["min_months_employed_in_singapore_in_past_12"]:
        fails.append(f"You must have worked in Singapore for at least {v['min_months_employed_in_singapore_in_past_12']} of the past 12 months.")
    av = v["max_property_annual_value_sgd"]
    if p.property_annual_value_cents is None:
        unknown.append(f"the Annual Value of the property you live in (the limit is S${av:,})")
    elif p.property_annual_value_cents > av * 100:
        fails.append(f"The Annual Value of your residential property must be S${av:,} or less.")
    if p.received_js_payout_past_3_years is True:
        fails.append(f"You must not have received a payout from this scheme in the past {v['min_years_since_last_payout']} years.")
    elif p.received_js_payout_past_3_years is None:
        unknown.append("whether you received a payout from this scheme in the past 3 years")
    return _finish("jobseeker_support", rule, fails, unknown,
                   "You appear to meet the published conditions. You still need to apply and send the required documents, and the agency decides.",
                   {"max_payout_sgd": 6000})


def _level_up(p: Profile, rule) -> dict[str, Any]:
    v = rule.value
    fails = []
    if p.residency is not Residency.CITIZEN:
        fails.append("This support is for Singapore Citizens.")
    if p.age < v["min_age"]:
        fails.append(f"You must be at least {v['min_age']} years old.")
    return _finish("skillsfuture_level_up", rule, fails, [], f"You appear to qualify for the mid-career credit (S${v['credit_mid_career_sgd']:,}) and course subsidies. Amounts can change: check the official page.")


def _pathways(p: Profile, rule) -> dict[str, Any]:
    v = rule.value
    fails, unknown = [], []
    if p.residency is not Residency.CITIZEN:
        fails.append("This programme is for Singaporean jobseekers.")
    if p.age < v["min_age"]:
        fails.append(f"You must be at least {v['min_age']} years old.")
    if p.currently_unemployed is False:
        fails.append("This programme is for people who are looking for work.")
    elif p.currently_unemployed is None:
        unknown.append("whether you are currently looking for work")
    return _finish("mid_career_pathways", rule, fails, unknown, "You appear to meet the published conditions for the attachment programme (4 to 6 months, with a training allowance).")


def _career_conversion(p: Profile, rule) -> dict[str, Any]:
    if p.residency is Residency.OTHER:
        return _verdict("career_conversion", "not_eligible", rule, failing="These programmes are for Singapore Citizens and Permanent Residents.", summary="Based on your answers you do not appear to meet this condition.")
    return _verdict("career_conversion", "confirm_with_agency", rule, unknown=["programme-specific conditions that vary by sector"],
                    summary="Career Conversion Programmes cover about 30 sectors and eligibility depends on the programme and the employer. Ask SWDA or e2i which one fits you.")


def _grit(p: Profile, rule) -> dict[str, Any]:
    v = rule.value
    fails, unknown = [], []
    if p.residency not in {Residency.CITIZEN, Residency.PR}:
        fails.append("You must be a Singapore Citizen or Permanent Resident.")
    years = set(v["graduated_years"])
    if p.graduated_year is None and p.completed_ns_year is None:
        unknown.append("the year you graduated, or finished National Service")
    elif not ((p.graduated_year in years) or (p.completed_ns_year in years)):
        fails.append(f"You must have graduated in {', '.join(str(y) for y in sorted(years))}, or graduated earlier and completed National Service in one of those years.")
    if p.has_prior_work_experience is True:
        fails.append("GRIT is for fresh graduates with no prior working experience.")
    elif p.has_prior_work_experience is None:
        unknown.append("whether you have prior working experience")
    return _finish("grit", rule, fails, unknown, "You appear to meet the published conditions for a 3 to 6 month traineeship. You must also be ready to commit to a full-time traineeship.")


def _career_health(p: Profile, rule) -> dict[str, Any]:
    return _verdict("career_health_sg", "confirm_with_agency", rule, unknown=["eligibility and booking details"],
                    summary="Career coaching is offered through SWDA and NTUC's e2i. No published eligibility conditions were found, so please ask them (SWDA 6669 7932, e2i 6474 0606).")


HANDLERS = {
    "jobseeker_support": _jobseeker_support, "skillsfuture_level_up": _level_up, "mid_career_pathways": _pathways,
    "career_conversion": _career_conversion, "grit": _grit, "career_health_sg": _career_health,
}


def evaluate(profile: Profile, *, ruleset: RuleSet | None = None, today: date | None = None) -> dict[str, Any]:
    ruleset = ruleset or get_rules()
    today = today or date.today()
    results: list[dict[str, Any]] = []
    for scheme, key in RULE_KEYS.items():
        lookup = ruleset.lookup(key, today)
        if not lookup.available:
            results.append({
                "scheme_key": scheme, "name": SCHEMES[scheme], "verdict": "unavailable", "failing_condition": None, "unknown_conditions": [],
                "summary": "This could not be checked against a verified official source. Please read the official page.", "official_url": None,
                "rules": [], "reason": f"rule_{lookup.status.value}",
            })
            continue
        results.append(HANDLERS[scheme](profile, lookup.rule))
    return {"schemes": results, "disclaimer": DISCLAIMER + " The agency makes the final decision.", "checked_on": today.isoformat()}
