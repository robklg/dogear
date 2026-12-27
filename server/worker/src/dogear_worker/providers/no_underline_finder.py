"""An underline finder for an instance that does not read pages."""

from typing import override

from dogear_worker.ports import BrokenOutput, ProviderUnavailable, UnderlineFinder, WordsFound


class NoUnderlineFinder(UnderlineFinder):
    @override
    async def find_underlines(
        self, content: bytes, media_type: str
    ) -> WordsFound | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
