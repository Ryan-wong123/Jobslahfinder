"""T050: guide topics, publish rule, approved hosts, overdue review flag, admin-only writes (FR-019, FR-036)."""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import GuidanceItem
from app.schemas.guidance import APPROVED_HOSTS, validate_official_url
from app.services import guidance as service
from app.tests.application_helpers import audit_events, signed_in
from app.tests.companion_support import companion_client, companion_db, login, make_user  # noqa: F401  (fixtures)
from app.models.enums import UserRole

TODAY = date(2026, 12, 6)
GOOD = {"slug": "notice-periods", "title": "Notice periods", "summary": "Original summary.",
        "official_url": "https://www.mom.gov.sg/employment-practices/termination-of-employment"}


@pytest.fixture(autouse=True)
def frozen_today(monkeypatch):
    monkeypatch.setattr(service, "today_sgt", lambda: TODAY)


def admin_client(db, client):
    admin = make_user(db, "admin@example.com", UserRole.ADMIN)
    login(client, admin)
    return admin


def topic(db, slug="t", published=True, reviewed=date(2026, 6, 1), **overrides) -> GuidanceItem:
    item = GuidanceItem(slug=slug, kind="GUIDE", title=overrides.pop("title", slug.title()), summary="s",
                        official_url="https://www.mom.gov.sg/x", last_reviewed_on=reviewed, published=published, **overrides)
    db.add(item)
    db.commit()
    return item


def test_signed_in_users_see_only_published_topics_with_review_date_and_disclaimer(companion_db, companion_client) -> None:
    topic(companion_db, "live", published=True)
    topic(companion_db, "draft", published=False, reviewed=None)
    signed_in(companion_db, companion_client)
    listed = companion_client.get("/guidance").json()
    assert [row["slug"] for row in listed] == ["live"]
    row = listed[0]
    assert set(row) == {"slug", "title", "summary", "official_url", "last_reviewed_on", "disclaimer"}
    assert row["last_reviewed_on"] == "2026-06-01" and "not legal or financial advice" in row["disclaimer"]
    assert companion_client.get("/guidance/live").status_code == 200


def test_unpublished_missing_and_malformed_slugs_share_one_404(companion_db, companion_client) -> None:
    topic(companion_db, "draft", published=False, reviewed=None)
    signed_in(companion_db, companion_client)
    for slug in ("draft", "nope", "UPPER", "a_b", "-x", "x" * 81):
        response = companion_client.get(f"/guidance/{slug}")
        assert response.status_code in (404, 422), slug
    assert companion_client.get("/guidance/draft").json() == companion_client.get("/guidance/nope").json() == {"detail": "Not found"}


def test_guidance_requires_sign_in(companion_client) -> None:
    for method, path in [("get", "/guidance"), ("get", "/guidance/x"), ("get", "/admin/guidance"),
                         ("post", "/admin/guidance"), ("patch", "/admin/guidance/1")]:
        assert getattr(companion_client, method)(path).status_code == 401, path


def test_admin_routes_reject_ordinary_users(companion_db, companion_client) -> None:
    item = topic(companion_db, "t", published=False, reviewed=None)
    signed_in(companion_db, companion_client)
    assert companion_client.get("/admin/guidance").status_code == 403
    assert companion_client.post("/admin/guidance", json=GOOD).status_code == 403
    assert companion_client.patch(f"/admin/guidance/{item.id}", json={"published": True}).status_code == 403
    assert companion_db.scalar(select(GuidanceItem).where(GuidanceItem.slug == GOOD["slug"])) is None
    companion_db.refresh(item)
    assert item.published is False


def test_admin_create_edit_publish_unpublish_are_audited(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    created = companion_client.post("/admin/guidance", json=GOOD)
    assert created.status_code == 201
    body = created.json()
    assert body["published"] is False and body["last_reviewed_on"] is None and body["next_review_due"] is None
    path = f"/admin/guidance/{body['id']}"
    assert companion_client.patch(path, json={"published": True}).status_code == 422  # no review date yet
    reviewed = companion_client.patch(path, json={"last_reviewed_on": "2026-12-01", "published": True}).json()
    assert reviewed["published"] is True and reviewed["next_review_due"] == "2027-12-01" and reviewed["overdue"] is False
    assert companion_client.get("/guidance/notice-periods").status_code == 200
    edited = companion_client.patch(path, json={"title": "New title"}).json()
    assert edited["title"] == "New title" and edited["slug"] == "notice-periods"
    assert companion_client.patch(path, json={"published": False}).json()["published"] is False
    assert companion_client.get("/guidance/notice-periods").status_code == 404
    entries = audit_events(companion_db, "admin.guidance_update")
    assert [e.details_json["action"] for e in entries] == ["create", "update", "update", "update"]
    assert entries[1].details_json["changed"] == ["last_reviewed_on", "published"]
    assert "summary" not in str(entries[0].details_json)


def test_create_with_published_true_needs_a_review_date(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    assert companion_client.post("/admin/guidance", json={**GOOD, "published": True}).status_code == 422
    ok = companion_client.post("/admin/guidance", json={**GOOD, "published": True, "last_reviewed_on": "2026-12-01"})
    assert ok.status_code == 201


def test_unpublishing_keeps_the_date_but_clearing_it_while_published_is_rejected(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    item = topic(companion_db, "t")
    path = f"/admin/guidance/{item.id}"
    assert companion_client.patch(path, json={"last_reviewed_on": None}).status_code == 422
    companion_db.refresh(item)
    assert item.last_reviewed_on == date(2026, 6, 1)


def test_review_date_cannot_be_in_the_future(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    item = topic(companion_db, "t", published=False, reviewed=None)
    assert companion_client.patch(f"/admin/guidance/{item.id}", json={"last_reviewed_on": "2026-12-07"}).status_code == 422
    assert companion_client.post("/admin/guidance", json={**GOOD, "last_reviewed_on": "2027-01-01"}).status_code == 422
    assert companion_client.patch(f"/admin/guidance/{item.id}", json={"last_reviewed_on": "2026-12-06"}).status_code == 200


def test_duplicate_slug_and_missing_id(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    assert companion_client.post("/admin/guidance", json=GOOD).status_code == 201
    duplicate = companion_client.post("/admin/guidance", json=GOOD)
    assert duplicate.status_code == 409 and duplicate.json() == {"detail": "A topic with this slug already exists"}
    assert companion_client.patch("/admin/guidance/99999", json={"title": "x"}).status_code == 404
    assert companion_client.patch("/admin/guidance/0", json={"title": "x"}).status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [{"slug": "Bad Slug"}, {"slug": ""}, {"slug": "x" * 81}, {"title": ""}, {"title": "x" * 161}, {"title": "a\x00"},
     {"summary": ""}, {"summary": "x" * 4001}, {"official_url": "http://www.mom.gov.sg/x"}, {"extra": 1},
     {"published": "yes"}, {"last_reviewed_on": "not-a-date"}],
)
def test_create_validation(companion_db, companion_client, overrides) -> None:
    admin_client(companion_db, companion_client)
    response = companion_client.post("/admin/guidance", json={**GOOD, **overrides})
    assert response.status_code == 422 and response.json() == {"detail": "Invalid request."}
    assert companion_db.scalar(select(GuidanceItem)) is None


def test_patch_cannot_change_slug_or_null_required_fields(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    item = topic(companion_db, "t")
    for payload in ({"slug": "other"}, {"title": None}, {"summary": None}, {"official_url": None}, {"published": None}, {"id": 5}):
        assert companion_client.patch(f"/admin/guidance/{item.id}", json=payload).status_code == 422, payload


@pytest.mark.parametrize("host", sorted(APPROVED_HOSTS))
def test_every_approved_host_is_accepted(host) -> None:
    assert validate_official_url(f"https://{host}/page") == f"https://{host}/page"


def test_allowlist_names_the_owner_approved_hosts() -> None:
    assert {"swda.gov.sg", "www.swda.gov.sg", "tal.sg", "www.tal.sg"} <= APPROVED_HOSTS
    assert {"e2i.com.sg", "www.e2i.com.sg", "togetherforbetter.gov.sg", "www.togetherforbetter.gov.sg"} <= APPROVED_HOSTS
    assert {"jobseekersupport.mycareersfuture.gov.sg", "static.mycareersfuture.gov.sg"} <= APPROVED_HOSTS
    assert "go.gov.sg" not in APPROVED_HOSTS and "mycareersfuture.gov.sg" not in APPROVED_HOSTS


@pytest.mark.parametrize(
    "url",
    [
        "http://www.mom.gov.sg/x", "https://evil.com/x", "https://mom.gov.sg.evil.com/x", "https://evilmom.gov.sg/x",
        "https://sub.mom.gov.sg/x", "https://gov.sg/x", "https://www.tal.sg.evil.com", "https://user@www.mom.gov.sg/x",
        "https://www.mom.gov.sg:8443/x", "https://go.gov.sg/jobseekersupport", "https://www.mycareersfuture.gov.sg/x", "https://e2i.com.sg.evil.com/x", "https://www.mom.gov.sg@evil.com/x", "javascript:alert(1)", "//www.mom.gov.sg/x",
        "https://www.mom.gov.sg/x y", "https://127.0.0.1/x", "ftp://www.mom.gov.sg/x", "https://WWW.MOM.GOV.SG.evil.com",
        "https://www.mom.gov.sg\\@evil.com", "", "https://www.mom.gov.sg/" + "a" * 2048,
    ],
)
def test_other_hosts_and_tricks_are_rejected(url) -> None:
    with pytest.raises(ValueError):
        validate_official_url(url)


def test_fragment_is_dropped_and_case_of_host_is_accepted() -> None:
    assert validate_official_url("https://WWW.MOM.GOV.SG/a#frag") == "https://WWW.MOM.GOV.SG/a"


def test_admin_cannot_save_an_unapproved_host_through_the_api(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    assert companion_client.post("/admin/guidance", json={**GOOD, "official_url": "https://example.com/a"}).status_code == 422
    item = topic(companion_db, "t")
    assert companion_client.patch(f"/admin/guidance/{item.id}", json={"official_url": "https://example.com/a"}).status_code == 422
    assert companion_client.patch(f"/admin/guidance/{item.id}", json={"official_url": "https://www.tal.sg/tafep/contact-us"}).status_code == 200


def test_next_review_due_and_overdue_after_twelve_months() -> None:
    assert service.next_review_due(date(2025, 12, 6)) == date(2026, 12, 6)
    assert service.next_review_due(date(2024, 2, 29)) == date(2025, 2, 28)
    assert service.next_review_due(None) is None
    assert service.is_overdue(date(2025, 12, 6), date(2026, 12, 6)) is False  # due today is not yet overdue
    assert service.is_overdue(date(2025, 12, 5), date(2026, 12, 6)) is True
    assert service.is_overdue(None, date(2030, 1, 1)) is False


def test_admin_list_flags_overdue_and_filters(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    topic(companion_db, "fresh", reviewed=date(2026, 11, 1))
    topic(companion_db, "stale", reviewed=date(2025, 11, 1))
    topic(companion_db, "draft", published=False, reviewed=None)
    rows = {row["slug"]: row for row in companion_client.get("/admin/guidance").json()}
    assert rows["stale"]["overdue"] is True and rows["stale"]["next_review_due"] == "2026-11-01"
    assert rows["fresh"]["overdue"] is False and rows["fresh"]["next_review_due"] == "2027-11-01"
    assert rows["draft"]["overdue"] is False and rows["draft"]["next_review_due"] is None
    only = companion_client.get("/admin/guidance?overdue=true").json()
    assert [row["slug"] for row in only] == ["stale"]
    assert sorted(row["slug"] for row in companion_client.get("/admin/guidance?overdue=false").json()) == ["draft", "fresh"]
    assert companion_client.get("/admin/guidance?overdue=maybe").status_code == 422


def test_mark_reviewed_clears_the_overdue_flag(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    item = topic(companion_db, "stale", reviewed=date(2025, 1, 1))
    assert companion_client.get("/admin/guidance?overdue=true").json()[0]["id"] == item.id
    done = companion_client.patch(f"/admin/guidance/{item.id}", json={"last_reviewed_on": "2026-12-06"}).json()
    assert done["overdue"] is False and done["next_review_due"] == "2027-12-06"
    assert companion_client.get("/admin/guidance?overdue=true").json() == []


def test_topic_text_is_stored_verbatim_as_data(companion_db, companion_client) -> None:
    admin_client(companion_db, companion_client)
    body = {**GOOD, "summary": "<script>alert(1)</script> text"}
    created = companion_client.post("/admin/guidance", json=body).json()
    assert created["summary"] == "<script>alert(1)</script> text"


def test_guidance_openapi_surface_is_exact(companion_client) -> None:
    paths = {p: sorted(m) for p, m in companion_client.get("/openapi.json").json()["paths"].items() if "guidance" in p}
    assert paths == {
        "/guidance": ["get"], "/guidance/{slug}": ["get"],
        "/admin/guidance": ["get", "post"], "/admin/guidance/{guidance_id}": ["patch"],
    }
