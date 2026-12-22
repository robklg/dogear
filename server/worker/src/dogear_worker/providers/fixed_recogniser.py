"""A recogniser that calls no model.

It serves local runs and tests of the whole app. It names one invented book.
The stand-in of the browser app uses its own.
"""

from dataclasses import dataclass
from typing import override

from dogear_worker.ports import ProviderUnavailable, Read, Recogniser

FIXED_READ = Read(
    title="A Tale of Three Owls",
    author="Ada Quill",
    translator=None,
    isbn=None,
    language="en",
    model_id="fixed",
)


@dataclass(frozen=True, slots=True)
class FixedRecogniser(Recogniser):
    answer: Read | ProviderUnavailable = FIXED_READ

    @override
    async def read_photo(self, content: bytes, media_type: str) -> Read | ProviderUnavailable:
        return self.answer

    @override
    async def read_text(self, text: str) -> Read | ProviderUnavailable:
        return self.answer
