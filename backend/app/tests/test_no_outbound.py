"""No third-party scraping and no server fetch of user URLs (T004, research R-04, constitution II/IV, SC-005).

Fails when HTTP-client, socket or browser-automation imports appear anywhere in application code outside the
approved AI and mail client modules. The retired aggregation code (``app/scrapers``) is gone, so there is no
exemption list: every module under ``app`` and ``risk_engine`` is scanned (tasks T056 to T060).
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
SCAN_ROOTS = [BACKEND / "app", BACKEND / "risk_engine"]

# Modules (and everything below them) that must not be imported by application code.
FORBIDDEN = {
    "requests", "httpx", "urllib3", "aiohttp", "httplib2", "pycurl", "mechanize", "websocket", "websockets",
    "selenium", "playwright", "pyppeteer", "webdriver_manager", "fake_useragent", "scrapy", "bs4",
    "urllib.request", "http.client", "socket", "ftplib", "telnetlib", "smtplib", "google",
}

# The only places the server may talk to the outside: the AI provider and the mail provider.
ALLOWED_CLIENT_MODULES = {
    "app/services/ai_gateway.py": {"google"},  # Companion AI provider client (only outbound AI path)
    "app/services/email.py": {"smtplib"},  # mail provider
    # Existing AI call site kept until its feature moves onto ai_gateway.
    "app/services/resumes.py": {"google"},
}

DYNAMIC_IMPORTERS = {"__import__", "import_module"}


def _matches(name: str) -> str | None:
    for forbidden in FORBIDDEN:
        if name == forbidden or name.startswith(forbidden + "."):
            return forbidden
    return None


def find_forbidden_imports(source: str) -> set[str]:
    """Return the forbidden module names that ``source`` imports (statically or by a literal dynamic import)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            names = [base] + [f"{base}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.Call):
            func = node.func
            callee = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            names = [
                arg.value
                for arg in node.args[:1]
                if callee in DYNAMIC_IMPORTERS and isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            ]
        else:
            continue
        for name in names:
            hit = _matches(name)
            if hit:
                found.add(hit)
    return found


def _source_files():
    for root in SCAN_ROOTS:
        for path in sorted(root.rglob("*.py")):
            relative = path.relative_to(BACKEND).as_posix()
            if "/tests/" in relative or "/test/" in relative or relative.startswith("app/tests"):
                continue
            yield relative, path


def test_no_http_client_or_browser_automation_outside_ai_and_mail_modules() -> None:
    violations: list[str] = []
    for relative, path in _source_files():
        found = find_forbidden_imports(path.read_text(encoding="utf-8"))
        unexpected = found - ALLOWED_CLIENT_MODULES.get(relative, set())
        if unexpected:
            violations.append(f"{relative}: {sorted(unexpected)}")
    assert not violations, "Outbound or scraping imports outside the AI and mail client modules:\n" + "\n".join(violations)


def test_allowlists_only_name_files_that_exist() -> None:
    for relative in ALLOWED_CLIENT_MODULES:
        assert (BACKEND / relative).is_file(), f"stale allowlist entry: {relative}"
    assert not (BACKEND / "app" / "scrapers").exists(), "app/scrapers was retired and must not come back"


def test_allowed_modules_import_only_what_they_are_allowed_for() -> None:
    for relative, allowed in ALLOWED_CLIENT_MODULES.items():
        found = find_forbidden_imports((BACKEND / relative).read_text(encoding="utf-8"))
        assert found <= allowed, f"{relative} imports {sorted(found - allowed)}"


def test_new_companion_modules_are_not_exempt() -> None:
    """Everything added for the Companion is scanned; only the AI gateway may import the AI client."""
    scanned = {relative for relative, _ in _source_files()}
    for expected in ("app/services/links.py", "app/security/ownership.py", "app/services/ai_consent.py",
                     "app/api/ai_consent.py", "app/models/application.py", "app/security/rate_limit.py"):
        assert expected in scanned
        assert expected not in ALLOWED_CLIENT_MODULES


@pytest.mark.parametrize(
    "snippet,expected",
    [
        ("import requests", {"requests"}),
        ("import requests.adapters as a", {"requests"}),
        ("from requests import get", {"requests"}),
        ("import httpx", {"httpx"}),
        ("from httpx import Client", {"httpx"}),
        ("import urllib.request", {"urllib.request"}),
        ("from urllib import request", {"urllib.request"}),
        ("from urllib.request import urlopen", {"urllib.request"}),
        ("import urllib3", {"urllib3"}),
        ("import aiohttp", {"aiohttp"}),
        ("from selenium import webdriver", {"selenium"}),
        ("from selenium.webdriver.common.by import By", {"selenium"}),
        ("import playwright.sync_api", {"playwright"}),
        ("import http.client", {"http.client"}),
        ("import socket", {"socket"}),
        ("from google import genai", {"google"}),
        ("import bs4", {"bs4"}),
        ("__import__('requests')", {"requests"}),
        ("import importlib\nimportlib.import_module('httpx')", {"httpx"}),
        ("def f():\n    import requests\n", {"requests"}),
        ("import urllib.parse\nfrom urllib.parse import urlsplit", set()),
        ("import json, os, re", set()),
        ("from http import HTTPStatus", set()),
        ("from fastapi import HTTPException", set()),
        ("import requests_cache_is_not_the_same_name_but_prefix_is_checked", set()),
    ],
)
def test_detector_flags_what_it_should(snippet: str, expected: set[str]) -> None:
    assert find_forbidden_imports(snippet) == expected


def test_detector_catches_a_planted_violation(tmp_path) -> None:
    planted = tmp_path / "fetch_job_page.py"
    planted.write_text("import httpx\n\ndef fetch(url):\n    return httpx.get(url).text\n")
    assert find_forbidden_imports(planted.read_text()) == {"httpx"}


# --- Offline data pipeline and ML environment (constitution 1.1.0, spec FR-096, task T104) -----------------------------
#
# ``pipelines/`` and ``ml/`` live beside ``backend/`` and are never imported by the web, worker or maintenance code.
# Exactly one module may talk to the network: the pipeline fetch module, which validates every URL against the
# exact-host allowlist in ``pipelines/sources.yml`` (its own refusal tests are task T131). Nothing in ``ml/`` may use a
# network client. The directories do not exist until tasks T130 onward, so these scans pass vacuously until then.

REPO = BACKEND.parent
PIPELINE_ALLOWED_CLIENT_MODULES = {
    "pipelines/pipelines/fetch.py": {"httpx"},  # the only HTTP client; official open-data hosts from sources.yml only
}
OFFLINE_ROOTS = ("pipelines", "ml")


def _offline_files(root_name: str):
    root = REPO / root_name
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(REPO).as_posix()
        parts = set(path.relative_to(REPO).parts)
        if "tests" in parts or "test" in parts or "dbt" in parts or "fixtures" in parts or ".venv" in parts:
            continue
        yield relative, path


def test_pipeline_http_client_is_confined_to_the_fetch_module() -> None:
    violations: list[str] = []
    for relative, path in _offline_files("pipelines"):
        found = find_forbidden_imports(path.read_text(encoding="utf-8"))
        unexpected = found - PIPELINE_ALLOWED_CLIENT_MODULES.get(relative, set())
        if unexpected:
            violations.append(f"{relative}: {sorted(unexpected)}")
    assert not violations, "Network or scraping imports outside pipelines/pipelines/fetch.py:\n" + "\n".join(violations)


def test_ml_environment_has_no_network_clients() -> None:
    violations: list[str] = []
    for relative, path in _offline_files("ml"):
        found = find_forbidden_imports(path.read_text(encoding="utf-8"))
        if found:
            violations.append(f"{relative}: {sorted(found)}")
    assert not violations, "ml/ must read local files only:\n" + "\n".join(violations)


def test_pipeline_allowlist_names_only_existing_files_once_the_package_exists() -> None:
    if not (REPO / "pipelines" / "pipelines").is_dir():
        pytest.skip("pipelines package not created yet (task T130)")
    for relative in PIPELINE_ALLOWED_CLIENT_MODULES:
        assert (REPO / relative).is_file(), f"stale pipeline allowlist entry: {relative}"


def _imports_offline_package(source: str) -> set[str]:
    hits: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            top = name.split(".")[0]
            if top in {"pipelines", "ml"}:
                hits.add(top)
    return hits


def test_web_worker_and_maintenance_code_never_import_the_offline_packages() -> None:
    violations = [
        f"{relative}: {sorted(hits)}"
        for relative, path in _source_files()
        if (hits := _imports_offline_package(path.read_text(encoding="utf-8")))
    ]
    assert not violations, "Backend code must not import pipelines or ml:\n" + "\n".join(violations)


@pytest.mark.parametrize(
    "snippet,expected",
    [
        ("import pipelines.fetch", {"pipelines"}),
        ("from ml import export_model", {"ml"}),
        ("from ml.reports import x", {"ml"}),
        ("import markdown_it", set()),
        ("from app.services import rules", set()),
    ],
)
def test_offline_package_import_detector(snippet: str, expected: set[str]) -> None:
    assert _imports_offline_package(snippet) == expected
