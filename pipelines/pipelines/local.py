"""A downloader that reads files from a directory instead of the network (no-network tests, offline demos, ``--from-dir``).

Files are named ``<source key>.csv``. Nothing here makes a request; the real downloader is ``pipelines.fetch.Fetcher``.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from pipelines.config import Source
from pipelines.fetch import FetchedFile, FetchError


class LocalFiles:
    def __init__(self, directory: Path, names: Mapping[str, str] | None = None) -> None:
        self.directory, self.names = directory, dict(names or {})

    def download_dataset(self, source: Source) -> FetchedFile:
        name = self.names.get(source.key, f"{source.key}.csv")
        path = self.directory / name
        try:
            content = path.read_bytes()
        except OSError as error:
            raise FetchError("local_file_missing", source.key) from error
        return FetchedFile(
            source_key=source.key, dataset_id=source.dataset_id or "", source_url=f"file://{path.name}",
            fetched_at=datetime.now(timezone.utc), content=content, sha256=hashlib.sha256(content).hexdigest(),
        )
