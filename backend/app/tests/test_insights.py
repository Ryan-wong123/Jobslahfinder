"""T180: personal insights equal hand calculations for a seeded user, apply the small-sample rule, and are private (spec US6, SC-108).

Seeded history, "now" = 2026-12-18 12:00 UTC (a Friday), no-reply threshold 14 days, week starts Monday. Hand calculation (day numbers are dates in 2026):

  app  status now      events (to_status @ date)                         fit
  A    OFFER           APPLIED 11-01, INTERVIEWING 11-05, OFFER 11-20    0.80
  B    REJECTED        APPLIED 11-02, REJECTED 11-12                     0.30
  C    APPLIED         APPLIED 11-03                                    0.50
  D    APPLIED         APPLIED 11-04                                    0.90
  E    INTERVIEWING    APPLIED 11-05, INTERVIEWING 11-15                 0.75
  F    APPLIED         APPLIED 12-10                                    0.20   (applied 8 days ago: not yet "no reply")
  G    SAVED           (none)
  H    WITHDRAWN       APPLIED 11-08, WITHDRAWN 11-09                    -

funnel: saved 8, applied 7 (A-F, H), interviewing 2 (A, E), offer 1 (A), rejected 1 (B), withdrawn 1 (H)
replies (APPLIED to first reply): A 4 days, B 10, E 10 -> n 3, below 5 so counts only. Withdrawal is not a reply.
no reply after 14 days: applied on or before 12-04: A B C D E H = 6 (F excluded); still APPLIED: C, D = 2 -> 2 of 6 = 0.333
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.models import AuditLog
from app.models.application import Application, FitCheck
from app.models.enums import StatusEventSource
from app.models.routine import WeeklyGoal
from app.models.status_event import ApplicationStatusEvent
from app.services.insights import personal_insights
from app.tests.application_helpers import audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db, make_user  # noqa: F401  (fixtures)

NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def at(month: int, day: int) -> datetime:
    return datetime(2026, month, day, 9, tzinfo=timezone.utc)


HISTORY = {
    "A": ("OFFER", [("APPLIED", at(11, 1)), ("INTERVIEWING", at(11, 5)), ("OFFER", at(11, 20))], 0.80),
    "B": ("REJECTED", [("APPLIED", at(11, 2)), ("REJECTED", at(11, 12))], 0.30),
    "C": ("APPLIED", [("APPLIED", at(11, 3))], 0.50),
    "D": ("APPLIED", [("APPLIED", at(11, 4))], 0.90),
    "E": ("INTERVIEWING", [("APPLIED", at(11, 5)), ("INTERVIEWING", at(11, 15))], 0.75),
    "F": ("APPLIED", [("APPLIED", at(12, 10))], 0.20),
    "G": ("SAVED", [], None),
    "H": ("WITHDRAWN", [("APPLIED", at(11, 8)), ("WITHDRAWN", at(11, 9))], None),
}


def seed(db, user, history=HISTORY):
    for index, (name, (status, events, fit)) in enumerate(history.items()):
        app = Application(user_id=user.id, title=f"Role {name}", company=f"Co {name}", status=status, dedupe_key=f"{index:064d}")
        db.add(app)
        db.flush()
        previous = None
        for to_status, when in events:
            db.add(ApplicationStatusEvent(user_id=user.id, application_id=app.id, from_status=previous, to_status=to_status, source=StatusEventSource.MANUAL.value, occurred_at=when))
            previous = to_status
        if fit is not None:
            db.add(FitCheck(application_id=app.id, user_id=user.id, matched_skills=[], missing_skills=[], match_ratio=fit, ai_used=False))
    db.commit()


def test_every_metric_equals_the_hand_calculation(companion_db) -> None:
    user = make_user(companion_db, "owner@example.com")
    seed(companion_db, user)
    r = personal_insights(companion_db, user, now=NOW)
    assert r["funnel"] == {"saved": 8, "applied": 7, "interviewing": 2, "offer": 1, "rejected": 1, "withdrawn": 1}
    reply = r["median_days_to_first_reply"]
    assert reply["n"] == 3 and reply["too_few"] is True and reply["days"] is None and "notice" in reply
    silent = r["no_reply_share"]
    assert (silent["count"], silent["n"], silent["too_few"], silent["after_days"]) == (2, 6, False, 14) and silent["share"] == 0.333
    weeks = {w["week_start"]: w["applied"] for w in r["weekly_activity"]["weeks"]}
    # Monday weeks: 10-26 has A (11-01 Sunday); 11-02 has B C D E (11-02..11-05) and H (11-08, Sunday); 12-07 has F (12-10)
    assert weeks == {"2026-10-26": 1, "2026-11-02": 5, "2026-11-09": 0, "2026-11-16": 0, "2026-11-23": 0, "2026-11-30": 0, "2026-12-07": 1, "2026-12-14": 0}
    assert r["weekly_activity"]["goal_per_week"] is None and len(weeks) == 8
    fit = {b["band"]: b for b in r["fit_vs_outcome"]["bands"]}
    # low (<0.4): B, F applied, none interviewed; medium (0.4 to 0.7): C; high (>=0.7): A, D, E; A and E interviewed. All under 5.
    assert (fit["low"]["count"], fit["low"]["n"]) == (0, 2) and (fit["medium"]["count"], fit["medium"]["n"]) == (0, 1) and (fit["high"]["count"], fit["high"]["n"]) == (2, 3)
    assert all(b["too_few"] and b["share"] is None for b in fit.values())


def test_median_reported_from_five_replies(companion_db) -> None:
    user = make_user(companion_db, "owner@example.com")
    history = {c: ("INTERVIEWING", [("APPLIED", at(11, 1)), ("INTERVIEWING", at(11, 1 + gap))], None) for c, gap in zip("ABCDE", [2, 4, 6, 8, 20])}
    seed(companion_db, user, history)
    reply = personal_insights(companion_db, user, now=NOW)["median_days_to_first_reply"]
    assert reply == {"n": 5, "too_few": False, "days": 6.0}


def test_threshold_setting_changes_no_reply_and_goal_is_reported(companion_db) -> None:
    from app.services.status_events import set_no_reply_days

    user = make_user(companion_db, "owner@example.com")
    seed(companion_db, user)
    companion_db.add(WeeklyGoal(user_id=user.id, target_per_week=5))
    companion_db.commit()
    set_no_reply_days(companion_db, user, 7)
    r = personal_insights(companion_db, user, now=NOW)
    assert (r["no_reply_share"]["count"], r["no_reply_share"]["n"], r["no_reply_share"]["after_days"]) == (3, 7, 7)  # F is now 8 days old
    assert r["weekly_activity"]["goal_per_week"] == 5


def test_empty_history_gives_zero_counts_not_errors(companion_db) -> None:
    user = make_user(companion_db, "empty@example.com")
    r = personal_insights(companion_db, user, now=NOW)
    assert r["funnel"]["saved"] == 0 and r["no_reply_share"]["n"] == 0 and r["no_reply_share"]["too_few"] is True
    assert sum(w["applied"] for w in r["weekly_activity"]["weeks"]) == 0


def test_another_user_sees_nothing_of_the_seeded_history(companion_db) -> None:
    owner = make_user(companion_db, "owner@example.com")
    seed(companion_db, owner)
    other = make_user(companion_db, "other@example.com")
    r = personal_insights(companion_db, other, now=NOW)
    assert r["funnel"] == {"saved": 0, "applied": 0, "interviewing": 0, "offer": 0, "rejected": 0, "withdrawn": 0}
    assert r["median_days_to_first_reply"]["n"] == 0 and r["no_reply_share"]["n"] == 0
    assert all(b["n"] == 0 for b in r["fit_vs_outcome"]["bands"])


def test_output_contains_no_content_fields(companion_db) -> None:
    user = make_user(companion_db, "owner@example.com")
    seed(companion_db, user)
    text = str(personal_insights(companion_db, user, now=NOW))
    assert "Role A" not in text and "Co A" not in text


def test_http_routes(companion_db, companion_client) -> None:
    assert companion_client.get("/insights/me").status_code == 401
    assert companion_client.patch("/insights/me/settings", json={"no_reply_days": 10}).status_code == 401
    user = signed_in(companion_db, companion_client)
    seed(companion_db, user)
    r = companion_client.get("/insights/me")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and r.json()["funnel"]["saved"] == 8 and "predict" in r.json()["notice"]
    assert companion_client.patch("/insights/me/settings", json={"no_reply_days": 30}).json() == {"no_reply_days": 30}
    assert companion_client.get("/insights/me").json()["no_reply_share"]["after_days"] == 30
    assert [e.target_id for e in audit_events(companion_db, "insight_settings.update")] == [user.id]
    for bad in (6, 61, "7", None):
        assert companion_client.patch("/insights/me/settings", json={"no_reply_days": bad}).status_code == 422
    assert companion_client.patch("/insights/me/settings", json={"no_reply_days": 14, "x": 1}).status_code == 422
