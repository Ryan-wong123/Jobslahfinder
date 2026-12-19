"""T131: the fetch module refuses everything outside the allowlist and enforces limits (FR-053, SC-110). No real network:
``httpx.MockTransport`` plays the publisher, and every test can see exactly which requests were made."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

import httpx
import pytest

from pipelines.config import AllowlistError, FetchSettings, RegistryError, load_registry
from pipelines.fetch import FetchError, Fetcher, strip_query

DATASET = "d_9917e751f7498502f70052a940a3f312"
BUCKET = "https://s3.ap-southeast-1.amazonaws.com/table-downloads-ingest.data.gov.sg"
FILE_URL = f"{BUCKET}/{DATASET}/abc.csv?X-Amz-Security-Token=SECRET-TOKEN&X-Amz-Signature=SIG"
CSV = b"year,occ_desc\n2025,analyst\n"


class Net:
    """Scripted publisher. ``routes`` maps (host, path) to a response factory; unknown routes fail the test."""

    def __init__(self, routes):
        self.routes, self.requests = routes, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.url.host, request.url.path)
        handler = self.routes.get(key)
        if handler is None:
            raise AssertionError(f"unexpected request to {request.url.host}{request.url.path}")
        return handler(request) if callable(handler) else handler


def json_response(payload, status=201):
    """The real data.gov.sg API answers HTTP 201 for initiate-download and poll-download (observed live 2026-12-18)."""
    return httpx.Response(status, json=payload)


def csv_response(body=CSV, content_type="text/csv"):
    return httpx.Response(200, content=body, headers={"content-type": content_type})


def build(registry, routes, **fetch_overrides):
    net = Net(routes)
    sleeps: list[float] = []
    clock = {"t": 0.0}

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["t"] += seconds

    settings = replace(registry.fetch, **fetch_overrides)
    reg = replace(registry, fetch=settings)
    client = httpx.Client(transport=httpx.MockTransport(net), follow_redirects=False)
    fetcher = Fetcher(reg, client=client, sleep=sleep, clock=lambda: clock["t"],
                      now=lambda: datetime(2026, 12, 18, tzinfo=timezone.utc))
    return fetcher, net, sleeps


def happy_routes():
    api = "/v1/public/api/datasets/%s/" % DATASET
    return {
        ("api-open.data.gov.sg", api + "initiate-download"): json_response({"code": 0, "data": {"message": "ok", "url": FILE_URL}}),
        ("api-open.data.gov.sg", api + "poll-download"): json_response({"code": 0, "data": {"status": "DOWNLOAD_SUCCESS", "url": FILE_URL}}),
        ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv"): csv_response(),
    }


def source(registry, key="mom_resident_occupational_wages_2025"):
    return registry.sources[key]


# ------------------------------------------------------------ happy path -----------------------------------------------------

def test_downloads_a_registered_dataset_and_never_stores_the_signed_query(registry) -> None:
    fetcher, net, _ = build(registry, happy_routes())
    fetched = fetcher.download_dataset(source(registry))
    assert fetched.content == CSV and fetched.bytes == len(CSV) and len(fetched.sha256) == 64
    assert fetched.source_url == f"{BUCKET}/{DATASET}/abc.csv"
    assert "SECRET-TOKEN" not in repr(fetched) and "?" not in fetched.source_url
    assert [r.url.host for r in net.requests] == ["api-open.data.gov.sg", "api-open.data.gov.sg", "s3.ap-southeast-1.amazonaws.com"]


def test_requests_carry_no_credentials_and_a_generic_user_agent(registry) -> None:
    fetcher, net, _ = build(registry, happy_routes())
    fetcher.download_dataset(source(registry))
    for request in net.requests:
        names = {k.lower() for k in request.headers}
        assert not names & {"authorization", "cookie", "x-api-key", "proxy-authorization"}
        assert request.headers["user-agent"] == "reentry-companion-pipeline"
        assert request.method == "GET" and request.url.scheme == "https"


def test_polling_waits_until_the_file_is_ready(registry) -> None:
    routes = happy_routes()
    api = "/v1/public/api/datasets/%s/poll-download" % DATASET
    states = iter(["DOWNLOAD_PENDING", "DOWNLOAD_PENDING", "DOWNLOAD_SUCCESS"])
    routes[("api-open.data.gov.sg", api)] = lambda req: json_response({"code": 0, "data": {"status": next(states), "url": FILE_URL}})
    fetcher, net, sleeps = build(registry, routes)
    assert fetcher.download_dataset(source(registry)).content == CSV
    assert len([r for r in net.requests if r.url.path.endswith("poll-download")]) == 3
    assert all(s >= registry.fetch.pace_seconds - 1e-9 for s in sleeps)


def test_gives_up_when_the_file_never_becomes_ready(registry) -> None:
    routes = happy_routes()
    api = "/v1/public/api/datasets/%s/poll-download" % DATASET
    routes[("api-open.data.gov.sg", api)] = json_response({"code": 0, "data": {"status": "DOWNLOAD_PENDING"}})
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "download_not_ready"


# ------------------------------------------------------- allowlist refusals --------------------------------------------------

@pytest.mark.parametrize(
    "url,reason",
    [
        ("https://evil.example.com/x.csv", "host_not_allowlisted"),
        ("http://api-open.data.gov.sg/v1/public/api/datasets/x/poll-download", "scheme_not_https"),
        ("https://api-open.data.gov.sg.evil.com/v1/public/api/datasets/x", "host_not_allowlisted"),
        ("https://evilapi-open.data.gov.sg/v1/public/api/datasets/x", "host_not_allowlisted"),
        ("https://data.gov.sg/datasets/x", "host_not_allowlisted"),
        ("https://user:pw@api-open.data.gov.sg/v1/public/api/datasets/x", "credentials_in_url"),
        ("https://api-open.data.gov.sg:8443/v1/public/api/datasets/x", "port_not_allowed"),
        ("https://api-open.data.gov.sg/other/path", "path_not_allowlisted"),
        ("https://s3.ap-southeast-1.amazonaws.com/some-other-bucket/file.csv", "path_not_allowlisted"),
        ("https://s3.ap-southeast-1.amazonaws.com/table-downloads-ingest.data.gov.sg/../other/f.csv", "suspicious_path"),
        ("https://s3.ap-southeast-1.amazonaws.com/table-downloads-ingest.data.gov.sg/%2e%2e/other", "suspicious_path"),
        ("https://203.0.113.9/v1/public/api/datasets/x", "host_not_allowlisted"),
        ("https://[::1]/v1/public/api/datasets/x", "host_not_allowlisted"),
        ("ftp://api-open.data.gov.sg/x", "scheme_not_https"),
        ("//api-open.data.gov.sg/x", "scheme_not_https"),
        ("https://api-open.data.gov.sg\\@evil.com/x", "host_not_allowlisted"),
    ],
)
def test_allowlist_check_refuses(registry, url, reason) -> None:
    with pytest.raises(AllowlistError) as caught:
        registry.allowlist_check(url)
    assert caught.value.reason in {reason, "malformed_url", "host_not_allowlisted", "credentials_in_url"}
    assert "SECRET" not in str(caught.value)


def test_allowlist_accepts_the_two_registered_hosts_case_insensitively(registry) -> None:
    assert registry.allowlist_check("https://API-OPEN.data.gov.sg/v1/public/api/datasets/d_x/poll-download")[0] == "api-open.data.gov.sg"
    assert registry.allowlist_check(f"{BUCKET}/{DATASET}/a.csv?sig=1")[1].endswith("a.csv")


def test_a_refused_url_makes_no_request_at_all(registry) -> None:
    fetcher, net, _ = build(registry, {})
    with pytest.raises(AllowlistError):
        fetcher._get("https://evil.example.com/x.csv", accept={"text/csv"})
    assert net.requests == []


def test_file_url_from_the_api_must_itself_be_allowlisted(registry) -> None:
    routes = happy_routes()
    api = "/v1/public/api/datasets/%s/poll-download" % DATASET
    for evil in ("https://evil.example.com/steal.csv", "http://s3.ap-southeast-1.amazonaws.com/table-downloads-ingest.data.gov.sg/x.csv",
                 "https://s3.ap-southeast-1.amazonaws.com/another-bucket/x.csv"):
        routes[("api-open.data.gov.sg", api)] = json_response({"code": 0, "data": {"status": "DOWNLOAD_SUCCESS", "url": evil}})
        fetcher, net, _ = build(registry, routes)
        with pytest.raises(FetchError) as caught:
            fetcher.download_dataset(source(registry))
        assert caught.value.reason == "file_url_not_allowlisted"
        assert not [r for r in net.requests if r.url.host != "api-open.data.gov.sg"]


def test_unverified_or_unknown_sources_are_never_fetched(registry) -> None:
    fetcher, net, _ = build(registry, {})
    for key in ("mom_resident_occupational_wages_by_sex_2025", "mom_reentry_12m_quarterly_by_age"):
        with pytest.raises(FetchError) as caught:
            fetcher.download_dataset(source(registry, key))
        assert caught.value.reason == "source_not_verified"
    assert net.requests == []


# --------------------------------------------------------------- redirects --------------------------------------------------

def test_a_redirect_off_the_allowlist_is_refused_and_not_followed(registry) -> None:
    routes = happy_routes()
    path = (("s3.ap-southeast-1.amazonaws.com"), f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[path] = httpx.Response(302, headers={"location": "https://evil.example.com/steal"})
    fetcher, net, _ = build(registry, routes)
    with pytest.raises(AllowlistError):
        fetcher.download_dataset(source(registry))
    assert all(r.url.host != "evil.example.com" for r in net.requests)


def test_a_downgrade_to_http_via_redirect_is_refused(registry) -> None:
    routes = happy_routes()
    path = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[path] = httpx.Response(301, headers={"location": "http://s3.ap-southeast-1.amazonaws.com/table-downloads-ingest.data.gov.sg/x.csv"})
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(AllowlistError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "scheme_not_https"


def test_a_redirect_within_the_allowlist_is_followed(registry) -> None:
    routes = happy_routes()
    first = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[first] = httpx.Response(302, headers={"location": f"/table-downloads-ingest.data.gov.sg/{DATASET}/moved.csv"})
    routes[("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/moved.csv")] = csv_response()
    fetcher, _, _ = build(registry, routes)
    assert fetcher.download_dataset(source(registry)).content == CSV


def test_redirect_loops_stop_after_the_limit(registry) -> None:
    routes = happy_routes()
    loop = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[loop] = httpx.Response(302, headers={"location": f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv"})
    fetcher, net, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "too_many_redirects"
    assert len([r for r in net.requests if r.url.host.startswith("s3")]) == registry.fetch.max_redirects + 1


# ------------------------------------------------------------------ limits --------------------------------------------------

def test_an_oversize_body_is_refused_by_declared_length_and_by_streaming(registry) -> None:
    path = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes = happy_routes()
    routes[path] = httpx.Response(200, content=b"x" * 10, headers={"content-type": "text/csv", "content-length": "999999"})
    fetcher, _, _ = build(registry, routes, max_bytes=1000)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "too_large"
    routes[path] = httpx.Response(200, content=b"y" * 5000, headers={"content-type": "text/csv"})  # no usable length
    fetcher, _, _ = build(registry, routes, max_bytes=1000)
    with pytest.raises(FetchError):
        fetcher.download_dataset(source(registry))


def test_a_body_exactly_at_the_cap_is_accepted(registry) -> None:
    routes = happy_routes()
    path = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[path] = csv_response(b"a" * 1000)  # the cap also applies to the small JSON API answers, so use a roomy one
    fetcher, _, _ = build(registry, routes, max_bytes=1000)
    assert fetcher.download_dataset(source(registry)).bytes == 1000
    routes[path] = csv_response(b"a" * 1001)
    fetcher, _, _ = build(registry, routes, max_bytes=1000)
    with pytest.raises(FetchError):
        fetcher.download_dataset(source(registry))


@pytest.mark.parametrize("content_type", ["text/html", "application/json", "image/png", "application/pdf", ""])
def test_the_wrong_content_type_is_refused(registry, content_type) -> None:
    routes = happy_routes()
    path = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[path] = httpx.Response(200, content=b"<html>", headers={"content-type": content_type} if content_type else {})
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "unexpected_content_type"


def test_charset_parameters_on_the_content_type_are_fine(registry) -> None:
    routes = happy_routes()
    path = ("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")
    routes[path] = csv_response(content_type="text/csv; charset=utf-8")
    fetcher, _, _ = build(registry, routes)
    assert fetcher.download_dataset(source(registry)).content == CSV


def test_a_timeout_is_a_fetch_error(registry) -> None:
    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)

    routes = happy_routes()
    routes[("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")] = boom
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "timeout"


def test_a_connection_failure_is_a_fetch_error_without_details(registry) -> None:
    def boom(request):
        raise httpx.ConnectError("dns failure for SECRET-HOST", request=request)

    routes = happy_routes()
    routes[("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")] = boom
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "transport_error" and "SECRET" not in str(caught.value)


@pytest.mark.parametrize("status", [403, 404, 500, 503])
def test_non_200_responses_are_refused(registry, status) -> None:
    routes = happy_routes()
    routes[("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")] = httpx.Response(status)
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "http_status"


# -------------------------------------------------------------------- pacing ------------------------------------------------

def test_api_calls_are_paced_to_the_published_quota(registry) -> None:
    fetcher, net, sleeps = build(registry, happy_routes())
    fetcher.download_dataset(source(registry))
    api_calls = [r for r in net.requests if r.url.host == "api-open.data.gov.sg"]
    assert len(api_calls) == 2 and len(sleeps) == 1 and sleeps[0] == pytest.approx(registry.fetch.pace_seconds)
    assert 60 / registry.fetch.pace_seconds <= 5, "at most 5 API requests a minute"


def test_http_429_backs_off_then_succeeds(registry) -> None:
    routes = happy_routes()
    api = "/v1/public/api/datasets/%s/initiate-download" % DATASET
    answers = iter([httpx.Response(429), httpx.Response(429), json_response({"code": 0, "data": {}})])
    routes[("api-open.data.gov.sg", api)] = lambda req: next(answers)
    fetcher, _, sleeps = build(registry, routes)
    assert fetcher.download_dataset(source(registry)).content == CSV
    backoffs = [s for s in sleeps if s >= registry.fetch.pace_seconds]
    assert backoffs[:2] == [registry.fetch.pace_seconds, registry.fetch.pace_seconds * 2]


def test_http_429_gives_up_after_the_retry_limit(registry) -> None:
    routes = happy_routes()
    routes[("api-open.data.gov.sg", "/v1/public/api/datasets/%s/initiate-download" % DATASET)] = httpx.Response(429)
    fetcher, net, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "rate_limited"
    assert len(net.requests) == registry.fetch.max_retries + 1


def test_api_errors_and_garbage_are_refused(registry) -> None:
    api = "/v1/public/api/datasets/%s/initiate-download" % DATASET
    for response, reason in ((json_response({"code": 2, "name": "DATASET_DOES_NOT_EXIST"}), "api_error"),
                             (httpx.Response(200, content=b"not json", headers={"content-type": "application/json"}), "api_not_json"),
                             (httpx.Response(200, content=b"{}", headers={"content-type": "text/html"}), "unexpected_content_type")):
        routes = happy_routes()
        routes[("api-open.data.gov.sg", api)] = response
        fetcher, _, _ = build(registry, routes)
        with pytest.raises(FetchError) as caught:
            fetcher.download_dataset(source(registry))
        assert caught.value.reason == reason


# ------------------------------------------------------------------- registry -----------------------------------------------

def test_strip_query_drops_tokens_and_lowercases_the_host() -> None:
    assert strip_query("https://S3.AP-southeast-1.amazonaws.com/b/f.csv?X-Amz-Signature=1#frag") == "https://s3.ap-southeast-1.amazonaws.com/b/f.csv"


@pytest.mark.parametrize(
    "host", ["*.data.gov.sg", "DATA.gov.sg", "203.0.113.9", "localhost", "data.gov.sg/path", "", "-bad.example.com", "a..b.com"],
)
def test_registry_rejects_unsafe_hosts(tmp_path, host) -> None:
    text = (
        "allowed_hosts:\n  - {host: api-open.data.gov.sg}\n  - {host: '%s'}\nsources: []\n" % host
    )
    path = tmp_path / "sources.yml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RegistryError):
        load_registry(path)


def test_registry_requires_the_api_host_and_refuses_credentials_or_open_redirects(tmp_path) -> None:
    for text in (
        "allowed_hosts:\n  - {host: example.com}\nsources: []\n",
        "allowed_hosts:\n  - {host: api-open.data.gov.sg}\nfetch: {send_credentials: true}\nsources: []\n",
        "allowed_hosts:\n  - {host: api-open.data.gov.sg}\nfetch: {follow_redirects_only_within_allowlist: false}\nsources: []\n",
        "allowed_hosts:\n  - {host: api-open.data.gov.sg}\nfetch: {max_bytes: 0}\nsources: []\n",
        "- not a mapping\n",
    ):
        path = tmp_path / "s.yml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(RegistryError):
            load_registry(path)


def test_a_verified_source_must_be_complete(tmp_path) -> None:
    base = "allowed_hosts:\n  - {host: api-open.data.gov.sg}\nlicences:\n  l: {}\nsources:\n  - {key: abc_source, status: verified, data_gov_sg_dataset_id: d_9917e751f7498502f70052a940a3f312, licence: l, format: csv, cadence_days: 365, columns: [a], verified_on: 2026-12-18}\n"
    path = tmp_path / "ok.yml"
    path.write_text(base, encoding="utf-8")
    assert load_registry(path).sources["abc_source"].downloadable
    for broken in (base.replace("licence: l,", ""), base.replace("columns: [a],", ""), base.replace("verified_on: 2026-12-18", ""),
                   base.replace("d_9917e751f7498502f70052a940a3f312", "d_short"), base.replace("licence: l,", "licence: nope,")):
        bad = tmp_path / "bad.yml"
        bad.write_text(broken, encoding="utf-8")
        with pytest.raises(RegistryError):
            load_registry(bad)


def test_the_shipped_registry_is_sound(registry) -> None:
    assert set(registry.allowed_hosts) == {"api-open.data.gov.sg", "s3.ap-southeast-1.amazonaws.com"}
    assert registry.allowed_hosts["s3.ap-southeast-1.amazonaws.com"].path_prefixes == ("/table-downloads-ingest.data.gov.sg/",)
    downloadable = [s for s in registry.sources.values() if s.downloadable]
    assert len(downloadable) == 6 and all(s.licence == "singapore_open_data_licence_v1" for s in downloadable)
    assert registry.fetch.max_bytes == 20 * 1024 * 1024 and registry.fetch.user_agent == "reentry-companion-pipeline"
    assert isinstance(FetchSettings().pace_seconds, float)
    assert "stats.mom.gov.sg" not in registry.allowed_hosts and "isomer-user-content.by.gov.sg" not in registry.allowed_hosts


def test_the_api_may_answer_200_or_201_but_the_file_host_must_answer_200(registry) -> None:
    routes = happy_routes()
    api = "/v1/public/api/datasets/%s/" % DATASET
    for action in ("initiate-download", "poll-download"):
        routes[("api-open.data.gov.sg", api + action)] = json_response({"code": 0, "data": {"status": "DOWNLOAD_SUCCESS", "url": FILE_URL}}, status=200)
    fetcher, _, _ = build(registry, routes)
    assert fetcher.download_dataset(source(registry)).content == CSV
    routes[("s3.ap-southeast-1.amazonaws.com", f"/table-downloads-ingest.data.gov.sg/{DATASET}/abc.csv")] = httpx.Response(201, content=CSV, headers={"content-type": "text/csv"})
    fetcher, _, _ = build(registry, routes)
    with pytest.raises(FetchError) as caught:
        fetcher.download_dataset(source(registry))
    assert caught.value.reason == "http_status"


def test_deferred_sources_are_registered_with_their_shape_but_never_fetched(registry) -> None:
    deferred = [s for s in registry.sources.values() if s.status == "columns_verified_deferred"]
    assert len(deferred) == 8
    fetcher, net, _ = build(registry, {})
    for deferred_source in deferred:
        assert deferred_source.columns and deferred_source.dataset_id and deferred_source.verified_on is not None
        assert not deferred_source.downloadable  # only status "verified" is ever fetched
        with pytest.raises(FetchError) as caught:
            fetcher.download_dataset(deferred_source)
        assert caught.value.reason == "source_not_verified"
    assert net.requests == []
    assert not [s for s in registry.sources.values() if s.status == "ids_verified_columns_pending"]
