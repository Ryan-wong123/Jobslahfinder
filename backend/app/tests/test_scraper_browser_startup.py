"""Regression tests: scrapers must be able to start a browser and always release it."""

import importlib
import types

import pytest


class _FakeOptions:
    def __init__(self) -> None:
        self.arguments: list[str] = []
        self.binary_location = None

    def add_argument(self, value: str) -> None:
        self.arguments.append(value)


@pytest.mark.parametrize("module_name", ["jobslah", "fastjobs", "jobstreet"])
def test_driver_factory_runs_without_name_errors(monkeypatch, module_name: str) -> None:
    module = importlib.import_module(f"app.scrapers.{module_name}")
    created: dict[str, object] = {}
    fake_webdriver = types.SimpleNamespace(Chrome=lambda service, options: created.update(options=options) or "driver")
    monkeypatch.setattr(module, "webdriver", fake_webdriver)
    monkeypatch.setattr(module, "Options", _FakeOptions)
    monkeypatch.setattr(module, "Service", lambda path: path)
    monkeypatch.setattr(module, "ChromeDriverManager", object)
    monkeypatch.setattr(module, "chrome_driver_path", lambda: "/usr/bin/chromedriver")
    monkeypatch.setenv("SCRAPER_PROXY_URL", "http://scraper-proxy:3128")

    factory = getattr(module, "create_driver", None) or module.create_selenium_driver
    assert factory() == "driver"
    assert "--proxy-server=http://scraper-proxy:3128" in created["options"].arguments


def test_mycareersfuture_releases_browser_when_page_scrape_fails(monkeypatch) -> None:
    module = importlib.import_module("app.scrapers.mycareersfuture")

    class FakeDriver:
        quit_calls = 0

        def quit(self) -> None:
            FakeDriver.quit_calls += 1

    monkeypatch.setattr(module, "create_driver", lambda: FakeDriver())

    def boom(driver, page, **kwargs):
        raise RuntimeError("chromium crashed")

    monkeypatch.setattr(module, "_scrape_page_with_driver", boom)
    with pytest.raises(RuntimeError):
        module.scrape_page(0)
    assert FakeDriver.quit_calls == 1


def test_mycareersfuture_keeps_jobs_when_a_later_page_fails(monkeypatch) -> None:
    module = importlib.import_module("app.scrapers.mycareersfuture")
    monkeypatch.setattr(module, "ensure_scraper_dependencies", lambda: None)

    def fake_scrape_page(page, **kwargs):
        if page == 1:
            raise RuntimeError("transient")
        return [{"external_job_id": f"job-{page}"}]

    monkeypatch.setattr(module, "scrape_page", fake_scrape_page)
    jobs = module.scrape_mycareersfuture_jobs(timeout_seconds=30)
    assert [job["external_job_id"] for job in jobs] == ["job-0", "job-2"]
