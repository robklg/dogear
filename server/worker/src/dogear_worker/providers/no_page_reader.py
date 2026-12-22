"""A page reader for an instance that does not read pages."""

from collections.abc import Sequence
from typing import override

from dogear_worker.ports import BrokenOutput, PageReader, PagesRead, ProviderUnavailable


class NoPageReader(PageReader):
    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
