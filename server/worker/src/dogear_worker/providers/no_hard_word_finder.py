"""A hard word finder for an instance that does not read pages."""

from typing import override

from dogear_worker.ports import BrokenOutput, HardWordFinder, ProviderUnavailable, WordsFound


class NoHardWordFinder(HardWordFinder):
    @override
    async def find_words(
        self, instructions: str, material: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
