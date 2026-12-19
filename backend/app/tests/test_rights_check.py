"""T120: Retrenchment Rights Check (spec US1, FR-040 to FR-045, SC-101).

Golden cases are computed by hand from the confirmed MOM rules (norm 0.5 to 1 month of pay per year of service, 2-year threshold,
union norm 1 month per year, pre-cut salary basis, notification and TADM windows). Money is in integer cents.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import AuditLog, RightsCheck
from app.models.enums import CompanySizeBand as Size
from app.models.enums import ContractBenefitClause as Clause
from app.services.rights_check import RightsInput, add_months, benefit_for, evaluate, public_result
from app.services.rules import clear_rules_cache, load_rule_files, parse_rules
from app.tests.application_helpers import audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db, make_user, login  # noqa: F401  (fixtures)

TODAY = date(2026, 12, 18)
LAST_DAY = date(2026, 12, 1)
RULES = load_rule_files(today=TODAY)


def run(months, salary, **kw):
    kw.setdefault("last_day_of_employment", LAST_DAY)
    return evaluate(RightsInput(years_of_service_months=months, monthly_salary_cents=salary, **kw), ruleset=RULES, today=TODAY)


def norm(result):
    return result["benefit"]["norm_range_cents"]


# (months of service, monthly salary cents, expected minimum, expected maximum), computed by hand
GOLDEN = [
    (72, 500000, 1500000, 3000000),      # 6 y x S$5,000: 2 weeks = 0.5 month -> S$15,000; 1 month -> S$30,000
    (24, 300000, 300000, 600000),        # exactly 2 y x S$3,000: S$3,000 to S$6,000
    (120, 800000, 4000000, 8000000),     # 10 y x S$8,000
    (90, 450000, 1687500, 3375000),      # 7.5 y x S$4,500 = S$33,750 at 1 month; half is S$16,875
    (25, 333333, 347222, 694444),        # 25 m x 3,333.33: 694,443.75 -> 694,444; half 347,221.875 -> 347,222 (half up)
    (60, 0, 0, 0),                       # zero salary
    (720, 1000000, 30000000, 60000000),  # 60 y x S$10,000: S$600,000 at 1 month per year; half is S$300,000
    (36, 123457, 185186, 370371),        # 3 y x 1,234.57: 370,371 at 1 month; half 185,185.5 -> 185,186 (half up)
]


@pytest.mark.parametrize("months,salary,low,high", GOLDEN)
def test_advisory_norm_range_matches_the_hand_computed_figures(months, salary, low, high) -> None:
    assert norm(run(months, salary)) == {"min": low, "max": high}


def test_the_spec_example_is_fifteen_to_thirty_thousand_dollars_with_sources() -> None:
    result = run(72, 500000, offered_benefit_cents=800000)
    assert norm(result) == {"min": 1500000, "max": 3000000}
    assert result["benefit"]["comparison"] == "below_norm"
    keys = {r["rule_key"] for r in result["rules"]}
    assert {"retrench.benefit.norm_per_year_of_service", "retrench.benefit.min_service_years"} <= keys
    for citation in result["rules"]:
        assert citation["source_url"].startswith("https://") and citation["verified_on"]
    assert result["disclaimer"].startswith("General information, not legal advice")


@pytest.mark.parametrize(
    "offer,expected",
    [(1499999, "below_norm"), (1500000, "within_norm"), (2000000, "within_norm"), (3000000, "within_norm"),
     (3000001, "above_norm"), (0, "below_norm")],
)
def test_comparison_boundaries_are_inclusive_at_both_ends(offer, expected) -> None:
    assert run(72, 500000, offered_benefit_cents=offer)["benefit"]["comparison"] == expected


def test_without_an_offer_nothing_is_compared() -> None:
    assert run(72, 500000)["benefit"]["comparison"] == "not_comparable"


@pytest.mark.parametrize("months", [0, 1, 12, 23])
def test_under_two_years_has_no_norm_but_explains_the_threshold(months) -> None:
    result = run(months, 500000, offered_benefit_cents=100000)
    benefit = result["benefit"]
    assert benefit["norm_range_cents"] is None and benefit["comparison"] == "not_comparable"
    assert benefit["service_threshold"]["met"] is False
    text = benefit["service_threshold"]["explanation"]
    assert "ex-gratia" in text and "contract may give more" in text


def test_exactly_two_years_meets_the_threshold() -> None:
    assert run(24, 500000)["benefit"]["service_threshold"]["met"] is True


def test_union_agreement_uses_one_month_per_year() -> None:
    result = run(60, 600000, contract_benefit_clause=Clause.UNION_AGREEMENT, offered_benefit_cents=3000000)
    reference = result["benefit"]["reference"]
    assert (reference["kind"], reference["min_cents"], reference["max_cents"]) == ("union_norm", 3000000, 3000000)  # 5 y x S$6,000
    assert result["benefit"]["comparison"] == "within_norm"
    assert run(60, 600000, contract_benefit_clause=Clause.UNION_AGREEMENT, offered_benefit_cents=2500000)["benefit"]["comparison"] == "below_norm"
    assert norm(result) == {"min": 1500000, "max": 3000000}  # the advisory range is still shown for context


@pytest.mark.parametrize("offer,expected", [(1200000, "within_norm"), (1300000, "above_norm"), (1100000, "below_norm")])
def test_a_contract_amount_governs_over_the_advisory_norm(offer, expected) -> None:
    result = run(72, 500000, contract_benefit_clause=Clause.AMOUNT, contract_benefit_cents=1200000, offered_benefit_cents=offer)
    assert result["benefit"]["reference"]["kind"] == "contract"
    assert result["benefit"]["comparison"] == expected
    assert norm(result) == {"min": 1500000, "max": 3000000}  # the advisory range is still shown for context


def test_a_recent_salary_cut_uses_the_pre_cut_salary_and_says_so() -> None:
    result = run(48, 400000, pre_cut_monthly_salary_cents=500000)  # 4 y; basis S$5,000 -> S$10,000 to S$20,000
    assert norm(result) == {"min": 1000000, "max": 2000000}
    assert result["benefit"]["basis_monthly_salary_cents"] == 500000
    assert "before the cut" in result["benefit"]["basis_note"]
    assert norm(run(48, 400000)) == {"min": 800000, "max": 1600000}


def test_no_cpf_and_final_pay_statements_come_from_rules() -> None:
    other = run(72, 500000)["other"]
    assert "CPF" in other["cpf"] and "unused annual leave" in other["final_pay"]


@pytest.mark.parametrize(
    "last_day,expected",
    [(date(2026, 12, 1), date(2027, 6, 1)), (date(2026, 8, 31), date(2027, 2, 28)), (date(2027, 8, 31), date(2028, 2, 29)),
     (date(2026, 12, 31), date(2027, 6, 30)), (date(2026, 1, 30), date(2026, 7, 30))],
)
def test_tadm_deadline_is_six_calendar_months_after_the_last_day(last_day, expected) -> None:
    result = run(72, 500000, last_day_of_employment=last_day)
    assert result["tadm"]["deadline"] == expected.isoformat()
    assert result["tadm"]["days_left"] == (expected - TODAY).days


@pytest.mark.parametrize("value,months,expected", [(date(2026, 1, 31), 1, date(2026, 2, 28)), (date(2026, 12, 15), 2, date(2027, 2, 15)),
                                                  (date(2026, 3, 31), -1, date(2026, 2, 28)), (date(2024, 1, 31), 1, date(2024, 2, 29))])
def test_add_months_clamps_to_month_end(value, months, expected) -> None:
    assert add_months(value, months) == expected


def test_tadm_applies_only_when_a_contract_or_agreement_provides_a_benefit() -> None:
    none = run(72, 500000, contract_benefit_clause=Clause.NONE)["tadm"]
    contract = run(72, 500000, contract_benefit_clause=Clause.AMOUNT, contract_benefit_cents=1)["tadm"]
    union = run(72, 500000, contract_benefit_clause=Clause.UNION_AGREEMENT)["tadm"]
    assert none["applies_to_your_situation"] is False and "negotiated" in none["scope_note"]
    assert "not something TADM enforces" in none["scope_note"]
    assert contract["applies_to_your_situation"] is True and union["applies_to_your_situation"] is True
    assert "contract or collective agreement provides for" in none["text"]


def test_mom_notification_depends_on_company_size() -> None:
    big = run(72, 500000, company_size_band=Size.GTE10)["notification"]
    small = run(72, 500000, company_size_band=Size.LT10)["notification"]
    assert big["applies"] is True and "within 5 working days" in big["text"] and "at least 10 employees" in big["text"]
    assert small["applies"] is False and "not required" in small["text"] and "strongly encouraged" in small["text"]


FORBIDDEN = re.compile(r"\b(illegal|unlawful|violat\w*|breach\w*|breaking the law|broke the law|owed to you by law|you are entitled)\b", re.I)


@pytest.mark.parametrize("offer", [None, 0, 100000, 2000000, 9000000])
@pytest.mark.parametrize("clause", list(Clause))
def test_wording_never_alleges_a_violation_or_a_legal_entitlement(offer, clause) -> None:
    kw = {"contract_benefit_cents": 1500000} if clause is Clause.AMOUNT else {}
    result = public_result(run(72, 500000, contract_benefit_clause=clause, offered_benefit_cents=offer, **kw))
    assert not FORBIDDEN.search(repr(result)), FORBIDDEN.search(repr(result))
    assert result["benefit"]["mandated_by_law"] is False


def _without(*keys):
    documents = load_rule_files(today=TODAY)
    for key in keys:
        documents.rules.pop(key, None)
    return documents


def test_a_missing_rule_makes_only_its_block_unavailable() -> None:
    result = evaluate(
        RightsInput(72, 500000, LAST_DAY, offered_benefit_cents=800000),
        ruleset=_without("retrench.benefit.norm_per_year_of_service", "tadm.claim.window", "retrench.notify.mom"), today=TODAY,
    )
    assert result["benefit"]["advisory_norm"] == {"available": False, "reason": "rule_missing"}
    assert result["benefit"]["norm_range_cents"] is None and result["benefit"]["comparison"] == "not_comparable"
    assert result["tadm"] == {"available": False, "reason": "rule_missing"}
    assert result["notification"] == {"available": False, "reason": "rule_missing"}
    assert result["benefit"]["service_threshold"]["available"] is True  # unaffected blocks still work


def test_an_unverified_rule_is_unavailable_not_guessed() -> None:
    documents = {"r.yml": {"rules": [{
        "rule_key": "retrench.benefit.norm_per_year_of_service", "kind": "retrenchment",
        "value": {"min_months_of_salary": 0.5, "max_months_of_salary": 1.0},
        "source_url": "https://www.mom.gov.sg/x", "verified_by": None, "verified_on": None}]}}
    ruleset = parse_rules(documents, today=TODAY)
    result = evaluate(RightsInput(72, 500000, LAST_DAY), ruleset=ruleset, today=TODAY)
    assert result["benefit"]["advisory_norm"] == {"available": False, "reason": "rule_unverified"}


def test_expired_rule_is_unavailable() -> None:
    expired = load_rule_files(today=TODAY)
    rule = expired.rules["tadm.claim.window"]
    from dataclasses import replace
    expired.rules["tadm.claim.window"] = replace(rule, valid_until=date(2026, 12, 1))
    result = evaluate(RightsInput(72, 500000, LAST_DAY), ruleset=expired, today=TODAY)
    assert result["tadm"] == {"available": False, "reason": "rule_expired"}


def test_benefit_for_rounds_half_up_to_the_cent() -> None:
    from decimal import Decimal
    assert benefit_for(100, 1, Decimal("0.5")) == 4   # 100 x 1/12 x 0.5 = 4.1667 -> 4
    assert benefit_for(99, 12, Decimal("0.5")) == 50  # 49.5 -> 50 (half up)


# ---------------------------------------------------------------- HTTP ----------------------------------------------------

def body(**overrides):
    base = {
        "years_of_service_months": 72, "monthly_salary_cents": 500000, "contract_benefit_clause": "NONE",
        "company_size_band": "GTE10", "last_day_of_employment": (date.today() - timedelta(days=10)).isoformat(),
    }
    return {**base, **overrides}


def test_evaluate_returns_the_result_and_stores_nothing(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post("/rights-check/evaluate", json=body(offered_benefit_cents=800000))
    assert response.status_code == 200
    data = response.json()
    assert data["benefit"]["norm_range_cents"] == {"min": 1500000, "max": 3000000}
    assert "_deadline" not in data and data["disclaimer"]
    assert companion_db.scalar(select(RightsCheck.id)) is None
    assert not [e for e in companion_db.scalars(select(AuditLog)) if e.event_type.startswith("rights_check")]


def test_unauthenticated_requests_are_refused(companion_client) -> None:
    for method, path in (("post", "/rights-check/evaluate"), ("post", "/rights-check/saved"), ("get", "/rights-check/saved"),
                         ("delete", "/rights-check/saved/1")):
        kwargs = {"json": body()} if method == "post" else {}
        assert getattr(companion_client, method)(path, **kwargs).status_code == 401


@pytest.mark.parametrize(
    "override",
    [
        {"years_of_service_months": -1}, {"years_of_service_months": 721}, {"monthly_salary_cents": -5},
        {"monthly_salary_cents": 10_000_001}, {"offered_benefit_cents": -1}, {"contract_benefit_clause": "MAYBE"},
        {"company_size_band": "HUGE"}, {"last_day_of_employment": "not-a-date"},
        {"last_day_of_employment": (date.today() + timedelta(days=500)).isoformat()},
        {"last_day_of_employment": (date.today() - timedelta(days=4000)).isoformat()},
        {"contract_benefit_clause": "AMOUNT"},                               # amount clause needs an amount
        {"contract_benefit_clause": "NONE", "contract_benefit_cents": 100},  # amount without the clause
        {"unexpected": 1}, {"years_of_service_months": 1.5},
    ],
)
def test_validation_failures_are_422_and_never_echo_values(companion_db, companion_client, override) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post("/rights-check/evaluate", json=body(**override))
    assert response.status_code == 422
    assert "not-a-date" not in response.text


def test_rate_limit_is_thirty_an_hour(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for _ in range(30):
        assert companion_client.post("/rights-check/evaluate", json=body()).status_code == 200
    limited = companion_client.post("/rights-check/evaluate", json=body())
    assert limited.status_code == 429 and "Retry-After" in limited.headers


def test_save_list_and_delete_round_trip_with_audit(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    created = companion_client.post("/rights-check/saved", json=body(offered_benefit_cents=800000, remind_enabled=True))
    assert created.status_code == 201
    saved = created.json()
    assert saved["remind_enabled"] is True and saved["rules_version"] != "unversioned"
    assert saved["tadm_deadline"] == add_months(date.today() - timedelta(days=10), 6).isoformat()
    assert saved["result"]["benefit"]["comparison"] == "below_norm"
    listed = companion_client.get("/rights-check/saved").json()
    assert [item["id"] for item in listed["items"]] == [saved["id"]] and listed["max_saved"] == 5
    assert companion_client.delete(f"/rights-check/saved/{saved['id']}").status_code == 204
    assert companion_client.get("/rights-check/saved").json()["items"] == []
    saves, deletes = audit_events(companion_db, "rights_check.save"), audit_events(companion_db, "rights_check.delete")
    assert len(saves) == len(deletes) == 1 and saves[0].user_id == user.id
    assert "800000" not in str(saves[0].details_json) and saves[0].details_json in (None, {})


def test_at_most_five_saved_checks(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for _ in range(5):
        assert companion_client.post("/rights-check/saved", json=body()).status_code == 201
    assert companion_client.post("/rights-check/saved", json=body()).status_code == 409
    assert len(companion_client.get("/rights-check/saved").json()["items"]) == 5


def test_another_users_saved_check_is_a_404_with_an_audit_entry(companion_db, companion_client) -> None:
    owner = make_user(companion_db, "owner@example.com")
    intruder = make_user(companion_db, "intruder@example.com")
    row = RightsCheck(
        user_id=owner.id, years_of_service_months=72, monthly_salary_cents=500000, contract_benefit_clause="NONE",
        company_size_band="GTE10", last_day_of_employment=date.today(), tadm_deadline=date.today(), rules_version="x",
    )
    companion_db.add(row)
    companion_db.commit()
    login(companion_client, intruder)
    assert companion_client.delete(f"/rights-check/saved/{row.id}").status_code == 404
    assert companion_client.delete("/rights-check/saved/999999").status_code == 404
    assert companion_client.get("/rights-check/saved").json()["items"] == []
    denied = audit_events(companion_db, "authz.denied")
    assert len(denied) == 2 and {d.user_id for d in denied} == {intruder.id}
    assert companion_db.get(RightsCheck, row.id) is not None


def test_reminder_flag_follows_the_deadline_window(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    soon = (date.today() - timedelta(days=170)).isoformat()   # deadline in about 14 days
    far = (date.today() - timedelta(days=10)).isoformat()
    a = companion_client.post("/rights-check/saved", json=body(last_day_of_employment=soon, remind_enabled=True)).json()
    b = companion_client.post("/rights-check/saved", json=body(last_day_of_employment=far, remind_enabled=True)).json()
    c = companion_client.post("/rights-check/saved", json=body(last_day_of_employment=soon, remind_enabled=False)).json()
    items = {i["id"]: i["reminder_due"] for i in companion_client.get("/rights-check/saved").json()["items"]}
    assert items[a["id"]] is True and items[b["id"]] is False and items[c["id"]] is False


def test_unsaved_evaluate_still_works_when_rules_are_missing(companion_db, companion_client, monkeypatch) -> None:
    from app.services import rights_check as module
    monkeypatch.setattr(module, "get_rules", lambda: parse_rules({}))
    signed_in(companion_db, companion_client)
    data = companion_client.post("/rights-check/evaluate", json=body()).json()
    assert data["tadm"]["available"] is False and data["rules"] == []
    assert companion_client.post("/rights-check/saved", json=body()).status_code == 503


# ------------------------------------------------------------ reminders (T123) --------------------------------------------

def _saved(db, user, days_until_deadline, *, remind=True):
    row = RightsCheck(
        user_id=user.id, years_of_service_months=72, monthly_salary_cents=500000, contract_benefit_clause="NONE",
        company_size_band="GTE10", last_day_of_employment=date.today(), rules_version="x", remind_enabled=remind,
        tadm_deadline=date.today() + timedelta(days=days_until_deadline),
    )
    db.add(row)
    db.commit()
    return row


def _opt_in(db, user, value=True):
    from app.models import WeeklyGoal
    db.add(WeeklyGoal(user_id=user.id, target_per_week=3, email_reminders_enabled=value))
    db.commit()


def test_reminders_mark_due_checks_once_and_send_no_email_by_default(companion_db) -> None:
    from app.core.config import get_settings
    from app.models.security import EmailDelivery
    from app.services.rights_check import send_deadline_reminders

    user = make_user(companion_db, "r1@example.com")
    due, far, past, off = (_saved(companion_db, user, 10), _saved(companion_db, user, 60), _saved(companion_db, user, -1),
                           _saved(companion_db, user, 5, remind=False))
    assert send_deadline_reminders(companion_db, get_settings()) == 1
    assert send_deadline_reminders(companion_db, get_settings()) == 0  # idempotent
    companion_db.expire_all()
    assert companion_db.get(RightsCheck, due.id).reminder_sent_at is not None
    for untouched in (far, past, off):
        assert companion_db.get(RightsCheck, untouched.id).reminder_sent_at is None
    assert companion_db.scalars(select(EmailDelivery)).all() == []


def test_reminder_email_only_for_opted_in_users_and_holds_only_the_deadline(companion_db) -> None:
    import json
    from app.core.config import get_settings
    from app.models.security import EmailDelivery
    from app.security.encryption import decrypt_mail_payload
    from app.services.rights_check import send_deadline_reminders

    yes, no = make_user(companion_db, "yes@example.com"), make_user(companion_db, "no@example.com")
    _opt_in(companion_db, yes, True)
    _opt_in(companion_db, no, False)
    row = _saved(companion_db, yes, 7)
    _saved(companion_db, no, 7)
    assert send_deadline_reminders(companion_db, get_settings()) == 2
    delivery = companion_db.scalars(select(EmailDelivery)).one()
    payload = json.loads(decrypt_mail_payload(get_settings(), delivery.encrypted_payload))
    assert payload["to_email"] == "yes@example.com" and row.tadm_deadline.strftime("%d %b %Y") in payload["body"]
    assert "500000" not in payload["body"] and "72" not in payload["body"] and "not legal advice" in payload["body"]


def test_inactive_user_gets_no_email(companion_db) -> None:
    from app.core.config import get_settings
    from app.models.security import EmailDelivery
    from app.services.rights_check import send_deadline_reminders

    user = make_user(companion_db, "off@example.com")
    _opt_in(companion_db, user, True)
    user.is_active = False
    companion_db.commit()
    _saved(companion_db, user, 3)
    send_deadline_reminders(companion_db, get_settings())
    assert companion_db.scalars(select(EmailDelivery)).all() == []


def test_the_task_is_scheduled_daily_in_the_maintenance_queue() -> None:
    from app.workers.celery_app import celery_app

    entry = celery_app.conf.beat_schedule["send-rights-check-reminders"]
    assert entry["task"] == "app.workers.tasks.send_rights_check_reminders" and entry["options"]
