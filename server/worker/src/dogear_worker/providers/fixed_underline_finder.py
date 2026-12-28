"""An underline finder that calls no model. It serves local runs and tests of the whole app."""

import json
from typing import override

from dogear_worker.ports import BrokenOutput, ProviderUnavailable, UnderlineFinder, WordsFound
from dogear_worker.underline_instructions import VERSION
from dogear_worker_contract.raw_answer import RawAnswer

# A word of the page that the fixed page reader reads.
WORDS = ("stars",)
FIXED_UNDERLINES = WordsFound(
    words=WORDS,
    model_id="fixed",
    raw=RawAnswer(
        text=json.dumps({"words": WORDS}),
        stop_reason="end_turn",
        model_id="fixed",
        instructions_version=VERSION,
    ),
)


class FixedUnderlineFinder(UnderlineFinder):
    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return FIXED_UNDERLINES
