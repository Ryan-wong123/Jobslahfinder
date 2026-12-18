"""T114: status events written in the same transaction as status changes, and the derived 'no reply yet' state (FR-063, FR-066)."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models import ApplicationStatusEvent
from app.models.application import Application
from app.models.enums import StatusEventSource
from app.services import status_events
from app.tests.application_helpers import add, signed_in
from app.tests.companion_support import companion_client, companion_db, make_user  # noqa: F401  (fixtures)


def events_for(db, application_id):
    return list(
        db.scalars(
            select(ApplicationStatusEvent)
            .where(ApplicationStatusEvent.application_id == application_id)
            .order_by(ApplicationStatusEvent.id)
        )
    )


def test_create_writes_an_initial_manual_event(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    application_id = add(companion_client, status="APPLIED").json()["id"]
    (event,) = events_for(companion_db, application_id)
    assert (event.from_status, event.to_status, event.source, event.user_id) == (None, "APPLIED", "MANUAL", user.id)


def test_status_change_writes_an_event_but_a_no_op_does_not(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    application_id = add(companion_client).json()["id"]
    path = f"/applications/{application_id}"
    assert companion_client.patch(path, json={"status": "APPLIED"}).status_code == 200
    assert companion_client.patch(path, json={"status": "APPLIED"}).status_code == 200  # same status: no new event
    assert companion_client.patch(path, json={"title": "Renamed"}).status_code == 200  # other field: no new event
    assert companion_client.patch(path, json={"status": "INTERVIEWING"}).status_code == 200
    transitions = [(e.from_status, e.to_status) for e in events_for(companion_db, application_id)]
    assert transitions == [(None, "SAVED"), ("SAVED", "APPLIED"), ("APPLIED", "INTERVIEWING")]


def test_deleting_the_application_removes_its_events_and_leaves_other_users_alone(companion_db, companion_client) -> None:
    # The runtime database role may not DELETE status events (append-only); removal is the foreign key's ON DELETE CASCADE.
    # SQLite only enforces foreign keys when asked, so ask.
    companion_db.connection().exec_driver_sql("PRAGMA foreign_keys=ON")
    signed_in(companion_db, companion_client)
    mine = add(companion_client).json()["id"]
    other_user = make_user(companion_db, "other@example.com")
    other_app = Application(user_id=other_user.id, title="x", company="y", status="SAVED", dedupe_key="d" * 64)
    companion_db.add(other_app)
    companion_db.flush()
    status_events.record_status_event(companion_db, other_app, from_status=None, to_status="SAVED")
    companion_db.commit()
    assert companion_client.delete(f"/applications/{mine}").status_code == 204
    assert events_for(companion_db, mine) == []
    assert len(events_for(companion_db, other_app.id)) == 1


def _age(db, application_id, days):
    event = events_for(db, application_id)[-1]
    event.occurred_at = datetime.now(UTC) - timedelta(days=days)
    db.commit()


def board_item(client, application_id):
    board = client.get("/applications/board").json()
    return next(item for column in board["columns"].values() for item in column if item["id"] == application_id)


def test_no_reply_is_derived_from_the_applied_date_and_never_stored(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    fresh = add(companion_client, title="Fresh", status="APPLIED").json()["id"]
    stale = add(companion_client, title="Stale", status="APPLIED").json()["id"]
    _age(companion_db, stale, 20)
    assert board_item(companion_client, fresh)["no_reply"] is False
    stale_item = board_item(companion_client, stale)
    assert stale_item["no_reply"] is True and stale_item["status"] == "APPLIED"  # silence is not a rejection
    detail = companion_client.get(f"/applications/{stale}").json()
    assert detail["no_reply"] is True and detail["status"] == "APPLIED"
    listed = companion_client.get("/applications").json()["items"]
    assert {i["id"]: i["no_reply"] for i in listed} == {fresh: False, stale: True}
    assert not hasattr(Application, "no_reply")  # not a column


def test_only_applied_applications_can_be_no_reply(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    ids = {s: add(companion_client, title=s, status=s).json()["id"] for s in ("SAVED", "INTERVIEWING", "REJECTED")}
    for application_id in ids.values():
        _age(companion_db, application_id, 90)
    assert [board_item(companion_client, i)["no_reply"] for i in ids.values()] == [False, False, False]


def test_moving_on_clears_it_and_threshold_is_per_user(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    application_id = add(companion_client, status="APPLIED").json()["id"]
    _age(companion_db, application_id, 10)
    assert board_item(companion_client, application_id)["no_reply"] is False  # 10 days < default 14
    assert status_events.set_no_reply_days(companion_db, user, 7) == 7
    assert board_item(companion_client, application_id)["no_reply"] is True
    companion_client.patch(f"/applications/{application_id}", json={"status": "INTERVIEWING"})
    assert board_item(companion_client, application_id)["no_reply"] is False


@pytest.mark.parametrize("days", [0, 6, 61, 365])
def test_threshold_outside_seven_to_sixty_is_refused(companion_db, companion_client, days) -> None:
    user = signed_in(companion_db, companion_client)
    with pytest.raises(ValueError):
        status_events.set_no_reply_days(companion_db, user, days)
    assert status_events.no_reply_days(companion_db, user) == 14


def test_no_reply_ignores_other_users_applications(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    intruder = make_user(companion_db, "intruder@example.com")
    foreign = Application(user_id=intruder.id, title="x", company="y", status="APPLIED", dedupe_key="e" * 64)
    companion_db.add(foreign)
    companion_db.flush()
    status_events.record_status_event(
        companion_db, foreign, from_status=None, to_status="APPLIED", occurred_at=datetime.now(UTC) - timedelta(days=99)
    )
    companion_db.commit()
    assert status_events.no_reply_ids(companion_db, user, [foreign]) == set()


def test_email_source_and_suggestion_id_are_recorded(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    application_id = add(companion_client, status="APPLIED").json()["id"]
    application = companion_db.get(Application, application_id)
    from app.schemas.applications import ApplicationUpdate
    from app.services import applications as service

    service.update_application(
        companion_db, user, application, ApplicationUpdate(status="REJECTED"),
        status_source=StatusEventSource.EMAIL, email_suggestion_id=42,
    )
    last = events_for(companion_db, application_id)[-1]
    assert (last.from_status, last.to_status, last.source, last.email_suggestion_id) == ("APPLIED", "REJECTED", "EMAIL", 42)
