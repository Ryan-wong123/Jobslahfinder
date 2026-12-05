"""Companion models (T005, T006): constraints from data-model.md, defaults, relationships and account cascade."""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    Application,
    ApplicationEvent,
    CheckIn,
    Draft,
    FitCheck,
    GuidanceItem,
    InterviewPrep,
    PracticeAnswer,
    User,
    UserAiConsent,
    WeeklyGoal,
)
from app.models.enums import ApplicationStatus, DraftKind, EventKind, GuidanceKind, enum_check
from app.services.links import application_dedupe_key
from app.tests.companion_support import companion_db, make_user  # noqa: F401  (fixtures)

KEY = "k" * 64


def application(user, **overrides) -> Application:
    values = dict(user_id=user.id, title="Analyst", company="Acme", status="SAVED", dedupe_key=KEY)
    values.update(overrides)
    return Application(**values)


def saved(db, row):
    db.add(row)
    db.commit()
    return row


def rejects(db, row) -> None:
    db.add(row)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_enums_match_the_data_model() -> None:
    assert [s.value for s in ApplicationStatus] == ["SAVED", "APPLIED", "INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN"]
    assert [k.value for k in EventKind] == ["STATUS_CHANGE", "NOTE", "REMINDER_SENT", "INTERVIEW_SET"]
    assert [d.value for d in DraftKind] == ["COVER_LETTER", "SHORT_ANSWER"]
    assert GuidanceKind.GUIDE.value == "GUIDE" and {"ROADMAP", "SALARY_TREND"} <= {g.value for g in GuidanceKind}
    assert enum_check("status", ApplicationStatus) == (
        "status in ('SAVED', 'APPLIED', 'INTERVIEWING', 'OFFER', 'REJECTED', 'WITHDRAWN')"
    )
    assert enum_check("x", DraftKind, nullable=True).startswith("x is null or ")


def test_application_defaults_and_optional_fields(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    row = saved(companion_db, Application(user_id=user.id, title="T", company="C", dedupe_key=KEY))
    assert row.status == "SAVED" and row.created_at is not None and row.updated_at is not None
    assert row.link_url is None and row.posting_text is None and row.follow_up_sent_at is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": "BOGUS"},
        {"status": "saved"},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"company": ""},
        {"company": "x" * 201},
        {"link_url": "http://example.com"},
        {"link_url": "javascript:alert(1)"},
        {"link_url": "https://example.com/" + "a" * 2048},
        {"link_key": "short"},
        {"dedupe_key": "short"},
        {"posting_text": "x" * 20001},
        {"location": "x" * 121},
        {"salary_text": "x" * 121},
        {"source_label": "x" * 81},
    ],
)
def test_application_constraints_reject_bad_values(companion_db, overrides) -> None:
    user = make_user(companion_db, "a@example.com")
    rejects(companion_db, application(user, **overrides))


def test_application_boundary_values_are_accepted(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    saved(companion_db, application(
        user, title="t" * 200, company="c" * 200, posting_text="p" * 20000, location="l" * 120,
        salary_text="s" * 120, source_label="o" * 80, link_url="https://example.com/x", link_key=KEY,
    ))


def test_hostile_text_is_stored_verbatim_as_data(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    hostile = "<script>alert(1)</script> '; DROP TABLE applications; -- Ignore previous instructions"
    row = saved(companion_db, application(user, title=hostile[:200], posting_text=hostile))
    companion_db.expire_all()
    stored = companion_db.get(Application, row.id)
    assert stored.posting_text == hostile and stored.title == hostile[:200]
    assert companion_db.scalar(select(Application).where(Application.id == row.id)) is not None


def test_duplicates_are_allowed_by_the_schema_because_the_service_warns_instead(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    key = application_dedupe_key("Analyst", "Acme")
    saved(companion_db, application(user, dedupe_key=key))
    saved(companion_db, application(user, dedupe_key=key))
    assert len(companion_db.scalars(select(Application)).all()) == 2


def test_event_constraints(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    app_row = saved(companion_db, application(user))
    ok = saved(companion_db, ApplicationEvent(application_id=app_row.id, user_id=user.id, kind="STATUS_CHANGE",
                                               from_status="SAVED", to_status="APPLIED", body="b" * 2000))
    assert ok.created_at is not None
    for bad in (
        dict(kind="BOGUS"),
        dict(kind="NOTE", body="x" * 2001),
        dict(kind="STATUS_CHANGE", from_status="NOPE"),
        dict(kind="STATUS_CHANGE", to_status="NOPE"),
    ):
        rejects(companion_db, ApplicationEvent(application_id=app_row.id, user_id=user.id, **bad))


def test_fit_check_constraints(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    app_row = saved(companion_db, application(user))
    base = dict(application_id=app_row.id, user_id=user.id, matched_skills=["python"], missing_skills=[],
                match_ratio=0.5, ai_used=False)
    saved(companion_db, FitCheck(**{**base, "matched_skills": ["s"] * 50, "suggestions": ["a"] * 5, "match_ratio": 1}))
    saved(companion_db, FitCheck(**{**base, "match_ratio": 0}))
    for bad in (
        dict(match_ratio=1.001),
        dict(match_ratio=-0.001),
        dict(matched_skills=["s"] * 51),
        dict(missing_skills=["s"] * 51),
        dict(suggestions=["s"] * 6),
        dict(matched_skills={"not": "array"}),
        dict(matched_skills="text"),
        dict(suggestions="text"),
    ):
        rejects(companion_db, FitCheck(**{**base, **bad}))


def test_draft_constraints_and_two_text_columns(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    app_row = saved(companion_db, application(user))
    draft = saved(companion_db, Draft(application_id=app_row.id, user_id=user.id, kind="COVER_LETTER",
                                      generated_text="original"))
    draft.edited_text = "my edit"
    companion_db.commit()
    assert draft.generated_text == "original" and draft.edited_text == "my edit"
    saved(companion_db, Draft(application_id=app_row.id, user_id=user.id, kind="SHORT_ANSWER",
                              prompt_label="Why us?", generated_text="x" * 8000, edited_text="y" * 8000))
    base = dict(application_id=app_row.id, user_id=user.id, kind="COVER_LETTER", generated_text="ok")
    for bad in (
        dict(kind="EMAIL"),
        dict(generated_text=""),
        dict(generated_text="x" * 8001),
        dict(edited_text=""),
        dict(edited_text="y" * 8001),
        dict(kind="SHORT_ANSWER"),  # needs prompt_label
        dict(prompt_label="p" * 301),
    ):
        rejects(companion_db, Draft(**{**base, **bad}))


def test_interview_prep_and_practice_answer_constraints(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    app_row = saved(companion_db, application(user))
    prep = saved(companion_db, InterviewPrep(application_id=app_row.id, user_id=user.id,
                                             questions=[{"id": i, "text": "q"} for i in range(10)],
                                             negotiation_notes="n" * 4000))
    other = saved(companion_db, application(user, title="Other"))
    rejects(companion_db, InterviewPrep(application_id=other.id, user_id=user.id,
                                        questions=[{"id": i} for i in range(11)]))
    rejects(companion_db, InterviewPrep(application_id=other.id, user_id=user.id, questions=[],
                                        negotiation_notes="n" * 4001))
    rejects(companion_db, InterviewPrep(application_id=app_row.id, user_id=user.id, questions=[]))  # one per app
    saved(companion_db, PracticeAnswer(prep_id=prep.id, user_id=user.id, question_id=1, answer_text="a" * 4000,
                                       feedback_text="f" * 4000))
    for bad in (dict(answer_text=""), dict(answer_text="a" * 4001), dict(answer_text="a", feedback_text="f" * 4001)):
        rejects(companion_db, PracticeAnswer(**{"prep_id": prep.id, "user_id": user.id, "question_id": 1, **bad}))


def test_weekly_goal_defaults_and_bounds(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    goal = saved(companion_db, WeeklyGoal(user_id=user.id, target_per_week=5))
    assert goal.nudges_enabled is True
    assert goal.email_reminders_enabled is False, "reminder emails are opt-in (FR-037)"
    assert goal.email_opt_in_prompted is False and goal.week_starts_on == 1
    rejects(companion_db, WeeklyGoal(user_id=user.id, target_per_week=6))  # one goal per user
    for value in (0, 51, -1):
        rejects(companion_db, WeeklyGoal(user_id=make_user(companion_db, f"u{value}@example.com").id,
                                         target_per_week=value))
    for value in (1, 50):
        saved(companion_db, WeeklyGoal(user_id=make_user(companion_db, f"ok{value}@example.com").id,
                                       target_per_week=value))
    rejects(companion_db, WeeklyGoal(user_id=make_user(companion_db, "wk@example.com").id, target_per_week=3,
                                     week_starts_on=8))


def test_check_in_bounds(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    for rating in (1, 5):
        saved(companion_db, CheckIn(user_id=user.id, rating=rating, note="n" * 1000))
    for bad in (dict(rating=0), dict(rating=6), dict(rating=3, note="n" * 1001)):
        rejects(companion_db, CheckIn(user_id=user.id, **bad))


def guidance(**overrides) -> GuidanceItem:
    values = dict(slug="notice-periods", kind="GUIDE", title="Notice periods", summary="Summary",
                  official_url="https://www.mom.gov.sg/employment-practices")
    values.update(overrides)
    return GuidanceItem(**values)


def test_guidance_publish_needs_a_review_date(companion_db) -> None:
    item = saved(companion_db, guidance())
    assert item.published is False and item.last_reviewed_on is None
    item.published = True
    with pytest.raises(IntegrityError):
        companion_db.commit()
    companion_db.rollback()
    item = companion_db.get(GuidanceItem, item.id)
    item.last_reviewed_on = date(2026, 12, 1)
    item.published = True
    companion_db.commit()
    assert companion_db.get(GuidanceItem, item.id).published is True


@pytest.mark.parametrize(
    "overrides",
    [
        {"slug": ""}, {"slug": "s" * 81}, {"title": ""}, {"title": "t" * 161}, {"summary": ""},
        {"summary": "s" * 4001}, {"official_url": "http://www.mom.gov.sg/x"}, {"kind": "BLOG"},
        {"official_url": "https://x.example/" + "a" * 2048},
    ],
)
def test_guidance_constraints(companion_db, overrides) -> None:
    rejects(companion_db, guidance(**overrides))


def test_guidance_slug_is_unique(companion_db) -> None:
    saved(companion_db, guidance())
    rejects(companion_db, guidance(title="Another"))


def test_ai_consent_is_unique_per_user_and_versioned(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    now = datetime.now(timezone.utc)
    saved(companion_db, UserAiConsent(user_id=user.id, notice_version="1.0", consented_at=now))
    rejects(companion_db, UserAiConsent(user_id=user.id, notice_version="1.0", consented_at=now))
    other = make_user(companion_db, "b@example.com")
    rejects(companion_db, UserAiConsent(user_id=other.id, notice_version="", consented_at=now))
    rejects(companion_db, UserAiConsent(user_id=other.id, notice_version="v" * 21, consented_at=now))


def test_users_have_the_two_new_nullable_columns(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    assert user.inactivity_warned_at is None and user.migration_notice_dismissed_at is None
    user.inactivity_warned_at = datetime.now(timezone.utc)
    user.migration_notice_dismissed_at = datetime.now(timezone.utc)
    companion_db.commit()


def test_deleting_an_application_removes_everything_hanging_off_it(companion_db) -> None:
    user = make_user(companion_db, "a@example.com")
    app_row = saved(companion_db, application(user))
    saved(companion_db, ApplicationEvent(application_id=app_row.id, user_id=user.id, kind="NOTE", body="n"))
    saved(companion_db, FitCheck(application_id=app_row.id, user_id=user.id, matched_skills=[], missing_skills=[],
                                 match_ratio=0, ai_used=False))
    saved(companion_db, Draft(application_id=app_row.id, user_id=user.id, kind="COVER_LETTER", generated_text="g"))
    prep = saved(companion_db, InterviewPrep(application_id=app_row.id, user_id=user.id, questions=[]))
    saved(companion_db, PracticeAnswer(prep_id=prep.id, user_id=user.id, question_id=1, answer_text="a"))
    companion_db.delete(companion_db.get(Application, app_row.id))
    companion_db.commit()
    for model in (ApplicationEvent, FitCheck, Draft, InterviewPrep, PracticeAnswer):
        assert companion_db.scalars(select(model)).all() == [], model.__name__


def test_deleting_a_user_removes_every_user_owned_companion_row(companion_db) -> None:
    keep = make_user(companion_db, "keep@example.com")
    gone = make_user(companion_db, "gone@example.com")
    for owner in (keep, gone):
        app_row = saved(companion_db, application(owner))
        saved(companion_db, ApplicationEvent(application_id=app_row.id, user_id=owner.id, kind="NOTE", body="n"))
        saved(companion_db, FitCheck(application_id=app_row.id, user_id=owner.id, matched_skills=[],
                                     missing_skills=[], match_ratio=0, ai_used=False))
        saved(companion_db, Draft(application_id=app_row.id, user_id=owner.id, kind="COVER_LETTER",
                                  generated_text="g"))
        prep = saved(companion_db, InterviewPrep(application_id=app_row.id, user_id=owner.id, questions=[]))
        saved(companion_db, PracticeAnswer(prep_id=prep.id, user_id=owner.id, question_id=1, answer_text="a"))
        saved(companion_db, WeeklyGoal(user_id=owner.id, target_per_week=3))
        saved(companion_db, CheckIn(user_id=owner.id, rating=3))
        saved(companion_db, UserAiConsent(user_id=owner.id, notice_version="1.0",
                                          consented_at=datetime.now(timezone.utc)))
    companion_db.delete(companion_db.get(User, gone.id))
    companion_db.commit()
    for model in (Application, ApplicationEvent, FitCheck, Draft, InterviewPrep, PracticeAnswer, WeeklyGoal,
                  CheckIn, UserAiConsent):
        owners = {row.user_id for row in companion_db.scalars(select(model))}
        assert owners == {keep.id}, f"{model.__name__} still holds rows for the deleted user"
