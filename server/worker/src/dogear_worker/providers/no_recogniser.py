"""A recogniser for an instance that does not read books with a model."""

from typing import override

from dogear_worker.ports import ProviderUnavailable, Read, Recogniser


class NoRecogniser(Recogniser):
    @override
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        return ProviderUnavailable()

    @override
    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        return ProviderUnavailable()
