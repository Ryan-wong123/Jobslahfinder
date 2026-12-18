"""Offline labour-market data pipeline (specs/001-job-search-companion, FR-052 to FR-062).

Runs only as a batch command (``python -m pipelines``), never from a web request. Imported by nothing in ``backend/``
(``test_no_outbound.py`` enforces that, and that ``fetch.py`` is the only module allowed to use an HTTP client).
"""
__version__ = "0.1.0"
