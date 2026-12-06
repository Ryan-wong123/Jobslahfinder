"""Validation of user-supplied job links and the keys used for duplicate detection (R-04, FR-026).

A link is syntax-checked and kept as inert text. Nothing in this module (or anywhere else) ever requests it, so
there is no server-side request to a user-controlled address. Hostnames are NOT resolved either: only IP *literals*
are inspected, because resolving a name would itself be a request to a user-supplied host.
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

MAX_LINK_LENGTH = 2048

_FORBIDDEN_CHARS = re.compile(r"[\s\x00-\x1f\x7f\\<>\"`]")
_HOST_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")
_NUMERIC_HOST = re.compile(r"^(0x[0-9a-f]*|[0-9]+)(\.(0x[0-9a-f]*|[0-9]+))*$")
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".intranet", ".lan", ".home", ".corp", ".localdomain")


class InvalidLinkError(ValueError):
    """Raised for any link that is not an acceptable plain https reference. The message is safe to show."""


@dataclass(frozen=True)
class ValidatedLink:
    url: str  # normalised, fragment removed, safe to store and display as text
    link_key: str  # SHA-256 hex of ``url`` for duplicate detection


def _reject(reason: str = "Enter a valid https link.") -> InvalidLinkError:
    return InvalidLinkError(reason)


def _check_host(host: str) -> str:
    host = host.lower().rstrip(".")
    if not host:
        raise _reject()
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None:
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        if not address.is_global:
            raise _reject()
        return host
    if _NUMERIC_HOST.match(host):
        # Decimal, octal or hex IPv4 shorthand such as 2130706433 or 0x7f.1 are rejected outright.
        raise _reject()
    if host == "localhost" or host.endswith(_LOCAL_SUFFIXES) or "." not in host:
        raise _reject()
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise _reject() from exc
    if len(ascii_host) > 253 or not all(_HOST_LABEL.match(label) for label in ascii_host.split(".")):
        raise _reject()
    return ascii_host


def validate_link(value: str) -> ValidatedLink:
    """Validate and normalise ``value``; raise :class:`InvalidLinkError` when it is not acceptable.

    Accepted: ``https`` only, at most 2,048 characters, a public host, no embedded credentials. The fragment is
    removed. Rejected: other schemes (``javascript:``, ``http:``, ``file:`` ...), credentials, private, loopback,
    link-local or reserved IP literals, ``localhost``-style names, control characters and whitespace.
    """
    if not isinstance(value, str):
        raise _reject()
    candidate = value.strip()
    if not candidate or len(candidate) > MAX_LINK_LENGTH or _FORBIDDEN_CHARS.search(candidate):
        raise _reject()
    try:
        parts = urlsplit(candidate)
        port = parts.port
    except ValueError as exc:
        raise _reject() from exc
    if parts.scheme.lower() != "https" or not parts.netloc or parts.hostname is None:
        raise _reject()
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise _reject()
    host = _check_host(parts.hostname)
    if port is not None and not (1 <= port <= 65535):
        raise _reject()
    netloc = f"[{host}]" if ":" in host else host
    if port is not None and port != 443:
        netloc = f"{netloc}:{port}"
    path = parts.path or "/"
    normalised = urlunsplit(("https", netloc, path, parts.query, ""))  # fragment dropped
    if len(normalised) > MAX_LINK_LENGTH:
        raise _reject()
    return ValidatedLink(url=normalised, link_key=hashlib.sha256(normalised.encode("utf-8")).hexdigest())


def _normalise_for_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def application_dedupe_key(title: str, company: str) -> str:
    """SHA-256 of the lower-cased, whitespace-collapsed ``title|company`` (data-model.md ``dedupe_key``)."""
    return hashlib.sha256(f"{_normalise_for_key(title)}|{_normalise_for_key(company)}".encode("utf-8")).hexdigest()
