"""T015: applications API (create, list, board, detail, update, delete, notes, auth, ownership, validation)."""
from sqlalchemy import select

from app.models import Application, ApplicationEvent
from app.tests.application_helpers import add, audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)


def test_create_lands_in_saved_and_is_audited_without_content(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    response = add(companion_client, posting_text="secret posting body", location="Singapore", salary_text="$5k")
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "SAVED" and body["title"] == "Backend Engineer"
    assert body["posting_text"] == "secret posting body"
    row = companion_db.get(Application, body["id"])
    assert row.user_id == user.id
    entries = audit_events(companion_db, "application.create")
    assert len(entries) == 1 and entries[0].target_id == body["id"]
    assert "secret posting body" not in str(entries[0].details_json)


def test_create_trims_and_stores_the_link_as_inert_text(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    response = add(companion_client, title="  Dev  ", link_url="https://example.com/jobs/1#frag")
    assert response.status_code == 201
    assert response.json()["title"] == "Dev"
    assert response.json()["link_url"] == "https://example.com/jobs/1"


def test_create_validation_failures(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    bad = [
        {"title": "", "company": "X"},
        {"title": "   ", "company": "X"},
        {"title": "x" * 201, "company": "X"},
        {"title": "T", "company": "x" * 201},
        {"title": "T", "company": "C", "status": "BOGUS"},
        {"title": "T", "company": "C", "posting_text": "x" * 20001},
        {"title": "T", "company": "C", "location": "x" * 121},
        {"title": "T", "company": "C", "salary_text": "x" * 121},
        {"title": "T", "company": "C", "source_label": "x" * 81},
        {"title": "T", "company": "C", "link_url": "http://example.com/a"},
        {"title": "T", "company": "C", "link_url": "javascript:alert(1)"},
        {"title": "T", "company": "C", "extra_field": 1},
        {"title": "T\x00", "company": "C"},
    ]
    for payload in bad:
        response = companion_client.post("/applications", json=payload)
        assert response.status_code == 422, payload
        assert response.json() == {"detail": "Invalid request."}


def test_unauthenticated_requests_are_rejected(companion_client) -> None:
    for method, path in [
        ("get", "/applications"),
        ("get", "/applications/board"),
        ("get", "/applications/1"),
        ("post", "/applications"),
        ("patch", "/applications/1"),
        ("delete", "/applications/1"),
        ("post", "/applications/1/notes"),
        ("post", "/applications/duplicate-check"),
    ]:
        assert getattr(companion_client, method)(path).status_code == 401, (method, path)


def test_list_filters_search_and_pagination(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    first = add(companion_client, title="Data Analyst", company="Globex").json()
    add(companion_client, title="Designer", company="Initech", posting_text="long body")
    add(companion_client, title="Nurse", company="Globex", status="APPLIED")
    companion_client.post(f"/applications/{first['id']}/notes", json={"body": "spoke to recruiter Mallory"})

    everything = companion_client.get("/applications").json()
    assert everything["total"] == 3 and everything["page"] == 1 and everything["page_size"] == 25
    assert all("posting_text" not in item for item in everything["items"])
    assert companion_client.get("/applications?status=APPLIED").json()["total"] == 1
    assert companion_client.get("/applications?company=glob").json()["total"] == 2
    assert companion_client.get("/applications?q=analyst").json()["total"] == 1
    assert companion_client.get("/applications?q=mallory").json()["total"] == 1  # notes are searched
    assert companion_client.get("/applications?q=%25").json()["total"] == 0  # wildcard is literal
    paged = companion_client.get("/applications?page=2&page_size=2").json()
    assert paged["total"] == 3 and len(paged["items"]) == 1


def test_list_rejects_bad_query_parameters(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    for query in ["status=NOPE", "page=0", "page=10001", "page_size=0", "page_size=101", "q=" + "x" * 101]:
        assert companion_client.get(f"/applications?{query}").status_code == 422, query


def test_users_only_see_their_own_applications(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client, "a@example.com")
    add(companion_client, title="Mine")
    companion_client.post("/auth/logout")
    signed_in(companion_db, companion_client, "b@example.com")
    assert companion_client.get("/applications").json()["total"] == 0
    assert companion_client.get("/applications/board").json()["counts"]["SAVED"] == 0


def test_board_counts_and_limits_each_column(companion_db, companion_client) -> None:
    user = signed_in(companion_db, companion_client)
    add(companion_client, title="One", status="APPLIED")
    for index in range(52):
        companion_db.add(
            Application(user_id=user.id, title=f"T{index}", company="C", status="SAVED", dedupe_key=f"{index:064d}")
        )
    companion_db.commit()
    board = companion_client.get("/applications/board").json()
    assert set(board["columns"]) == {"SAVED", "APPLIED", "INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN"}
    assert board["counts"]["SAVED"] == 52 and len(board["columns"]["SAVED"]) == 50
    assert board["counts"]["APPLIED"] == 1 and board["counts"]["OFFER"] == 0
    assert "posting_text" not in board["columns"]["APPLIED"][0]


def test_detail_includes_text_events_and_latest_fit_check_id(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client, posting_text="body text").json()
    detail = companion_client.get(f"/applications/{created['id']}").json()
    assert detail["posting_text"] == "body text"
    assert detail["events"] == [] and detail["latest_fit_check_id"] is None


def test_update_fields_status_change_and_timeline(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client).json()
    path = f"/applications/{created['id']}"
    response = companion_client.patch(path, json={"status": "INTERVIEWING", "location": "Jurong"})
    assert response.status_code == 200
    assert response.json()["status"] == "INTERVIEWING" and response.json()["location"] == "Jurong"
    events = companion_db.scalars(select(ApplicationEvent).where(ApplicationEvent.application_id == created["id"])).all()
    assert [(e.kind, e.from_status, e.to_status) for e in events] == [("STATUS_CHANGE", "SAVED", "INTERVIEWING")]
    assert len(audit_events(companion_db, "application.status_change")) == 1
    # any status may move to any other
    assert companion_client.patch(path, json={"status": "SAVED"}).json()["status"] == "SAVED"
    # same status writes no extra event
    companion_client.patch(path, json={"status": "SAVED"})
    assert len(companion_db.scalars(select(ApplicationEvent).where(ApplicationEvent.kind == "STATUS_CHANGE")).all()) == 2
    # field-only edit is audited as an update
    companion_client.patch(path, json={"title": "Renamed"})
    assert len(audit_events(companion_db, "application.update")) >= 1


def test_update_validation_and_empty_body(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    path = f"/applications/{add(companion_client).json()['id']}"
    for payload in [{"status": "NOPE"}, {"title": ""}, {"company": "x" * 201}, {"nope": 1}, {"link_url": "http://x.com"}]:
        assert companion_client.patch(path, json=payload).status_code == 422, payload
    assert companion_client.patch(path, json={}).status_code == 200


def test_interview_date_is_stored_and_recorded(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    path = f"/applications/{add(companion_client).json()['id']}"
    response = companion_client.patch(path, json={"interview_at": "2030-01-15T10:00:00+08:00"})
    assert response.status_code == 200
    assert response.json()["interview_at"].startswith("2030-01-15T02:00:00")
    detail = companion_client.get(path).json()
    assert [e["kind"] for e in detail["events"]] == ["INTERVIEW_SET"]
    assert companion_client.patch(path, json={"interview_at": None}).json()["interview_at"] is None


def test_notes_are_added_to_the_timeline(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    path = f"/applications/{add(companion_client).json()['id']}"
    response = companion_client.post(f"{path}/notes", json={"body": "Called HR"})
    assert response.status_code == 201
    assert response.json()["kind"] == "NOTE" and response.json()["body"] == "Called HR"
    entries = audit_events(companion_db, "application.note_add")
    assert len(entries) == 1 and "Called HR" not in str(entries[0].details_json)
    assert companion_client.get(path).json()["events"][-1]["body"] == "Called HR"
    for bad in [{"body": ""}, {"body": "  "}, {"body": "x" * 2001}, {}, {"body": "ok", "extra": 1}]:
        assert companion_client.post(f"{path}/notes", json=bad).status_code == 422, bad


def test_delete_cascades_events(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    created = add(companion_client).json()
    path = f"/applications/{created['id']}"
    companion_client.post(f"{path}/notes", json={"body": "n"})
    assert companion_client.delete(path).status_code == 204
    assert companion_client.get(path).status_code == 404
    assert companion_db.scalars(select(ApplicationEvent)).all() == []
    assert len(audit_events(companion_db, "application.delete")) == 1


def test_foreign_application_is_404_and_audited_for_every_route(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client, "owner@example.com")
    mine = add(companion_client).json()["id"]
    companion_client.post("/auth/logout")
    intruder = signed_in(companion_db, companion_client, "intruder@example.com")
    missing = companion_client.get("/applications/987654")
    calls = [
        companion_client.get(f"/applications/{mine}"),
        companion_client.patch(f"/applications/{mine}", json={"title": "Hijack"}),
        companion_client.delete(f"/applications/{mine}"),
        companion_client.post(f"/applications/{mine}/notes", json={"body": "x"}),
    ]
    for response in calls:
        assert response.status_code == 404 and response.json() == missing.json() == {"detail": "Not found"}
    denied = audit_events(companion_db, "authz.denied")
    assert len(denied) == 5 and all(e.user_id == intruder.id for e in denied)
    assert companion_db.get(Application, mine).title == "Backend Engineer"


def test_create_is_rate_limited(companion_db, companion_client, monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "application_create_rate_limit_per_hour", 2)
    signed_in(companion_db, companion_client)
    assert add(companion_client, title="A").status_code == 201
    assert add(companion_client, title="B").status_code == 201
    assert add(companion_client, title="C").status_code == 429
