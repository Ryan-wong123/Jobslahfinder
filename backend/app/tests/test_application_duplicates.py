"""T016: duplicate detection by link or by title and company (FR-005)."""
from app.tests.application_helpers import add, audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db  # noqa: F401  (fixtures)


def test_same_link_is_a_duplicate_until_confirmed(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    first = add(companion_client, title="A", company="X", link_url="https://example.com/job/1").json()
    again = add(companion_client, title="B", company="Y", link_url="https://example.com/job/1#section")
    assert again.status_code == 409
    assert again.json() == {"detail": "Possible duplicate", "existing_id": first["id"]}
    assert len(audit_events(companion_db, "application.duplicate_blocked")) == 1
    confirmed = add(companion_client, title="B", company="Y", link_url="https://example.com/job/1", confirm_duplicate=True)
    assert confirmed.status_code == 201 and confirmed.json()["id"] != first["id"]


def test_same_title_and_company_ignoring_case_and_spacing(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    first = add(companion_client, title="Data  Analyst", company="Globex").json()
    again = add(companion_client, title=" data analyst ", company="GLOBEX")
    assert again.status_code == 409 and again.json()["existing_id"] == first["id"]
    assert add(companion_client, title="Data Analyst", company="Globex", confirm_duplicate=True).status_code == 201


def test_different_job_is_not_a_duplicate(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    add(companion_client, title="Data Analyst", company="Globex")
    assert add(companion_client, title="Data Analyst", company="Initech").status_code == 201


def test_duplicates_are_per_user(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client, "a@example.com")
    add(companion_client, link_url="https://example.com/job/1")
    companion_client.post("/auth/logout")
    signed_in(companion_db, companion_client, "b@example.com")
    assert add(companion_client, link_url="https://example.com/job/1").status_code == 201


def test_duplicate_check_endpoint_stores_nothing(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    first = add(companion_client, title="A", company="X", link_url="https://example.com/job/1").json()
    hit = companion_client.post("/applications/duplicate-check", json={"title": "A", "company": "X"})
    assert hit.json() == {"duplicate": True, "existing_id": first["id"]}
    by_link = companion_client.post(
        "/applications/duplicate-check", json={"title": "Z", "company": "Z", "link_url": "https://example.com/job/1"}
    )
    assert by_link.json() == {"duplicate": True, "existing_id": first["id"]}
    miss = companion_client.post("/applications/duplicate-check", json={"title": "Q", "company": "Q"})
    assert miss.json() == {"duplicate": False, "existing_id": None}
    assert companion_client.get("/applications").json()["total"] == 1
    assert companion_client.post("/applications/duplicate-check", json={"title": "", "company": "Q"}).status_code == 422


def test_editing_into_a_duplicate_is_allowed_but_not_into_the_same_row(companion_db, companion_client) -> None:
    signed_in(companion_db, companion_client)
    first = add(companion_client, title="A", company="X").json()
    # renaming to its own title and company must not trip over itself
    response = companion_client.patch(f"/applications/{first['id']}", json={"title": "A", "location": "SG"})
    assert response.status_code == 200
