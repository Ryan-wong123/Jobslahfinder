"""Rules loader (task T113): verified-only, approved sources only, expiry, version selection, shipped files are sound."""
from __future__ import annotations

from datetime import date

import pytest

from app.services.rules import RuleStatus, load_rule_files, parse_rules

TODAY = date(2026, 12, 18)


def _rule(**overrides):
    base = {
        "rule_key": "k.one", "kind": "retrenchment", "value": {"n": 1},
        "source_url": "https://www.mom.gov.sg/employment-practices/retrenchment/responsible-retrenchment",
        "verified_by": "tester", "verified_on": date(2026, 12, 1),
    }
    base.update(overrides)
    return base


def _set(*rules, today=TODAY):
    return parse_rules({"t.yml": {"rules": list(rules)}}, today=today)


def test_verified_rule_with_official_source_is_available() -> None:
    lookup = _set(_rule()).lookup("k.one", TODAY)
    assert lookup.available and lookup.rule.citation()["verified_on"] == "2026-12-01"


@pytest.mark.parametrize("missing", ["verified_on", "verified_by"])
def test_rule_without_verification_is_unavailable(missing) -> None:
    rule = _rule()
    rule[missing] = None
    ruleset = _set(rule)
    lookup = ruleset.lookup("k.one", TODAY)
    assert lookup.status is RuleStatus.UNVERIFIED and not lookup.available
    assert lookup.unavailable() == {"available": False, "reason": "rule_unverified"}
    assert not ruleset.errors


def test_blank_verified_by_is_unverified() -> None:
    assert _set(_rule(verified_by="  ")).lookup("k.one", TODAY).status is RuleStatus.UNVERIFIED


@pytest.mark.parametrize(
    "url",
    [
        "http://www.mom.gov.sg/x", "https://evil.example.com/x", "https://mom.gov.sg.evil.com/x", "https://go.gov.sg/jobseekersupport",
        "https://user@www.mom.gov.sg/x", "https://www.mom.gov.sg:8443/x", "", None, 5,
    ],
)
def test_unapproved_or_malformed_source_is_rejected_and_reported(url) -> None:
    ruleset = _set(_rule(source_url=url))
    assert not ruleset.lookup("k.one", TODAY).available
    assert any("source_url" in e for e in ruleset.errors)


def test_future_verification_date_is_rejected() -> None:
    ruleset = _set(_rule(verified_on=date(2027, 1, 5)))
    assert not ruleset.lookup("k.one", TODAY).available and ruleset.errors


def test_non_date_value_is_rejected() -> None:
    ruleset = _set(_rule(verified_on="2026-12-01"))
    assert not ruleset.lookup("k.one", TODAY).available and ruleset.errors


def test_validity_window_expired_and_not_yet_valid() -> None:
    ruleset = _set(_rule(valid_from=date(2026, 1, 1), valid_until=date(2026, 12, 31)))
    assert ruleset.lookup("k.one", date(2026, 12, 31)).available
    assert ruleset.lookup("k.one", date(2027, 1, 1)).status is RuleStatus.EXPIRED
    assert ruleset.lookup("k.one", date(2025, 12, 31)).status is RuleStatus.NOT_YET_VALID


def test_valid_until_must_follow_valid_from() -> None:
    assert _set(_rule(valid_from=date(2026, 6, 1), valid_until=date(2026, 1, 1))).errors


def test_duplicate_key_and_missing_value_and_bad_structure() -> None:
    assert any("duplicate" in e for e in _set(_rule(), _rule()).errors)
    assert _set(_rule(value=None)).lookup("k.one", TODAY).status is RuleStatus.UNVERIFIED
    assert parse_rules({"bad.yml": ["not", "a", "mapping"]}).errors
    assert parse_rules({"bad.yml": {"rules": [{"no_key": 1}]}}).errors


def test_unknown_key_is_missing() -> None:
    assert _set(_rule()).lookup("nope", TODAY).status is RuleStatus.MISSING


def test_version_is_latest_verification_date_of_named_rules() -> None:
    ruleset = _set(_rule(), _rule(rule_key="k.two", verified_on=date(2026, 12, 10)))
    assert ruleset.version() == "2026-12-10" and ruleset.version(["k.one"]) == "2026-12-01"


def test_shipped_rule_files_load_without_errors_and_every_rule_is_verified() -> None:
    ruleset = load_rule_files(today=TODAY)
    assert ruleset.errors == []
    assert ruleset.unverified == {}
    assert len(ruleset.rules) >= 20
    for rule in ruleset.rules.values():
        assert rule.source_url.startswith("https://") and rule.verified_by and rule.verified_on <= TODAY


def test_shipped_cpf_table_switches_on_the_first_day_of_2027() -> None:
    ruleset = load_rule_files(today=TODAY)
    k26, k27 = "cpf.rates.citizen_or_pr_third_year_onwards.2026", "cpf.rates.citizen_or_pr_third_year_onwards.2027"
    assert ruleset.lookup(k26, date(2026, 12, 31)).available and not ruleset.lookup(k27, date(2026, 12, 31)).available
    assert ruleset.lookup(k27, date(2027, 1, 1)).available and not ruleset.lookup(k26, date(2027, 1, 1)).available


def test_shipped_retrenchment_values_match_the_confirmed_sources() -> None:
    rules = load_rule_files(today=TODAY)
    norm = rules.lookup("retrench.benefit.norm_per_year_of_service", TODAY).rule.value
    assert (norm["min_months_of_salary"], norm["max_months_of_salary"], norm["advisory"]) == (0.5, 1.0, True)
    assert rules.lookup("retrench.benefit.min_service_years", TODAY).rule.value["years"] == 2
    assert rules.lookup("retrench.notify.mom", TODAY).rule.value == {
        "min_employees": 10, "working_days": 5, "trigger": "after the employee is informed of the retrenchment",
        "smaller_employers": "not required but strongly encouraged",
    }
    assert rules.lookup("tadm.claim.window", TODAY).rule.value["months_from_last_day_of_employment"] == 6


def test_shipped_jobseeker_support_schedule_adds_up_to_the_published_maximum() -> None:
    value = load_rule_files(today=TODAY).lookup("jobseeker_support.payout", TODAY).rule.value
    assert sum(m["max_payout_sgd"] for m in value["monthly_schedule"]) == value["total_max_sgd"] == 6000
    assert [m["target_points"] for m in value["monthly_schedule"]] == [10, 10, 10, 5, 5, 5]


def test_unreadable_file_is_reported_not_raised(tmp_path) -> None:
    (tmp_path / "a.yml").write_text("rules: [unclosed", encoding="utf-8")
    ruleset = load_rule_files(tmp_path, ("a.yml", "missing.yml"), today=TODAY)
    assert len(ruleset.errors) == 2 and not ruleset.rules
