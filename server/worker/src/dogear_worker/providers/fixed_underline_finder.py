"""An underline finder that calls no model. It serves local runs and tests of the whole app."""

from typing import override

from dogear_worker.ports import BrokenOutput, ProviderUnavailable, UnderlineFinder, WordsFound

# A word of the page that the fixed page reader reads.
FIXED_UNDERLINES = WordsFound(words=("stars",), model_id="fixed")


class FixedUnderlineFinder(UnderlineFinder):
    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return FIXED_UNDERLINES
