"""Regression tests: scrapers must be able to start a browser and always release it."""

import importlib
import types

import pytest


class _FakeOptions:
    def __init__(self) -> None:
        self.arguments: list[str] = []
        self.binary_location = None
        self.page_load_strategy = None

    def add_argument(self, value: str) -> None:
        self.arguments.append(value)


@pytest.mark.parametrize("module_name", ["jobslah", "fastjobs", "jobstreet"])
def test_driver_factory_runs_without_name_errors(monkeypatch, module_name: str) -> None:
    module = importlib.import_module(f"app.scrapers.{module_name}")
    created: dict[str, object] = {}
    class FakeChrome:
        def __init__(self, service, options) -> None:
            created.update(options=options, driver=self)

        def set_page_load_timeout(self, seconds) -> None:
            created["page_load_timeout"] = seconds

        def set_script_timeout(self, seconds) -> None:
            created["script_timeout"] = seconds

    fake_webdriver = types.SimpleNamespace(Chrome=FakeChrome)
    monkeypatch.setattr(module, "webdriver", fake_webdriver)
    monkeypatch.setattr(module, "Options", _FakeOptions)
    monkeypatch.setattr(module, "Service", lambda path: path)
    monkeypatch.setattr(module, "ChromeDriverManager", object)
    monkeypatch.setattr(module, "chrome_driver_path", lambda: "/usr/bin/chromedriver")
    monkeypatch.setenv("SCRAPER_PROXY_URL", "http://scraper-proxy:3128")

    factory = getattr(module, "create_driver", None) or module.create_selenium_driver
    assert factory() is created["driver"]
    assert "--proxy-server=http://scraper-proxy:3128" in created["options"].arguments
    # A hung page must not block a scrape for Selenium's 300s default.
    assert created["options"].page_load_strategy == "eager"
    assert 0 < created["page_load_timeout"] <= 60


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


def test_fastjobs_waits_for_rendered_job_links_not_just_body(monkeypatch) -> None:
    module = importlib.import_module("app.scrapers.fastjobs")
    waited: dict[str, object] = {}

    class FakeDriver:
        page_source = "<html></html>"

        def set_page_load_timeout(self, seconds) -> None:
            pass

        def get(self, url) -> None:
            raise module.TimeoutException("slow page")

        def execute_script(self, script) -> None:
            waited["stopped"] = script

    class FakeWait:
        def __init__(self, driver, seconds) -> None:
            pass

        def until(self, condition):
            waited["condition"] = condition
            return True

    monkeypatch.setattr(module, "WebDriverWait", FakeWait)
    monkeypatch.setattr(module, "EC", types.SimpleNamespace(presence_of_element_located=lambda locator: locator))
    monkeypatch.setattr(module, "By", types.SimpleNamespace(CSS_SELECTOR="css selector", TAG_NAME="tag name"))

    module.fetch_html_with_browser(FakeDriver(), module.FASTJOBS_LISTING_URL, timeout_seconds=15)

    assert waited["stopped"] == "window.stop();"
    assert waited["condition"] == ("css selector", "a[href*='/singapore-job-ad/']")


def test_jobslah_tolerates_slow_page_load_and_cleanup_errors(monkeypatch) -> None:
    module = importlib.import_module("app.scrapers.jobslah")

    class FakeDriver:
        def get(self, url) -> None:
            raise module.TimeoutException("slow page")

        def execute_script(self, script) -> None:
            pass

        def quit(self) -> None:
            raise RuntimeError("chromedriver already gone")

    class FakeWait:
        def __init__(self, driver, seconds) -> None:
            pass

        def until(self, condition):
            raise module.TimeoutException("no cards")

    monkeypatch.setattr(module, "create_driver", lambda: FakeDriver())
    monkeypatch.setattr(module, "WebDriverWait", FakeWait)
    monkeypatch.setattr(module, "EC", types.SimpleNamespace(presence_of_element_located=lambda locator: locator))
    monkeypatch.setattr(module, "By", types.SimpleNamespace(CSS_SELECTOR="css selector", ID="id"))

    # The real failure (no cards) must surface, not the cleanup error.
    with pytest.raises(RuntimeError, match="Timed out waiting for JobsLah job cards"):
        module.scrape_jobslah_jobs(timeout_seconds=15)


def test_page_diagnostics_is_single_line_and_drops_query_strings() -> None:
    from app.scrapers.diagnostics import page_diagnostics

    class FakeDriver:
        title = "Just a moment...\n"
        current_url = "https://www.fastjobs.sg/singapore-jobs/?token=abc123&x=1"

        def execute_script(self, script):
            return "Checking your browser\nbefore accessing " + "x" * 500

    text = page_diagnostics(FakeDriver())
    assert "\n" not in text
    assert "title='Just a moment...'" in text
    assert "url=www.fastjobs.sg/singapore-jobs/" in text
    assert "abc123" not in text
    assert len(text) < 320


def test_page_diagnostics_never_raises() -> None:
    from app.scrapers.diagnostics import page_diagnostics

    class BrokenDriver:
        @property
        def title(self):
            raise RuntimeError("gone")

        current_url = None

        def execute_script(self, script):
            raise RuntimeError("gone")

    assert "<unavailable>" in page_diagnostics(BrokenDriver())


def test_dead_driver_detection_and_forced_cleanup() -> None:
    from app.scrapers.diagnostics import is_driver_dead, quit_driver_quietly

    class ReadTimeoutError(Exception):
        pass

    assert is_driver_dead(ReadTimeoutError("HTTPConnectionPool(host='localhost'): Read timed out."))
    wrapped = RuntimeError("scrape failed")
    wrapped.__cause__ = Exception("invalid session id")
    assert is_driver_dead(wrapped)
    assert not is_driver_dead(ValueError("selector not found"))

    killed: list[bool] = []

    class StuckDriver:
        service = types.SimpleNamespace(process=types.SimpleNamespace(kill=lambda: killed.append(True)))

        def quit(self) -> None:
            raise RuntimeError("chromedriver hung")

    quit_driver_quietly(StuckDriver())
    assert killed == [True]
