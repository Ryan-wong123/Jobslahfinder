"""T170 to T172: Support Navigator and Jobseeker Support activity log (spec US4, FR-046 to FR-051, SC-106).

The profile table below was prepared by hand from the verified rules (rules/schemes.yml: SWDA Jobseeker Support page, MOM Annex A, SWDA GRIT page,
togetherforbetter.gov.sg) before the code was run; it is also published as docs/support-cases.md."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import ActivityLogEntry, AuditLog
from app.models.application import Application
from app.services.activity_log import summarise
from app.services.rules import load_rule_files, parse_rules
from app.services.support_navigator import EndReason as E
from app.services.support_navigator import Profile, Residency as R, evaluate
from app.tests.application_helpers import add, audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db, login, make_user  # noqa: F401  (fixtures)

TODAY = date(2026, 12, 19)
RULES = load_rule_files(today=TODAY)


def verdicts(profile: Profile) -> dict[str, str]:
    return {s["scheme_key"]: s["verdict"] for s in evaluate(profile, ruleset=RULES, today=TODAY)["schemes"]}


def base(**kw) -> Profile:
    values = dict(residency=R.CITIZEN, age=45, employment_end_reason=E.RETRENCHED, months_worked_past_year=12, avg_gross_monthly_income_cents=450000,
                  property_annual_value_cents=2500000, received_js_payout_past_3_years=False, currently_unemployed=True)
    values.update(kw)
    return Profile(**values)


# (name, profile, expected verdicts) prepared by hand
CASES = [
    ("P1 retrenched citizen aged 45", base(), dict(jobseeker_support="eligible", skillsfuture_level_up="eligible", mid_career_pathways="eligible",
                                                   career_conversion="confirm_with_agency", grit="confirm_with_agency", career_health_sg="confirm_with_agency")),
    ("P2 citizen aged 38 earning above the limit", base(age=38, avg_gross_monthly_income_cents=620000, months_worked_past_year=8),
     dict(jobseeker_support="not_eligible", skillsfuture_level_up="not_eligible", mid_career_pathways="not_eligible", career_conversion="confirm_with_agency",
          grit="confirm_with_agency", career_health_sg="confirm_with_agency")),
    ("P3 PR whose employer closed, aged 29", base(residency=R.PR, age=29, employment_end_reason=E.BUSINESS_CLOSURE, months_worked_past_year=10, avg_gross_monthly_income_cents=380000, property_annual_value_cents=1800000),
     dict(jobseeker_support="eligible", skillsfuture_level_up="not_eligible", mid_career_pathways="not_eligible", career_conversion="confirm_with_agency",
          grit="confirm_with_agency", career_health_sg="confirm_with_agency")),
    ("P4 fresh graduate, never employed", base(age=25, employment_end_reason=E.STILL_EMPLOYED, months_worked_past_year=0, avg_gross_monthly_income_cents=None, property_annual_value_cents=None,
                                               graduated_year=2026, has_prior_work_experience=False),
     dict(jobseeker_support="not_eligible", skillsfuture_level_up="not_eligible", mid_career_pathways="not_eligible", career_conversion="confirm_with_agency",
          grit="eligible", career_health_sg="confirm_with_agency")),
    ("P5 citizen aged 52 who resigned", base(age=52, employment_end_reason=E.RESIGNED, avg_gross_monthly_income_cents=500000),
     dict(jobseeker_support="not_eligible", skillsfuture_level_up="eligible", mid_career_pathways="eligible", career_conversion="confirm_with_agency",
          grit="confirm_with_agency", career_health_sg="confirm_with_agency")),
    ("P6 work-pass holder, retrenched", base(residency=R.OTHER, age=35, avg_gross_monthly_income_cents=300000),
     dict(jobseeker_support="not_eligible", skillsfuture_level_up="not_eligible", mid_career_pathways="not_eligible", career_conversion="not_eligible",
          grit="not_eligible", career_health_sg="confirm_with_agency")),
]


@pytest.mark.parametrize("name,profile,expected", CASES, ids=[c[0] for c in CASES])
def test_the_six_prepared_profiles_match_the_hand_table(name, profile, expected) -> None:
    assert verdicts(profile) == expected, name


def test_every_verdict_names_its_source_and_a_failing_condition_when_not_eligible() -> None:
    for _, profile, _ in CASES:
        for scheme in evaluate(profile, ruleset=RULES, today=TODAY)["schemes"]:
            assert scheme["official_url"].startswith("https://") and scheme["rules"] and scheme["rules"][0]["verified_on"]
            assert (scheme["verdict"] == "not_eligible") == bool(scheme["failing_condition"])
            assert (scheme["verdict"] == "confirm_with_agency") == bool(scheme["unknown_conditions"])
    assert "income" in next(s for s in evaluate(CASES[1][1], ruleset=RULES, today=TODAY)["schemes"] if s["scheme_key"] == "jobseeker_support")["failing_condition"]


@pytest.mark.parametrize(
    "change,expected",
    [
        (dict(avg_gross_monthly_income_cents=500000), "eligible"), (dict(avg_gross_monthly_income_cents=500001), "not_eligible"),
        (dict(property_annual_value_cents=3100000), "eligible"), (dict(property_annual_value_cents=3100001), "not_eligible"),
        (dict(age=21), "eligible"), (dict(age=20), "not_eligible"),
        (dict(months_worked_past_year=6), "eligible"), (dict(months_worked_past_year=5), "not_eligible"),
        (dict(received_js_payout_past_3_years=True), "not_eligible"), (dict(received_js_payout_past_3_years=None), "confirm_with_agency"),
        (dict(avg_gross_monthly_income_cents=None), "confirm_with_agency"), (dict(property_annual_value_cents=None), "confirm_with_agency"),
        (dict(employment_end_reason=E.CONTRACT_ENDED), "confirm_with_agency"), (dict(employment_end_reason=E.OTHER), "confirm_with_agency"),
        (dict(employment_end_reason=E.DISMISSED_ILLNESS), "eligible"), (dict(employment_end_reason=E.RESIGNED), "not_eligible"),
        (dict(residency=R.PR), "eligible"), (dict(residency=R.OTHER), "not_eligible"),
    ],
)
def test_jobseeker_support_boundaries_are_inclusive_where_the_rule_says_or_less(change, expected) -> None:
    assert verdicts(base(**change))["jobseeker_support"] == expected


def test_a_hard_failure_beats_missing_information_and_unknowns_are_all_listed() -> None:
    mixed = evaluate(base(age=20, avg_gross_monthly_income_cents=None), ruleset=RULES, today=TODAY)["schemes"][0]
    assert mixed["verdict"] == "not_eligible" and "21" in mixed["failing_condition"]
    unknown = evaluate(base(avg_gross_monthly_income_cents=None, property_annual_value_cents=None, received_js_payout_past_3_years=None), ruleset=RULES, today=TODAY)["schemes"][0]
    assert unknown["verdict"] == "confirm_with_agency" and len(unknown["unknown_conditions"]) == 3


def test_level_up_and_pathways_boundaries() -> None:
    assert verdicts(base(age=40))["skillsfuture_level_up"] == "eligible" and verdicts(base(age=39))["skillsfuture_level_up"] == "not_eligible"
    assert verdicts(base(residency=R.PR))["skillsfuture_level_up"] == "not_eligible"
    assert verdicts(base(currently_unemployed=False))["mid_career_pathways"] == "not_eligible"
    assert verdicts(base(currently_unemployed=None))["mid_career_pathways"] == "confirm_with_agency"


@pytest.mark.parametrize(
    "change,expected",
    [(dict(graduated_year=2024), "eligible"), (dict(graduated_year=2026), "eligible"), (dict(graduated_year=2023), "not_eligible"),
     (dict(graduated_year=2023, completed_ns_year=2025), "eligible"), (dict(graduated_year=2026, has_prior_work_experience=True), "not_eligible"),
     (dict(graduated_year=2026, has_prior_work_experience=None), "confirm_with_agency"), (dict(graduated_year=None), "confirm_with_agency"),
     (dict(graduated_year=2026, residency=R.OTHER), "not_eligible")],
)
def test_grit_conditions(change, expected) -> None:
    fresh = dict(age=24, employment_end_reason=E.STILL_EMPLOYED, months_worked_past_year=0, has_prior_work_experience=False)
    assert verdicts(base(**{**fresh, **change}))["grit"] == expected


def test_an_unverified_missing_or_expired_rule_gives_no_verdict() -> None:
    documents = {"s.yml": {"rules": [{"rule_key": "jobseeker_support.eligibility", "kind": "scheme", "value": RULES.rules["jobseeker_support.eligibility"].value,
                                      "source_url": "https://www.swda.gov.sg/x", "verified_by": None, "verified_on": None}]}}
    ruleset = parse_rules(documents, today=TODAY)
    by_key = {s["scheme_key"]: s for s in evaluate(base(), ruleset=ruleset, today=TODAY)["schemes"]}
    assert by_key["jobseeker_support"]["verdict"] == "unavailable" and by_key["jobseeker_support"]["reason"] == "rule_unverified"
    assert by_key["grit"]["verdict"] == "unavailable" and by_key["grit"]["official_url"] is None and by_key["grit"]["reason"] == "rule_missing"
    expired = load_rule_files(today=TODAY)
    expired.rules["grit.eligibility"] = replace(expired.rules["grit.eligibility"], valid_until=date(2026, 12, 1))
    assert {s["scheme_key"]: s["verdict"] for s in evaluate(base(), ruleset=expired, today=TODAY)["schemes"]}["grit"] == "unavailable"


# ------------------------------------------------------------------------------------------------------------- HTTP -----------

def body(**kw) -> dict:
    values = {"residency": "citizen", "age": 45, "employment_end_reason": "retrenched", "months_worked_past_year": 12, "avg_gross_monthly_income_cents": 450000,
              "property_annual_value_cents": 2500000, "received_js_payout_past_3_years": False, "currently_unemployed": True}
    values.update(kw)
    return values


def test_eligibility_returns_all_schemes_stores_nothing_and_logs_no_answers(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post("/support/eligibility", json=body())
    assert response.status_code == 200
    data = response.json()
    assert [s["scheme_key"] for s in data["schemes"]] == ["jobseeker_support", "skillsfuture_level_up", "mid_career_pathways", "career_conversion", "grit", "career_health_sg"]
    assert data["schemes"][0]["verdict"] == "eligible" and data["schemes"][0]["max_payout_sgd"] == 6000 and "agency makes the final decision" in data["disclaimer"]
    assert companion_db.scalar(select(ActivityLogEntry.id)) is None and not [a for a in companion_db.scalars(select(AuditLog)) if "450000" in json.dumps(a.details_json)]


@pytest.mark.parametrize(
    "override",
    [{"residency": "martian"}, {"age": 14}, {"age": 101}, {"age": "forty"}, {"employment_end_reason": "fired"}, {"months_worked_past_year": 13}, {"months_worked_past_year": -1},
     {"avg_gross_monthly_income_cents": -1}, {"avg_gross_monthly_income_cents": 10_000_001}, {"property_annual_value_cents": -5}, {"graduated_year": 1800},
     {"received_js_payout_past_3_years": "maybe"}, {"unexpected": 1}],
)
def test_eligibility_validation_is_422_without_echoing_values(companion_db, companion_client, override) -> None:
    signed_in(companion_db, companion_client)
    response = companion_client.post("/support/eligibility", json=body(**override))
    assert response.status_code == 422 and "martian" not in response.text and "forty" not in response.text


def test_eligibility_needs_a_signed_in_user(companion_client) -> None:
    assert companion_client.post("/support/eligibility", json=body()).status_code == 401
    assert companion_client.get("/support/activities").status_code == 401
    assert companion_client.get("/support/activities/summary?month=2026-12").status_code == 401


# ------------------------------------------------------------------------------------------------------ activity log ---------

def log(client, **kw):
    payload = {"activity_type": "SUBMIT_JOB_APPLICATION", "occurred_on": "2026-12-10", **kw}
    return client.post("/support/activities", json=payload)


def test_activity_crud_with_audit_and_no_text_in_audit(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    created = log(companion_client, note="Applied via portal PRIVATE-NOTE")
    assert created.status_code == 201
    entry = created.json()
    assert entry["activity_type"] == "SUBMIT_JOB_APPLICATION" and entry["note"] == "Applied via portal PRIVATE-NOTE"
    changed = companion_client.patch(f"/support/activities/{entry['id']}", json={"activity_type": "ATTEND_JOB_INTERVIEW", "note": ""}).json()
    assert changed["activity_type"] == "ATTEND_JOB_INTERVIEW" and changed["note"] is None
    assert companion_client.get("/support/activities").json()["total"] == 1
    assert companion_client.delete(f"/support/activities/{entry['id']}").status_code == 204
    assert companion_client.get("/support/activities").json()["items"] == []
    events = [e for e in companion_db.scalars(select(AuditLog)) if e.event_type.startswith("activity.")]
    assert [e.event_type for e in events] == ["activity.create", "activity.update", "activity.delete"] and {e.user_id for e in events} == {user.id}
    assert "PRIVATE-NOTE" not in json.dumps([e.details_json for e in events])


@pytest.mark.parametrize(
    "override",
    [{"activity_type": "NOT_AN_ACTIVITY"}, {"occurred_on": "2099-01-01"}, {"occurred_on": "1990-01-01"}, {"occurred_on": "yesterday"}, {"note": "n" * 201},
     {"note": "bad\x00nul"}, {"application_id": 0}, {"extra": 1}],
)
def test_activity_validation_failures_are_422(companion_db, companion_client, override) -> None:
    signed_in(companion_db, companion_client)
    assert log(companion_client, **override).status_code == 422
    assert companion_client.get("/support/activities").json()["total"] == 0


def test_a_hostile_note_is_stored_and_returned_as_data(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    note = "<script>alert(1)</script> ' OR 1=1 --"
    assert log(companion_client, note=note).json()["note"] == note
    assert companion_client.get("/support/activities").json()["items"][0]["note"] == note


def test_list_filters_and_pagination(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for day, kind in (("2026-11-30", "SUBMIT_JOB_APPLICATION"), ("2026-12-01", "ATTEND_JOB_INTERVIEW"), ("2026-12-15", "SUBMIT_JOB_APPLICATION")):
        log(companion_client, occurred_on=day, activity_type=kind)
    items = companion_client.get("/support/activities").json()["items"]
    assert [i["occurred_on"] for i in items] == ["2026-12-15", "2026-12-01", "2026-11-30"]
    assert companion_client.get("/support/activities?type=ATTEND_JOB_INTERVIEW").json()["total"] == 1
    assert companion_client.get("/support/activities?from=2026-12-01&to=2026-12-31").json()["total"] == 2
    assert [i["occurred_on"] for i in companion_client.get("/support/activities?page_size=1&page=2").json()["items"]] == ["2026-12-01"]
    for bad in ("page=0", "page_size=101", "type=BOGUS", "from=notadate"):
        assert companion_client.get(f"/support/activities?{bad}").status_code == 422


def test_another_users_activity_or_application_is_a_404_with_an_audit_entry(companion_db, companion_client) -> None:
    owner = make_user(companion_db, "owner@example.com")
    intruder = make_user(companion_db, "intruder@example.com")
    entry = ActivityLogEntry(user_id=owner.id, activity_type="OTHER", occurred_on=TODAY)
    app = Application(user_id=owner.id, title="x", company="y", status="SAVED", dedupe_key="c" * 64)
    companion_db.add_all([entry, app])
    companion_db.commit()
    login(companion_client, intruder)
    assert companion_client.patch(f"/support/activities/{entry.id}", json={"note": "hijack"}).status_code == 404
    assert companion_client.delete(f"/support/activities/{entry.id}").status_code == 404
    assert log(companion_client, application_id=app.id).status_code == 404
    assert companion_client.get("/support/activities").json()["items"] == []
    assert len(audit_events(companion_db, "authz.denied")) == 3 and {e.user_id for e in audit_events(companion_db, "authz.denied")} == {intruder.id}
    companion_db.expire_all()
    assert companion_db.get(ActivityLogEntry, entry.id).note is None


def test_an_activity_can_be_linked_to_the_users_own_application(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    application = add(companion_client).json()
    assert log(companion_client, application_id=application["id"]).json()["application_id"] == application["id"]
    companion_client.delete(f"/applications/{application['id']}")
    assert companion_client.get("/support/activities").json()["items"][0]["application_id"] in (None, application["id"])


# ---------------------------------------------------------------------------------------------------- monthly summary --------

def fill(db, user_id, entries):
    for kind, count in entries.items():
        for _ in range(count):
            db.add(ActivityLogEntry(user_id=user_id, activity_type=kind, occurred_on=date(2026, 12, 10)))
    db.commit()


def test_the_summary_applies_the_official_caps(companion_db) -> None:
    user = make_user(companion_db, "s@example.com")
    fill(companion_db, user.id, {"SUBMIT_JOB_APPLICATION": 7, "CAREER_COACHING_OR_ADVISORY": 1, "CAREER_EVENT_WORKSHOP_SEMINAR": 4, "ATTEND_JOB_INTERVIEW": 3, "OTHER": 2})
    result = summarise(companion_db, user.id, "2026-12", 1, ruleset=RULES, today=TODAY)
    items = {i["activity_type"]: i for i in result["items"]}
    assert items["SUBMIT_JOB_APPLICATION"]["counted"] == 5 and items["SUBMIT_JOB_APPLICATION"]["points"] == 5          # 5 applications of 1 point each
    assert items["CAREER_EVENT_WORKSHOP_SEMINAR"]["counted"] == 3 and items["CAREER_EVENT_WORKSHOP_SEMINAR"]["points"] == 6  # 3 events of 2 points
    assert items["ATTEND_JOB_INTERVIEW"]["points"] == 12                                                                 # 3 interviews of 4 points (no cap in the source)
    assert items["CAREER_COACHING_OR_ADVISORY"]["points"] == 4 and items["CAREER_COACHING_OR_ADVISORY"]["uncertain"] is False  # official list v8: 1 time, max 4 points
    assert items["ATTEND_JOB_INTERVIEW"]["note"] and "no maximum" in items["ATTEND_JOB_INTERVIEW"]["note"]
    assert items["OTHER"]["points"] == 0 and items["OTHER"]["logged"] == 2
    assert result["total_points"] == 5 + 6 + 12 + 4 and result["points_available"] is True
    assert result["target_points"] == 10 and result["target_met"] is True and result["max_payout_sgd"] == 1500
    assert "decides your points and payouts" in result["notice"]


def test_an_entry_whose_maximum_is_below_its_own_points_is_flagged_not_trusted(companion_db) -> None:
    documents = {"s.yml": {"rules": [{"rule_key": "jobseeker_support.points_table", "kind": "scheme", "source_url": "https://jobseekersupport.mycareersfuture.gov.sg/x",
                                      "verified_by": "t", "verified_on": date(2026, 12, 18), "valid_from": date(2026, 1, 1),
                                      "value": [{"activity": "career_coaching_or_advisory", "points": 4, "max_times": 1, "max_points": 1}]}]}}
    user = make_user(companion_db, "inc@example.com")
    fill(companion_db, user.id, {"CAREER_COACHING_OR_ADVISORY": 1})
    item = summarise(companion_db, user.id, "2026-12", ruleset=parse_rules(documents, today=TODAY), today=TODAY)["items"][0]
    assert item["uncertain"] is True and item["points"] == 4 and "inconsistent" in item["note"]


def test_the_careers_and_skills_workshop_is_a_one_point_activity_capped_at_one(companion_db) -> None:
    user = make_user(companion_db, "csc@example.com")
    fill(companion_db, user.id, {"CAREERS_SKILLS_COMMUNITY_WORKSHOP": 2})
    item = summarise(companion_db, user.id, "2026-12", ruleset=RULES, today=TODAY)["items"][0]
    assert (item["logged"], item["counted"], item["points"]) == (2, 1, 1)


@pytest.mark.parametrize("scheme_month,target,payout", [(1, 10, 1500), (2, 10, 1250), (3, 10, 1000), (4, 5, 750), (5, 5, 750), (6, 5, 750)])
def test_targets_and_payout_ceilings_follow_the_published_schedule(companion_db, scheme_month, target, payout) -> None:
    user = make_user(companion_db, f"t{scheme_month}@example.com")
    fill(companion_db, user.id, {"SUBMIT_JOB_APPLICATION": 4})
    result = summarise(companion_db, user.id, "2026-12", scheme_month, ruleset=RULES, today=TODAY)
    assert (result["target_points"], result["max_payout_sgd"]) == (target, payout) and result["target_met"] is (4 >= target)


def test_without_a_verified_points_table_only_counts_are_shown(companion_db) -> None:
    user = make_user(companion_db, "u@example.com")
    fill(companion_db, user.id, {"SUBMIT_JOB_APPLICATION": 2})
    result = summarise(companion_db, user.id, "2026-12", 1, ruleset=parse_rules({}), today=TODAY)
    assert result["points_available"] is False and result["total_points"] is None and result["target_met"] is None and result["reason"] == "rule_missing"
    assert result["items"][0]["logged"] == 2 and result["items"][0]["points"] is None


def test_the_summary_is_per_user_and_per_calendar_month(companion_db) -> None:
    a, b = make_user(companion_db, "a@example.com"), make_user(companion_db, "b@example.com")
    fill(companion_db, a.id, {"SUBMIT_JOB_APPLICATION": 2})
    fill(companion_db, b.id, {"SUBMIT_JOB_APPLICATION": 5})
    companion_db.add(ActivityLogEntry(user_id=a.id, activity_type="SUBMIT_JOB_APPLICATION", occurred_on=date(2026, 11, 30)))
    companion_db.add(ActivityLogEntry(user_id=a.id, activity_type="SUBMIT_JOB_APPLICATION", occurred_on=date(2027, 1, 1)))
    companion_db.commit()
    assert summarise(companion_db, a.id, "2026-12", ruleset=RULES, today=TODAY)["items"][0]["logged"] == 2
    assert summarise(companion_db, a.id, "2026-11", ruleset=RULES, today=TODAY)["items"][0]["logged"] == 1
    assert summarise(companion_db, a.id, "2027-01", ruleset=RULES, today=TODAY)["items"][0]["logged"] == 1
    assert summarise(companion_db, b.id, "2026-12", ruleset=RULES, today=TODAY)["total_points"] == 5
    assert summarise(companion_db, a.id, "2026-10", ruleset=RULES, today=TODAY)["items"] == []


def test_summary_endpoint_validates_the_month_and_scheme_month(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    log(companion_client)
    ok = companion_client.get("/support/activities/summary?month=2026-12&scheme_month=1")
    assert ok.status_code == 200 and ok.json()["month"] == "2026-12" and ok.json()["rules"]
    for bad in ("month=2026-13", "month=2026-1", "month=abc", "month=2026-12&scheme_month=0", "month=2026-12&scheme_month=7", ""):
        assert companion_client.get(f"/support/activities/summary?{bad}").status_code == 422, bad
