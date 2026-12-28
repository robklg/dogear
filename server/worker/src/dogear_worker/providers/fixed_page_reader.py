"""A page reader that calls no model.

It serves local runs and tests of the whole app. It reads one invented page.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict
from typing import override

from dogear_worker.page_instructions import VERSION
from dogear_worker.ports import BrokenOutput, PageRead, PageReader, PagesRead, ProviderUnavailable
from dogear_worker_contract.raw_answer import RawAnswer

PAGE = PageRead(
    number=1,
    text="The first owl woke before the others and counted the stars.",
    framing="whole",
    legibility="clear",
)
FIXED_PAGES = PagesRead(
    pages=(PAGE,),
    model_id="fixed",
    raw=RawAnswer(
        text=json.dumps({"pages": [asdict(PAGE)]}),
        stop_reason="end_turn",
        model_id="fixed",
        instructions_version=VERSION,
    ),
)


class FixedPageReader(PageReader):
    @override
    async def read_pages(
        self, content: bytes, media_type: str, language: str, broken: Sequence[str]
    ) -> PagesRead | BrokenOutput | ProviderUnavailable:
        return FIXED_PAGES
