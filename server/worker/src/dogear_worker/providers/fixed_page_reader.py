"""A page reader that calls no model.

It serves local runs and tests of the whole app. It reads one invented page.
"""

from collections.abc import Sequence
from typing import override

from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable

FIXED_PAGES = PagesRead(
    pages=(
        PageRead(
            number=1,
            text="The first owl woke before the others and counted the stars.",
            framing="whole",
            legibility="clear",
        ),
    ),
    model_id="fixed",
)


class FixedPageReader(PageReader):
    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return FIXED_PAGES
