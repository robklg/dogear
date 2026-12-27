"""A hard word finder that calls no model. It serves local runs and tests of the whole app."""

from typing import override

from dogear_worker.ports import BrokenOutput, HardWordFinder, ProviderUnavailable, WordsFound

# A word of the page that the fixed page reader reads.
FIXED_HARD_WORDS = WordsFound(words=("counted",), model_id="fixed")


class FixedHardWordFinder(HardWordFinder):
    @override
    async def find_words(
        self, instructions: str, material: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return FIXED_HARD_WORDS
