import importlib


def test_mycareersfuture_import_does_not_execute_scraper() -> None:
    module = importlib.import_module("app.scrapers.mycareersfuture")

    assert hasattr(module, "main")
    assert hasattr(module, "scrape_mycareersfuture_jobs")


def test_jobslah_import_does_not_execute_scraper() -> None:
    module = importlib.import_module("app.scrapers.jobslah")

    assert hasattr(module, "fetch_jobslah_jobs")
    assert module.parse_employment_and_location("Full TimeOn-siteMarine Parade, Singapore") == (
        "Full Time",
        "Marine Parade, Singapore",
    )
