"""Source registry and download allowlist loader (FR-052, FR-053, constitution 1.1.0 Egress).

``sources.yml`` is the single place that says which hosts the pipeline may talk to and which datasets it may download. Nothing is
inferred from the network: a dataset that is not listed with status ``verified`` is never fetched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

DEFAULT_REGISTRY = Path(__file__).resolve().parents[1] / "sources.yml"
HOST_PATTERN = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
DATASET_ID_PATTERN = re.compile(r"^d_[0-9a-f]{32}$")
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{2,79}$")
API_HOST = "api-open.data.gov.sg"
API_PATH = "/v1/public/api/datasets/{dataset_id}/{action}"


class RegistryError(ValueError):
    """The registry file is malformed or unsafe. Messages name keys and fields, never secrets."""


class AllowlistError(Exception):
    """A URL is outside the allowlist. ``reason`` is a short code; the message never contains a query string."""

    def __init__(self, reason: str, where: str = "") -> None:
        super().__init__(f"{reason}{': ' + where if where else ''}")
        self.reason = reason


@dataclass(frozen=True)
class AllowedHost:
    host: str
    path_prefixes: tuple[str, ...]
    reason: str


@dataclass(frozen=True)
class FetchSettings:
    max_bytes: int = 20 * 1024 * 1024
    timeout_seconds: float = 30.0
    max_redirects: int = 3
    user_agent: str = "reentry-companion-pipeline"
    pace_seconds: float = 12.0  # 5 API requests a minute without a key (guide.data.gov.sg, read 2026-12-18)
    max_retries: int = 3


@dataclass(frozen=True)
class Source:
    key: str
    status: str
    dataset_id: str | None
    title: str
    publisher: str
    licence: str | None
    format: str
    cadence_days: int
    columns: tuple[str, ...]
    verified_on: date | None
    last_verified_sha256_prefix: str | None = None

    @property
    def downloadable(self) -> bool:
        return self.status == "verified" and self.dataset_id is not None and self.verified_on is not None


@dataclass
class Registry:
    allowed_hosts: dict[str, AllowedHost]
    fetch: FetchSettings
    sources: dict[str, Source]
    licences: dict[str, dict[str, Any]] = field(default_factory=dict)

    def allowlist_check(self, url: str) -> tuple[str, str]:
        """Return ``(host, path)`` for an allowed https URL, else raise AllowlistError. Query strings are never echoed."""
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as error:
            raise AllowlistError("malformed_url") from error
        if parts.scheme != "https":
            raise AllowlistError("scheme_not_https")
        if parts.username is not None or parts.password is not None:
            raise AllowlistError("credentials_in_url")
        if port not in (None, 443):
            raise AllowlistError("port_not_allowed")
        host = (parts.hostname or "").lower()
        allowed = self.allowed_hosts.get(host)
        if allowed is None:
            raise AllowlistError("host_not_allowlisted", host)
        path = parts.path or "/"
        if "\\" in path or ".." in path.split("/") or "%2e" in path.lower():
            raise AllowlistError("suspicious_path", host)
        if not any(path.startswith(prefix) for prefix in allowed.path_prefixes):
            raise AllowlistError("path_not_allowlisted", host)
        return host, path


def _date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    raise RegistryError("dates must be YYYY-MM-DD")


def load_registry(path: Path = DEFAULT_REGISTRY) -> Registry:
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise RegistryError("registry unreadable") from error
    if not isinstance(document, dict):
        raise RegistryError("registry must be a mapping")

    hosts: dict[str, AllowedHost] = {}
    for entry in document.get("allowed_hosts") or []:
        host = str(entry.get("host", "")) if isinstance(entry, dict) else ""
        if not HOST_PATTERN.match(host) or host != host.lower() or "*" in host:
            raise RegistryError(f"allowed host is not an exact lower-case DNS name: {host[:60]!r}")
        prefixes = tuple(entry.get("path_prefixes") or ["/"])
        if not all(isinstance(p, str) and p.startswith("/") for p in prefixes):
            raise RegistryError(f"path prefixes for {host} must start with /")
        if host in hosts:
            raise RegistryError(f"duplicate allowed host {host}")
        hosts[host] = AllowedHost(host=host, path_prefixes=prefixes, reason=str(entry.get("reason", "")))
    if API_HOST not in hosts:
        raise RegistryError(f"the dataset API host {API_HOST} must be allowlisted")

    raw_fetch = document.get("fetch") or {}
    settings = FetchSettings(
        max_bytes=int(raw_fetch.get("max_bytes", FetchSettings.max_bytes)),
        timeout_seconds=float(raw_fetch.get("timeout_seconds", FetchSettings.timeout_seconds)),
        user_agent=str(raw_fetch.get("user_agent", FetchSettings.user_agent)),
    )
    if raw_fetch.get("send_credentials", False):
        raise RegistryError("send_credentials must stay false")
    if raw_fetch.get("follow_redirects_only_within_allowlist", True) is not True:
        raise RegistryError("redirects must stay within the allowlist")
    if settings.max_bytes <= 0 or settings.timeout_seconds <= 0:
        raise RegistryError("fetch limits must be positive")

    sources: dict[str, Source] = {}
    for entry in document.get("sources") or []:
        key = str(entry.get("key", ""))
        if not KEY_PATTERN.match(key) or key in sources:
            raise RegistryError(f"bad or duplicate source key {key[:60]!r}")
        dataset_id = entry.get("data_gov_sg_dataset_id")
        if dataset_id is not None and not DATASET_ID_PATTERN.match(str(dataset_id)):
            raise RegistryError(f"bad dataset id for {key}")
        status = str(entry.get("status", "candidate"))
        columns = tuple(str(c) for c in entry.get("columns") or [])
        source = Source(
            key=key, status=status, dataset_id=dataset_id, title=str(entry.get("title", "")),
            publisher=str(entry.get("publisher", "Ministry of Manpower (via data.gov.sg)")),
            licence=entry.get("licence"), format=str(entry.get("format", "csv")),
            cadence_days=int(entry.get("cadence_days", 0) or 0), columns=columns, verified_on=_date(entry.get("verified_on")),
            last_verified_sha256_prefix=(entry.get("last_verified_download") or {}).get("sha256_prefix"),
        )
        if status == "verified":
            problems = [
                name for name, ok in (
                    ("dataset id", source.dataset_id), ("licence", source.licence), ("columns", columns),
                    ("verified_on", source.verified_on), ("cadence_days", source.cadence_days > 0), ("csv format", source.format == "csv"),
                ) if not ok
            ]
            if problems:
                raise RegistryError(f"verified source {key} is missing: {', '.join(problems)}")
        sources[key] = source
    licences = document.get("licences") or {}
    for source in sources.values():
        if source.status == "verified" and source.licence not in licences:
            raise RegistryError(f"source {source.key} names an unknown licence")
    return Registry(allowed_hosts=hosts, fetch=settings, sources=sources, licences=licences)
