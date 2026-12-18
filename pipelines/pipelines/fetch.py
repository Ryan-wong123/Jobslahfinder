"""The only network code in the pipeline (FR-053, constitution 1.1.0 Egress; ``test_no_outbound.py`` allows an HTTP client here only).

Rules this module enforces, each covered by ``tests/test_fetch.py``:

* every URL, including each redirect hop and the file URL returned by the dataset API, is checked against the registry allowlist
  (https only, exact host, path prefix, no credentials, no odd ports) *before* any request is made;
* redirects are followed by hand, at most ``max_redirects``, and a hop outside the allowlist is refused, not followed;
* responses are streamed with a hard size cap and a content-type check, with a timeout on every request;
* no cookies, no Authorization header, a generic user agent, and no query string (signed tokens) in logs, errors or stored URLs;
* the data.gov.sg API quota (5 requests a minute without a key) is respected by pacing, with bounded back-off on HTTP 429.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from pipelines.config import API_HOST, API_PATH, AllowlistError, Registry, Source

CSV_TYPES = {"text/csv", "application/csv", "application/octet-stream", "binary/octet-stream", "text/plain"}
JSON_TYPES = {"application/json"}
POLL_ATTEMPTS = 6


class FetchError(Exception):
    """A fetch failed. ``reason`` is a short code; messages never include query strings or response bodies."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}{': ' + detail if detail else ''}")
        self.reason = reason


@dataclass(frozen=True)
class FetchedFile:
    source_key: str
    dataset_id: str
    source_url: str  # host and path only: the signed query string is dropped
    fetched_at: datetime
    content: bytes
    sha256: str

    @property
    def bytes(self) -> int:
        return len(self.content)


def strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, "", ""))


class Fetcher:
    def __init__(
        self,
        registry: Registry,
        *,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self.registry = registry
        self._sleep = sleep
        self._clock = clock
        self._now = now
        settings = registry.fetch
        self._client = client or httpx.Client(
            timeout=settings.timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": settings.user_agent, "Accept": "*/*"},
            cookies=None,
        )
        self._owns_client = client is None
        self._last_api_call: float | None = None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    # -- one allowlisted GET ------------------------------------------------------------------------------------------------
    def _get(self, url: str, *, accept: set[str], api: bool = False) -> tuple[bytes, str]:
        settings = self.registry.fetch
        current = url
        for _hop in range(settings.max_redirects + 1):
            self.registry.allowlist_check(current)  # refuses before any request is made
            if api:
                self._pace()
            try:
                with self._client.stream("GET", current, headers={"User-Agent": settings.user_agent}) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("redirect_without_location")
                        current = urljoin(current, location)
                        continue
                    if response.status_code == 429:
                        raise FetchError("rate_limited")
                    # The data.gov.sg dataset API answers 201 (observed live 2026-12-18, as its guide shows); file hosts answer 200.
                    if response.status_code not in ((200, 201) if api else (200,)):
                        raise FetchError("http_status", str(response.status_code))
                    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    if content_type not in accept:
                        raise FetchError("unexpected_content_type", content_type or "none")
                    declared = response.headers.get("content-length")
                    if declared and declared.isdigit() and int(declared) > settings.max_bytes:
                        raise FetchError("too_large")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body.extend(chunk)
                        if len(body) > settings.max_bytes:
                            raise FetchError("too_large")
                    return bytes(body), content_type
            except httpx.TimeoutException as error:
                raise FetchError("timeout") from error
            except httpx.TransportError as error:
                raise FetchError("transport_error", type(error).__name__) from error
        raise FetchError("too_many_redirects")

    def _pace(self) -> None:
        settings = self.registry.fetch
        if self._last_api_call is not None:
            wait = settings.pace_seconds - (self._clock() - self._last_api_call)
            if wait > 0:
                self._sleep(wait)
        self._last_api_call = self._clock()

    def _api_json(self, dataset_id: str, action: str) -> dict:
        url = f"https://{API_HOST}{API_PATH.format(dataset_id=dataset_id, action=action)}"
        settings = self.registry.fetch
        for attempt in range(settings.max_retries + 1):
            try:
                body, _ = self._get(url, accept=JSON_TYPES, api=True)
                break
            except FetchError as error:
                if error.reason == "rate_limited" and attempt < settings.max_retries:
                    self._sleep(settings.pace_seconds * (2**attempt))
                    continue
                raise
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as error:
            raise FetchError("api_not_json") from error
        if not isinstance(payload, dict) or payload.get("code") != 0:
            raise FetchError("api_error", str(payload.get("name", "")) if isinstance(payload, dict) else "")
        return payload

    # -- a registered dataset -----------------------------------------------------------------------------------------------
    def download_dataset(self, source: Source) -> FetchedFile:
        if not source.downloadable or source.dataset_id is None:
            raise FetchError("source_not_verified", source.key)
        self._api_json(source.dataset_id, "initiate-download")
        file_url = ""
        for attempt in range(POLL_ATTEMPTS):
            payload = self._api_json(source.dataset_id, "poll-download")
            data = payload.get("data") or {}
            if data.get("status") == "DOWNLOAD_SUCCESS" and isinstance(data.get("url"), str):
                file_url = data["url"]
                break
            if attempt + 1 < POLL_ATTEMPTS:
                self._sleep(self.registry.fetch.pace_seconds)
        if not file_url:
            raise FetchError("download_not_ready", source.key)
        try:
            self.registry.allowlist_check(file_url)
        except AllowlistError as error:
            raise FetchError("file_url_not_allowlisted", error.reason) from error
        content, _ = self._get(file_url, accept=CSV_TYPES)
        return FetchedFile(
            source_key=source.key,
            dataset_id=source.dataset_id,
            source_url=strip_query(file_url),
            fetched_at=self._now(),
            content=content,
            sha256=hashlib.sha256(content).hexdigest(),
        )
