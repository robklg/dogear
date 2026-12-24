"""Photos of pages that a developer keeps on their own device, to find out why one was misread.

Off unless the configuration names a folder (PRIV-006). The developer removes
the photos.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import override
from uuid import uuid4

from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable

KEEP_PHOTOS_VARIABLE = "DOGEAR_KEEP_PHOTOS"
SUFFIXES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def is_in_repository(folder: Path) -> bool:
    resolved = folder.resolve()
    return any((place / ".git").exists() for place in (resolved, *resolved.parents))


class KeepingPageReader(PageReader):
    """Reads with another page reader, and keeps each photo beside the answer to it."""

    def __init__(self, reader: PageReader, folder: Path) -> None:
        self._reader: PageReader = reader
        self._folder: Path = folder

    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        # In the order of arrival, and apart where two arrive at the same moment.
        name = f"{datetime.now(UTC):%Y%m%d-%H%M%S-%f}-{uuid4().hex[:6]}"
        asked = {"language": language, "rules_broken_before": list(broken)}
        self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._write(f"{name}{SUFFIXES.get(media_type, '.photo')}", content)
        # Before the model is asked: a photo that runs out of time gets no answer.
        self._record(name, {**asked, "outcome": "no answer in time", "answer": {}})
        answer = await self._reader.read_pages(content, media_type, language, broken)
        self._record(name, {**asked, "outcome": type(answer).__name__, "answer": asdict(answer)})
        return answer

    def _record(self, name: str, record: Mapping[str, object]) -> None:
        text = json.dumps(record, ensure_ascii=False, indent=2)
        self._write(f"{name}.json", text.encode())

    def _write(self, name: str, content: bytes) -> None:
        """Write a file that only the developer can read, also in a folder that others can."""
        path = self._folder / name
        path.touch(mode=0o600)
        _ = path.write_bytes(content)
