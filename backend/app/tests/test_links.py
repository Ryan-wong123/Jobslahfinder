"""URL validator (R-04, FR-026): https only, no credentials, no private literals, fragment stripped, stable key."""
import hashlib

import pytest

from app.services.links import InvalidLinkError, application_dedupe_key, validate_link


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com/job",
        "javascript:alert(1)",
        "JAVASCRIPT:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://example.com/x",
        "//example.com/job",
        "example.com/job",
        "https://",
        "https:///path",
        "https://user:pass@example.com/job",
        "https://user@example.com/job",
        "https://example.com@evil.test/job",
        "https://127.0.0.1/job",
        "https://127.1/job",
        "https://2130706433/job",
        "https://0x7f000001/job",
        "https://0177.0.0.1/job",
        "https://10.0.0.5/job",
        "https://192.168.1.10/job",
        "https://172.16.0.1/job",
        "https://169.254.169.254/latest/meta-data",
        "https://100.64.0.1/job",
        "https://0.0.0.0/job",
        "https://[::1]/job",
        "https://[fe80::1]/job",
        "https://[fc00::1]/job",
        "https://[::ffff:127.0.0.1]/job",
        "https://[::ffff:10.0.0.1]/job",
        "https://localhost/job",
        "https://app.localhost/job",
        "https://printer.local/job",
        "https://db.internal/job",
        "https://intranet/job",
        "https://exa mple.com/job",
        "https://example.com/job name",
        "https://example.com/job\nnext",
        "https://example.com/\x00",
        "https://example.com\\@evil.test/",
        "https://example.com/<script>",
        "https://-bad.example.com/job",
        "https://exa_mple.com/job",
        "https://example.com:99999/job",
        "https://example.com:0/job",
        "https://example.com:abc/job",
        "",
        "   ",
        "https://example.com/" + "a" * 2048,
    ],
)
def test_rejects_unsafe_or_malformed_links(value: str) -> None:
    with pytest.raises(InvalidLinkError):
        validate_link(value)


@pytest.mark.parametrize("value", [None, 123, ["https://example.com"], b"https://example.com"])
def test_rejects_non_string_input(value) -> None:
    with pytest.raises(InvalidLinkError):
        validate_link(value)  # type: ignore[arg-type]


def test_accepts_plain_https_link_and_strips_fragment() -> None:
    result = validate_link("  https://Jobs.Example.com/Careers/123?ref=abc#apply-now ")
    assert result.url == "https://jobs.example.com/Careers/123?ref=abc"
    assert "#" not in result.url
    assert result.link_key == hashlib.sha256(result.url.encode()).hexdigest()
    assert len(result.link_key) == 64


def test_normalisation_makes_equivalent_links_share_a_key() -> None:
    keys = {
        validate_link(v).link_key
        for v in (
            "https://example.com",
            "https://example.com/",
            "HTTPS://EXAMPLE.COM:443/",
            "https://example.com/#top",
            "https://example.com./",
        )
    }
    assert len(keys) == 1
    assert validate_link("https://example.com/a").link_key != validate_link("https://example.com/b").link_key
    assert validate_link("https://example.com:8443/").url == "https://example.com:8443/"


def test_accepts_public_ip_literal_and_length_boundary() -> None:
    assert validate_link("https://8.8.8.8/job").url == "https://8.8.8.8/job"
    path = "/" + "a" * (2048 - len("https://example.com/"))
    assert len(validate_link("https://example.com" + path).url) == 2048
    with pytest.raises(InvalidLinkError):
        validate_link("https://example.com" + path + "a")


def test_accepts_internationalised_host_as_punycode() -> None:
    result = validate_link("https://münchen.example/jobs")
    assert result.url.startswith("https://xn--mnchen-3ya.example/")


def test_error_message_is_generic_and_does_not_echo_input() -> None:
    with pytest.raises(InvalidLinkError) as caught:
        validate_link("https://user:s3cr3t@10.0.0.1/private")
    assert "s3cr3t" not in str(caught.value) and "10.0.0.1" not in str(caught.value)


def test_validator_makes_no_network_or_dns_calls(monkeypatch) -> None:
    import socket

    def boom(*args, **kwargs):
        raise AssertionError("network or DNS access attempted")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    monkeypatch.setattr(socket, "gethostbyname", boom)
    monkeypatch.setattr(socket.socket, "connect", boom)
    assert validate_link("https://this-host-does-not-resolve.example/job").url


def test_dedupe_key_ignores_case_and_spacing_but_not_content() -> None:
    base = application_dedupe_key("Data Analyst", "Acme Pte Ltd")
    assert base == application_dedupe_key("  data   ANALYST ", "acme pte ltd")
    assert base != application_dedupe_key("Data Scientist", "Acme Pte Ltd")
    assert base != application_dedupe_key("Data Analyst", "Other Co")
    assert len(base) == 64
