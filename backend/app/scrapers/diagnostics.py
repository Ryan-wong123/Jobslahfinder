"""Helpers that make live-browser scraper failures explain themselves.

Everything returned here ends up in the admin-only scraping error column and audit
log, so it is kept short, single-line, and free of query strings and page secrets.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

_WHITESPACE = re.compile(r"\s+")
_DEAD_DRIVER_MARKERS = (
    "readtimeout",
    "maxretryerror",
    "connection refused",
    "invalid session id",
    "disconnected",
    "not reachable",
    "chrome failed to start",
    "target window already closed",
    "no such window",
)


def _compact(value: str | None, limit: int) -> str:
    text = _WHITESPACE.sub(" ", value or "").strip()
    text = "".join(ch for ch in text if ch.isprintable())
    return text[:limit]


def page_diagnostics(driver: Any) -> str:
    """One-line description of what the browser is showing (title, host/path, text start)."""
    parts: list[str] = []
    try:
        parts.append(f"title='{_compact(driver.title, 80)}'")
    except Exception:  # noqa: BLE001 - diagnostics must never raise
        parts.append("title=<unavailable>")
    try:
        parsed = urlparse(driver.current_url or "")
        parts.append(f"url={parsed.hostname or ''}{parsed.path[:60]}")
    except Exception:  # noqa: BLE001
        parts.append("url=<unavailable>")
    try:
        body = driver.execute_script("return document.body ? document.body.innerText : ''")
        parts.append(f"text='{_compact(body, 100)}'")
    except Exception:  # noqa: BLE001
        parts.append("text=<unavailable>")
    return " ".join(parts)


def is_driver_dead(exc: BaseException) -> bool:
    """True when the browser/chromedriver connection is gone and continuing is pointless."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        text = f"{type(current).__name__} {current}".lower()
        if any(marker in text for marker in _DEAD_DRIVER_MARKERS):
            return True
        current = current.__cause__ or current.__context__
    return False


def quit_driver_quietly(driver: Any) -> None:
    """Quit the browser; if that fails, kill the chromedriver process so Chromium is not leaked."""
    try:
        driver.quit()
        return
    except Exception:  # noqa: BLE001 - cleanup must not mask the scrape result
        pass
    try:
        process = driver.service.process
        if process is not None:
            process.kill()
    except Exception:  # noqa: BLE001
        pass
